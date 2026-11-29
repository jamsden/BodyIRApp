# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Vertical dB peak level meter with clip indicator."""

import time
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QFont, QLinearGradient
from PyQt6.QtWidgets import QWidget


class LevelMeter(QWidget):
    """Vertical bar meter showing peak level in dB with color gradient."""

    DB_MIN = -60.0
    DB_MAX = 0.0
    PEAK_HOLD_SECONDS = 1.5

    def __init__(self, channel_label="", parent=None):
        super().__init__(parent)
        self._channel_label = channel_label
        self._level_db = self.DB_MIN
        self._peak_db = self.DB_MIN
        self._peak_time = 0.0
        self._clip_detected = False
        self.setFixedWidth(32)
        self.setMinimumHeight(100)

    def update_level(self, audio_chunk):
        """Update the meter from an audio chunk (1D float array)."""
        if len(audio_chunk) == 0:
            return
        peak = np.max(np.abs(audio_chunk))
        if peak > 0:
            self._level_db = max(self.DB_MIN, 20 * np.log10(peak + 1e-10))
        else:
            self._level_db = self.DB_MIN

        now = time.time()
        if self._level_db >= self._peak_db or (now - self._peak_time) > self.PEAK_HOLD_SECONDS:
            self._peak_db = self._level_db
            self._peak_time = now

        if peak >= 0.999:
            self._clip_detected = True

        self.update()

    def reset(self):
        """Reset meter state."""
        self._level_db = self.DB_MIN
        self._peak_db = self.DB_MIN
        self._clip_detected = False
        self.update()

    def _db_to_y(self, db):
        """Convert dB value to y pixel coordinate."""
        clip_h = 10
        bar_top = clip_h + 2
        bar_bottom = self.height() - 20
        bar_height = bar_bottom - bar_top
        ratio = (db - self.DB_MIN) / (self.DB_MAX - self.DB_MIN)
        ratio = max(0.0, min(1.0, ratio))
        return int(bar_bottom - ratio * bar_height)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        # Background
        p.fillRect(0, 0, w, h, QColor(30, 30, 30))

        clip_h = 10
        bar_left = 4
        bar_right = w - 4
        bar_width = bar_right - bar_left
        bar_top = clip_h + 2
        bar_bottom = h - 20
        bar_height = bar_bottom - bar_top

        # Clip indicator at top
        if self._clip_detected:
            p.fillRect(bar_left, 1, bar_width, clip_h, QColor(255, 0, 0))
        else:
            p.fillRect(bar_left, 1, bar_width, clip_h, QColor(60, 0, 0))

        # Draw gradient bar background (dark)
        p.fillRect(bar_left, bar_top, bar_width, bar_height, QColor(20, 20, 20))

        # Draw filled level bar
        level_y = self._db_to_y(self._level_db)
        if level_y < bar_bottom:
            # Green/yellow/red gradient
            for y in range(level_y, bar_bottom):
                ratio = 1.0 - (y - bar_top) / bar_height
                db_at_y = self.DB_MIN + ratio * (self.DB_MAX - self.DB_MIN)
                if db_at_y >= -3:
                    color = QColor(255, 0, 0)
                elif db_at_y >= -12:
                    color = QColor(255, 200, 0)
                else:
                    color = QColor(0, 200, 0)
                p.setPen(color)
                p.drawLine(bar_left, y, bar_right, y)

        # Peak hold indicator
        peak_y = self._db_to_y(self._peak_db)
        if self._peak_db > self.DB_MIN:
            p.setPen(QColor(255, 255, 255))
            p.drawLine(bar_left, peak_y, bar_right, peak_y)

        # dB scale markings
        p.setPen(QColor(160, 160, 160))
        font = QFont("Monospace", 7)
        p.setFont(font)
        for db in [0, -6, -12, -24, -36, -48]:
            y = self._db_to_y(db)
            p.drawLine(bar_right + 1, y, bar_right + 3, y)

        # Channel label at bottom
        p.setPen(QColor(200, 200, 200))
        p.setFont(QFont("Helvetica", 8))
        p.drawText(0, h - 4, w, 14, Qt.AlignmentFlag.AlignHCenter, self._channel_label)

        p.end()
