"""Offscreen GUI: the glass window, 34 px title bar with the two-colour title, opening the test video, drawer,
Settings and About, Ember <-> Jungle, keys, drag-and-drop, resume history, screenshots. Rendered PNGs of the UI land
in docs/screenshots/ when TEKVIDEO_SHOTS_DIR is set (scripts/render_shots.py), else in the test's temp folder."""
from __future__ import annotations

import os

import pytest

from conftest import pump

pytest.importorskip("PySide6.QtWidgets")


def shots_dir(tmp_path):
    d = os.environ.get("TEKVIDEO_SHOTS_DIR") or str(tmp_path / "shots")
    os.makedirs(d, exist_ok=True)
    return d


def make_window(qapp, theme="ember", engine="auto"):
    from tekvideo.core.settings import Settings
    from tekvideo.gui import app as gui_app
    from tekvideo.gui.theme import Appearance, ThemeManager, set_manager
    from tekvideo.gui.theme.manager import manager
    from tekvideo.gui.window import PlayerWindow
    gui_app.make_app()
    set_manager(ThemeManager(Appearance(theme=theme), None))
    manager().apply(qapp)
    s = Settings.load()
    s.engine = engine
    s.screenshot_dir = os.path.join(os.environ["TEKVIDEO_DATA_DIR"], "shots")
    win = PlayerWindow(s, headless=True, interactive=False)
    win.open_url = lambda *_: None
    win.resize(1600, 900)
    win.show()
    pump(qapp, 0.3)
    return win


def open_and_wait(qapp, win, path):
    assert win.open_any(str(path))
    assert pump(qapp, 8, until=lambda: win.backend.duration > 0), "video did not load"
    pump(qapp, 3, until=lambda: win.backend.current_image() is not None)   # first picture before pausing
    win.backend.pause()
    pump(qapp, 0.2)


@pytest.mark.parametrize("theme", ["ember", "jungle"])
def test_title_bar_split_title_and_engine(qapp, theme):
    from tekvideo.gui.theme.manager import manager
    win = make_window(qapp, theme)
    try:
        assert win.titlebar.height() == round(34 * manager().base_px / 13)
        assert win.titlebar.title.parts() == ("Tek", "Video")
        html = win.titlebar.title.text().lower()
        if theme == "ember":
            assert "#d9a441" in html and "#e5573b" in html
        else:
            assert "#00ff7f" in html and "#ffffff" in html
        assert win.backend is not None and win.engine_label() in ("libmpv", "Qt Multimedia")
        assert win.windowFlags() & __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.FramelessWindowHint
    finally:
        win.close()


def test_open_play_drawer_settings_about_and_screenshots(qapp, media, tmp_path):
    out = shots_dir(tmp_path)
    win = make_window(qapp, "ember")
    try:
        open_and_wait(qapp, win, media / "sample.mkv")
        page = win.page
        assert page.title.text() == "sample.mkv"
        assert win.playlist.items == [str(media / "sample.mkv"), str(media / "sample.mp4")]   # natural folder list
        win.seek(5.0)
        assert pump(qapp, 4, until=lambda: abs(win.backend.position - 5.0) < 0.1)
        pump(qapp, 0.6)
        if win.backend.name == "mpv":
            assert [c.title for c in win.backend.chapters()] == ["Opening", "Middle", "Closing"]
            assert len(page.seek.chapters) == 3 and win.current_chapter_index() == 1
        win.seek(1.0)
        pump(qapp, 0.4)
        win.cycle_ab()
        win.seek(6.0)
        pump(qapp, 0.4)
        win.cycle_ab()
        assert win.ab.state == "active" and page.seek.a is not None and page.seek.b is not None
        win.seek(5.0)
        pump(qapp, 0.8)
        assert win.grab().save(os.path.join(out, "tekvideo-ember-player.png"))
        # drawer: chapters tab, then closed and reopened with P
        win.set_drawer_tab("chapters")
        pump(qapp, 0.3)
        if win.backend.name == "mpv":
            assert page.list.count() == 3 and "Middle" in page.list.item(1).text()
        assert win.grab().save(os.path.join(out, "tekvideo-ember-chapters.png"))
        win.toggle_drawer()
        pump(qapp, 0.2)
        assert not page.drawer.isVisible() and win.settings.drawer_open is False
        win.toggle_drawer()
        pump(qapp, 0.2)
        assert page.drawer.isVisible()
        win.set_drawer_tab("playlist")
        assert page.list.count() == 2 and page.list.item(0).text().startswith("▶")
        # PNG screenshot of the video frame (Ctrl+S)
        shot = win.screenshot()
        assert shot and os.path.isfile(shot) and shot.endswith(".png") and "sample 0-00-05" in os.path.basename(shot)
        from PySide6.QtGui import QImage
        assert QImage(shot).width() == 320
        assert win.toast is not None and os.path.basename(shot) in win.toast.body.text()
        # Settings and About
        win.open_settings("playback")
        pump(qapp, 0.4)
        assert win.settings_panel.isVisible()
        assert win.grab().save(os.path.join(out, "tekvideo-ember-settings.png"))
        win.open_settings("appearance")
        pump(qapp, 0.4)
        assert win.grab().save(os.path.join(out, "tekvideo-ember-appearance.png"))
        win.settings_panel.close_panel()
        win.navigate("about")
        pump(qapp, 0.3)
        about = win.pages["about"]
        assert about.title.parts() == ("Tek", "Video")
        assert win.engine_label().split()[0] in about.engine.text()
        about.toggle_notices()
        assert "libmpv" in about.notices.toPlainText() and "LGPL" in about.notices.toPlainText()
        assert win.grab().save(os.path.join(out, "tekvideo-ember-about.png"))
        opened = []
        win.open_url = opened.append
        about.gh.click()
        about.ov.click()
        assert opened == ["https://github.com/Napistu69/TekVideo", "https://overseer.ae"]
        win.navigate("player")
    finally:
        win.close()


def test_switch_ember_to_jungle_keeps_video_surface(qapp, media, tmp_path):
    out = shots_dir(tmp_path)
    win = make_window(qapp, "ember")
    try:
        open_and_wait(qapp, win, media / "sample.mkv")
        surface = win.surface
        from PySide6.QtGui import QGuiApplication
        real_ws = QGuiApplication.platformName() not in ("offscreen", "minimal")   # offscreen can't reparent native windows
        native_id = surface.win_id() if real_ws else None
        win.set_appearance(theme="jungle")
        pump(qapp, 3, until=lambda: win.page is not None and win.surface.parent() is win.page and win.surface.isVisible())
        from tekvideo.gui.theme.manager import manager
        assert manager().appearance.theme == "jungle" and manager().theme.action == "#00FF7F"
        assert win.surface is surface and surface.parent() is not None and surface.isVisible()
        if real_ws:
            assert surface.win_id() == native_id                 # libmpv's window survives the rebuild
        assert win.page.title.text() == "sample.mkv"
        assert "#00ff7f" in win.titlebar.title.text().lower()
        win.seek(5.0)
        pump(qapp, 0.8)
        assert win.grab().save(os.path.join(out, "tekvideo-jungle-player.png"))
        win.set_drawer_tab("chapters")
        win.open_settings("appearance")
        pump(qapp, 0.4)
        assert win.grab().save(os.path.join(out, "tekvideo-jungle-appearance.png"))
        win.settings_panel.close_panel()
        win.navigate("about")
        pump(qapp, 0.3)
        assert win.grab().save(os.path.join(out, "tekvideo-jungle-about.png"))
        win.set_appearance(theme="ember")
        pump(qapp, 0.5)
        assert manager().appearance.theme == "ember"
    finally:
        win.close()


def test_appearance_persists_to_disk(qapp, tmp_path):
    from tekvideo.gui.theme.manager import install, manager
    from tekvideo.gui.theme.palette import Appearance
    install(tmp_path)
    manager().appearance.theme = "jungle"
    manager().save()
    assert Appearance.load(tmp_path / "appearance.json").theme == "jungle"
    install(tmp_path)
    assert manager().appearance.theme == "jungle"


def test_keyboard_shortcuts_drive_the_player(qapp, media):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    win = make_window(qapp, "ember")
    try:
        open_and_wait(qapp, win, media / "sample.mkv")
        win.activateWindow()
        win.setFocus()
        pump(qapp, 0.2)
        b = win.backend
        win.seek(6.0)
        assert pump(qapp, 4, until=lambda: abs(b.position - 6.0) < 0.1)
        keys = []

        def key(k, mod=Qt.NoModifier):
            QTest.keyClick(win, k, mod)
            pump(qapp, 0.25)
            keys.append(k)
        key(Qt.Key_Right)
        assert pump(qapp, 3, until=lambda: abs(b.position - 11.0) < 0.3), b.position
        key(Qt.Key_Left)
        key(Qt.Key_Left)
        assert pump(qapp, 3, until=lambda: abs(b.position - 1.0) < 0.3), b.position
        key(Qt.Key_BracketRight)
        assert b.speed == 1.25
        key(Qt.Key_Backspace)
        assert b.speed == 1.0
        vol = win.settings.volume
        key(Qt.Key_M)
        assert win.settings.muted is True
        key(Qt.Key_M)
        key(Qt.Key_Down)
        assert win.settings.volume == vol - 5
        key(Qt.Key_L)
        assert win.ab.state == "a"
        key(Qt.Key_L)
        key(Qt.Key_L)
        assert win.ab.state in ("off", "a")                 # third press clears (or 2nd ignored if no movement)
        open_p = win.settings.drawer_open
        key(Qt.Key_P)
        assert win.settings.drawer_open is (not open_p)
        key(Qt.Key_P)
        if b.name == "mpv":
            win.seek(5.0)
            pump(qapp, 0.5)
            key(Qt.Key_PageDown)
            assert pump(qapp, 3, until=lambda: abs(b.position - 8.0) < 0.2), b.position
            key(Qt.Key_PageUp)
            assert pump(qapp, 3, until=lambda: abs(b.position - 4.0) < 0.2), b.position
            before = b.selected_track("audio")
            key(Qt.Key_A)
            pump(qapp, 0.3)
            assert b.selected_track("audio") != before
            delay = b.sub_delay
            key(Qt.Key_X)
            assert abs(b.sub_delay - (delay + 0.1)) < 1e-6
            key(Qt.Key_Z)
            vis = b.sub_visible
            key(Qt.Key_V)
            assert b.sub_visible is (not vis)
        key(Qt.Key_F)
        assert win.is_fullscreen() and not win.titlebar.isVisible() and not win.sidebar.isVisible()
        win._hide_chrome()
        assert not win.page.bar.isVisible()
        win.poke_chrome()
        assert win.page.bar.isVisible()
        key(Qt.Key_Escape)
        assert not win.is_fullscreen() and win.sidebar.isVisible()
        key(Qt.Key_Space)
        assert pump(qapp, 2, until=lambda: not b.paused)
    finally:
        win.close()


def test_drop_folder_subtitle_and_resume_history(qapp, media):
    srt = media / "sample.en.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:11,000\nAuto-found subtitle\n", encoding="utf-8")
    win = make_window(qapp, "ember")
    try:
        assert win.handle_drop([str(media)])
        assert pump(qapp, 8, until=lambda: win.backend.duration > 0)
        assert win.current_path == str(media / "sample.mkv") and len(win.playlist.items) == 2
        pump(qapp, 0.4)
        assert any(t.external for t in win.backend.tracks("sub")), "matching sample.en.srt was not auto-loaded"
        extra = media / "manual.vtt"
        extra.write_text("WEBVTT\n\n00:00.000 --> 00:05.000\nDropped\n", encoding="utf-8")
        assert win.handle_drop([str(extra)])
        pump(qapp, 0.4)
        assert sum(1 for t in win.backend.tracks("sub") if t.external) >= 2
        win.backend.pause()
        win.seek(4.0)
        assert pump(qapp, 4, until=lambda: abs(win.backend.position - 4.0) < 0.1)
        win.backend.set_speed(1.5)
        win.save_resume()
        e = win.history.get(str(media / "sample.mkv"))
        assert e is not None and abs(e.position - 4.0) < 0.2 and e.speed == 1.5
        win.next_file()
        assert pump(qapp, 8, until=lambda: win.current_path.endswith("sample.mp4") and win.backend.duration > 0)
        win.prev_file()
        assert pump(qapp, 8, until=lambda: win.current_path.endswith("sample.mkv") and win.backend.duration > 0)
        assert pump(qapp, 4, until=lambda: abs(win.backend.position - 4.0) < 0.4), win.backend.position  # resumed
        assert win.backend.speed == 1.5
        win.clear_history()
        assert win.history.count() == 0
    finally:
        win.close()


def test_qt_engine_in_the_window(qapp, media, tmp_path):
    out = shots_dir(tmp_path)
    win = make_window(qapp, "ember", engine="qt")
    try:
        assert win.backend.name == "qt"
        open_and_wait(qapp, win, media / "sample.mp4")
        assert pump(qapp, 4, until=lambda: win.backend.current_image() is not None)
        win.navigate("about")
        pump(qapp, 0.3)
        assert "Qt Multimedia" in win.pages["about"].engine.text()
        assert win.grab().save(os.path.join(out, "tekvideo-ember-about-qt-engine.png"))
        win.navigate("player")
        win.set_engine("auto")
        pump(qapp, 1.0)
        assert win.settings.engine == "auto" and win.current_path.endswith("sample.mp4")
    finally:
        win.close()


def test_smoke_screenshot_cli(tmp_path, media):
    import subprocess
    import sys
    out = tmp_path / "smoke.png"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, "-m", "tekvideo", "--smoke-screenshot", str(out), "--theme", "jungle",
                        "--video", str(media / "sample.mkv"), "--size", "1280x720"], capture_output=True, text=True,
                       env=env, timeout=180)
    assert p.returncode == 0, p.stdout + p.stderr
    from PySide6.QtGui import QImage
    img = QImage(str(out))
    assert (img.width(), img.height()) == (1280, 720)
