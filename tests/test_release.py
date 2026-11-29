# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Tests for release plumbing: version, CLI flags used by the build, licence collection."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _run_main(*args):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    return subprocess.run([sys.executable, str(ROOT / "main.py"), *args],
                          capture_output=True, text=True, env=env, timeout=60, cwd=ROOT)


def test_version_is_semver():
    from version import __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_version_flag_prints_version_and_exits():
    from version import __version__
    r = _run_main("--version")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == f"Body IR Generator {__version__}"


def test_self_test_flag_exercises_app_and_exits_zero():
    r = _run_main("--self-test")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "self-test passed" in r.stdout


def test_window_title_shows_version():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from app import MainWindow
    from version import __version__
    w = MainWindow()
    try:
        assert w.windowTitle() == f"Body IR Generator {__version__}"
    finally:
        w._engine.cleanup()


def test_collect_licenses_gathers_project_and_package_licences(tmp_path):
    from packaging_tools.collect_licenses import RUNTIME_PACKAGES, collect
    collect(tmp_path)
    assert (tmp_path / "LICENSE").read_text().startswith(" " * 20 + "GNU GENERAL PUBLIC LICENSE")
    assert (tmp_path / "THIRD_PARTY_LICENSES.md").exists()
    for pkg in RUNTIME_PACKAGES:
        files = list((tmp_path / "third_party" / pkg).rglob("*"))
        assert any(f.is_file() for f in files), f"no licence collected for {pkg}"
    # libsndfile's LGPL text ships inside soundfile and must be included
    assert any("COPYING" in f.name for f in (tmp_path / "third_party" / "soundfile").rglob("*"))


def test_frozen_app_uses_persistent_matplotlib_cache(tmp_path, monkeypatch):
    # PyInstaller's runtime hook points MPLCONFIGDIR at a fresh temp dir each
    # launch, so the font cache (~16 s to build) would be rebuilt every time.
    import main
    env = {"MPLCONFIGDIR": "/tmp/_MEIxyz/mpl-temp"}
    main.configure_matplotlib_cache(frozen=True, env=env, cache_root=tmp_path)
    assert env["MPLCONFIGDIR"] == str(tmp_path / "BodyIRApp" / "matplotlib")
    assert (tmp_path / "BodyIRApp" / "matplotlib").is_dir()


def test_source_run_leaves_matplotlib_config_alone(tmp_path):
    import main
    env = {}
    main.configure_matplotlib_cache(frozen=False, env=env, cache_root=tmp_path)
    assert "MPLCONFIGDIR" not in env


def test_default_cache_root_is_per_user_and_persistent():
    import main
    root = main.user_cache_root()
    assert root.is_absolute()
    assert "tmp" not in root.parts and "Temp" not in root.parts
