# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Tests for IR generation (ir_processor.generate_ir_from_array).

Synthetic recordings are built from a known "body" impulse response:
piezo = noise, mic = piezo convolved with the known IR (+ optional mic noise).
A correct estimator should recover the known IR's shape.
"""

import numpy as np
import pytest
from scipy.signal import fftconvolve

from ir_processor import (PRE_ROLL, blend_dry_wet, fractional_octave_smooth,
                          generate_ir_from_array)

IR_LEN = 2048


def _normalize(x, target_db=-12.0):
    """Same peak normalisation MainWindow applies before IR generation."""
    return x * (10 ** (target_db / 20) / np.max(np.abs(x)))


def _known_ir(sr, rng, n=600, decay_s=0.003):
    """A decaying random 'body' response (by default well inside the 2048-sample IR)."""
    t = np.arange(n) / sr
    h = rng.standard_normal(n) * np.exp(-t / decay_s)
    h[0] = 1.0
    return h / np.max(np.abs(h))


def _synthetic_recording(seconds, sr=48000, mic_noise_db=None, seed=0,
                         ir_len=600, decay_s=0.003, mic_lead=0):
    """Build a piezo/mic pair. mic_lead > 0 makes the mic response start
    that many samples *before* the piezo (acausal relative to the piezo)."""
    rng = np.random.default_rng(seed)
    h = _known_ir(sr, rng, ir_len, decay_s)
    n = int(seconds * sr)
    source = rng.standard_normal(n + mic_lead)
    piezo = source[:n]
    mic = fftconvolve(source, h)[mic_lead: mic_lead + n]  # mic[t] = (source*h)[t + lead]
    if mic_noise_db is not None:
        mic_rms = np.sqrt(np.mean(mic ** 2))
        mic = mic + rng.standard_normal(len(mic)) * mic_rms * 10 ** (mic_noise_db / 20)
    audio = np.column_stack([_normalize(piezo), _normalize(mic)]).astype(np.float32)
    return audio, h


def _shape_similarity(estimated, true, offset):
    """Normalised correlation of the IRs, with the true IR placed at `offset`
    samples (1.0 = identical shape)."""
    t = np.zeros(IR_LEN)
    n = min(len(true), IR_LEN - offset)
    t[offset: offset + n] = true[:n]
    return float(np.dot(estimated, t) / (np.linalg.norm(estimated) * np.linalg.norm(t)))


def _similarity(audio, h, sr=48000):
    ir, _, _, info = generate_ir_from_array(audio, sr)
    return _shape_similarity(ir, h, info["latency_samples"])


def test_output_contract_is_unchanged():
    audio, _ = _synthetic_recording(30)
    ir, freq_x, freq_y, info = generate_ir_from_array(audio, 48000)

    assert ir.shape == (IR_LEN,)
    assert ir.dtype == np.float32
    assert np.all(np.isfinite(ir))
    assert freq_x.shape == freq_y.shape
    assert freq_x.min() >= 40 and freq_x.max() <= 16000
    assert np.all(np.isfinite(freq_y))
    assert info["segments_processed"] > 0
    assert info["sample_rate"] == 48000


def test_recovers_known_body_response():
    audio, h = _synthetic_recording(30)
    assert _similarity(audio, h) > 0.999


def test_ten_second_recording_averages_many_segments():
    # The UI's minimum duration is 10 s; it should still give a well-averaged estimate.
    audio, _ = _synthetic_recording(10)
    *_, info = generate_ir_from_array(audio, 48000)
    assert info["segments_processed"] >= 20


def test_six_second_recording_produces_ir():
    audio, h = _synthetic_recording(6)
    assert _similarity(audio, h) > 0.99


def test_noisy_mic_short_recording_still_recovers_response():
    # Room noise on the mic as loud as the signal: only many averages recover the IR.
    # (The old 8 x 2^17 non-overlapping scheme gets ~0.88 here.)
    audio, h = _synthetic_recording(10, mic_noise_db=0)
    assert _similarity(audio, h) > 0.98


def test_works_at_44100():
    audio, h = _synthetic_recording(10, sr=44100)
    *_, info = generate_ir_from_array(audio, 44100)
    assert info["sample_rate"] == 44100
    assert _similarity(audio, h, sr=44100) > 0.99


def test_silent_recording_raises():
    audio = np.full((48000 * 10, 2), 1e-4, dtype=np.float32)
    with pytest.raises(ValueError, match="Zero segments"):
        generate_ir_from_array(audio, 48000)


# ── #3: pre-roll window, tail fade, latency-compensated blend ──────────

def test_reports_pre_roll_latency():
    audio, _ = _synthetic_recording(10)
    *_, info = generate_ir_from_array(audio, 48000)
    assert info["latency_samples"] == PRE_ROLL


def test_keeps_response_that_starts_before_the_piezo():
    # Mic response starts 20 samples ahead of the piezo; it must land inside the IR
    # (at PRE_ROLL - 20) instead of wrapping off the front.
    lead = 20
    audio, h = _synthetic_recording(10, mic_lead=lead)
    ir, _, _, info = generate_ir_from_array(audio, 48000)
    assert _shape_similarity(ir, h, info["latency_samples"] - lead) > 0.99


def test_tail_fades_to_silence_when_response_is_longer_than_ir():
    # 30 ms decay over 4000 samples: much longer than the 2048-sample IR.
    audio, h = _synthetic_recording(10, ir_len=4000, decay_s=0.03)
    ir, *_ = generate_ir_from_array(audio, 48000)
    peak = np.max(np.abs(ir))
    assert abs(ir[-1]) < 1e-3 * peak
    assert np.max(np.abs(ir[-16:])) < 0.01 * peak


def test_start_fades_in_when_pre_response_is_longer_than_pre_roll():
    # Mic leads the piezo by more than the pre-roll, so response exists at the
    # very start of the IR window; it must be faded in, not cut off abruptly.
    audio, _ = _synthetic_recording(10, mic_lead=PRE_ROLL + 50)
    ir, *_ = generate_ir_from_array(audio, 48000)
    peak = np.max(np.abs(ir))
    assert abs(ir[0]) < 1e-3 * peak
    assert np.max(np.abs(ir[:4])) < 0.01 * peak


def test_plot_shows_response_of_returned_ir():
    audio, _ = _synthetic_recording(10, ir_len=4000, decay_s=0.03)
    ir, freq_x, freq_y, _ = generate_ir_from_array(audio, 48000)
    expected = 20 * np.log10(np.abs(np.fft.rfft(ir.astype(np.float64), 4096)) + 1e-10)
    bins = np.round(freq_x * 4096 / 48000).astype(int)
    np.testing.assert_allclose(freq_y, expected[bins], atol=1e-3)


def test_blend_delays_dry_to_match_ir_latency():
    dry = np.zeros(100, dtype=np.float32)
    dry[10] = 1.0
    wet = np.zeros(100, dtype=np.float32)
    wet[10 + 5] = 1.0  # wet is dry through an IR with 5 samples of latency
    out = blend_dry_wet(dry, wet, amount=0.5, latency_samples=5)
    assert out.shape == dry.shape
    assert out[15] == pytest.approx(1.0)
    assert np.count_nonzero(out) == 1


def test_blend_extremes_are_pure_dry_and_pure_wet():
    rng = np.random.default_rng(1)
    dry = rng.standard_normal(50).astype(np.float32)
    wet = rng.standard_normal(50).astype(np.float32)
    np.testing.assert_allclose(blend_dry_wet(dry, wet, 1.0, 3), wet)
    np.testing.assert_allclose(blend_dry_wet(dry, wet, 0.0, 3)[3:], dry[:-3])


# ── #14: coherence ────────────────────────────────────────────────────

def _resonant_ir(sr, n=2048):
    """Body-like response: direct sound plus a few damped resonances (smooth spectrum)."""
    from scipy.signal import iirpeak, lfilter
    x = np.zeros(n)
    x[0] = 1.0
    y = 0.3 * x
    for f0, q in ((110, 8), (220, 10), (400, 6), (2500, 4), (7000, 3)):
        b, a = iirpeak(f0, q, fs=sr)
        y = y + lfilter(b, a, x)
    return y / np.max(np.abs(y))


def _recording_with_hf_mic_noise(seconds, noise_db, sr=48000, seed=0):
    """Resonant body response; mic has noise only above 4 kHz, noise_db relative to the mic signal."""
    from scipy.fft import irfft, rfft
    rng = np.random.default_rng(seed)
    h = _resonant_ir(sr)
    n = int(seconds * sr)
    piezo = rng.standard_normal(n)
    mic = fftconvolve(piezo, h)[:n]
    spec = rfft(rng.standard_normal(n))
    spec[np.arange(len(spec)) * sr / n < 4000] = 0
    noise = irfft(spec, n)
    mic = mic + noise / np.std(noise) * np.std(mic) * 10 ** (noise_db / 20)
    return np.column_stack([_normalize(piezo), _normalize(mic)]).astype(np.float32), h


def _band_rms_db_error(ir, h, lo, hi, sr=48000, n=8192):
    """RMS dB difference of magnitude responses in [lo, hi] Hz, after removing the
    overall gain offset measured in the clean 200 Hz - 3 kHz band."""
    f = np.arange(n // 2 + 1) * sr / n
    d = (20 * np.log10(np.abs(np.fft.rfft(ir, n)) + 1e-12)
         - 20 * np.log10(np.abs(np.fft.rfft(h, n)) + 1e-12))
    d -= np.median(d[(f > 200) & (f < 3000)])
    band = (f >= lo) & (f <= hi)
    return float(np.sqrt(np.mean(d[band] ** 2)))


def test_reports_coherence_spectrum():
    audio, _ = _synthetic_recording(10)
    *_, info = generate_ir_from_array(audio, 48000)
    f, c = info["coherence_freq"], info["coherence"]
    assert f.shape == c.shape
    assert np.all((c >= 0) & (c <= 1 + 1e-9))
    assert info["mean_coherence"] > 0.95  # noiseless synthetic recording


def test_coherence_drops_where_mic_is_noisy():
    audio, _ = _recording_with_hf_mic_noise(10, noise_db=10)
    *_, info = generate_ir_from_array(audio, 48000)
    f, c = info["coherence_freq"], info["coherence"]
    assert np.median(c[(f > 200) & (f < 3000)]) > 0.95
    assert np.median(c[(f > 5000) & (f < 15000)]) < 0.5


def test_low_coherence_band_is_regularised():
    # Unregularised H1 gives ~2.4 dB RMS error above 4 kHz here.
    audio, h = _recording_with_hf_mic_noise(6, noise_db=10)
    ir, *_ = generate_ir_from_array(audio, 48000)
    assert _band_rms_db_error(ir, h, 4000, 16000) < 1.2
    assert _band_rms_db_error(ir, h, 200, 3000) < 0.1


# ── #15: fractional-octave smoothing and minimum phase ────────────────

def _roughness_db(ir, lo=1000, hi=10000, sr=48000, n=8192):
    """Std of bin-to-bin dB steps in the magnitude response: high = jagged."""
    f = np.arange(n // 2 + 1) * sr / n
    db = 20 * np.log10(np.abs(np.fft.rfft(ir, n)) + 1e-12)
    band = (f >= lo) & (f <= hi)
    return float(np.std(np.diff(db[band])))


def test_octave_smoothing_leaves_flat_spectrum_unchanged():
    f = np.linspace(0, 24000, 8193)
    np.testing.assert_allclose(fractional_octave_smooth(f, np.full_like(f, 3.0), 1 / 3), 3.0)


def test_octave_smoothing_spreads_a_narrow_peak_over_the_band():
    f = np.linspace(0, 24000, 8193)
    v = np.ones_like(f)
    k = int(np.argmin(np.abs(f - 5000)))
    v[k] = 101.0
    out = fractional_octave_smooth(f, v, 1 / 3)
    assert out[k] < 3.0               # 100x spike averaged over ~1/3 octave (~390 bins)
    assert out[k + 100] > 1.0         # neighbours within the band pick some of it up
    assert out[k + 1000] == pytest.approx(1.0)  # far outside the band: untouched


def test_octave_smoothing_ignores_zero_weight_bins():
    f = np.linspace(0, 24000, 8193)
    v = np.ones_like(f)
    w = np.ones_like(f)
    k = int(np.argmin(np.abs(f - 5000)))
    v[k], w[k] = 1000.0, 0.0           # unreliable outlier
    out = fractional_octave_smooth(f, v, 1 / 3, weights=w)
    assert out[k + 1] == pytest.approx(1.0, abs=1e-3)


def test_smoothing_option_makes_ir_response_less_jagged():
    audio, _ = _synthetic_recording(10)  # random 'body' -> jagged spectrum
    raw, *_ = generate_ir_from_array(audio, 48000)
    smooth, *_ = generate_ir_from_array(audio, 48000, smoothing=1 / 3)
    assert _roughness_db(smooth) < 0.5 * _roughness_db(raw)


def test_minimum_phase_has_no_latency_and_front_loaded_energy():
    audio, _ = _synthetic_recording(10)
    orig, _, _, info_o = generate_ir_from_array(audio, 48000)
    minp, _, _, info_m = generate_ir_from_array(audio, 48000, phase="minimum")
    assert info_m["latency_samples"] == 0
    lat = info_o["latency_samples"]
    early = lambda x: np.sum(x[:64] ** 2) / np.sum(x ** 2)
    assert early(minp) > early(orig[lat:])  # minimum phase concentrates energy earliest
    assert np.argmax(np.abs(minp)) < 16


def test_minimum_phase_keeps_the_magnitude_response():
    audio, _ = _synthetic_recording(10)
    orig, *_ = generate_ir_from_array(audio, 48000)
    minp, *_ = generate_ir_from_array(audio, 48000, phase="minimum")
    n = 8192
    f = np.arange(n // 2 + 1) * 48000 / n
    # Compare 1/6-octave power-smoothed responses so fine truncation ripple doesn't dominate
    smooth_db = lambda x: 10 * np.log10(
        fractional_octave_smooth(f, np.abs(np.fft.rfft(x, n)) ** 2, 1 / 6))
    band = (f > 200) & (f < 10000)
    assert np.median(np.abs(smooth_db(minp)[band] - smooth_db(orig)[band])) < 0.5


def test_smoothing_produces_minimum_phase_ir():
    audio, _ = _synthetic_recording(10)
    a, _, _, info_a = generate_ir_from_array(audio, 48000, smoothing=1 / 6)
    b, _, _, info_b = generate_ir_from_array(audio, 48000, smoothing=1 / 6, phase="minimum")
    assert info_a["latency_samples"] == 0
    np.testing.assert_array_equal(a, b)


def test_unknown_phase_mode_raises():
    audio, _ = _synthetic_recording(6)
    with pytest.raises(ValueError, match="phase"):
        generate_ir_from_array(audio, 48000, phase="linear")


# ── #2: clear error for recordings that are too short ─────────────────

def test_too_short_recording_says_so_and_gives_minimum_length():
    audio, _ = _synthetic_recording(1.0)  # shorter than skip + one segment
    with pytest.raises(ValueError, match=r"too short.*1\.3 s"):
        generate_ir_from_array(audio, 48000)


def test_long_enough_but_silent_recording_still_blames_levels():
    audio = np.full((48000 * 3, 2), 1e-4, dtype=np.float32)
    with pytest.raises(ValueError, match="clipped|quiet"):
        generate_ir_from_array(audio, 48000)
