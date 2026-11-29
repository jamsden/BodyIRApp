# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Tests for AudioEngine's public API (no audio hardware needed)."""

import inspect

from audio_engine import AudioEngine


def test_start_playback_takes_audio_and_sample_rate_only():
    # Channel count comes from the audio array's shape (#7).
    params = list(inspect.signature(AudioEngine.start_playback).parameters)
    assert params == ["self", "audio", "sample_rate"]
