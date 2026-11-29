# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Transport controls: Record, Stop, Generate IR, Play, Save."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
                              QSpinBox, QSlider, QLabel, QComboBox)


class TransportBar(QWidget):
    """Horizontal control bar with all action buttons and duration spinner."""

    record_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    generate_ir_clicked = pyqtSignal()
    play_convolved_clicked = pyqtSignal()
    play_mic_clicked = pyqtSignal()
    stop_playback_clicked = pyqtSignal()
    save_recording_clicked = pyqtSignal()
    save_ir_clicked = pyqtSignal()
    load_recording_clicked = pyqtSignal()
    duration_changed = pyqtSignal(int)
    blend_changed = pyqtSignal(float)  # 0.0 = dry piezo, 1.0 = full IR
    ir_options_changed = pyqtSignal()  # smoothing / phase selection changed

    def __init__(self, parent=None):
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)

        # Row 1: Record controls
        row1 = QHBoxLayout()
        self._record_btn = QPushButton("● Record")
        self._record_btn.setStyleSheet("QPushButton { color: #ff4444; font-weight: bold; }")
        self._record_btn.clicked.connect(self.record_clicked)
        row1.addWidget(self._record_btn)

        self._stop_btn = QPushButton("■ Stop")
        self._stop_btn.clicked.connect(self.stop_clicked)
        row1.addWidget(self._stop_btn)

        row1.addSpacing(12)
        row1.addWidget(QLabel("Duration:"))
        self._duration_spin = QSpinBox()
        self._duration_spin.setRange(10, 120)
        self._duration_spin.setValue(30)
        self._duration_spin.setSuffix(" sec")
        self._duration_spin.valueChanged.connect(self.duration_changed)
        row1.addWidget(self._duration_spin)

        row1.addSpacing(16)

        self._generate_btn = QPushButton("Generate IR")
        self._generate_btn.setStyleSheet("QPushButton { font-weight: bold; }")
        self._generate_btn.clicked.connect(self.generate_ir_clicked)
        row1.addWidget(self._generate_btn)

        row1.addSpacing(12)
        row1.addWidget(QLabel("Smoothing:"))
        self._smoothing_combo = QComboBox()
        for label, octaves in (("Off", None), ("1/12 oct", 1 / 12),
                               ("1/6 oct", 1 / 6), ("1/3 oct", 1 / 3)):
            self._smoothing_combo.addItem(label, octaves)
        self._smoothing_combo.setToolTip(
            "Fractional-octave smoothing of the IR magnitude.\n"
            "Any smoothing produces a minimum-phase IR.")
        self._smoothing_combo.currentIndexChanged.connect(self._on_ir_options_changed)
        row1.addWidget(self._smoothing_combo)

        row1.addSpacing(4)
        row1.addWidget(QLabel("Phase:"))
        self._phase_combo = QComboBox()
        self._phase_combo.addItem("Measured", "original")
        self._phase_combo.addItem("Minimum", "minimum")
        self._phase_combo.setToolTip(
            "Measured: keeps the recorded timing (2.7 ms pre-roll latency).\n"
            "Minimum: causal IR with zero latency.")
        self._phase_combo.currentIndexChanged.connect(self._on_ir_options_changed)
        row1.addWidget(self._phase_combo)

        row1.addStretch()
        outer.addLayout(row1)

        # Row 2: Playback and save
        row2 = QHBoxLayout()
        self._play_conv_btn = QPushButton("▶ Play Piezo+IR")
        self._play_conv_btn.setToolTip("Play the piezo through the IR (Space: play/stop)")
        self._play_conv_btn.clicked.connect(self.play_convolved_clicked)
        row2.addWidget(self._play_conv_btn)

        self._play_mic_btn = QPushButton("▶ Play Mic (Compare)")
        self._play_mic_btn.setToolTip("Play the reference mic for comparison (Space: play/stop)")
        self._play_mic_btn.clicked.connect(self.play_mic_clicked)
        row2.addWidget(self._play_mic_btn)

        self._stop_play_btn = QPushButton("■ Stop Playback")
        self._stop_play_btn.clicked.connect(self.stop_playback_clicked)
        row2.addWidget(self._stop_play_btn)

        row2.addSpacing(8)

        row2.addWidget(QLabel("Blend:"))
        self._blend_label_dry = QLabel("Dry")
        self._blend_label_dry.setStyleSheet("color: #888; font-size: 10px;")
        row2.addWidget(self._blend_label_dry)
        self._blend_slider = QSlider(Qt.Orientation.Horizontal)
        self._blend_slider.setRange(0, 100)
        self._blend_slider.setValue(100)
        self._blend_slider.setFixedWidth(100)
        self._blend_slider.valueChanged.connect(self._on_blend_changed)
        row2.addWidget(self._blend_slider)
        self._blend_label_wet = QLabel("IR")
        self._blend_label_wet.setStyleSheet("color: #888; font-size: 10px;")
        row2.addWidget(self._blend_label_wet)

        row2.addSpacing(16)

        self._save_rec_btn = QPushButton("Save Recording")
        self._save_rec_btn.clicked.connect(self.save_recording_clicked)
        row2.addWidget(self._save_rec_btn)

        self._save_ir_btn = QPushButton("Save IR")
        self._save_ir_btn.clicked.connect(self.save_ir_clicked)
        row2.addWidget(self._save_ir_btn)

        self._load_rec_btn = QPushButton("Load Recording")
        self._load_rec_btn.clicked.connect(self.load_recording_clicked)
        row2.addWidget(self._load_rec_btn)

        row2.addStretch()

        self._status_label = QLabel("Ready")
        self._status_label.setStyleSheet("color: #aaa;")
        row2.addWidget(self._status_label)

        outer.addLayout(row2)

        # Initial state
        self.set_state("idle")

    def set_state(self, state):
        """Enable/disable buttons based on application state."""
        self._record_btn.setEnabled(state in ("idle", "recorded", "ir_ready"))
        self._stop_btn.setEnabled(state == "recording")
        self._generate_btn.setEnabled(state in ("recorded", "ir_ready"))
        self._play_conv_btn.setEnabled(state in ("ir_ready", "playing"))
        self._play_mic_btn.setEnabled(state in ("recorded", "ir_ready", "playing"))
        self._stop_play_btn.setEnabled(state == "playing")
        self._save_rec_btn.setEnabled(state in ("recorded", "ir_ready"))
        self._save_ir_btn.setEnabled(state == "ir_ready")
        self._load_rec_btn.setEnabled(state in ("idle", "recorded", "ir_ready"))
        self._duration_spin.setEnabled(state in ("idle", "recorded", "ir_ready"))
        self._blend_slider.setEnabled(state in ("ir_ready", "playing"))
        self._options_enabled = state in ("idle", "recorded", "ir_ready")
        self._smoothing_combo.setEnabled(self._options_enabled)
        self._update_phase_enabled()

    def _update_phase_enabled(self):
        # Smoothing always yields minimum phase, so the phase choice only
        # applies when smoothing is off.
        self._phase_combo.setEnabled(
            self._options_enabled and self._smoothing_combo.currentData() is None)

    def _on_ir_options_changed(self):
        self._update_phase_enabled()
        self.ir_options_changed.emit()

    def ir_options(self):
        """Return (smoothing_octaves_or_None, phase_mode) for IR generation."""
        smoothing = self._smoothing_combo.currentData()
        phase = "minimum" if smoothing else self._phase_combo.currentData()
        return smoothing, phase

    def _on_blend_changed(self, value):
        self.blend_changed.emit(value / 100.0)

    def set_status(self, text):
        """Update the status label text."""
        self._status_label.setText(text)
