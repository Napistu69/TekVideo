"""Primary engine: libmpv (LGPL build) through tekvideo.engine.mpv_ctypes.

Locked-down options: no config files, no scripts (Lua/JS), no youtube-dl, no on-screen controller or console,
no input bindings of its own. Local playback only. Two ways to show the picture:
  * embedded: mpv draws into our surface's native window (wid) - normal desktop use, GPU accelerated;
  * headless: vo=null, and the surface paints frames fetched with screenshot-raw - for tests, offscreen
    screenshots, and platforms where a native window cannot be shared.
"""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage

from . import mpv_ctypes as mc
from .base import Backend, Chapter, Track

SAFE_OPTIONS = {
    "config": "no", "ytdl": "no", "load-scripts": "no", "osc": "no", "load-osd-console": "no",
    "load-stats-overlay": "no", "load-auto-profiles": "no", "load-select": "no", "load-positioning": "no",
    "input-default-bindings": "no", "input-vo-keyboard": "no", "input-cursor": "no", "input-builtin-bindings": "no",
    "terminal": "no", "idle": "yes", "keep-open": "yes", "drag-and-drop": "no", "sub-auto": "no",
    "audio-file-auto": "no", "cover-art-auto": "no", "audio-pitch-correction": "yes", "screenshot-format": "png",
    "screenshot-png-compression": "6", "osd-level": "1", "osd-bar": "no", "osd-on-seek": "no", "save-position-on-quit": "no", "resume-playback": "no",
    "hr-seek": "yes", "cursor-autohide": "no",
}
OBSERVE = (("time-pos", mc.FMT_DOUBLE), ("duration", mc.FMT_DOUBLE), ("pause", mc.FMT_FLAG),
           ("track-list", mc.FMT_NODE), ("chapter-list", mc.FMT_NODE), ("eof-reached", mc.FMT_FLAG))
ASPECTS = {"auto": "-1", "16:9": "16:9", "4:3": "4:3", "21:9": "2.33", "1:1": "1:1", "9:16": "9:16"}


class MpvBackend(Backend):
    name = "mpv"
    label = "libmpv"
    supports = frozenset(Backend.FEATURES)

    def __init__(self, parent=None, wid: int | None = None, headless: bool = False, hwdec: bool = True,
                 lib=None, extra_options: dict | None = None, poll_ms: int = 15):
        super().__init__(parent)
        self.headless = headless or wid is None
        self.embeds_native_window = not self.headless
        opts = dict(SAFE_OPTIONS)
        opts["hwdec"] = "auto-safe" if hwdec else "no"
        if self.headless:
            opts.update({"vo": "null", "ao": "null"} if headless else {"vo": "null"})
        else:
            opts["wid"] = str(int(wid))
        opts.update(extra_options or {})
        self.m = mc.Mpv(lib, initialize=False)
        self.skipped_options: list[str] = []
        for k, v in opts.items():
            try:
                self.m.set_option(k, v)
            except mc.MpvError:
                self.skipped_options.append(k)      # option unknown to this libmpv version
        self.m.initialize()
        for prop, fmt in OBSERVE:
            self.m.observe(prop, fmt)
        self._tracks: list[dict] = []
        self._chapters: list[dict] = []
        self._pending: dict = {}
        self._image: QImage | None = None
        self._ended = False
        self.timer = QTimer(self)
        self.timer.setInterval(poll_ms)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(120)
        self.preview_timer.timeout.connect(self._refresh_preview)
        if self.headless:
            self.preview_timer.start()

    def version(self) -> str:
        return self.m.get_string("mpv-version") or "mpv"

    # ---- events ---------------------------------------------------------------------------------------------
    def poll(self) -> None:
        if not self.m.handle:
            return
        for eid, p in self.m.events():
            if eid == mc.EV_PROPERTY_CHANGE and p:
                self._on_prop(p["name"], p["value"])
            elif eid == mc.EV_FILE_LOADED:
                self._on_loaded()
            elif eid == mc.EV_END_FILE and p and p["reason"] == mc.END_ERROR:
                self.error.emit(f"libmpv could not play this file ({p['error']}).")
                self.ended.emit("error")
            elif eid == mc.EV_PLAYBACK_RESTART and self.headless:
                self._refresh_preview(force=True)

    def _on_prop(self, name: str, value) -> None:
        if name == "time-pos" and value is not None:
            self.position = float(value)
            self.position_changed.emit(self.position)
        elif name == "duration" and value is not None:
            self.duration = float(value)
            self.duration_changed.emit(self.duration)
        elif name == "pause" and value is not None:
            self.paused = bool(value)
            self.pause_changed.emit(self.paused)
        elif name == "track-list":
            self._tracks = value or []
            self.tracks_changed.emit()
        elif name == "chapter-list":
            self._chapters = value or []
            self.chapters_changed.emit()
        elif name == "eof-reached":
            if value and not self._ended and self.path:
                self._ended = True
                self.ended.emit("eof")
            elif not value:
                self._ended = False

    def _on_loaded(self) -> None:
        try:
            self.m.set("start", "none")
        except mc.MpvError:
            pass
        p, self._pending = self._pending, {}
        if p.get("aid"):
            self._try_set("aid", p["aid"])
        if p.get("sid"):
            self._try_set("sid", p["sid"])
        for sub in p.get("subs", []):
            self.add_subtitle(sub, select=False)
        self._apply_runtime()
        self.file_loaded.emit(self.path)
        if self.headless:
            QTimer.singleShot(60, lambda: self._refresh_preview(force=True))

    def _try_set(self, name, value) -> bool:
        try:
            self.m.set(name, value)
            return True
        except mc.MpvError:
            return False

    def _apply_runtime(self):
        self._try_set("speed", float(self.speed))
        self._try_set("volume", float(self.volume))
        self._try_set("mute", bool(self.muted))
        self._try_set("sub-visibility", bool(self.sub_visible))
        self._try_set("sub-delay", float(self.sub_delay))
        self._try_set("sub-scale", float(self.sub_scale))

    # ---- transport --------------------------------------------------------------------------------------------
    def load(self, path: str, start: float = 0.0, aid: str = "", sid: str = "", subs: list[str] | None = None) -> None:
        self.path = path
        self.position, self.duration, self._ended = 0.0, 0.0, False
        self._pending = {"aid": aid, "sid": sid, "subs": list(subs or [])}
        self._try_set("start", f"{start:.3f}" if start > 0 else "none")
        self._try_set("ab-loop-a", "no")
        self._try_set("ab-loop-b", "no")
        self.ab = (None, None)
        self.m.command("loadfile", path, "replace")
        self._try_set("pause", False)

    def play(self) -> None:
        if self._ended and self.duration:
            self.seek(0.0)
        self._try_set("pause", False)

    def pause(self) -> None:
        self._try_set("pause", True)

    def stop(self) -> None:
        self.m.command("stop")
        self.path = ""
        self.position = self.duration = 0.0
        self._image = None
        self.frame_ready.emit()

    def seek(self, seconds: float) -> None:
        if not self.path:
            return
        try:
            self.m.command("seek", f"{max(0.0, seconds):.3f}", "absolute+exact")
        except mc.MpvError:
            pass

    def frame_step(self, forward: bool = True) -> None:
        try:
            self.m.command("frame-step" if forward else "frame-back-step")
        except mc.MpvError:
            pass

    def set_speed(self, speed: float) -> None:
        self.speed = max(0.25, min(4.0, round(speed, 2)))
        self._try_set("speed", float(self.speed))

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(130, int(volume)))
        self._try_set("volume", float(self.volume))

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self._try_set("mute", self.muted)

    # ---- tracks ----------------------------------------------------------------------------------------------
    def tracks(self, kind: str) -> list[Track]:
        out = []
        for t in self._tracks:
            if t.get("type") != kind or t.get("albumart"):
                continue
            out.append(Track(str(t.get("id")), kind, t.get("title", "") or "", t.get("lang", "") or "",
                             t.get("codec", "") or "", bool(t.get("selected")), bool(t.get("external"))))
        return out

    def set_track(self, kind: str, track_id: str | None) -> None:
        prop = {"audio": "aid", "sub": "sid", "video": "vid"}[kind]
        self._try_set(prop, track_id if track_id else "no")

    def add_subtitle(self, path: str, select: bool = True) -> bool:
        try:
            self.m.command("sub-add", path, "select" if select else "auto")
            return True
        except mc.MpvError:
            return False

    def set_sub_visible(self, on: bool) -> None:
        self.sub_visible = bool(on)
        self._try_set("sub-visibility", self.sub_visible)

    def set_sub_delay(self, seconds: float) -> None:
        self.sub_delay = round(seconds, 2)
        self._try_set("sub-delay", float(self.sub_delay))

    def set_sub_scale(self, scale: float) -> None:
        self.sub_scale = round(max(0.3, min(4.0, scale)), 2)
        self._try_set("sub-scale", float(self.sub_scale))

    def set_audio_delay(self, seconds: float) -> None:
        self.audio_delay = round(seconds, 2)
        self._try_set("audio-delay", float(self.audio_delay))

    def chapters(self) -> list[Chapter]:
        return [Chapter(i, float(c.get("time", 0.0)), c.get("title", "") or "") for i, c in enumerate(self._chapters)]

    def set_ab_loop(self, a: float | None, b: float | None) -> None:
        self.ab = (a, b)
        self._try_set("ab-loop-a", f"{a:.3f}" if a is not None else "no")
        self._try_set("ab-loop-b", f"{b:.3f}" if b is not None else "no")

    # ---- picture ---------------------------------------------------------------------------------------------
    def screenshot(self, path: str, with_subs: bool = True) -> bool:
        try:
            self.m.command("screenshot-to-file", path, "subtitles" if with_subs else "video")
            return True
        except mc.MpvError:
            return False

    def set_hwdec(self, on: bool) -> None:
        self._try_set("hwdec", "auto-safe" if on else "no")

    def hwdec_current(self) -> str:
        v = self.m.get_string("hwdec-current")
        return "" if v in (None, "", "no") else v

    def set_aspect(self, aspect: str) -> None:
        self._try_set("video-aspect-override", ASPECTS.get(aspect, "-1"))

    def set_zoom(self, zoom: float) -> None:
        import math
        self._try_set("video-zoom", float(math.log2(max(0.1, zoom))))

    def current_image(self):
        return self._image

    def show_text(self, text: str, ms: int = 1500) -> None:
        try:
            self.m.command("show-text", text, str(ms))
        except mc.MpvError:
            pass

    def _refresh_preview(self, force: bool = False) -> None:
        if not self.headless or not self.path or not self.m.handle:
            return
        if self.paused and not force and self._image is not None:
            return
        try:
            r = self.m.command_node("screenshot-raw", "subtitles", "bgra")
        except mc.MpvError:
            try:
                r = self.m.command_node("screenshot-raw", "subtitles")     # libmpv older than 0.38
            except mc.MpvError:
                return
        if not isinstance(r, dict) or "data" not in r:
            return
        w, h, stride = int(r["w"]), int(r["h"]), int(r["stride"])
        if r.get("format") == "bgra":
            img = QImage(r["data"], w, h, stride, QImage.Format_ARGB32)
        elif r.get("format") == "bgr0":     # 4th byte is 0, not 255: drop it, or Qt would treat it as transparent
            img = QImage(r["data"], w, h, stride, QImage.Format_RGB32).convertToFormat(QImage.Format_RGB888)
        else:
            return
        self._image = img.copy()
        self.frame_ready.emit()

    def close(self) -> None:
        self.timer.stop()
        self.preview_timer.stop()
        self.m.close()
