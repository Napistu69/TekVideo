"""Shared fixtures. Test media lives in tests/data (made once with ffmpeg testsrc2 + sine; no downloads):
  sample.mkv  12 s, 320x180 MPEG-4 video, 2 Opus audio tracks (English, Japanese), SRT + styled ASS subtitles,
              3 chapters (Opening 0 s, Middle 4 s, Closing 8 s)
  sample.mp4  6 s, MPEG-4 video + AAC audio (for the Qt Multimedia fallback)
libmpv tests use TEKVIDEO_LIBMPV when set (CI: the freshly built LGPL DLL), else whatever libmpv is found."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _data_dir(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("TEKVIDEO_DATA_DIR", str(tmp_path_factory.mktemp("data")))


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    return app


def pump(app, secs: float = 0.2, until=None):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.01)
    return until() if until is not None else True


@pytest.fixture
def media(tmp_path):
    """A private copy of the test media folder (some tests add subtitle files next to the videos)."""
    d = tmp_path / "media"
    d.mkdir()
    for n in ("sample.mkv", "sample.mp4"):
        shutil.copy(DATA / n, d / n)
    return d


@pytest.fixture(scope="session")
def mpv_lib():
    from tekvideo.engine import mpv_ctypes
    lib = mpv_ctypes.load_library()
    if lib is None:
        pytest.skip("no libmpv on this machine")
    return lib
