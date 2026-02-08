"""IR generation and convolution.

Adapts the spectral deconvolution algorithm from
../generateBodyIR/generateBodyIR.py to work on in-memory numpy arrays.
"""

import numpy as np
from scipy.signal import fftconvolve
from scipy.signal.windows import hann
from scipy.fft import fft, ifft
import soundfile as sf
from PyQt6.QtCore import QThread, pyqtSignal


def generate_ir_from_array(audio_data, sample_rate):
    """Generate a body IR from a stereo audio array.

    Performs spectral deconvolution: IR = FFT(mic) / FFT(pickup),
    averaged over multiple segments with near-zero frequency protection.

    Based on http://acousticir.free.fr/spip.php?article136&var_mode=calcul

    Args:
        audio_data: Nx2 numpy array. Column 0 = piezo pickup, column 1 = mic.
        sample_rate: Sample rate in Hz.

    Returns:
        Tuple of (ir_1024, freq_x, freq_y, info_dict):
            ir_2048: 2048-sample float32 impulse response array.
            freq_x: Frequency axis array for plotting (Hz).
            freq_y: Magnitude array for plotting (dB).
            info_dict: Dict with 'segments_processed', 'avg_near_zero', 'sample_rate'.

    Raises:
        ValueError: If no suitable segments are found (all clipped or too low).
    """
    N = 2 ** 17  # ~3 second segment size at 44.1kHz
    nstep = 1
    nstart = 3   # Start from segment 3 (~6 seconds in)
    nlast = 15   # Check up to segment 15
    count = 0
    num_segments = 8  # Number of good segments to average
    nzcount = 0
    acc_sxy = np.zeros(N, dtype=complex)   # cross-spectral density
    acc_sxx = np.zeros(N, dtype=np.float64)  # auto-spectral density of piezo
    window = hann(N)

    max_gain_db = 100
    max_gain = 10 ** (max_gain_db / 20)

    for n in range(nstart, nlast, nstep):
        start = (n - 1) * N
        finish = n * N
        if finish > len(audio_data):
            break

        s = audio_data[start:finish, :]
        smax = max(np.max(np.abs(s[:, 0])), np.max(np.abs(s[:, 1])))

        clip = smax > 0.999
        toolow = smax < 0.178  # More than ~15 dB down

        if not (clip or toolow):
            pickup = s[:, 0] * window
            mic = s[:, 1] * window

            pupfft = fft(pickup)
            micfft = fft(mic)

            # H1 estimator: accumulate cross- and auto-spectral densities
            acc_sxy += np.conj(pupfft) * micfft
            acc_sxx += np.abs(pupfft) ** 2

            count += 1
            if count == num_segments:
                break

    if count == 0:
        raise ValueError(
            "Zero segments processed. All segments were either clipped "
            "(too loud) or had insufficient level (too quiet). "
            "Try adjusting your recording levels."
        )

    # H1 transfer function estimate: H = Sxy / Sxx
    eps = np.max(acc_sxx) * 10 ** (-max_gain_db / 10)
    h_fft = acc_sxy / (acc_sxx + eps)

    # Clip magnitude to max gain while preserving phase
    h_mag = np.abs(h_fft)
    nzcount = int(np.sum(h_mag > max_gain))
    h_mag = np.clip(h_mag, 0, max_gain)
    h_fft = h_mag * np.exp(1j * np.angle(h_fft))

    irnnz = ifft(h_fft)
    ir4096 = np.real(irnnz[0:4096])
    ir_2048 = ir4096[0:2048].astype(np.float32)

    # Frequency response for plotting (40 Hz – 16 kHz)
    fftir4096 = fft(ir4096)
    all_freq_y = 20 * np.log10(np.abs(fftir4096[0:2048]) + 1e-10)
    all_freq_x = sample_rate * np.arange(1, 2049) / 4096
    plot_mask = (all_freq_x >= 40) & (all_freq_x <= 16000)
    freq_x = all_freq_x[plot_mask]
    freq_y = all_freq_y[plot_mask]

    info = {
        'segments_processed': count,
        'avg_near_zero': nzcount / (count * 2) if count > 0 else 0,
        'sample_rate': sample_rate,
    }

    return ir_2048, freq_x, freq_y.real.astype(np.float64), info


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
