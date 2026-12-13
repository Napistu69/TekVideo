"""The Qt Multimedia fallback engine plays, seeks, changes speed, loops A-B, shows external subtitles as text and
saves screenshots - with no libmpv involved."""
from __future__ import annotations

import pytest

from conftest import pump

pytest.importorskip("PySide6.QtMultimedia")


@pytest.fixture
def qtb(qapp):
    from tekvideo.engine.qt_backend import QtMultimediaBackend
    b = QtMultimediaBackend()
    b.set_muted(True)
    yield b
    b.close()


def test_qt_backend_plays_seeks_and_screenshots(qapp, qtb, media, tmp_path):
    loaded = []
    qtb.file_loaded.connect(loaded.append)
    qtb.load(str(media / "sample.mp4"))
    assert pump(qapp, 8, until=lambda: loaded and qtb.duration > 5), "Qt Multimedia did not load the MP4"
    assert abs(qtb.duration - 6.0) < 0.3
    assert pump(qapp, 5, until=lambda: qtb.current_image() is not None), "no decoded frame"
    qtb.pause()
    qtb.seek(3.0)
    assert pump(qapp, 4, until=lambda: abs(qtb.position - 3.0) < 0.2)
    out = tmp_path / "qt.png"
    assert pump(qapp, 3, until=lambda: qtb.screenshot(str(out)))
    from PySide6.QtGui import QImage
    assert QImage(str(out)).width() == 320
    qtb.set_speed(1.5)
    assert qtb.player.playbackRate() == 1.5
    assert [t.kind for t in qtb.tracks("audio")] == ["audio"]


def test_qt_backend_external_subtitles_and_ab_loop(qapp, qtb, media, tmp_path):
    srt = tmp_path / "sample.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:05,000\nFallback text\n", encoding="utf-8")
    texts = []
    qtb.sub_text_changed.connect(texts.append)
    qtb.load(str(media / "sample.mp4"), subs=[str(srt)])
    assert pump(qapp, 8, until=lambda: qtb.duration > 5)
    assert pump(qapp, 4, until=lambda: "Fallback text" in texts)
    ext = [t for t in qtb.tracks("sub") if t.external]
    assert ext and ext[0].selected
    qtb.set_sub_visible(False)
    assert texts[-1] == ""
    qtb.set_sub_visible(True)
    qtb.set_ab_loop(1.0, 2.0)
    qtb.seek(1.0)
    qtb.play()
    pump(qapp, 3.0)
    assert qtb.position <= 2.6                                 # wrapped back to A at least once
    assert "chapters" not in qtb.supports and "external_subs" in qtb.supports


def test_engine_selection_falls_back(qapp, monkeypatch):
    from tekvideo.engine import select
    monkeypatch.setattr(select, "mpv_available", lambda: False)
    assert select.resolve("auto") == "qt" and select.resolve("mpv") == "qt"
    b, notes = select.create("mpv", headless=True)
    try:
        assert b.name == "qt" and notes and "libmpv was not found" in notes[0]
    finally:
        b.close()
    assert select.resolve("qt") == "qt"
