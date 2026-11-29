# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Space bar play/stop and resume-from-playhead (#24). Offscreen Qt; the audio
engine's start/stop are intercepted, so no audio device is used."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

from app import MainWindow, _normalize_to_db
from ir_processor import generate_ir_from_array

SR = 48000


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    w = MainWindow()
    eng = w._engine
    calls = []

    def start_playback(audio, sample_rate, start_fraction=0.0):
        calls.append(("start", audio, start_fraction))
        eng._is_playing = True
        eng._playback_length = len(audio)
        eng._playback_position = int(start_fraction * len(audio))

    def stop_playback():
        calls.append(("stop",))
        eng._is_playing = False

    def start_recording():
        calls.append(("record",))

    eng.start_playback = start_playback
    eng.stop_playback = stop_playback
    eng.start_recording = start_recording
    w.show()
    w.activateWindow()
    w.calls = calls
    yield w
    eng._is_playing = False
    eng.cleanup()
    w.close()


def _load_recording(w, seconds=3):
    rng = np.random.default_rng(0)
    audio = (rng.standard_normal((int(seconds * SR), 2)) * 0.1).astype(np.float32)
    w._recording_data, w._recording_sr = audio, SR
    w._piezo_waveform.set_audio(audio[:, 0], SR)
    w._mic_waveform.set_audio(audio[:, 1], SR)
    w._set_state("recorded")
    return audio


def _generate_ir(w):
    a = w._recording_data
    norm = np.column_stack([_normalize_to_db(a[:, 0]), _normalize_to_db(a[:, 1])])
    w._on_ir_finished(*generate_ir_from_array(norm, SR))


def _space(w, target=None):
    QTest.keyClick(target or w.focusWidget() or w, Qt.Key.Key_Space)


def _starts(w):
    return [c for c in w.calls if c[0] == "start"]


def test_space_plays_piezo_ir_when_ir_is_ready(win):
    _load_recording(win)
    _generate_ir(win)
    _space(win)
    assert win._state == "playing"
    (_, audio, start), = _starts(win)
    np.testing.assert_array_equal(audio, win._blended_audio())
    assert start == 0.0


def test_space_while_playing_stops(win):
    _load_recording(win)
    _generate_ir(win)
    _space(win)
    _space(win)
    assert win.calls[-1] == ("stop",)
    assert win._state == "ir_ready"


def test_space_plays_mic_when_there_is_no_ir(win):
    audio = _load_recording(win)
    _space(win)
    (_, played, _), = _starts(win)
    np.testing.assert_array_equal(played, _normalize_to_db(audio[:, 1], -12.0))


def test_space_resumes_the_last_used_source(win):
    audio = _load_recording(win)
    _generate_ir(win)
    win._on_play_mic()
    _space(win)  # stop
    _space(win)  # resume
    assert [c[0] for c in win.calls] == ["start", "stop", "start"]
    np.testing.assert_array_equal(_starts(win)[-1][1], _normalize_to_db(audio[:, 1], -12.0))


def test_stop_keeps_playhead_and_next_play_resumes_there(win):
    _load_recording(win)
    _generate_ir(win)
    _space(win)
    win._engine._playback_position = win._engine._playback_length // 2  # halfway
    _space(win)  # stop
    assert win._piezo_waveform._playhead_pos == pytest.approx(0.5)
    assert win._mic_waveform._playhead_pos == pytest.approx(0.5)
    _space(win)
    assert _starts(win)[-1][2] == pytest.approx(0.5)


def test_stop_button_also_keeps_playhead(win):
    _load_recording(win)
    _generate_ir(win)
    win._on_play_convolved()
    win._engine._playback_position = win._engine._playback_length // 4
    win._on_stop_playback()
    assert win._piezo_waveform._playhead_pos == pytest.approx(0.25)
    win._on_play_convolved()
    assert _starts(win)[-1][2] == pytest.approx(0.25)


def test_clicking_waveform_while_stopped_sets_start_position(win):
    _load_recording(win)
    _generate_ir(win)
    win._on_playhead_dragged(0.3)
    _space(win)
    assert _starts(win)[-1][2] == pytest.approx(0.3)


def test_after_reaching_the_end_playback_restarts_from_the_beginning(win):
    _load_recording(win)
    _generate_ir(win)
    _space(win)
    win._engine._is_playing = False
    win._on_playback_finished()
    assert win._piezo_waveform._playhead_pos < 0  # hidden at end
    _space(win)
    assert _starts(win)[-1][2] == 0.0


def test_space_does_not_click_the_focused_button(win):
    _load_recording(win)
    _generate_ir(win)
    btn = win._transport._record_btn
    btn.setFocus()
    _space(win, target=btn)
    assert ("record",) not in win.calls
    assert win._state == "playing"


def test_space_ignored_with_no_recording(win):
    _space(win)
    assert win.calls == []


def test_space_ignored_while_recording(win):
    _load_recording(win)
    win._set_state("recording")
    _space(win)
    assert win.calls == []


def test_space_in_another_window_is_typed_normally(win):
    _load_recording(win)
    other = QLineEdit()
    other.show()
    other.setFocus()
    _space(win, target=other)
    assert other.text() == " "
    assert win.calls == []
    other.close()


def test_play_buttons_mention_the_shortcut(win):
    assert "Space" in win._transport._play_conv_btn.toolTip()
    assert "Space" in win._transport._play_mic_btn.toolTip()
