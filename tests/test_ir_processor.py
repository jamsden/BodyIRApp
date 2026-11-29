"""Tests for IR generation (ir_processor.generate_ir_from_array).

Synthetic recordings are built from a known "body" impulse response:
piezo = noise, mic = piezo convolved with the known IR (+ optional mic noise).
A correct estimator should recover the known IR's shape.
"""

import numpy as np
import pytest
from scipy.signal import fftconvolve

from ir_processor import generate_ir_from_array

IR_LEN = 2048


def _normalize(x, target_db=-12.0):
    """Same peak normalisation MainWindow applies before IR generation."""
    return x * (10 ** (target_db / 20) / np.max(np.abs(x)))


def _known_ir(sr, rng):
    """A decaying random 'body' response, well inside the 2048-sample IR."""
    n = 600
    t = np.arange(n) / sr
    h = rng.standard_normal(n) * np.exp(-t / 0.003)
    h[0] = 1.0
    return h / np.max(np.abs(h))


def _synthetic_recording(seconds, sr=48000, mic_noise_db=None, seed=0):
    rng = np.random.default_rng(seed)
    h = _known_ir(sr, rng)
    piezo = rng.standard_normal(int(seconds * sr))
    mic = fftconvolve(piezo, h)[: len(piezo)]
    if mic_noise_db is not None:
        mic_rms = np.sqrt(np.mean(mic ** 2))
        mic = mic + rng.standard_normal(len(mic)) * mic_rms * 10 ** (mic_noise_db / 20)
    audio = np.column_stack([_normalize(piezo), _normalize(mic)]).astype(np.float32)
    return audio, h


def _shape_similarity(estimated, true):
    """Normalised correlation of the two IRs over the full IR length (1.0 = identical shape)."""
    t = np.zeros(IR_LEN)
    t[: len(true)] = true
    return float(np.dot(estimated, t) / (np.linalg.norm(estimated) * np.linalg.norm(t)))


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
    ir, *_ = generate_ir_from_array(audio, 48000)
    assert _shape_similarity(ir, h) > 0.999


def test_ten_second_recording_averages_many_segments():
    # The UI's minimum duration is 10 s; it should still give a well-averaged estimate.
    audio, _ = _synthetic_recording(10)
    *_, info = generate_ir_from_array(audio, 48000)
    assert info["segments_processed"] >= 20


def test_six_second_recording_produces_ir():
    audio, h = _synthetic_recording(6)
    ir, *_ = generate_ir_from_array(audio, 48000)
    assert _shape_similarity(ir, h) > 0.99


def test_noisy_mic_short_recording_still_recovers_response():
    # Room noise on the mic as loud as the signal: only many averages recover the IR.
    # (The old 8 x 2^17 non-overlapping scheme gets ~0.88 here.)
    audio, h = _synthetic_recording(10, mic_noise_db=0)
    ir, *_ = generate_ir_from_array(audio, 48000)
    assert _shape_similarity(ir, h) > 0.98


def test_works_at_44100():
    audio, h = _synthetic_recording(10, sr=44100)
    ir, freq_x, _, info = generate_ir_from_array(audio, 44100)
    assert info["sample_rate"] == 44100
    assert _shape_similarity(ir, h) > 0.99


def test_silent_recording_raises():
    audio = np.full((48000 * 10, 2), 1e-4, dtype=np.float32)
    with pytest.raises(ValueError, match="Zero segments"):
        generate_ir_from_array(audio, 48000)
