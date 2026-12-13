"""What every playback engine offers the window. Both engines speak in seconds and string track ids."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal


@dataclass(frozen=True)
class Track:
    id: str               # engine's own id ("1", "2", ... for libmpv; list index for Qt; "ext:<path>" external)
    kind: str             # "video" | "audio" | "sub"
    title: str = ""
    lang: str = ""
    codec: str = ""
    selected: bool = False
    external: bool = False

    def label(self) -> str:
        bits = [b for b in (self.title, self.lang.upper() if self.lang else "", self.codec) if b]
        name = " · ".join(bits) if bits else f"Track {self.id}"
        return name + (" (file)" if self.external else "")


@dataclass(frozen=True)
class Chapter:
    index: int
    time: float
    title: str = ""

    def label(self) -> str:
        return self.title or f"Chapter {self.index + 1}"


class Backend(QObject):
    """Base class. Engines emit these signals from the GUI thread."""
    position_changed = Signal(float)
    duration_changed = Signal(float)
    pause_changed = Signal(bool)
    tracks_changed = Signal()
    chapters_changed = Signal()
    file_loaded = Signal(str)
    ended = Signal(str)            # "eof" | "error"
    error = Signal(str)
    frame_ready = Signal()         # a new picture for painted surfaces (Qt engine, headless libmpv preview)
    sub_text_changed = Signal(str)  # Qt engine only: text to draw over the picture

    name = "none"
    label = "None"
    embeds_native_window = False   # True: the engine draws into the surface's native window itself
    supports = frozenset()         # feature names, see FEATURES

    FEATURES = ("chapters", "ass", "bitmap_subs", "external_subs", "frame_back", "sub_scale", "audio_delay",
                "hwdec", "aspect", "zoom")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = ""
        self.position = 0.0
        self.duration = 0.0
        self.paused = True
        self.speed = 1.0
        self.volume = 80
        self.muted = False
        self.sub_visible = True
        self.sub_delay = 0.0
        self.sub_scale = 1.0
        self.audio_delay = 0.0
        self.ab: tuple[float | None, float | None] = (None, None)

    # identity
    def version(self) -> str:
        return ""

    # to implement
    def load(self, path: str, start: float = 0.0, aid: str = "", sid: str = "") -> None: ...
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def stop(self) -> None: ...
    def seek(self, seconds: float) -> None: ...
    def frame_step(self, forward: bool = True) -> None: ...
    def set_speed(self, speed: float) -> None: ...
    def set_volume(self, volume: int) -> None: ...
    def set_muted(self, muted: bool) -> None: ...
    def tracks(self, kind: str) -> list[Track]: return []
    def set_track(self, kind: str, track_id: str | None) -> None: ...
    def add_subtitle(self, path: str, select: bool = True) -> bool: return False
    def set_sub_visible(self, on: bool) -> None: ...
    def set_sub_delay(self, seconds: float) -> None: ...
    def set_sub_scale(self, scale: float) -> None: ...
    def set_audio_delay(self, seconds: float) -> None: ...
    def chapters(self) -> list[Chapter]: return []
    def set_ab_loop(self, a: float | None, b: float | None) -> None: ...
    def screenshot(self, path: str, with_subs: bool = True) -> bool: return False
    def set_hwdec(self, on: bool) -> None: ...
    def set_aspect(self, aspect: str) -> None: ...
    def set_zoom(self, zoom: float) -> None: ...
    def current_image(self):
        """QImage of the current picture for painted surfaces, or None."""
        return None
    def hwdec_current(self) -> str: return ""
    def close(self) -> None: ...

    # shared helpers
    def toggle_pause(self) -> None:
        self.play() if self.paused else self.pause()

    def seek_relative(self, delta: float) -> None:
        target = self.position + delta
        if self.duration > 0:
            target = min(target, max(0.0, self.duration - 0.05))
        self.seek(max(0.0, target))

    def selected_track(self, kind: str) -> str:
        for t in self.tracks(kind):
            if t.selected:
                return t.id
        return ""

    def cycle_track(self, kind: str) -> Track | None:
        """Next track of that kind; for subtitles the cycle includes 'off' (returns None)."""
        ts = self.tracks(kind)
        if not ts:
            return None
        ids = [t.id for t in ts] + ([None] if kind == "sub" else [])
        cur = self.selected_track(kind) or None
        nxt = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]
        self.set_track(kind, nxt)
        return next((t for t in ts if t.id == nxt), None)
