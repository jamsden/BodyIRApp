"""IR generation and convolution.

Adapts the spectral deconvolution algorithm from
../generateBodyIR/generateBodyIR.py to work on in-memory numpy arrays.
"""

import numpy as np
from scipy.signal import fftconvolve
from scipy.signal.windows import hann
from scipy.fft import rfft, irfft
import soundfile as sf
from PyQt6.QtCore import QThread, pyqtSignal

IR_LENGTH = 2048          # samples in the saved IR
SEGMENT_SIZE = 2 ** 14    # analysis segment; must be well above IR_LENGTH + piezo->mic delay
SKIP_SECONDS = 1.0        # ignore the start of the take (button press, getting ready)
CLIP_LEVEL = 0.999
MIN_LEVEL = 0.178         # reject segments whose peak is below this (~15 dB under full scale)
MAX_GAIN_DB = 100
PLOT_FFT_SIZE = 4096
PRE_ROLL = 128            # IR window starts this many samples before t=0 (keeps mic pre-response)
FADE_IN_LENGTH = 64       # half-Hann fade at the start of the IR (inside the pre-roll)
FADE_OUT_LENGTH = 256     # half-Hann fade at the end of the IR


def generate_ir_from_array(audio_data, sample_rate, segment_size=SEGMENT_SIZE,
                           skip_seconds=SKIP_SECONDS):
    """Generate a body IR from a stereo audio array.

    Estimates the piezo->mic transfer function with the H1 estimator
    H = Sxy / Sxx, where the cross- and auto-spectra are averaged Welch-style
    over Hann-windowed segments with 50% overlap. Segments that clip or are
    too quiet are skipped. The IR is the first IR_LENGTH samples of irfft(H).

    Based on http://acousticir.free.fr/spip.php?article136&var_mode=calcul

    Args:
        audio_data: Nx2 numpy array. Column 0 = piezo pickup, column 1 = mic.
        sample_rate: Sample rate in Hz.
        segment_size: Analysis segment length in samples.
        skip_seconds: Seconds at the start of the recording to ignore.

    Returns:
        Tuple of (ir, freq_x, freq_y, info_dict):
            ir: IR_LENGTH-sample float32 impulse response array.
            freq_x: Frequency axis array for plotting (Hz).
            freq_y: Magnitude array for plotting (dB).
            info_dict: Dict with 'segments_processed', 'avg_near_zero', 'sample_rate'.

    Raises:
        ValueError: If no suitable segments are found (all clipped or too low).
    """
    hop = segment_size // 2
    window = hann(segment_size, sym=False)
    n_bins = segment_size // 2 + 1
    acc_sxy = np.zeros(n_bins, dtype=np.complex128)  # cross-spectral density
    acc_sxx = np.zeros(n_bins, dtype=np.float64)     # auto-spectral density of piezo
    count = 0

    max_gain = 10 ** (MAX_GAIN_DB / 20)

    first = int(skip_seconds * sample_rate)
    for start in range(first, len(audio_data) - segment_size + 1, hop):
        s = audio_data[start:start + segment_size, :]
        smax = np.max(np.abs(s))
        if smax > CLIP_LEVEL or smax < MIN_LEVEL:
            continue

        pupfft = rfft(s[:, 0] * window)
        micfft = rfft(s[:, 1] * window)

        # H1 estimator: accumulate cross- and auto-spectral densities
        acc_sxy += np.conj(pupfft) * micfft
        acc_sxx += np.abs(pupfft) ** 2
        count += 1

    if count == 0:
        raise ValueError(
            "Zero segments processed. All segments were either clipped "
            "(too loud) or had insufficient level (too quiet). "
            "Try adjusting your recording levels."
        )

    # H1 transfer function estimate: H = Sxy / Sxx
    eps = np.max(acc_sxx) * 10 ** (-MAX_GAIN_DB / 10)
    h_fft = acc_sxy / (acc_sxx + eps)

    # Clip magnitude to max gain while preserving phase
    h_mag = np.abs(h_fft)
    nzcount = int(np.sum(h_mag > max_gain))
    h_mag = np.clip(h_mag, 0, max_gain)
    h_fft = h_mag * np.exp(1j * np.angle(h_fft))

    # One-sided spectrum -> real IR by construction. irfft is circular, so
    # response arriving at the mic before the piezo sits at the end of ir_full;
    # rotate by PRE_ROLL so the window starts slightly before t=0.
    ir_full = irfft(h_fft, n=segment_size)
    ir = np.roll(ir_full, PRE_ROLL)[:IR_LENGTH]
    ir[:FADE_IN_LENGTH] *= hann(2 * FADE_IN_LENGTH + 1)[:FADE_IN_LENGTH]
    ir[-FADE_OUT_LENGTH:] *= hann(2 * FADE_OUT_LENGTH + 1)[FADE_OUT_LENGTH + 1:]
    ir = ir.astype(np.float32)

    # Frequency response of the returned IR for plotting (40 Hz – 16 kHz)
    plot_spectrum = rfft(ir.astype(np.float64), PLOT_FFT_SIZE)
    all_freq_y = 20 * np.log10(np.abs(plot_spectrum) + 1e-10)
    all_freq_x = sample_rate * np.arange(len(plot_spectrum)) / PLOT_FFT_SIZE
    plot_mask = (all_freq_x >= 40) & (all_freq_x <= 16000)
    freq_x = all_freq_x[plot_mask]
    freq_y = all_freq_y[plot_mask]

    info = {
        'segments_processed': count,
        'avg_near_zero': nzcount / (count * 2) if count > 0 else 0,
        'sample_rate': sample_rate,
        'latency_samples': PRE_ROLL,
    }

    return ir, freq_x, freq_y.astype(np.float64), info


def convolve_with_ir(piezo_audio, ir):
    """Convolve a mono piezo signal with the IR.

    Args:
        piezo_audio: 1D float32 array of the piezo channel.
        ir: 1D float32 array of the impulse response.

    Returns:
        1D float32 array of the convolved audio, normalized to prevent clipping.
    """
    result = fftconvolve(piezo_audio, ir, mode='full').astype(np.float32)
    # Truncate to original length
    result = result[:len(piezo_audio)]
    # Normalize to prevent clipping
    peak = np.max(np.abs(result))
    if peak > 0:
        result = result * (0.95 / peak)
    return result


def blend_dry_wet(dry, wet, amount, latency_samples):
    """Mix dry and IR-processed audio, delaying dry to match the IR's latency.

    Args:
        dry: 1D array of unprocessed audio.
        wet: 1D array of dry convolved with the IR (same length as dry).
        amount: 0.0 = all dry, 1.0 = all wet.
        latency_samples: Pre-roll latency of the IR (info['latency_samples']).

    Returns:
        1D array the same length as dry.
    """
    delayed = np.zeros_like(dry)
    delayed[latency_samples:] = dry[:len(dry) - latency_samples]
    return (1.0 - amount) * delayed + amount * wet


def save_wav(audio, sample_rate, filepath):
    """Save audio array as a WAV file.

    Args:
        audio: numpy array (1D mono or 2D stereo).
        sample_rate: Sample rate in Hz.
        filepath: Output file path.
    """
    sf.write(filepath, audio, sample_rate)


class IRWorker(QThread):
    """QThread worker for IR generation (avoids blocking the GUI)."""

    finished = pyqtSignal(object, object, object, object)
    error = pyqtSignal(str)

    def __init__(self, audio_data, sample_rate, parent=None):
        super().__init__(parent)
        self._audio = audio_data
        self._sr = sample_rate

    def run(self):
        try:
            ir, freq_x, freq_y, info = generate_ir_from_array(self._audio, self._sr)
            self.finished.emit(ir, freq_x, freq_y, info)
        except Exception as e:
            self.error.emit(str(e))
