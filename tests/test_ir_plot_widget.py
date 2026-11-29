# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Rendering tests for IRPlotWidget (offscreen Qt, no display needed)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication

from widgets.ir_plot_widget import IRPlotWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _pixel(widget, fx, fy):
    widget._canvas.draw()
    img = np.asarray(widget._canvas.buffer_rgba())
    h, w = img.shape[:2]
    return img[int(h * fy), int(w * fx)][:3].astype(int)


def test_plot_background_stays_dark_with_coherence_shading(qapp):
    # matplotlib 3.11 makes the twin (coherence) axes' patch visible; it must
    # not paint the default white over the dark theme (#17).
    w = IRPlotWidget()
    f = np.linspace(40, 16000, 500)
    w.plot_frequency_response(f, np.zeros_like(f), coherence=(f, np.full_like(f, 0.5)))
    above_coherence = _pixel(w, 0.5, 0.25)  # plot area, above the 0.5 coherence fill
    assert above_coherence.max() < 60, above_coherence


def test_plot_background_dark_without_coherence(qapp):
    w = IRPlotWidget()
    f = np.linspace(40, 16000, 500)
    w.plot_frequency_response(f, np.zeros_like(f))
    assert _pixel(w, 0.5, 0.25).max() < 60
