# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Matplotlib-embedded IR frequency response plot widget."""

import numpy as np
from PyQt6.QtWidgets import QWidget, QVBoxLayout
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.ticker import ScalarFormatter


class IRPlotWidget(QWidget):
    """Displays the IR frequency response as a semilog plot embedded in Qt."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._figure = Figure(figsize=(8, 2.5), dpi=100)
        self._figure.patch.set_facecolor('#1a1a1e')
        self._canvas = FigureCanvasQTAgg(self._figure)
        self._axes = self._figure.add_subplot(111)
        self._coh_axes = None
        self._style_axes()

        layout = QVBoxLayout(self)
        layout.addWidget(self._canvas)
        layout.setContentsMargins(0, 0, 0, 0)

        self.setMinimumHeight(180)

    def _style_axes(self):
        """Apply dark theme styling to axes."""
        ax = self._axes
        ax.set_facecolor('#19191e')
        ax.tick_params(colors='#aaa', which='both')
        ax.xaxis.label.set_color('#aaa')
        ax.yaxis.label.set_color('#aaa')
        ax.title.set_color('#ccc')
        for spine in ax.spines.values():
            spine.set_color('#444')
        ax.grid(True, which='both', alpha=0.2, color='#555')

    def _remove_coherence_axes(self):
        if self._coh_axes is not None:
            self._coh_axes.remove()
            self._coh_axes = None

    def plot_frequency_response(self, freq_x, freq_y, title="IR Frequency Response",
                                coherence=None):
        """Plot the IR frequency response.

        Args:
            freq_x: Frequency array in Hz.
            freq_y: Magnitude array in dB.
            title: Plot title.
            coherence: Optional (freqs, values) piezo/mic coherence (0-1),
                drawn faintly on a secondary axis.
        """
        self._remove_coherence_axes()
        self._axes.clear()
        self._style_axes()
        if coherence is not None:
            coh_f, coh = coherence
            mask = (coh_f >= freq_x[0]) & (coh_f <= freq_x[-1])
            self._coh_axes = self._axes.twinx()
            # The twin axes now draws the plot background (the main axes' patch
            # is hidden below so the shading shows through). Set it explicitly:
            # matplotlib >= 3.11 shows its patch, which defaults to white.
            self._coh_axes.set_facecolor(self._axes.get_facecolor())
            self._coh_axes.fill_between(coh_f[mask], coh[mask], color='#888', alpha=0.25,
                                        linewidth=0, step='mid')
            self._coh_axes.set_ylim(0, 1)
            self._coh_axes.set_ylabel('Coherence', color='#888')
            self._coh_axes.tick_params(colors='#888')
            for spine in self._coh_axes.spines.values():
                spine.set_color('#444')
            # Keep the IR curve drawn above the coherence fill
            self._axes.set_zorder(self._coh_axes.get_zorder() + 1)
            self._axes.patch.set_visible(False)
        self._axes.semilogx(freq_x, freq_y, color='#00ccff', linewidth=0.8)
        self._axes.set_xlabel('Frequency (Hz)')
        self._axes.set_ylabel('Magnitude (dB)')
        self._axes.set_title(title)
        # Explicit ticks at musically meaningful frequencies
        ticks = [50, 100, 200, 500, 1000, 2000, 5000, 10000]
        tick_labels = ['50', '100', '200', '500', '1k', '2k', '5k', '10k']
        self._axes.set_xticks(ticks)
        self._axes.set_xticklabels(tick_labels)
        self._axes.xaxis.set_minor_formatter(ScalarFormatter())
        self._axes.tick_params(axis='x', which='minor', labelbottom=False)
        self._figure.tight_layout()
        self._canvas.draw()

    def clear(self):
        """Clear the plot."""
        self._remove_coherence_axes()
        self._axes.clear()
        self._axes.patch.set_visible(True)
        self._style_axes()
        self._canvas.draw()
