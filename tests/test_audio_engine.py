# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Tests for AudioEngine's public API (no audio hardware needed)."""

import inspect

import pytest

from audio_engine import AudioEngine


def test_start_playback_signature():
    # Channel count comes from the audio array's shape (#7); start position from #24.
    params = list(inspect.signature(AudioEngine.start_playback).parameters)
    assert params == ["self", "audio", "sample_rate", "start_fraction"]


def test_start_playback_begins_at_requested_fraction(monkeypatch):
    import numpy as np
    import sounddevice as sd
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])

    class FakeStream:
        def __init__(self, **kw): pass
        def start(self): pass
        def stop(self): pass
        def close(self): pass

    monkeypatch.setattr(sd, "OutputStream", FakeStream)
    eng = AudioEngine()
    eng.start_playback(np.zeros(1000, dtype=np.float32), 48000, start_fraction=0.25)
    assert eng._playback_position == 250
    assert eng.playback_fraction == 0.25
    eng.stop_playback()


class _FakeStream:
    """Stand-in for sd.OutputStream; finish() simulates PortAudio's finished callback."""
    instances = []

    def __init__(self, **kw):
        self.finished_callback = kw.get("finished_callback")
        self.closed = False
        _FakeStream.instances.append(self)

    def start(self): pass
    def stop(self): pass
    def close(self): self.closed = True
    def finish(self):
        from PyQt6.QtWidgets import QApplication
        self.finished_callback()
        for _ in range(3):  # let any queued/deferred handling run
            QApplication.processEvents()


@pytest.fixture
def engine(monkeypatch):
    import sounddevice as sd
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    _FakeStream.instances = []
    monkeypatch.setattr(sd, "OutputStream", _FakeStream)
    eng = AudioEngine()
    eng.start_monitoring = lambda: None  # no input device in tests
    finished = []
    eng.playback_finished.connect(lambda: finished.append(True))
    eng.finished_events = finished
    return eng


def _audio():
    import numpy as np
    return np.zeros(1000, dtype=np.float32)


def test_reaching_the_end_reports_playback_finished(engine):
    engine.start_playback(_audio(), 48000)
    _FakeStream.instances[-1].finish()
    assert engine.finished_events == [True]
    assert not engine.is_playing


def test_user_stop_does_not_report_reaching_the_end(engine):
    # Otherwise the app would treat every stop as "end reached" and reset the playhead.
    engine.start_playback(_audio(), 48000)
    stream = _FakeStream.instances[-1]
    engine.stop_playback()
    stream.finish()  # PortAudio calls this after stop() too
    assert engine.finished_events == []


def test_late_finish_from_previous_playback_does_not_stop_the_new_one(engine):
    # Stop then quickly restart (e.g. Space Space): the old stream's finished
    # callback arriving late must not close the new stream.
    engine.start_playback(_audio(), 48000)
    old = _FakeStream.instances[-1]
    engine.stop_playback()
    engine.start_playback(_audio(), 48000)
    new = _FakeStream.instances[-1]
    old.finish()
    assert engine.is_playing
    assert not new.closed
    assert engine.finished_events == []
