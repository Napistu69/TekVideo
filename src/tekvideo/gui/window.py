"""TekVideo's main window: the glass shell wired to the playback engine, playlist, resume history and settings.

All app state lives here, never only in widgets, because a look change rebuilds every widget. The video surface
is the one exception: it is kept alive across rebuilds so libmpv never loses its window."""
from __future__ import annotations

import json

import os
import sys
import time
import webbrowser

from PySide6.QtCore import QEvent, QTimer, QUrl, Qt
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QMenu, QWidget

from .. import APP_NAME, APP_VERSION, URL_GITHUB, URL_OVERSEER
from ..core import paths
from ..core.abloop import ABLoop
from ..core.history import History, should_resume
from ..core.playlist import MEDIA_EXTS, Playlist, is_media, natural_key
from ..core.settings import Settings
from ..core.subtitles import SUB_EXTS, find_external_subs, is_subtitle
from ..core.timefmt import fmt_time
from ..engine import select
from . import settings_pages
from .about import AboutPage
from .player_page import PlayerPage
from .surface import VideoSurface
from .theme.manager import manager
from .theme.settings_kit import PreviewText
from .theme.shell import SETTINGS, GlassShell, NavItem
from .theme.widgets import label

TITLE_ROLES = {"jungle": ("action", "text")}      # theme key -> ("Tek" role, "Video" role)
DEFAULT_TITLE_ROLES = ("action", "danger")        # Ember: gold #D9A441 "Tek" + ember #E5573B "Video"
SPEEDS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0)
VIDEO_FILTER = ("Videos (" + " ".join(f"*{e}" for e in sorted(MEDIA_EXTS)) + ");;All files (*)")
SUB_FILTER = "Subtitles (" + " ".join(f"*{e}" for e in sorted(SUB_EXTS)) + ");;All files (*)"
CHROME_HIDE_MS = 2500


def resource_base() -> str:
    return getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))


def asset_path(*parts: str) -> str:
    return os.path.join(resource_base(), "assets", *parts)


class PlayerWindow(GlassShell):
    URL_GITHUB = URL_GITHUB
    URL_OVERSEER = URL_OVERSEER

    def __init__(self, settings: Settings | None = None, history: History | None = None,
                 headless: bool | None = None, interactive: bool = True):
        icon = asset_path("tekvideo.png")
        super().__init__(APP_NAME, APP_VERSION, glyph="film", start_page="player", defer_build=True,
                         logo_path=icon if os.path.isfile(icon) else None, split_prefix="Tek")
        self.settings = settings or Settings.load()
        self.history = history or History(paths.history_path())
        self.headless = headless
        self.interactive = interactive
        self.open_url = webbrowser.open          # only runs when a link button is clicked
        self.backend = None
        self.engine_notes: list[str] = []
        self._mpv_info: dict | None = None
        self.playlist: Playlist | None = None
        self.current_path = ""
        self.ab = ABLoop()
        self.drawer_tab = "playlist"
        self.show_notices = False
        self._fs = False
        self._was_max = False
        self._chrome = True
        self._chapter_idx = -1
        self.last_screenshot = ""
        self.surface = VideoSurface()
        self.surface.image_source = lambda: self.backend.current_image() if self.backend is not None else None
        self.surface.double_clicked.connect(self.toggle_fullscreen)
        self.surface.wheel_steps.connect(lambda n: self.set_volume(self.settings.volume + 5 * n))
        self.surface.mouse_moved.connect(self.poke_chrome)
        self.surface.files_hint_clicked.connect(self.open_file_dialog)
        self.overlays_changed.connect(self._sync_overlays)
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.setInterval(CHROME_HIDE_MS)
        self.hide_timer.timeout.connect(self._hide_chrome)
        self.save_timer = QTimer(self)
        self.save_timer.setInterval(5000)
        self.save_timer.timeout.connect(self.save_resume)
        self.save_timer.start()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.hide_toast)
        self.setAcceptDrops(True)
        self._shortcuts()
        self.build()

    # ---- shell hooks ------------------------------------------------------------------------------------
    def nav_items(self):
        return [NavItem("player", "film", "Player", lambda: PlayerPage(self)),
                NavItem(SETTINGS, "settings", "Settings", None, bottom=True),
                NavItem("about", "info", "About", lambda: AboutPage(self), bottom=True)]

    def settings_sections(self):
        return settings_pages.sections(self)

    def sidebar_footer(self):
        return label(f"v{APP_VERSION} · offline", "faint")

    def preview_text(self):
        return PreviewText("Grove gathering.mkv", "Chapters · ASS subtitles · D3D11", "1.00×", "Play")

    def title_roles(self) -> tuple[str, str]:
        return TITLE_ROLES.get(manager().appearance.theme, DEFAULT_TITLE_ROLES)

    def on_built(self):
        tb = getattr(self, "titlebar", None)
        if tb is not None and hasattr(getattr(tb, "title", None), "first_role"):
            tb.title.first_role, tb.title.second_role = self.title_roles()
            tb.title._refresh()
        if self._fs:
            self._apply_fullscreen_chrome()
        self.refresh_pages()

    def _teardown(self):
        """Like GlassShell._teardown, but the video surface survives (libmpv keeps drawing into its window)."""
        self.surface.setParent(self)
        self.surface.hide()
        for ch in self.children():
            if isinstance(ch, QWidget) and ch is not self.surface:
                ch.setParent(None)
                ch.deleteLater()
        lay = self.layout()
        if lay is not None:
            QWidget().setLayout(lay)

    @property
    def page(self) -> PlayerPage | None:
        return self.pages.get("player")

    def refresh_pages(self):
        for key in ("player", "about"):
            p = self.pages.get(key)
            if p is not None and hasattr(p, "refresh"):
                p.refresh()

    # ---- engine -------------------------------------------------------------------------------------------
    def ensure_backend(self):
        if self.backend is not None:
            return self.backend
        hl = select.headless_platform() if self.headless is None else self.headless
        wid = None if hl else self.surface.win_id()
        self.backend, self.engine_notes = select.create(self.settings.engine, self, wid=wid,
                                                        hwdec=self.settings.hwdec, headless=hl)
        b = self.backend
        b.position_changed.connect(self._on_position)
        b.duration_changed.connect(lambda _d: self.page and self.page.refresh_time())
        b.pause_changed.connect(lambda _p: self.page and self.page.refresh_transport())
        b.chapters_changed.connect(self._on_chapters)
        b.file_loaded.connect(self._on_loaded)
        b.ended.connect(self._on_ended)
        b.error.connect(lambda msg: self.notify("Can't play this file", msg, 6000))
        b.frame_ready.connect(self.surface.update)
        b.sub_text_changed.connect(lambda t: self.surface.set_sub_text(t, self.backend.sub_scale))
        b.set_volume(self.settings.volume)
        b.set_muted(self.settings.muted)
        b.set_sub_scale(self.settings.sub_scale)
        for note in self.engine_notes:
            self.notify("Playback engine", note, 6000)
        self.refresh_pages()
        return b

    def engine_label(self) -> str:
        if self.backend is not None:
            return self.backend.label
        kind = select.resolve(self.settings.engine)
        return {"mpv": "libmpv", "qt": "Qt Multimedia"}.get(kind, "No engine")

    def set_engine(self, pref: str):
        if pref == self.settings.engine:
            return
        self.update_setting(engine=pref)
        path, pos = self.current_path, (self.backend.position if self.backend else 0.0)
        self.save_resume()
        if self.backend is not None:
            self.backend.close()
            self.backend.deleteLater()
            self.backend = None
        self._mpv_info = None
        self.surface.use_native(False)
        self.ensure_backend()
        if path:
            self.play_path(path, start=pos)
        self.notify("Playback engine", f"Now using {self.engine_label()}.")

    def set_hwdec(self, on: bool):
        self.update_setting(hwdec=on)
        if self.backend is not None:
            self.backend.set_hwdec(on)

    def set_sub_scale(self, scale: float):
        self.update_setting(sub_scale=scale)
        if self.backend is not None:
            self.backend.set_sub_scale(scale)

    # ---- engine events -------------------------------------------------------------------------------------
    def _on_position(self, pos: float):
        page = self.page
        if page is None:
            return
        page.refresh_time()
        if self.ab.state == "a":
            page.seek.set_loop(self.ab.a, None)
        idx = self.current_chapter_index()
        if idx != self._chapter_idx:
            self._chapter_idx = idx
            if self.drawer_tab == "chapters":
                page.refresh_drawer()

    def _on_chapters(self):
        if self.page is not None:
            self.page.refresh_transport()
            self.page.refresh_drawer()

    def _on_loaded(self, _path: str):
        if self.page is not None:
            self.page.refresh()

    def _on_ended(self, reason: str):
        if reason == "eof" and self.current_path and self.backend is not None:
            self.history.save(self.current_path, self.backend.duration, self.backend.duration,
                              self.backend.selected_track("audio"), self.backend.selected_track("sub"),
                              self.backend.speed)
        nxt = self.playlist.next_index(auto=True) if self.playlist else None
        if reason == "eof" and nxt is not None:
            QTimer.singleShot(0, lambda: self.play_index(nxt))
        elif self.page is not None:
            self.page.refresh_transport()

    # ---- opening -------------------------------------------------------------------------------------------
    def open_any(self, path: str) -> bool:
        if os.path.isdir(path):
            return self.open_folder(path)
        if is_subtitle(path):
            return self.add_subtitle(path)
        if os.path.isfile(path):
            return self.open_file(path)
        return False

    def open_from_other_instance(self, targets: list[str]) -> None:
        """A second launch handed its files over: play them here and come to the front."""
        from .single_instance import bring_to_front
        targets = [t for t in targets if os.path.exists(t)]
        if targets:
            if self._settings_open:
                self.settings_panel.close_panel()
            if self.current_page != "player":
                self.navigate("player")
            self.handle_drop(targets) if len(targets) > 1 else self.open_any(targets[0])
        bring_to_front(self)
        marker = os.environ.get("TEKVIDEO_TEST_MARKER")     # tests only: records what was handed over
        if marker:
            try:
                with open(marker, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(targets) + "\n")
            except OSError:
                pass

    def open_file(self, path: str) -> bool:
        self.playlist = Playlist.for_file(path, shuffle=self.settings.shuffle, repeat=self.settings.repeat,
                                          seed=int(time.time()))
        return self.play_path(os.path.abspath(path))

    def open_files(self, files: list[str]) -> bool:
        files = sorted((os.path.abspath(f) for f in files), key=natural_key)
        self.playlist = Playlist(items=files, index=0, shuffle=False, repeat=self.settings.repeat)
        self.playlist.set_shuffle(self.settings.shuffle, int(time.time()))
        return self.play_path(files[0])

    def open_folder(self, folder: str) -> bool:
        pl = Playlist.for_folder(folder, shuffle=self.settings.shuffle, repeat=self.settings.repeat,
                                 seed=int(time.time()))
        if not pl.items:
            self.notify("Nothing to play", "That folder has no video or audio files.")
            return False
        self.playlist = pl
        self.update_setting(last_dir=os.path.abspath(folder))
        return self.play_path(pl.current)

    def play_index(self, index: int) -> bool:
        if self.playlist is None:
            return False
        path = self.playlist.go(index)
        return self.play_path(path) if path else False

    def play_path(self, path: str, start: float | None = None) -> bool:
        if not path or not os.path.isfile(path):
            self.notify("File not found", path or "")
            return False
        self.save_resume()
        b = self.ensure_backend()
        aid = sid = ""
        resumed = 0.0
        entry = self.history.get(path)
        if start is None:
            start = 0.0
            if entry is not None and self.settings.auto_resume and should_resume(
                    entry.position, entry.duration, self.settings.resume_min_pct, self.settings.resume_max_pct):
                start = resumed = entry.position
        if entry is not None:
            aid, sid = entry.aid, entry.sid
            b.set_speed(entry.speed or 1.0)
        else:
            b.set_speed(1.0)
        self.ab = ABLoop()
        b.set_sub_delay(self.settings.sub_delay)
        b.load(path, start=start, aid=aid, sid=sid, subs=find_external_subs(path))
        self.current_path = path
        self._chapter_idx = -1
        self.surface.has_media = True
        self.surface.sub_text = ""
        self.surface.use_native(b.embeds_native_window)
        self.surface.update()
        self.settings.last_dir = os.path.dirname(path)
        self._save_settings()
        self.setWindowTitle(f"{os.path.basename(path)} - {APP_NAME}")
        if resumed:
            self.osd(f"Resumed at {fmt_time(resumed)}")
        if self.page is not None:
            self.page.refresh()
        return True

    def open_file_dialog(self):
        if not self.interactive:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open video", self.settings.last_dir or os.path.expanduser("~"),
                                              VIDEO_FILTER)
        if path:
            self.open_file(path)

    def open_folder_dialog(self):
        if not self.interactive:
            return
        folder = QFileDialog.getExistingDirectory(self, "Open folder", self.settings.last_dir or os.path.expanduser("~"))
        if folder:
            self.open_folder(folder)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths_ = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.handle_drop(paths_)

    def handle_drop(self, paths_: list[str]) -> bool:
        subs = [p for p in paths_ if is_subtitle(p)]
        media = [p for p in paths_ if os.path.isfile(p) and is_media(p)]
        dirs = [p for p in paths_ if os.path.isdir(p)]
        ok = False
        if dirs:
            ok = self.open_folder(dirs[0])
        elif len(media) > 1:
            ok = self.open_files(media)
        elif media:
            ok = self.open_file(media[0])
        elif paths_ and not subs and os.path.isfile(paths_[0]):
            ok = self.open_file(paths_[0])        # unknown extension: let the engine try
        for s in subs:
            ok = self.add_subtitle(s) or ok
        return ok

    # ---- transport -----------------------------------------------------------------------------------------
    def has_media(self) -> bool:
        return bool(self.current_path) and self.backend is not None

    def toggle_play(self):
        if not self.has_media():
            self.open_file_dialog()
            return
        self.backend.toggle_pause()

    def stop(self):
        if not self.has_media():
            return
        self.save_resume()
        self.backend.stop()
        self.current_path = ""
        self.ab = ABLoop()
        self.surface.has_media = False
        self.surface.sub_text = ""
        self.surface.use_native(False)
        self.surface.update()
        self.setWindowTitle(APP_NAME)
        self.refresh_pages()

    def seek(self, t: float):
        if self.has_media():
            self.backend.seek(t)

    def seek_rel(self, d: float):
        if self.has_media():
            self.backend.seek_relative(d)

    def frame_step(self, forward: bool = True):
        if self.has_media():
            self.backend.frame_step(forward)

    def next_file(self, auto: bool = False):
        if self.playlist is None:
            return
        idx = self.playlist.next_index(auto=auto)
        if idx is not None:
            self.play_index(idx)
        else:
            self.osd("End of the playlist")

    def prev_file(self):
        if self.playlist is None:
            return
        if self.has_media() and self.backend.position > 3.0:
            self.seek(0.0)
            return
        idx = self.playlist.prev_index()
        if idx is not None:
            self.play_index(idx)

    def current_chapter_index(self) -> int:
        if not self.has_media():
            return -1
        cur = -1
        for c in self.backend.chapters():
            if c.time <= self.backend.position + 0.05:
                cur = c.index
        return cur

    def go_chapter(self, index: int):
        chs = self.backend.chapters() if self.has_media() else []
        if 0 <= index < len(chs):
            self.seek(chs[index].time)
            self.osd(f"Chapter {index + 1}: {chs[index].label()}")

    def chapter_step(self, delta: int):
        chs = self.backend.chapters() if self.has_media() else []
        if not chs:
            self.seek_rel(60.0 * delta)
            return
        cur = self.current_chapter_index()
        target = cur + delta
        if delta < 0 and cur >= 0 and self.backend.position - chs[cur].time > 2.0:
            target = cur
        self.go_chapter(max(0, min(len(chs) - 1, target)))

    def change_speed(self, direction: int):
        if not self.has_media():
            return
        cur = self.backend.speed
        if direction > 0:
            nxt = next((s for s in SPEEDS if s > cur + 1e-6), SPEEDS[-1])
        else:
            nxt = next((s for s in reversed(SPEEDS) if s < cur - 1e-6), SPEEDS[0])
        self.backend.set_speed(nxt)
        self.osd(f"Speed {nxt:.2f}×")
        self.page and self.page.refresh_transport()

    def reset_speed(self):
        if self.has_media():
            self.backend.set_speed(1.0)
            self.osd("Speed 1.00×")
            self.page and self.page.refresh_transport()

    def set_volume(self, v: int):
        v = max(0, min(100, int(v)))
        self.settings.volume = v
        if self.backend is not None:
            self.backend.set_volume(v)
        if self.page is not None and self.page.vol.value() != v:
            self.page.vol.blockSignals(True)
            self.page.vol.setValue(v)
            self.page.vol.blockSignals(False)
        self._save_settings()

    def toggle_mute(self):
        self.settings.muted = not self.settings.muted
        if self.backend is not None:
            self.backend.set_muted(self.settings.muted)
        self.osd("Muted" if self.settings.muted else "Sound on")
        self._save_settings()
        self.page and self.page.refresh_transport()

    def cycle_ab(self):
        if not self.has_media():
            return
        self.ab = self.ab.cycle(self.backend.position)
        if self.ab.state == "active":
            self.backend.set_ab_loop(self.ab.a, self.ab.b)
        else:
            self.backend.set_ab_loop(None, None)
        self.osd(self.ab.label())
        self.page and self.page.refresh_transport()

    # ---- tracks & subtitles --------------------------------------------------------------------------------
    def cycle_audio(self):
        if not self.has_media():
            return
        t = self.backend.cycle_track("audio")
        self.osd(f"Audio: {t.label()}" if t else "No other audio track")

    def cycle_sub(self):
        if not self.has_media():
            return
        if not self.backend.tracks("sub"):
            self.osd("No subtitles")
            return
        t = self.backend.cycle_track("sub")
        self.osd(f"Subtitles: {t.label()}" if t else "Subtitles: off")

    def toggle_subs(self):
        if not self.has_media():
            return
        self.backend.set_sub_visible(not self.backend.sub_visible)
        self.osd("Subtitles shown" if self.backend.sub_visible else "Subtitles hidden")

    def sub_delay(self, delta: float):
        if not self.has_media():
            return
        self.backend.set_sub_delay(self.backend.sub_delay + delta)
        self.osd(f"Subtitle delay {self.backend.sub_delay:+.1f} s")

    def add_subtitle(self, path: str) -> bool:
        if not self.has_media():
            self.notify("Open a video first", "Then drop the subtitle file on the player.")
            return False
        ok = self.backend.add_subtitle(path, select=True)
        self.osd(f"Subtitles: {os.path.basename(path)}" if ok else "That subtitle file could not be read")
        return ok

    def load_sub_dialog(self):
        if not self.interactive or not self.has_media():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Load subtitles", os.path.dirname(self.current_path), SUB_FILTER)
        if path:
            self.add_subtitle(path)

    def build_audio_menu(self) -> QMenu:
        m = QMenu(self)
        tracks = self.backend.tracks("audio") if self.has_media() else []
        if not tracks:
            m.addAction("No audio tracks").setEnabled(False)
        for t in tracks:
            a = QAction(t.label(), m, checkable=True, checked=t.selected)
            a.triggered.connect(lambda _=False, tid=t.id: self.backend.set_track("audio", tid))
            m.addAction(a)
        return m

    def build_subtitle_menu(self) -> QMenu:
        m = QMenu(self)
        tracks = self.backend.tracks("sub") if self.has_media() else []
        off = QAction("Off", m, checkable=True, checked=not any(t.selected for t in tracks))
        off.triggered.connect(lambda _=False: self.backend and self.backend.set_track("sub", None))
        m.addAction(off)
        for t in tracks:
            a = QAction(t.label(), m, checkable=True, checked=t.selected)
            a.triggered.connect(lambda _=False, tid=t.id: self.backend.set_track("sub", tid))
            m.addAction(a)
        m.addSeparator()
        m.addAction("Load subtitle file…", self.load_sub_dialog)
        m.addAction("Delay −0.1 s (Z)", lambda: self.sub_delay(-0.1))
        m.addAction("Delay +0.1 s (X)", lambda: self.sub_delay(0.1))
        m.addAction("Bigger", lambda: self.set_sub_scale(min(4.0, self.settings.sub_scale + 0.1)))
        m.addAction("Smaller", lambda: self.set_sub_scale(max(0.3, self.settings.sub_scale - 0.1)))
        return m

    def audio_menu(self):
        if self.interactive:
            self.build_audio_menu().exec(QCursor.pos())

    def subtitle_menu(self):
        if self.interactive:
            self.build_subtitle_menu().exec(QCursor.pos())

    # ---- screenshots ---------------------------------------------------------------------------------------
    def screenshot_dir(self) -> str:
        return self.settings.screenshot_dir or str(paths.default_screenshot_dir())

    def screenshot(self) -> str:
        if not self.has_media():
            self.notify("Nothing to capture", "Open a video first.")
            return ""
        folder = self.screenshot_dir()
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(self.current_path))[0]
        t = fmt_time(self.backend.position, True).replace(":", "-")
        ms = int((self.backend.position % 1) * 1000)
        name = f"{stem} {t}.{ms:03d}.png"
        out = os.path.join(folder, name)
        n = 2
        while os.path.exists(out):
            out = os.path.join(folder, f"{stem} {t}.{ms:03d} ({n}).png")
            n += 1
        if self.backend.screenshot(out) and os.path.isfile(out):
            self.last_screenshot = out
            self.notify("Screenshot saved", os.path.basename(out), 2500)
            self.osd(f"Saved {os.path.basename(out)}")
            return out
        self.notify("Screenshot failed", "The current frame could not be saved.")
        return ""

    def choose_screenshot_dir(self):
        if not self.interactive:
            return
        d = QFileDialog.getExistingDirectory(self, "Screenshot folder", self.screenshot_dir())
        if d:
            self.update_setting(screenshot_dir=d)
            lb = getattr(self, "w_shot_dir", None)
            if lb is not None:
                lb.setText(d)

    def open_screenshot_dir(self):
        os.makedirs(self.screenshot_dir(), exist_ok=True)
        if self.interactive:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.screenshot_dir()))

    # ---- drawer ----------------------------------------------------------------------------------------------
    def toggle_drawer(self):
        self.update_setting(drawer_open=not self.settings.drawer_open)
        self.page and self.page.refresh_drawer()

    def set_drawer_tab(self, tab: str):
        self.drawer_tab = tab
        self.page and self.page.refresh_drawer()

    def toggle_shuffle(self):
        self.update_setting(shuffle=not self.settings.shuffle)
        if self.playlist:
            self.playlist.set_shuffle(self.settings.shuffle, int(time.time()))
        self.osd("Shuffle on" if self.settings.shuffle else "Shuffle off")
        self.page and self.page.refresh_drawer()

    def cycle_repeat(self):
        order = ("off", "all", "one")
        nxt = order[(order.index(self.settings.repeat) + 1) % 3]
        self.update_setting(repeat=nxt)
        if self.playlist:
            self.playlist.repeat = nxt
        self.osd({"off": "Repeat off", "all": "Repeat all", "one": "Repeat this file"}[nxt])
        self.page and self.page.refresh_drawer()

    # ---- full screen -----------------------------------------------------------------------------------------
    def _sync_overlays(self):
        """Keep the libmpv window (a native window, always on top of Qt widgets) from covering our overlays."""
        self.surface.set_covered(self._settings_open or self.message is not None)
        toast = self.toast
        self.surface.set_cutouts([toast.geometry()] if toast is not None and toast.isVisible() else [])

    def on_escape(self):
        """Esc: close the top overlay first, leave full screen only when nothing is open. (A window-wide shortcut
        runs before any widget sees the key, so the overlays can't rely on their own keyPressEvent.)"""
        if not self.close_overlay():
            self.exit_fullscreen()

    def is_fullscreen(self) -> bool:
        return self._fs

    def toggle_fullscreen(self):
        if self._fs:
            self.exit_fullscreen()
        else:
            self._fs = True
            self._was_max = self.isMaximized()
            self.showFullScreen()
            self._apply_fullscreen_chrome()
            self.hide_timer.start()

    def exit_fullscreen(self):
        if not self._fs:
            return
        self._fs = False
        self.hide_timer.stop()
        self.surface.unsetCursor()
        self.showMaximized() if self._was_max else self.showNormal()
        self._apply_fullscreen_chrome()

    def _apply_fullscreen_chrome(self):
        fs = self._fs
        native = manager().appearance.native_frame
        if getattr(self, "titlebar", None) is not None:
            self.titlebar.setVisible(not fs and not native)
        if getattr(self, "sidebar", None) is not None:
            self.sidebar.setVisible(not fs)
        if self.page is not None:
            self.page.layout().setContentsMargins(*([0] * 4 if fs else [self.page.layout().spacing()] * 4))
            self.page.set_chrome_visible(True)
            self.page.refresh_drawer()
        self._chrome = True

    def poke_chrome(self):
        if not self._fs:
            return
        if not self._chrome and self.page is not None:
            self.page.set_chrome_visible(True)
            self._chrome = True
        self.surface.unsetCursor()
        self.hide_timer.start()

    def _hide_chrome(self):
        if self._fs and self.page is not None:
            self.page.set_chrome_visible(False)
            self._chrome = False
            self.surface.setCursor(Qt.BlankCursor)

    def eventFilter(self, obj, ev) -> bool:
        if self._fs and ev.type() == QEvent.MouseMove:
            self.poke_chrome()
        return super().eventFilter(obj, ev)

    # ---- keys ------------------------------------------------------------------------------------------------
    def _shortcuts(self):
        def sc(keys, fn):
            for k in (keys if isinstance(keys, (list, tuple)) else [keys]):
                s = QShortcut(QKeySequence(k), self)
                s.setContext(Qt.WindowShortcut)
                s.activated.connect(fn)
        sc("Space", self.toggle_play)
        sc(["F", "F11"], self.toggle_fullscreen)
        sc("Escape", self.on_escape)
        sc("Ctrl+O", self.open_file_dialog)
        sc("Ctrl+Shift+O", self.open_folder_dialog)
        sc("PgUp", lambda: self.chapter_step(-1))
        sc("PgDown", lambda: self.chapter_step(1))
        sc("Left", lambda: self.seek_rel(-5))
        sc("Right", lambda: self.seek_rel(5))
        sc("Shift+Left", lambda: self.seek_rel(-30))
        sc("Shift+Right", lambda: self.seek_rel(30))
        sc(".", lambda: self.frame_step(True))
        sc(",", lambda: self.frame_step(False))
        sc("[", lambda: self.change_speed(-1))
        sc("]", lambda: self.change_speed(1))
        sc("Backspace", self.reset_speed)
        sc("Up", lambda: self.set_volume(self.settings.volume + 5))
        sc("Down", lambda: self.set_volume(self.settings.volume - 5))
        sc("M", self.toggle_mute)
        sc("L", self.cycle_ab)
        sc("A", self.cycle_audio)
        sc("S", self.cycle_sub)
        sc("V", self.toggle_subs)
        sc("Z", lambda: self.sub_delay(-0.1))
        sc("X", lambda: self.sub_delay(0.1))
        sc("P", self.toggle_drawer)
        sc("Ctrl+S", self.screenshot)
        sc("N", lambda: self.next_file(auto=False))
        sc("B", self.prev_file)

    # ---- messages ----------------------------------------------------------------------------------------------
    def osd(self, text: str):
        """Short note over the video (libmpv's own on-screen text when it draws the picture)."""
        b = self.backend
        if b is not None and getattr(b, "embeds_native_window", False) and hasattr(b, "show_text"):
            b.show_text(text)
        self.surface.setToolTip("")
        self.last_osd = text

    def notify(self, title: str, body: str, auto_hide_ms: int = 0):
        self.show_toast(title, body)
        if auto_hide_ms:
            self.toast_timer.start(auto_hide_ms)

    # ---- settings / history / about -------------------------------------------------------------------------------
    def _save_settings(self):
        try:
            self.settings.save()
        except OSError:
            pass

    def update_setting(self, **changes):
        for k, v in changes.items():
            setattr(self.settings, k, v)
        self._save_settings()

    def history_text(self) -> str:
        n = self.history.count()
        return f"{n} file{'s' if n != 1 else ''} remembered, stored only here: {self.history.path}"

    def clear_history(self):
        self.history.clear()
        lb = getattr(self, "w_history", None)
        if lb is not None:
            try:
                lb.setText(self.history_text())
            except RuntimeError:
                pass
        self.notify("History cleared", "TekVideo forgot every saved position.", 2500)

    def save_resume(self):
        b = self.backend
        if not self.current_path or b is None or b.duration <= 0:
            return
        try:
            self.history.save(self.current_path, b.position, b.duration, b.selected_track("audio"),
                              b.selected_track("sub"), b.speed)
        except Exception:  # noqa: BLE001  (never let a history write stop playback)
            pass

    def mpv_info(self) -> dict:
        if self._mpv_info is None:
            from ..engine import mpv_ctypes
            try:
                self._mpv_info = mpv_ctypes.build_info()
            except Exception as exc:  # noqa: BLE001
                self._mpv_info = {"available": False, "error": str(exc)}
        return self._mpv_info

    def about_info(self) -> dict:
        b = self.backend
        kind = b.name if b is not None else select.resolve(self.settings.engine)
        if kind == "mpv":
            mi = self.mpv_info()
            ver = (b.version() if b is not None else "") or mi.get("version", "")
            engine = f"libmpv · {ver}"
            lic = mi.get("license", "?")
            detail = [f"{lic} build" + (" (from this system, not shipped by TekVideo)" if lic == "GPL" else ""),
                      f"FFmpeg {mi.get('ffmpeg_version', '?')}", f"Library: {mi.get('path', '?')}"]
            if b is not None and not b.embeds_native_window:
                detail.append("Picture mode: painted frames (no shared native window on this platform)")
            hw = b.hwdec_current() if (b is not None and self.current_path) else ""
            detail.append(f"Hardware decoding: {hw.upper() if hw else ('on when the file allows' if self.settings.hwdec else 'off')}")
        elif kind == "qt":
            engine = f"Qt Multimedia · Qt {self._qt_version()}"
            detail = ["Fallback engine: plays and seeks, audio and text subtitles, speed, A-B loop, screenshots.",
                      "Not available here: chapters, styled ASS and picture (PGS) subtitles. Add libmpv for those."]
        else:
            engine, detail = "No playback engine found", ["Install TekVideo again to restore libmpv."]
        scr = QGuiApplication.primaryScreen()
        disp = ""
        if scr is not None:
            g = scr.geometry()
            dpr = scr.devicePixelRatio()
            disp = f"{round(g.width() * dpr)}×{round(g.height() * dpr)} at {round(dpr * 100)}% scaling"
        computer = "  ·  ".join(x for x in (disp, f"Data: {paths.data_dir()}" + (" (portable)" if paths.is_portable() else "")) if x)
        return {"engine": engine, "engine_detail": "\n".join(detail), "computer": computer}

    @staticmethod
    def _qt_version() -> str:
        from PySide6 import QtCore
        return QtCore.qVersion()

    def third_party_text(self) -> str:
        for name in ("THIRD_PARTY_NOTICES.md", "NOTICE"):
            p = os.path.join(resource_base(), name)
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as fh:
                    return fh.read()
        return "THIRD_PARTY_NOTICES.md is missing from this copy of TekVideo."

    def copy_details(self):
        info = self.about_info()
        text = f"{APP_NAME} {APP_VERSION}\n{info['engine']}\n{info['engine_detail']}\n{info['computer']}"
        QGuiApplication.clipboard().setText(text)
        self.notify("Copied", "Version and engine details are on the clipboard.", 2500)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.ensure_backend)

    def closeEvent(self, e):
        self.save_resume()
        self.settings.window_zoomed = self.isMaximized()
        self._save_settings()
        if self.backend is not None:
            self.backend.close()
        try:
            self.history.close()
        except Exception:  # noqa: BLE001
            pass
        super().closeEvent(e)
