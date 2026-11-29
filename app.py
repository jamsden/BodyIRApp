# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""MainWindow: layout assembly, state machine, and signal wiring."""

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFileDialog, QMessageBox,
)

from audio_engine import AudioEngine
from ir_processor import IRWorker, blend_dry_wet, convolve_with_ir, save_wav
from widgets.device_selector import DeviceSelector
from widgets.waveform_widget import WaveformWidget
from widgets.level_meter import LevelMeter
from widgets.transport_bar import TransportBar
from widgets.ir_plot_widget import IRPlotWidget
from version import __version__


def _normalize_to_db(audio, target_db=-12.0):
    """Normalize audio so its peak equals target_db. Returns a copy."""
    peak = np.max(np.abs(audio))
    if peak < 1e-10:
        return audio.copy()
    target_linear = 10.0 ** (target_db / 20.0)
    return audio * (target_linear / peak)


class MainWindow(QMainWindow):
    """Application main window."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Body IR Generator {__version__}")
        self.setMinimumSize(900, 700)

        # Core objects
        self._engine = AudioEngine(self)
        self._ir_worker = None
        self._recording_data = None
        self._recording_sr = None
        self._ir = None
        self._convolved = None
        self._piezo_normalized = None
        self._ir_latency = 0  # IR pre-roll in samples; dry is delayed to match
        self._blend = 1.0  # 0.0 = dry piezo, 1.0 = full IR
        self._playing_convolved = False  # True when playing piezo+IR (blend applies)
        self._state = "idle"
        self._resume_fraction = 0.0  # where the next play starts (playhead when stopped)
        self._last_source = None     # "convolved" or "mic": what Space resumes

        self._build_ui()
        self._connect_signals()
        self._set_state("idle")

        # Space bar play/stop, ahead of whichever widget has focus
        QApplication.instance().installEventFilter(self)

        # Re-trigger device selection now that signals are connected,
        # then restore saved settings
        self._device_selector.refresh_devices()
        self._device_selector.restore_settings()

        # Apply dark stylesheet
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #1e1e22;
                color: #ddd;
            }
            QPushButton {
                background-color: #333;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 6px 14px;
                color: #ddd;
            }
            QPushButton:hover { background-color: #444; }
            QPushButton:pressed { background-color: #555; }
            QPushButton:disabled { color: #666; border-color: #3a3a3a; }
            QComboBox {
                background-color: #333;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 4px;
                color: #ddd;
            }
            QComboBox QAbstractItemView {
                background-color: #333;
                color: #ddd;
                selection-background-color: #555;
            }
            QSpinBox {
                background-color: #333;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 4px;
                color: #ddd;
            }
            QLabel { color: #bbb; }
        """)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        # Device selector row
        self._device_selector = DeviceSelector(self._engine)
        main_layout.addWidget(self._device_selector)

        # Piezo waveform + meter
        piezo_row = QHBoxLayout()
        self._piezo_waveform = WaveformWidget("Piezo")
        self._piezo_meter = LevelMeter("P")
        piezo_row.addWidget(self._piezo_waveform, stretch=1)
        piezo_row.addWidget(self._piezo_meter)
        main_layout.addLayout(piezo_row)

        # Mic waveform + meter
        mic_row = QHBoxLayout()
        self._mic_waveform = WaveformWidget("Mic", color=QColor(0, 220, 100))
        self._mic_meter = LevelMeter("M")
        mic_row.addWidget(self._mic_waveform, stretch=1)
        mic_row.addWidget(self._mic_meter)
        main_layout.addLayout(mic_row)

        # Transport bar
        self._transport = TransportBar()
        main_layout.addWidget(self._transport)

        # IR plot
        self._ir_plot = IRPlotWidget()
        main_layout.addWidget(self._ir_plot)

    def _connect_signals(self):
        # Device selector
        self._device_selector.input_changed.connect(self._engine.set_input_device)
        self._device_selector.output_changed.connect(self._engine.set_output_device)
        self._device_selector.sample_rate_changed.connect(self._engine.set_sample_rate)
        self._device_selector.piezo_channel_changed.connect(self._engine.set_piezo_channel)
        self._device_selector.mic_channel_changed.connect(self._engine.set_mic_channel)
        self._device_selector.output_left_changed.connect(self._engine.set_output_left_channel)
        self._device_selector.output_right_changed.connect(self._engine.set_output_right_channel)

        # Transport bar
        self._transport.record_clicked.connect(self._on_record)
        self._transport.stop_clicked.connect(self._on_stop_recording)
        self._transport.generate_ir_clicked.connect(self._on_generate_ir)
        self._transport.play_convolved_clicked.connect(self._on_play_convolved)
        self._transport.play_mic_clicked.connect(self._on_play_mic)
        self._transport.stop_playback_clicked.connect(self._on_stop_playback)
        self._transport.save_recording_clicked.connect(self._on_save_recording)
        self._transport.save_ir_clicked.connect(self._on_save_ir)
        self._transport.load_recording_clicked.connect(self._on_load_recording)
        self._transport.duration_changed.connect(
            lambda v: self._engine.set_duration(v)
        )
        self._transport.blend_changed.connect(self._on_blend_changed)
        self._transport.ir_options_changed.connect(self._on_ir_options_changed)

        # Audio engine
        self._engine.chunk_ready.connect(self._on_chunk_ready)
        self._engine.recording_finished.connect(self._on_recording_finished)
        self._engine.playback_finished.connect(self._on_playback_finished)
        self._engine.monitor_chunk_ready.connect(self._on_monitor_chunk)
        self._engine.playback_position_changed.connect(self._on_playback_position)

        # Playhead dragging from either waveform
        self._piezo_waveform.playhead_dragged.connect(self._on_playhead_dragged)
        self._mic_waveform.playhead_dragged.connect(self._on_playhead_dragged)

    # ── State Machine ────────────────────────────────────────────────

    def _set_state(self, state):
        self._state = state
        self._transport.set_state(state)

    # ── Recording ────────────────────────────────────────────────────

    def _on_record(self):
        self._piezo_waveform.clear()
        self._mic_waveform.clear()
        self._piezo_meter.reset()
        self._mic_meter.reset()
        self._ir_plot.clear()
        self._recording_data = None
        self._ir = None
        self._convolved = None
        self._reset_playback_position()

        try:
            self._engine.start_recording()
        except RuntimeError as e:
            QMessageBox.critical(self, "Recording Error", str(e))
            return

        self._set_state("recording")
        self._transport.set_status("Recording...")

    def _on_stop_recording(self):
        self._engine.stop_recording()

    def _on_chunk_ready(self, chunk):
        if chunk.ndim < 2:
            return
        p_ch = min(self._engine.piezo_channel, chunk.shape[1] - 1)
        m_ch = min(self._engine.mic_channel, chunk.shape[1] - 1)
        piezo = chunk[:, p_ch]
        mic = chunk[:, m_ch]
        self._piezo_waveform.append_chunk(piezo)
        self._mic_waveform.append_chunk(mic)
        self._piezo_meter.update_level(piezo)
        self._mic_meter.update_level(mic)

    def _on_monitor_chunk(self, chunk):
        """Update meters from monitoring stream (armed metering)."""
        if chunk.ndim < 2:
            return
        p_ch = min(self._engine.piezo_channel, chunk.shape[1] - 1)
        m_ch = min(self._engine.mic_channel, chunk.shape[1] - 1)
        self._piezo_meter.update_level(chunk[:, p_ch])
        self._mic_meter.update_level(chunk[:, m_ch])

    def _on_recording_finished(self, audio, sample_rate):
        self._recording_data = audio
        self._recording_sr = sample_rate

        if len(audio) == 0:
            self._transport.set_status("Recording empty")
            self._set_state("idle")
            return

        # Show full waveforms
        self._piezo_waveform.set_audio(audio[:, 0], sample_rate)
        self._mic_waveform.set_audio(audio[:, 1], sample_rate)

        duration = len(audio) / sample_rate
        self._transport.set_status(f"Recorded {duration:.1f}s")
        self._set_state("recorded")

    # ── IR Generation ────────────────────────────────────────────────

    def _on_generate_ir(self):
        if self._recording_data is None:
            return

        self._set_state("generating")
        self._transport.set_status("Generating IR...")

        # Normalize each channel to -12dB before IR generation
        normalized = np.column_stack([
            _normalize_to_db(self._recording_data[:, 0], -12.0),
            _normalize_to_db(self._recording_data[:, 1], -12.0),
        ])

        smoothing, phase = self._transport.ir_options()
        self._ir_worker = IRWorker(
            normalized, self._recording_sr, parent=self,
            smoothing=smoothing, phase=phase,
        )
        self._ir_worker.finished.connect(self._on_ir_finished)
        self._ir_worker.error.connect(self._on_ir_error)
        self._ir_worker.start()

    def _on_ir_options_changed(self):
        """Regenerate straight away so smoothing / phase can be A/B'd quickly."""
        if self._state == "ir_ready":
            self._on_generate_ir()

    def _on_ir_finished(self, ir, freq_x, freq_y, info):
        self._ir = ir
        self._ir_latency = info['latency_samples']
        self._ir_worker = None

        # Pre-convolve piezo with IR and store normalized versions for blending
        piezo = self._recording_data[:, 0]
        self._convolved = convolve_with_ir(piezo, ir)
        self._piezo_normalized = _normalize_to_db(piezo, -12.0)

        # Plot frequency response
        self._ir_plot.plot_frequency_response(
            freq_x, freq_y, coherence=(info['coherence_freq'], info['coherence'])
        )

        segs = info['segments_processed']
        self._transport.set_status(
            f"IR ready ({segs} seg, coherence {info['mean_coherence']:.2f})"
        )
        self._set_state("ir_ready")

    def _on_ir_error(self, message):
        self._ir_worker = None
        QMessageBox.warning(self, "IR Generation Failed", message)
        self._transport.set_status("IR generation failed")
        self._set_state("recorded")

    # ── Playback ─────────────────────────────────────────────────────

    def _blended_audio(self):
        """Mix dry piezo and convolved based on blend knob."""
        wet = _normalize_to_db(self._convolved, -12.0)
        return blend_dry_wet(self._piezo_normalized, wet, self._blend, self._ir_latency)

    def _on_play_convolved(self):
        if self._convolved is None:
            return
        self._playing_convolved = True
        self._last_source = "convolved"
        audio = self._blended_audio()
        if self._engine.is_playing:
            self._engine.switch_playback_source(audio)
            self._transport.set_status("Playing Piezo+IR...")
            return
        try:
            self._engine.start_playback(audio, self._recording_sr,
                                        start_fraction=self._resume_fraction)
        except RuntimeError as e:
            QMessageBox.critical(self, "Playback Error", str(e))
            return
        self._set_state("playing")
        self._transport.set_status("Playing Piezo+IR...")

    def _on_play_mic(self):
        if self._recording_data is None:
            return
        self._playing_convolved = False
        self._last_source = "mic"
        mic = _normalize_to_db(self._recording_data[:, 1], -12.0)
        if self._engine.is_playing:
            self._engine.switch_playback_source(mic)
            self._transport.set_status("Playing Mic (compare)...")
            return
        try:
            self._engine.start_playback(mic, self._recording_sr,
                                        start_fraction=self._resume_fraction)
        except RuntimeError as e:
            QMessageBox.critical(self, "Playback Error", str(e))
            return
        self._set_state("playing")
        self._transport.set_status("Playing Mic (compare)...")

    def _on_blend_changed(self, value):
        self._blend = value
        if self._engine.is_playing and self._playing_convolved and self._convolved is not None:
            self._engine.switch_playback_source(self._blended_audio())

    def _toggle_playback(self):
        """Space bar: stop if playing, otherwise play the last-used source
        (Piezo+IR if an IR exists, else Mic) from the playhead."""
        if self._engine.is_playing:
            self._on_stop_playback()
            return
        if self._state not in ("recorded", "ir_ready"):
            return
        source = self._last_source or ("convolved" if self._convolved is not None else "mic")
        if source == "convolved" and self._convolved is None:
            source = "mic"
        if source == "convolved":
            self._on_play_convolved()
        else:
            self._on_play_mic()

    def eventFilter(self, obj, event):
        """Application-wide filter: Space toggles playback in this window, taking
        precedence over the focused widget (which would otherwise click a
        focused button). Other windows (dialogs) get Space as usual."""
        if (event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease)
                and event.key() == Qt.Key.Key_Space
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and isinstance(obj, QWidget) and obj.window() is self):
            if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                self._toggle_playback()
            return True
        return super().eventFilter(obj, event)

    def _reset_playback_position(self):
        self._resume_fraction = 0.0
        self._last_source = None
        self._piezo_waveform.set_playhead(-1.0)
        self._mic_waveform.set_playhead(-1.0)

    def _on_stop_playback(self):
        # Keep the playhead where playback stopped; the next play resumes there.
        fraction = self._engine.playback_fraction
        self._engine.stop_playback()
        self._resume_fraction = fraction
        self._piezo_waveform.set_playhead(fraction)
        self._mic_waveform.set_playhead(fraction)
        if self._ir is not None:
            self._set_state("ir_ready")
            self._transport.set_status("IR ready")
        elif self._recording_data is not None:
            self._set_state("recorded")
            self._transport.set_status("Recorded")
        else:
            self._set_state("idle")
            self._transport.set_status("Ready")

    def _on_playback_finished(self):
        """Playback reached the end: next play starts from the beginning."""
        self._resume_fraction = 0.0
        self._piezo_waveform.set_playhead(-1.0)
        self._mic_waveform.set_playhead(-1.0)
        if self._ir is not None:
            self._set_state("ir_ready")
            self._transport.set_status("IR ready")
        elif self._recording_data is not None:
            self._set_state("recorded")
            self._transport.set_status("Recorded")
        else:
            self._set_state("idle")
            self._transport.set_status("Ready")

    def _on_playback_position(self, fraction):
        """Update playhead on both waveforms during playback."""
        self._piezo_waveform.set_playhead(fraction)
        self._mic_waveform.set_playhead(fraction)

    def _on_playhead_dragged(self, fraction):
        """User clicked/dragged the playhead: seek if playing, otherwise set
        where the next play starts. Syncs both waveforms."""
        self._piezo_waveform.set_playhead(fraction)
        self._mic_waveform.set_playhead(fraction)
        if self._engine.is_playing:
            self._engine.seek_playback(fraction)
        else:
            self._resume_fraction = fraction

    # ── Save / Load ──────────────────────────────────────────────────

    def _on_save_recording(self):
        if self._recording_data is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Recording", "", "WAV files (*.wav)"
        )
        if path:
            save_wav(self._recording_data, self._recording_sr, path)
            self._transport.set_status(f"Recording saved")

    def _on_save_ir(self):
        if self._ir is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save IR", "", "WAV files (*.wav)"
        )
        if path:
            save_wav(self._ir, self._recording_sr, path)
            self._transport.set_status(f"IR saved ({len(self._ir)} samples)")

    def _on_load_recording(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Recording", "", "WAV files (*.wav)"
        )
        if not path:
            return

        try:
            audio, sr = sf.read(path, dtype='float32')
        except Exception as e:
            QMessageBox.critical(self, "Load Error", str(e))
            return

        if audio.ndim == 1:
            QMessageBox.warning(
                self, "Load Error",
                "File must be stereo (channel 1=piezo, channel 2=mic)."
            )
            return

        if audio.shape[1] < 2:
            QMessageBox.warning(
                self, "Load Error",
                "File must have at least 2 channels."
            )
            return

        # Use only the first 2 channels
        audio = audio[:, :2]
        self._recording_data = audio
        self._recording_sr = sr
        self._ir = None
        self._convolved = None
        self._reset_playback_position()

        self._piezo_waveform.set_audio(audio[:, 0], sr)
        self._mic_waveform.set_audio(audio[:, 1], sr)
        self._piezo_meter.reset()
        self._mic_meter.reset()
        self._ir_plot.clear()

        duration = len(audio) / sr
        self._transport.set_status(f"Loaded {duration:.1f}s from file")
        self._set_state("recorded")

    # ── Cleanup ───────────────────────────────────────────────────

    def closeEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self._device_selector.save_settings()
        self._engine.cleanup()
        super().closeEvent(event)
