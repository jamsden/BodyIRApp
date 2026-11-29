# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Generate assets/icon.png (1024x1024): a decaying impulse response in the app's
dark-theme colours. PyInstaller converts it to .icns / .ico at build time.

Usage: python -m packaging_tools.make_icon
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent.parent / "assets" / "icon.png"


def make_icon(path=OUT):
    fig = plt.figure(figsize=(10.24, 10.24), dpi=100)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    # macOS-style rounded square with a margin
    ax.add_patch(FancyBboxPatch((0.08, 0.08), 0.84, 0.84,
                                boxstyle="round,pad=0,rounding_size=0.18",
                                facecolor="#1e1e22", edgecolor="#3a3a44", linewidth=6))
    rng = np.random.default_rng(7)
    t = np.linspace(0, 1, 400)
    ir = np.exp(-t / 0.16) * (np.sin(2 * np.pi * 9 * t) * 0.7 + rng.standard_normal(len(t)) * 0.3)
    ir[0] = 1.0
    x = 0.17 + 0.66 * t
    y = 0.5 + 0.28 * ir / np.max(np.abs(ir))
    ax.plot([0.17, 0.83], [0.5, 0.5], color="#3a3a44", linewidth=5)
    ax.plot(x, y, color="#00ccff", linewidth=9, solid_capstyle="round")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, transparent=True)
    plt.close(fig)
    return path


if __name__ == "__main__":
    print(make_icon())
