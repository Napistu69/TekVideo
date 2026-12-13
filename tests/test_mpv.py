"""TekVideo's own ctypes wrapper for libmpv and the libmpv engine, against a real libmpv (skipped if none).

CI runs these with TEKVIDEO_LIBMPV pointing at the freshly built LGPL libmpv-2.dll."""
from __future__ import annotations

import os

import pytest

from conftest import pump

pytestmark = pytest.mark.mpv


def test_candidate_paths_put_the_override_first(monkeypatch, tmp_path):
    from tekvideo.engine import mpv_ctypes as mc
    monkeypatch.setenv("TEKVIDEO_LIBMPV", str(tmp_path / "mine.so"))
    paths = mc.candidate_paths([tmp_path / "extra"])
    assert paths[0] == str(tmp_path / "mine.so")
    assert any(p.startswith(str(tmp_path / "extra")) for p in paths[1:])
    assert len(paths) == len(set(paths))
    assert paths[-1] in mc.LIB_NAMES                       # the system loader is the last resort


def test_library_loads_and_reports_its_build(mpv_lib):
    from tekvideo.engine import mpv_ctypes as mc
    major, _minor = mc.api_version(mpv_lib)
    assert major >= 2
    info = mc.build_info(mpv_lib)
    assert info["available"] and info["version"].startswith("mpv")
    assert info["license"] in ("LGPL", "GPL") and info["features"]
    assert info["license"] == ("GPL" if "gpl" in info["features"] else "LGPL")
    assert os.path.exists(info["path"])


def _wait_loaded(m, secs=8.0):
    import time
    from tekvideo.engine import mpv_ctypes as mc
    end = time.monotonic() + secs
    while time.monotonic() < end:
        for eid, _p in m.events(timeout=0.1):
            if eid == mc.EV_FILE_LOADED:
                return True
    return False


def test_raw_wrapper_commands_properties_and_nodes(mpv_lib, media):
    from tekvideo.engine import mpv_ctypes as mc
    m = mc.Mpv(mpv_lib, {"vo": "null", "ao": "null", "config": "no", "ytdl": "no", "pause": "yes"})
    try:
        m.command("loadfile", str(media / "sample.mkv"))
        assert _wait_loaded(m), "libmpv did not load the sample"
        assert abs(m.get_double("duration") - 12.0) < 0.2
        chapters = m.get_node("chapter-list")
        assert [c["title"] for c in chapters] == ["Opening", "Middle", "Closing"]
        tracks = m.get_node("track-list")
        assert sorted(t["type"] for t in tracks).count("audio") == 2
        m.set("speed", 1.5)
        assert m.get_double("speed") == 1.5
        assert m.get_flag("pause") is True
        with pytest.raises(mc.MpvError):
            m.command("no-such-command")
    finally:
        m.close()
    assert not m.handle


@pytest.fixture
def mpvb(qapp, mpv_lib):
    from tekvideo.engine.mpv_backend import MpvBackend
    b = MpvBackend(headless=True, lib=mpv_lib)
    b.set_muted(True)
    yield b
    b.close()


def _open(qapp, b, path):
    loaded = []
    b.file_loaded.connect(loaded.append)
    b.load(str(path))
    assert pump(qapp, 8, until=lambda: loaded and b.duration > 0), "file did not load"
    b.pause()
    return loaded


def test_backend_tracks_chapters_and_cycling(qapp, mpvb, media):
    _open(qapp, mpvb, media / "sample.mkv")
    assert abs(mpvb.duration - 12.0) < 0.2
    assert pump(qapp, 3, until=lambda: len(mpvb.chapters()) == 3)
    assert [round(c.time) for c in mpvb.chapters()] == [0, 4, 8]
    audio = mpvb.tracks("audio")
    assert [t.lang for t in audio] == ["eng", "jpn"]
    subs = mpvb.tracks("sub")
    assert len(subs) == 2 and {t.codec for t in subs} >= {"ass"}
    first = mpvb.selected_track("audio")
    nxt = mpvb.cycle_track("audio")
    assert nxt is not None and nxt.id != first
    assert pump(qapp, 3, until=lambda: mpvb.selected_track("audio") == nxt.id)
    # subtitles cycle through "off"
    seen = set()
    for _ in range(3):
        t = mpvb.cycle_track("sub")
        pump(qapp, 0.3)
        seen.add(t.id if t else None)
    assert None in seen


def test_backend_seek_frame_step_speed_ab_screenshot(qapp, mpvb, media, tmp_path):
    _open(qapp, mpvb, media / "sample.mkv")
    mpvb.seek(5.0)
    assert pump(qapp, 8, until=lambda: abs(mpvb.position - 5.0) < 0.05)
    pump(qapp, 0.4)                                           # let the seek's picture land; a frame-step during the seek is dropped by mpv
    for _ in range(3):
        mpvb.frame_step(True)
        if pump(qapp, 3, until=lambda: mpvb.position > 5.03):
            break
    assert mpvb.position > 5.03
    after = mpvb.position
    mpvb.frame_step(False)
    assert pump(qapp, 8, until=lambda: mpvb.position < after - 0.03)
    mpvb.set_speed(9)
    assert mpvb.speed == 4.0
    mpvb.set_speed(0.5)
    assert mpvb.m.get_double("speed") == 0.5
    mpvb.set_ab_loop(2.0, 3.0)
    assert mpvb.m.get_string("ab-loop-a").startswith("2")
    mpvb.seek(2.0)
    mpvb.set_speed(2.0)
    mpvb.play()
    pump(qapp, 2.5)
    assert 1.9 <= mpvb.position <= 3.2                      # looped between A and B
    mpvb.set_ab_loop(None, None)
    assert mpvb.m.get_string("ab-loop-a") == "no"
    mpvb.pause()
    out = tmp_path / "shot.png"
    assert mpvb.screenshot(str(out))
    assert pump(qapp, 8, until=lambda: out.exists() and out.stat().st_size > 1000)
    from PySide6.QtGui import QImage
    assert QImage(str(out)).width() == 320
    assert pump(qapp, 8, until=lambda: mpvb.current_image() is not None)


def test_backend_external_subtitles_and_painted_preview(qapp, mpvb, media, tmp_path):
    srt = tmp_path / "extra.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:10,000\nHello Tribe\n", encoding="utf-8")
    _open(qapp, mpvb, media / "sample.mkv")
    assert mpvb.add_subtitle(str(srt))
    assert pump(qapp, 3, until=lambda: any(t.external for t in mpvb.tracks("sub")))
    ext = [t for t in mpvb.tracks("sub") if t.external][0]
    assert pump(qapp, 3, until=lambda: mpvb.selected_track("sub") == ext.id)
    mpvb.set_sub_delay(0.25)
    mpvb.set_sub_scale(1.4)
    assert mpvb.m.get_double("sub-delay") == pytest.approx(0.25) and mpvb.m.get_double("sub-scale") == pytest.approx(1.4, abs=1e-4)
    mpvb.seek(1.0)
    assert pump(qapp, 8, until=lambda: mpvb.current_image() is not None)
    img = mpvb.current_image()
    assert img.width() == 320 and img.height() == 180
    c = img.pixelColor(img.width() // 4, img.height() // 4)
    assert c.alpha() == 255                                  # painted frames are opaque (not see-through bgr0)


def test_backend_reports_end_of_file(qapp, mpvb, media):
    ends = []
    mpvb.ended.connect(ends.append)
    _open(qapp, mpvb, media / "sample.mp4")
    mpvb.seek(max(0.0, mpvb.duration - 0.4))
    mpvb.play()
    assert pump(qapp, 8, until=lambda: ends == ["eof"]), ends


def test_backend_reports_unplayable_file(qapp, mpvb, tmp_path):
    bad = tmp_path / "broken.mkv"
    bad.write_bytes(b"not a video at all" * 100)
    errors = []
    mpvb.error.connect(errors.append)
    mpvb.load(str(bad))
    assert pump(qapp, 8, until=lambda: errors), "no error for a broken file"
