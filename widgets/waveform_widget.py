# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Custom QPainter-based waveform display widget."""

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QFont, QPen
from PyQt6.QtWidgets import QWidget


class WaveformWidget(QWidget):
    """Displays an audio waveform using custom painting.

    Supports two modes:
    - Scroll mode (during recording): shows a rolling window of recent audio.
    - Static mode (after recording): shows the full waveform.
    """

    # Emitted when user drags the playhead (fractional position 0.0-1.0)
    playhead_dragged = pyqtSignal(float)

    def __init__(self, channel_label="", color=None, parent=None):
        super().__init__(parent)
        self._channel_label = channel_label
        self._pen_color = color or QColor(0, 180, 255)
        self._audio_data = None
        self._sample_rate = 48000
        self._scroll_buffer = np.array([], dtype='float32')
        self._scroll_mode = False
        self._visible_seconds = 5.0
        self._clip_detected = False
        self._playhead_pos = -1.0  # fractional position 0.0-1.0, negative = hidden
        self._dragging = False
        self.setMinimumHeight(120)
        self.setMinimumWidth(200)
        self.setMouseTracking(False)

    def set_audio(self, audio, sample_rate):
        """Set full waveform for static display (post-recording)."""
        self._audio_data = audio.astype('float32')
        self._sample_rate = sample_rate
        self._scroll_mode = False
        self._scroll_buffer = np.array([], dtype='float32')
        self._clip_detected = np.max(np.abs(audio)) >= 0.999 if len(audio) > 0 else False
        self.update()

    def append_chunk(self, chunk):
        """Append audio chunk during recording (scroll mode)."""
        self._scroll_mode = True
        self._scroll_buffer = np.concatenate([self._scroll_buffer, chunk])
        max_samples = int(self._visible_seconds * self._sample_rate)
        if len(self._scroll_buffer) > max_samples:
            self._scroll_buffer = self._scroll_buffer[-max_samples:]
        if np.max(np.abs(chunk)) >= 0.999:
            self._clip_detected = True
        self.update()

    def clear(self):
        """Reset the display."""
        self._audio_data = None
        self._scroll_buffer = np.array([], dtype='float32')
        self._scroll_mode = False
        self._clip_detected = False
        self._playhead_pos = -1.0
        self.update()

    def set_playhead(self, fraction):
        """Set playhead position as a fraction (0.0-1.0). Negative to hide."""
        self._playhead_pos = fraction
        self.update()

    def _downsample(self, data, width):
        """Downsample audio to min/max per pixel column."""
        n = len(data)
        if n == 0 or width <= 0:
            return np.zeros(width), np.zeros(width)
        bucket_size = max(1, n // width)
        usable = bucket_size * width
        if usable > n:
            usable = (n // bucket_size) * bucket_size
            width = usable // bucket_size
        if usable == 0:
            return np.zeros(max(1, width)), np.zeros(max(1, width))
        trimmed = data[:usable]
        reshaped = trimmed.reshape(width, bucket_size)
        return reshaped.min(axis=1), reshaped.max(axis=1)

    def _x_to_fraction(self, x):
        """Convert pixel x to fractional position 0.0-1.0."""
        return max(0.0, min(1.0, x / max(1, self.width())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self._scroll_mode:
            if self._audio_data is not None and len(self._audio_data) > 0:
                self._dragging = True
                frac = self._x_to_fraction(event.position().x())
                self._playhead_pos = frac
                self.playhead_dragged.emit(frac)
                self.update()

    def mouseMoveEvent(self, event):
        if self._dragging:
            frac = self._x_to_fraction(event.position().x())
            self._playhead_pos = frac
            self.playhead_dragged.emit(frac)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w = self.width()
        h = self.height()
        margin_top = 18
        margin_bottom = 4
        draw_h = h - margin_top - margin_bottom
        center_y = margin_top + draw_h // 2

        # Background
        bg = QColor(25, 25, 30)
        p.fillRect(0, 0, w, h, bg)

        # Center line
        p.setPen(QPen(QColor(60, 60, 70), 1))
        p.drawLine(0, center_y, w, center_y)

        # Determine which data to draw
        data = None
        if self._scroll_mode and len(self._scroll_buffer) > 0:
            data = self._scroll_buffer
        elif self._audio_data is not None and len(self._audio_data) > 0:
            data = self._audio_data

        if data is not None and len(data) > 0:
            mins, maxs = self._downsample(data, w)
            half_h = draw_h / 2.0

            pen = QPen(self._pen_color, 1)
            p.setPen(pen)

            for x in range(len(mins)):
                y_min = int(center_y - maxs[x] * half_h)
                y_max = int(center_y - mins[x] * half_h)
                y_min = max(margin_top, min(h - margin_bottom, y_min))
                y_max = max(margin_top, min(h - margin_bottom, y_max))
                p.drawLine(x, y_min, x, y_max)

        # Playhead
        if 0.0 <= self._playhead_pos <= 1.0 and not self._scroll_mode:
            px = int(self._playhead_pos * w)
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.drawLine(px, 0, px, h)

        # Clip border
        if self._clip_detected:
            p.setPen(QPen(QColor(255, 0, 0), 2))
            p.drawRect(1, 1, w - 2, h - 2)

        # Channel label
        p.setPen(QColor(200, 200, 200))
        p.setFont(QFont("Helvetica", 10, QFont.Weight.Bold))
        p.drawText(6, 14, self._channel_label)

        # If static mode, show duration
        if not self._scroll_mode and self._audio_data is not None and len(self._audio_data) > 0:
            duration = len(self._audio_data) / max(1, self._sample_rate)
            p.setPen(QColor(120, 120, 130))
            p.setFont(QFont("Helvetica", 8))
            p.drawText(w - 80, 14, f"{duration:.1f}s")

        p.end()
