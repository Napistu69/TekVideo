"""Fallback engine: Qt Multimedia (LGPL, part of PySide6). Used when libmpv is missing or you pick it in Settings.

What it can do: play/pause/seek, speed with pitch kept, volume, audio and embedded text-subtitle tracks, external
SRT/VTT/ASS (as plain text, read by tekvideo.core.subtitles), frame stepping by seeking, A-B loop, screenshots of
the decoded picture. What it can't: chapters, ASS styling, bitmap (PGS) subtitles. About and --diagnose say which
engine is active."""
from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage

from ..core.subtitles import CueTrack, load_cues
from .base import Backend, Track

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer, QVideoSink
    AVAILABLE = True
except ImportError:  # pragma: no cover
    AVAILABLE = False


def qt_version() -> str:
    from PySide6 import QtCore
    return QtCore.qVersion()


class QtMultimediaBackend(Backend):
    name = "qt"
    label = "Qt Multimedia"
    supports = frozenset({"external_subs", "frame_back"})

    def __init__(self, parent=None):
        super().__init__(parent)
        if not AVAILABLE:
            raise RuntimeError("Qt Multimedia is not available")
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        if hasattr(self.player, "setPitchCompensation"):
            try:
                self.player.setPitchCompensation(True)
            except Exception:  # noqa: BLE001
                pass
        self._image: QImage | None = None
        self._ext: list[CueTrack] = []
        self._ext_active = -1
        self._embedded_text = ""
        self._last_text = ""
        self._start = 0.0
        self.sink.videoFrameChanged.connect(self._on_frame)
        if hasattr(self.sink, "subtitleTextChanged"):
            self.sink.subtitleTextChanged.connect(self._on_embedded_sub)
        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(lambda ms: self._set_duration(ms / 1000.0))
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.errorOccurred.connect(lambda _e, msg: self.error.emit(msg or "Qt Multimedia could not play this file."))
        self.player.tracksChanged.connect(self.tracks_changed.emit)
        self.set_volume(self.volume)

    def version(self) -> str:
        return f"Qt {qt_version()} Multimedia"

    # ---- signals in ----------------------------------------------------------------------------------------
    def _on_frame(self, frame):
        if frame.isValid():
            img = frame.toImage()
            if not img.isNull():
                self._image = img
                self.frame_ready.emit()

    def _on_pos(self, ms: int):
        self.position = ms / 1000.0
        a, b = self.ab
        if a is not None and b is not None and self.position >= b:
            self.seek(a)
        self.position_changed.emit(self.position)
        self._update_text()

    def _set_duration(self, s: float):
        self.duration = s
        self.duration_changed.emit(s)

    def _on_state(self, state):
        self.paused = state != QMediaPlayer.PlaybackState.PlayingState
        self.pause_changed.emit(self.paused)

    def _on_status(self, status):
        S = QMediaPlayer.MediaStatus
        if status == S.LoadedMedia and self.path:
            if self._start > 0:
                self.player.setPosition(int(self._start * 1000))
                self._start = 0.0
            self.file_loaded.emit(self.path)
            self.tracks_changed.emit()
        elif status == S.EndOfMedia:
            self.ended.emit("eof")
        elif status == S.InvalidMedia:
            self.ended.emit("error")

    def _on_embedded_sub(self, text: str):
        self._embedded_text = text or ""
        self._update_text()

    def _update_text(self):
        text = ""
        if self.sub_visible:
            if 0 <= self._ext_active < len(self._ext):
                text = self._ext[self._ext_active].text_at(self.position, self.sub_delay)
            else:
                text = self._embedded_text
        if text != self._last_text:
            self._last_text = text
            self.sub_text_changed.emit(text)

    # ---- transport ------------------------------------------------------------------------------------------
    def load(self, path: str, start: float = 0.0, aid: str = "", sid: str = "", subs: list[str] | None = None) -> None:
        self.path = path
        self.position = self.duration = 0.0
        self._ext, self._ext_active = [], -1
        self._start = start
        self.ab = (None, None)
        self.player.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
        for s in subs or []:
            self.add_subtitle(s, select=False)
        if aid.isdigit():
            self.player.setActiveAudioTrack(int(aid))
        if sid:
            self.set_track("sub", sid)
        self.player.setPlaybackRate(self.speed)
        self.player.play()

    def play(self) -> None:
        self.player.play()

    def pause(self) -> None:
        self.player.pause()

    def stop(self) -> None:
        self.player.stop()
        self.player.setSource(QUrl())
        self.path = ""
        self._image = None
        self.frame_ready.emit()

    def seek(self, seconds: float) -> None:
        self.player.setPosition(int(max(0.0, seconds) * 1000))

    def _fps(self) -> float:
        try:
            v = self.player.metaData().value(QMediaMetaData.Key.VideoFrameRate)
            return float(v) if v else 25.0
        except Exception:  # noqa: BLE001
            return 25.0

    def frame_step(self, forward: bool = True) -> None:
        self.player.pause()
        step = 1.0 / max(1.0, self._fps())
        self.seek(self.position + (step if forward else -step))

    def set_speed(self, speed: float) -> None:
        self.speed = max(0.25, min(4.0, round(speed, 2)))
        self.player.setPlaybackRate(self.speed)

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(100, int(volume)))
        self.audio.setVolume(self.volume / 100.0)

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self.audio.setMuted(self.muted)

    # ---- tracks ---------------------------------------------------------------------------------------------
    @staticmethod
    def _meta_track(i: int, md, kind: str, active: int) -> Track:
        def val(key):
            try:
                v = md.value(key)
            except Exception:  # noqa: BLE001
                return ""
            if v is None:
                return ""
            if hasattr(v, "name") and kind and key == QMediaMetaData.Key.Language:
                try:
                    from PySide6.QtCore import QLocale
                    return QLocale.languageToCode(v)
                except Exception:  # noqa: BLE001
                    return str(v)
            return str(v)
        return Track(str(i), kind, val(QMediaMetaData.Key.Title), val(QMediaMetaData.Key.Language), "",
                     i == active)

    def tracks(self, kind: str) -> list[Track]:
        if kind == "audio":
            act = self.player.activeAudioTrack()
            return [self._meta_track(i, md, "audio", act) for i, md in enumerate(self.player.audioTracks())]
        if kind == "sub":
            act = self.player.activeSubtitleTrack() if self._ext_active < 0 else -99
            out = [self._meta_track(i, md, "sub", act) for i, md in enumerate(self.player.subtitleTracks())]
            out += [Track(f"ext:{i}", "sub", os.path.basename(t.name), "", "text", i == self._ext_active, True)
                    for i, t in enumerate(self._ext)]
            return out
        if kind == "video":
            act = self.player.activeVideoTrack()
            return [self._meta_track(i, md, "video", act) for i, md in enumerate(self.player.videoTracks())]
        return []

    def set_track(self, kind: str, track_id: str | None) -> None:
        if kind == "audio" and track_id is not None and track_id.isdigit():
            self.player.setActiveAudioTrack(int(track_id))
        elif kind == "sub":
            if track_id and track_id.startswith("ext:"):
                self._ext_active = int(track_id[4:])
                self.player.setActiveSubtitleTrack(-1)
            else:
                self._ext_active = -1
                self.player.setActiveSubtitleTrack(int(track_id) if track_id and track_id.isdigit() else -1)
            self._update_text()
        elif kind == "video" and track_id is not None and track_id.isdigit():
            self.player.setActiveVideoTrack(int(track_id))
        self.tracks_changed.emit()

    def add_subtitle(self, path: str, select: bool = True) -> bool:
        try:
            cues = load_cues(path)
        except OSError:
            return False
        if not cues:
            return False
        self._ext.append(CueTrack(cues, path))
        if select or self._ext_active < 0 and self.player.activeSubtitleTrack() < 0:
            self._ext_active = len(self._ext) - 1
        self.tracks_changed.emit()
        self._update_text()
        return True

    def set_sub_visible(self, on: bool) -> None:
        self.sub_visible = bool(on)
        self._update_text()

    def set_sub_delay(self, seconds: float) -> None:
        self.sub_delay = round(seconds, 2)
        self._update_text()

    def set_sub_scale(self, scale: float) -> None:
        self.sub_scale = round(max(0.3, min(4.0, scale)), 2)
        self.sub_text_changed.emit(self._last_text)

    def set_audio_delay(self, seconds: float) -> None:
        self.audio_delay = 0.0          # not available in Qt Multimedia

    def set_ab_loop(self, a: float | None, b: float | None) -> None:
        self.ab = (a, b)

    def screenshot(self, path: str, with_subs: bool = True) -> bool:
        if self._image is None or self._image.isNull():
            return False
        return self._image.save(path, "PNG")

    def current_image(self):
        return self._image

    def close(self) -> None:
        self.player.stop()
