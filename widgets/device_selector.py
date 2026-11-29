# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Audio device and channel selection combo boxes."""

import sounddevice as sd
from PyQt6.QtCore import pyqtSignal, QSettings
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                              QComboBox, QPushButton)


class DeviceSelector(QWidget):
    """Combo boxes for selecting audio devices, channels, and sample rate."""

    input_changed = pyqtSignal(int)
    output_changed = pyqtSignal(int)
    sample_rate_changed = pyqtSignal(int)
    piezo_channel_changed = pyqtSignal(int)
    mic_channel_changed = pyqtSignal(int)
    output_left_changed = pyqtSignal(int)
    output_right_changed = pyqtSignal(int)

    def __init__(self, audio_engine, parent=None):
        super().__init__(parent)
        self._engine = audio_engine

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)

        # Row 1: Input device, channel assignments, sample rate, refresh
        row1 = QHBoxLayout()

        row1.addWidget(QLabel("Input:"))
        self._input_combo = QComboBox()
        self._input_combo.setMinimumWidth(200)
        row1.addWidget(self._input_combo)

        row1.addSpacing(8)

        row1.addWidget(QLabel("Piezo Ch:"))
        self._piezo_ch_combo = QComboBox()
        self._piezo_ch_combo.setMinimumWidth(50)
        row1.addWidget(self._piezo_ch_combo)

        row1.addSpacing(4)

        row1.addWidget(QLabel("Mic Ch:"))
        self._mic_ch_combo = QComboBox()
        self._mic_ch_combo.setMinimumWidth(50)
        row1.addWidget(self._mic_ch_combo)

        row1.addSpacing(12)

        row1.addWidget(QLabel("Rate:"))
        self._rate_combo = QComboBox()
        self._rate_combo.addItem("44100", 44100)
        self._rate_combo.addItem("48000", 48000)
        self._rate_combo.setCurrentIndex(1)  # Default 48000
        row1.addWidget(self._rate_combo)

        row1.addSpacing(8)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_devices)
        row1.addWidget(refresh_btn)

        row1.addStretch()
        outer.addLayout(row1)

        # Row 2: Output device, channel assignments
        row2 = QHBoxLayout()

        row2.addWidget(QLabel("Output:"))
        self._output_combo = QComboBox()
        self._output_combo.setMinimumWidth(200)
        row2.addWidget(self._output_combo)

        row2.addSpacing(8)

        row2.addWidget(QLabel("Left Ch:"))
        self._out_left_combo = QComboBox()
        self._out_left_combo.setMinimumWidth(50)
        row2.addWidget(self._out_left_combo)

        row2.addSpacing(4)

        row2.addWidget(QLabel("Right Ch:"))
        self._out_right_combo = QComboBox()
        self._out_right_combo.setMinimumWidth(50)
        row2.addWidget(self._out_right_combo)

        row2.addStretch()
        outer.addLayout(row2)

        # Connections
        self._input_combo.currentIndexChanged.connect(self._on_input_changed)
        self._output_combo.currentIndexChanged.connect(self._on_output_changed)
        self._rate_combo.currentIndexChanged.connect(self._on_rate_changed)
        self._piezo_ch_combo.currentIndexChanged.connect(self._on_piezo_ch_changed)
        self._mic_ch_combo.currentIndexChanged.connect(self._on_mic_ch_changed)
        self._out_left_combo.currentIndexChanged.connect(self._on_out_left_changed)
        self._out_right_combo.currentIndexChanged.connect(self._on_out_right_changed)

        self.refresh_devices()

    def refresh_devices(self):
        """Re-query audio devices and populate combo boxes."""
        self._input_combo.blockSignals(True)
        self._output_combo.blockSignals(True)

        self._input_combo.clear()
        self._output_combo.clear()

        for idx, name, channels in self._engine.get_input_devices():
            self._input_combo.addItem(f"{name} ({channels}ch)", idx)

        for idx, name, channels in self._engine.get_output_devices():
            self._output_combo.addItem(f"{name} ({channels}ch)", idx)

        self._input_combo.blockSignals(False)
        self._output_combo.blockSignals(False)

        # Trigger initial selection
        if self._input_combo.count() > 0:
            self._on_input_changed(0)
        if self._output_combo.count() > 0:
            self._on_output_changed(0)

    def _populate_input_channels(self, device_idx):
        """Populate piezo/mic channel combos for the selected input device."""
        self._piezo_ch_combo.blockSignals(True)
        self._mic_ch_combo.blockSignals(True)

        self._piezo_ch_combo.clear()
        self._mic_ch_combo.clear()

        try:
            info = sd.query_devices(device_idx)
            n_ch = info['max_input_channels']
        except Exception:
            n_ch = 0

        for i in range(n_ch):
            self._piezo_ch_combo.addItem(str(i + 1), i)
            self._mic_ch_combo.addItem(str(i + 1), i)

        # Default: piezo=ch0, mic=ch1 (or ch0 if mono)
        if n_ch >= 2:
            self._mic_ch_combo.setCurrentIndex(1)

        self._piezo_ch_combo.blockSignals(False)
        self._mic_ch_combo.blockSignals(False)

        # Emit the selected channels
        self._on_piezo_ch_changed(self._piezo_ch_combo.currentIndex())
        self._on_mic_ch_changed(self._mic_ch_combo.currentIndex())

    def _populate_output_channels(self, device_idx):
        """Populate left/right output channel combos for the selected output device."""
        self._out_left_combo.blockSignals(True)
        self._out_right_combo.blockSignals(True)

        self._out_left_combo.clear()
        self._out_right_combo.clear()

        try:
            info = sd.query_devices(device_idx)
            n_ch = info['max_output_channels']
        except Exception:
            n_ch = 0

        for i in range(n_ch):
            self._out_left_combo.addItem(str(i + 1), i)
            self._out_right_combo.addItem(str(i + 1), i)

        # Default: left=ch0, right=ch1 (or ch0 if mono)
        if n_ch >= 2:
            self._out_right_combo.setCurrentIndex(1)

        self._out_left_combo.blockSignals(False)
        self._out_right_combo.blockSignals(False)

        # Emit the selected channels
        self._on_out_left_changed(self._out_left_combo.currentIndex())
        self._on_out_right_changed(self._out_right_combo.currentIndex())

    def _on_input_changed(self, index):
        if index >= 0:
            device_idx = self._input_combo.itemData(index)
            if device_idx is not None:
                self.input_changed.emit(device_idx)
                self._populate_input_channels(device_idx)

    def _on_output_changed(self, index):
        if index >= 0:
            device_idx = self._output_combo.itemData(index)
            if device_idx is not None:
                self.output_changed.emit(device_idx)
                self._populate_output_channels(device_idx)

    def _on_rate_changed(self, index):
        if index >= 0:
            rate = self._rate_combo.itemData(index)
            if rate is not None:
                self.sample_rate_changed.emit(rate)

    def _on_piezo_ch_changed(self, index):
        if index >= 0:
            ch = self._piezo_ch_combo.itemData(index)
            if ch is not None:
                self.piezo_channel_changed.emit(ch)

    def _on_mic_ch_changed(self, index):
        if index >= 0:
            ch = self._mic_ch_combo.itemData(index)
            if ch is not None:
                self.mic_channel_changed.emit(ch)

    def _on_out_left_changed(self, index):
        if index >= 0:
            ch = self._out_left_combo.itemData(index)
            if ch is not None:
                self.output_left_changed.emit(ch)

    def _on_out_right_changed(self, index):
        if index >= 0:
            ch = self._out_right_combo.itemData(index)
            if ch is not None:
                self.output_right_changed.emit(ch)

    def save_settings(self):
        """Persist current selections to QSettings."""
        s = QSettings("BodyIRApp", "BodyIRApp")
        # Save device names (indices can change between sessions)
        s.setValue("input_device", self._input_combo.currentText())
        s.setValue("output_device", self._output_combo.currentText())
        s.setValue("sample_rate", self._rate_combo.currentData())
        s.setValue("piezo_channel", self._piezo_ch_combo.currentIndex())
        s.setValue("mic_channel", self._mic_ch_combo.currentIndex())
        s.setValue("output_left", self._out_left_combo.currentIndex())
        s.setValue("output_right", self._out_right_combo.currentIndex())

    def restore_settings(self):
        """Restore selections from QSettings."""
        s = QSettings("BodyIRApp", "BodyIRApp")

        # Match input device by name
        saved_input = s.value("input_device", "")
        if saved_input:
            for i in range(self._input_combo.count()):
                if self._input_combo.itemText(i) == saved_input:
                    self._input_combo.setCurrentIndex(i)
                    break

        # Match output device by name
        saved_output = s.value("output_device", "")
        if saved_output:
            for i in range(self._output_combo.count()):
                if self._output_combo.itemText(i) == saved_output:
                    self._output_combo.setCurrentIndex(i)
                    break

        # Sample rate
        saved_rate = s.value("sample_rate", type=int)
        if saved_rate:
            idx = self._rate_combo.findData(saved_rate)
            if idx >= 0:
                self._rate_combo.setCurrentIndex(idx)

        # Channel selections (set after device selection populates combos)
        piezo_ch = s.value("piezo_channel", type=int)
        if piezo_ch is not None and piezo_ch < self._piezo_ch_combo.count():
            self._piezo_ch_combo.setCurrentIndex(piezo_ch)

        mic_ch = s.value("mic_channel", type=int)
        if mic_ch is not None and mic_ch < self._mic_ch_combo.count():
            self._mic_ch_combo.setCurrentIndex(mic_ch)

        out_left = s.value("output_left", type=int)
        if out_left is not None and out_left < self._out_left_combo.count():
            self._out_left_combo.setCurrentIndex(out_left)

        out_right = s.value("output_right", type=int)
        if out_right is not None and out_right < self._out_right_combo.count():
            self._out_right_combo.setCurrentIndex(out_right)
