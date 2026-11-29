# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Jim Amsden
"""Entry point for Body IR Generator application.

Command-line flags (used by the release build, also handy for support):
    --version    print the version and exit
    --self-test  load every dependency, generate an IR from the bundled sample
                 and build the main window offscreen (no audio streams are
                 opened), then exit 0 on success or 1 on failure
"""

import os
import sys
from pathlib import Path

from version import __version__

APP_NAME = "Body IR Generator"


def resource_path(*parts):
    """Path to a bundled resource, both from source and in a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def user_cache_root():
    """Per-user, persistent cache directory for this platform."""
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Caches"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    return Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))


def configure_matplotlib_cache(frozen=None, env=None, cache_root=None):
    """In a packaged build, keep matplotlib's config/font cache between launches.

    PyInstaller's matplotlib runtime hook sets MPLCONFIGDIR to a new temporary
    directory on every launch, so the font cache (about 16 s to build on a Mac
    with many fonts) would be rebuilt each time. Must run before matplotlib
    is imported.
    """
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    env = os.environ if env is None else env
    if not frozen:
        return
    cache = Path(cache_root or user_cache_root()) / "BodyIRApp" / "matplotlib"
    cache.mkdir(parents=True, exist_ok=True)
    env["MPLCONFIGDIR"] = str(cache)


def self_test():
    """Exercise the packaged app headlessly. Returns a process exit code."""
    import tempfile
    import traceback

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        import numpy as np
        import sounddevice as sd
        import soundfile as sf
        from PyQt6.QtCore import QT_VERSION_STR
        from PyQt6.QtWidgets import QApplication

        from app import MainWindow, _normalize_to_db
        from ir_processor import generate_ir_from_array

        devices = len(sd.query_devices())  # loads PortAudio
        audio, sr = sf.read(resource_path("docs", "Martin 00C.wav"), dtype="float32")  # libsndfile
        norm = np.column_stack([_normalize_to_db(audio[:, 0]), _normalize_to_db(audio[:, 1])])
        ir, freq_x, freq_y, info = generate_ir_from_array(norm, sr, smoothing=1 / 6)

        app = QApplication.instance() or QApplication([sys.argv[0]])
        window = MainWindow()
        try:
            window._recording_data, window._recording_sr = audio, sr
            window._on_ir_finished(ir, freq_x, freq_y, info)  # convolution + matplotlib plot
            if window.grab().isNull():  # renders all widgets (Qt platform + style plugins)
                raise RuntimeError("main window rendered an empty image")
        finally:
            window._engine.cleanup()
        print(f"{APP_NAME} {__version__} self-test passed: Qt {QT_VERSION_STR}, "
              f"{devices} audio devices, IR {len(ir)} samples from "
              f"{info['segments_processed']} segments")
        return 0
    except Exception:
        log = Path(tempfile.gettempdir()) / "BodyIRApp-selftest.log"
        log.write_text(traceback.format_exc())
        traceback.print_exc()
        print(f"{APP_NAME} {__version__} self-test FAILED (details in {log})")
        return 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    configure_matplotlib_cache()
    if "--version" in argv:
        print(f"{APP_NAME} {__version__}")
        return 0
    if "--self-test" in argv:
        return self_test()

    from PyQt6.QtWidgets import QApplication
    from app import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
