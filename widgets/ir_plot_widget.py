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

    def plot_frequency_response(self, freq_x, freq_y, title="IR Frequency Response"):
        """Plot the IR frequency response.

        Args:
            freq_x: Frequency array in Hz.
            freq_y: Magnitude array in dB.
            title: Plot title.
        """
        self._axes.clear()
        self._style_axes()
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
        self._axes.clear()
        self._style_axes()
        self._canvas.draw()
