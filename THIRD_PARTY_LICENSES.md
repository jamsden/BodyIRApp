# Third-party licences

Body IR Generator is licensed under the GNU General Public License v3.0 only (see `LICENSE`).
It uses, and release builds bundle, the components below. All are compatible with GPL-3.0.
Full licence texts for every bundled component are included in release builds (#21). For a source
install, each package's licence is in its `*.dist-info` directory under the venv's `site-packages`.

## Python packages (runtime)

| Component | Version tested | Licence | Project |
|---|---|---|---|
| PyQt6 | 6.12.1 | GPL-3.0-only | https://www.riverbankcomputing.com/software/pyqt/ |
| PyQt6-sip | 13.13.1 | BSD-2-Clause | https://www.riverbankcomputing.com/software/sip/ |
| numpy | 2.5.5 | BSD-3-Clause (and bundled 0BSD, MIT, Zlib, CC0-1.0 parts) | https://numpy.org |
| scipy | 1.18.1 | BSD-3-Clause | https://scipy.org |
| matplotlib | 3.11.2 | Matplotlib licence (PSF-based, BSD-compatible) | https://matplotlib.org |
| sounddevice | 0.5.6 | MIT | https://github.com/spatialaudio/python-sounddevice |
| soundfile | 0.14.0 | BSD-3-Clause | https://github.com/bastibe/python-soundfile |
| cffi | 2.1.1 | MIT-0 | https://cffi.readthedocs.io |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| contourpy | 1.4.0 | BSD-3-Clause | https://github.com/contourpy/contourpy |
| cycler | 0.12.1 | BSD-3-Clause | https://github.com/matplotlib/cycler |
| fonttools | 4.69.1 | MIT | https://github.com/fonttools/fonttools |
| kiwisolver | 1.5.1 | BSD-3-Clause | https://github.com/nucleic/kiwi |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | https://github.com/pypa/packaging |
| pillow | 13.0.0 | MIT-CMU | https://python-pillow.github.io |
| pyparsing | 3.3.3 | MIT | https://github.com/pyparsing/pyparsing |
| python-dateutil | 4.0.0 | BSD-3-Clause | https://github.com/dateutil/dateutil |
| typing_extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| tzdata | 2026.6 | Apache-2.0 | https://github.com/python/tzdata |

## Native libraries bundled inside those packages

| Library | Shipped in | Licence |
|---|---|---|
| Qt 6 | PyQt6-Qt6 | LGPL-3.0 |
| PortAudio | sounddevice | MIT |
| libsndfile (and its codecs) | soundfile | LGPL-2.1-or-later |
| OpenBLAS | numpy, scipy | BSD-3-Clause |

The LGPL components (Qt, libsndfile) are dynamically linked shared libraries and can be replaced
by the user, as the LGPL requires.

## Development only (not distributed)

pytest (MIT), pluggy (MIT), iniconfig (MIT), Pygments (BSD-2-Clause).
