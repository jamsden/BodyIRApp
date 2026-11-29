# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""PyInstaller spec for Body IR Generator.

Build:  pyinstaller --noconfirm BodyIRApp.spec
Output: dist/BodyIRApp.app (macOS) or dist/BodyIRApp/BodyIRApp.exe (Windows)
"""

import sys
from pathlib import Path

sys.path.insert(0, SPECPATH)
from version import __version__  # noqa: E402
from packaging_tools.collect_licenses import collect  # noqa: E402

APP_NAME = "Body IR Generator"
licences = collect(Path(workpath) / "licenses")

a = Analysis(
    ["main.py"],
    pathex=[SPECPATH],
    datas=[
        ("docs/Martin 00C.wav", "docs"),
        ("docs/Martin 00C IR.wav", "docs"),
        (str(licences), "licenses"),
    ],
    excludes=["tkinter", "PyQt5", "PySide2", "PySide6", "IPython", "pytest", "packaging_tools"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BodyIRApp",
    console=False,
    icon="assets/icon.png",
)
coll = COLLECT(exe, a.binaries, a.datas, name="BodyIRApp")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="BodyIRApp.app",
        icon="assets/icon.png",
        bundle_identifier="io.github.jamsden.bodyirapp",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": APP_NAME,
            "CFBundleName": APP_NAME,
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,
            # numpy/scipy wheels for arm64 require macOS 14+
            "LSMinimumSystemVersion": "14.0",
            # Without this, macOS silently denies audio input to the packaged app.
            "NSMicrophoneUsageDescription": (
                "Body IR Generator records your piezo pickup and reference "
                "microphone to compute the instrument body impulse response."
            ),
        },
    )
