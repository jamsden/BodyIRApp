# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""IR generation and convolution.

The IR estimate began as an in-memory adaptation of the author's earlier
standalone generateBodyIR script (spectral deconvolution of a piezo/mic
recording, after http://acousticir.free.fr/spip.php?article136). It has
since been reworked into a Welch-averaged H1 estimator with coherence
regularisation, pre-roll windowing and optional smoothing / minimum
phase; see generate_ir_from_array() and the README for details.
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
REG_WINDOW_LENGTH = 512        # short IR window (incl. pre-roll) that low-coherence bins are pulled toward
COHERENCE_BAND = (40, 16000)   # Hz range used for info['mean_coherence']
PHASE_MODES = ('original', 'minimum')


def fractional_octave_smooth(freqs, values, fraction, weights=None):
    """Average `values` over a band `fraction` octaves wide centred on each bin.

    Args:
        freqs: Ascending bin frequencies (Hz), e.g. from an rfft.
        values: Array to smooth (same length), e.g. power |H|^2.
        fraction: Band width in octaves (1/3 = third-octave).
        weights: Optional per-bin weights (e.g. coherence); low-weight bins
            contribute less. Defaults to equal weights.

    Returns:
        Smoothed array, same length as values. Each band always includes its
        own bin, so very narrow (low-frequency) bands are left unchanged.
    """
    freqs = np.asarray(freqs, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    w = np.ones_like(values) if weights is None else np.asarray(weights, dtype=np.float64)
    w = w + 1e-12  # a band whose weights are all zero falls back to a plain mean
    idx = np.arange(len(freqs))
    lo = np.minimum(np.searchsorted(freqs, freqs * 2 ** (-fraction / 2), 'left'), idx)
    hi = np.maximum(np.searchsorted(freqs, freqs * 2 ** (fraction / 2), 'right'), idx + 1)
    cw = np.concatenate([[0.0], np.cumsum(w)])
    cv = np.concatenate([[0.0], np.cumsum(w * values)])
    return (cv[hi] - cv[lo]) / (cw[hi] - cw[lo])


def _minimum_phase_spectrum(h_mag, n):
    """Minimum-phase one-sided spectrum with magnitude h_mag (length n//2+1),
    via the folded real cepstrum."""
    cepstrum = irfft(np.log(np.maximum(h_mag, 1e-12)), n=n)
    fold = np.zeros(n)
    fold[0] = cepstrum[0]
    fold[1:n // 2] = 2 * cepstrum[1:n // 2]
    fold[n // 2] = cepstrum[n // 2]
    return np.exp(rfft(fold))


def _short_window_spectrum(h_fft, n):
    """Spectrum of the IR restricted to REG_WINDOW_LENGTH samples starting
    PRE_ROLL before t=0, with a half-Hann taper on the late part."""
    ir = np.roll(irfft(h_fft, n=n), PRE_ROLL)
    taper_len = REG_WINDOW_LENGTH - PRE_ROLL
    win = np.zeros(n)
    win[:PRE_ROLL] = 1.0
    win[PRE_ROLL:REG_WINDOW_LENGTH] = hann(2 * taper_len + 1)[taper_len + 1:]
    return rfft(np.roll(ir * win, -PRE_ROLL))


def generate_ir_from_array(audio_data, sample_rate, segment_size=SEGMENT_SIZE,
                           skip_seconds=SKIP_SECONDS, smoothing=None, phase='original'):
    """Generate a body IR from a stereo audio array.

    Estimates the piezo->mic transfer function with the H1 estimator
    H = Sxy / Sxx, where the cross- and auto-spectra are averaged Welch-style
    over Hann-windowed segments with 50% overlap. Segments that clip or are
    too quiet are skipped. Bins with low piezo/mic coherence are pulled toward
    the spectrum of a short-windowed IR. The IR is an IR_LENGTH window of
    irfft(H) starting PRE_ROLL samples before t=0, faded at both ends.

    Optionally the IR is made minimum phase (causal, so no pre-roll: latency
    0). Optional fractional-octave smoothing (coherence-weighted) of the
    magnitude always produces a minimum-phase IR.

    Based on http://acousticir.free.fr/spip.php?article136&var_mode=calcul

    Args:
        audio_data: Nx2 numpy array. Column 0 = piezo pickup, column 1 = mic.
        sample_rate: Sample rate in Hz.
        segment_size: Analysis segment length in samples.
        skip_seconds: Seconds at the start of the recording to ignore.
        smoothing: None, or smoothing bandwidth in octaves (e.g. 1/6, 1/3).
            Implies phase='minimum'.
        phase: 'original' (measured phase) or 'minimum' (minimum phase);
            only matters when smoothing is None.

    Returns:
        Tuple of (ir, freq_x, freq_y, info_dict):
            ir: IR_LENGTH-sample float32 impulse response array.
            freq_x: Frequency axis array for plotting (Hz).
            freq_y: Magnitude array for plotting (dB).
            info_dict: Dict with 'segments_processed', 'avg_near_zero', 'sample_rate',
                'latency_samples', 'coherence_freq', 'coherence', 'mean_coherence'.

    Raises:
        ValueError: If the recording is shorter than skip_seconds plus one
            segment, if no suitable segments are found (all clipped or too
            low), or if phase is not one of PHASE_MODES.
    """
    if phase not in PHASE_MODES:
        raise ValueError(f"Unknown phase mode {phase!r}; expected one of {PHASE_MODES}")

    hop = segment_size // 2
    window = hann(segment_size, sym=False)
    n_bins = segment_size // 2 + 1
    acc_sxy = np.zeros(n_bins, dtype=np.complex128)  # cross-spectral density
    acc_sxx = np.zeros(n_bins, dtype=np.float64)     # auto-spectral density of piezo
    acc_syy = np.zeros(n_bins, dtype=np.float64)     # auto-spectral density of mic
    count = 0

    max_gain = 10 ** (MAX_GAIN_DB / 20)

    first = int(skip_seconds * sample_rate)
    if len(audio_data) < first + segment_size:
        raise ValueError(
            f"Recording is too short ({len(audio_data) / sample_rate:.1f} s). "
            f"At least {(first + segment_size) / sample_rate:.1f} s is needed; "
            f"10 s or more gives a much better estimate."
        )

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
        acc_syy += np.abs(micfft) ** 2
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

    # Magnitude-squared coherence: 1 where the mic is fully explained by the
    # piezo, toward 0 where mic noise / unrelated sound dominates.
    freqs = np.arange(n_bins) * sample_rate / segment_size
    coherence = np.clip(np.abs(acc_sxy) ** 2 / (acc_sxx * acc_syy + 1e-30), 0.0, 1.0)

    # Regularise (frequency-dependent windowing): the body response is short,
    # while estimation noise is spread over the whole segment. Pull each bin
    # toward the spectrum of a short-windowed IR, in proportion to how
    # unreliable it is (1 - coherence). Complex blend keeps coherent phase.
    h_fft = coherence * h_fft + (1.0 - coherence) * _short_window_spectrum(h_fft, segment_size)

    h_mag = np.abs(h_fft)
    if smoothing:
        h_mag = np.sqrt(fractional_octave_smooth(freqs, h_mag ** 2, smoothing,
                                                 weights=coherence))

    # Backstop: clip magnitude to max gain
    nzcount = int(np.sum(h_mag > max_gain))
    h_mag = np.clip(h_mag, 0, max_gain)

    # A smoothed magnitude paired with the measured (jagged) phase isn't a
    # compact IR, and truncation brings the ripple back, so smoothing always
    # uses minimum phase.
    if phase == 'minimum' or smoothing:
        h_fft = _minimum_phase_spectrum(h_mag, segment_size)
        latency = 0
    else:
        h_fft = h_mag * np.exp(1j * np.angle(h_fft))
        latency = PRE_ROLL

    # One-sided spectrum -> real IR by construction. irfft is circular, so with
    # the measured phase, response arriving at the mic before the piezo sits at
    # the end of ir_full; rotate so the window starts PRE_ROLL before t=0.
    ir_full = irfft(h_fft, n=segment_size)
    ir = np.roll(ir_full, latency)[:IR_LENGTH]
    if latency:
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
        'latency_samples': latency,
        'coherence_freq': freqs,
        'coherence': coherence,
        'mean_coherence': float(np.mean(
            coherence[(freqs >= COHERENCE_BAND[0]) & (freqs <= COHERENCE_BAND[1])])),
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

    def __init__(self, audio_data, sample_rate, parent=None, **options):
        super().__init__(parent)
        self._audio = audio_data
        self._sr = sample_rate
        self._options = options  # passed to generate_ir_from_array (smoothing, phase)

    def run(self):
        try:
            ir, freq_x, freq_y, info = generate_ir_from_array(self._audio, self._sr, **self._options)
            self.finished.emit(ir, freq_x, freq_y, info)
        except Exception as e:
            self.error.emit(str(e))

