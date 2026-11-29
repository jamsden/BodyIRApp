# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Collect licence texts for a release build.

Copies the project's LICENSE and THIRD_PARTY_LICENSES.md, plus every licence /
copying / notice file shipped by each bundled runtime package (from the
installed distributions), into DEST/third_party/<package>/.

Usage: python -m packaging_tools.collect_licenses DEST
"""

import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Must match the runtime table in THIRD_PARTY_LICENSES.md
RUNTIME_PACKAGES = [
    "PyQt6", "PyQt6-Qt6", "PyQt6_sip", "numpy", "scipy", "matplotlib",
    "sounddevice", "soundfile", "cffi", "pycparser", "contourpy", "cycler",
    "fonttools", "kiwisolver", "packaging", "pillow", "pyparsing",
    "python-dateutil", "typing_extensions", "tzdata",
]
_MARKERS = ("LICENSE", "LICENCE", "COPYING", "NOTICE")


def _licence_files(package):
    for f in distribution(package).files or []:
        if any(m in f.name.upper() for m in _MARKERS) or "licensing" in f.parts:
            yield f


def collect(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", dest / "LICENSE")
    shutil.copy2(ROOT / "THIRD_PARTY_LICENSES.md", dest / "THIRD_PARTY_LICENSES.md")
    for package in RUNTIME_PACKAGES:
        found = False
        for f in _licence_files(package):
            src = Path(f.locate())
            if src.is_file():
                target = dest / "third_party" / package / Path(*f.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
                found = True
        if not found:
            raise RuntimeError(f"no licence file found for {package}")
    return dest


if __name__ == "__main__":
    print(collect(sys.argv[1]))
