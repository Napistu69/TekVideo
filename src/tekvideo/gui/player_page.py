"""The player screen: video, seek bar, control bar and the Playlist / Chapters drawer."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QListWidget, QListWidgetItem, QSizePolicy, QSlider, QVBoxLayout,
                               QWidget)

from ..core.timefmt import fmt_time
from . import player_icons  # noqa: F401  (registers the player icons)
from .seekbar import SeekBar
from .theme.layout import pad, px
from .theme.manager import manager
from .theme.widgets import ElidedLabel, GlassPanel, SegmentedControl, button, ibutton, icon_only, label


def _tool(icon: str, tip: str, cb, name: str | None = None):
    b = icon_only(icon, tip)
    b.setAccessibleName(name or tip)
    b.setFocusPolicy(Qt.NoFocus)          # Space must reach the player, not a focused button
    b.clicked.connect(lambda _=False: cb())
    return b


def list_style() -> str:
    th = manager().theme
    return (f"QListWidget {{ background: transparent; border: none; color: {th.text}; outline: 0; }}"
            f"QListWidget::item {{ padding: {px(7)}px {px(8)}px; border-radius: {px(8)}px; }}"
            f"QListWidget::item:hover {{ background: {th.hover_bg}; }}"
            f"QListWidget::item:selected {{ background: {th.select_bg}; color: {th.text}; }}")


class PlayerPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        root = QHBoxLayout(self)
        m = pad(10)
        root.setContentsMargins(m, m, m, m)
        root.setSpacing(pad(10))
        col = QVBoxLayout()
        col.setSpacing(px(8))
        root.addLayout(col, 1)

        # header: file name + engine badge
        self.header = QWidget()
        hh = QHBoxLayout(self.header)
        hh.setContentsMargins(px(4), 0, px(4), 0)
        hh.setSpacing(px(8))
        self.title = ElidedLabel("")
        self.title.setProperty("role", "title")
        hh.addWidget(self.title, 1)
        self.engine_chip = label("", chip="accent")
        hh.addWidget(self.engine_chip)
        self.hw_chip = label("", chip="accent")
        hh.addWidget(self.hw_chip)
        col.addWidget(self.header)

        # video
        col.addWidget(win.surface, 1)
        win.surface.show()

        # seek row + controls in one glass bar (auto-hides in full screen)
        self.bar = GlassPanel("panel", 14)
        bv = QVBoxLayout(self.bar)
        bv.setContentsMargins(pad(12), px(6), pad(12), px(8))
        bv.setSpacing(px(2))
        srow = QHBoxLayout()
        srow.setSpacing(px(8))
        self.pos_lbl = label("0:00", "caption")
        self.dur_lbl = label("0:00", "caption")
        self.seek = SeekBar()
        self.seek.seek_requested.connect(win.seek)
        srow.addWidget(self.pos_lbl)
        srow.addWidget(self.seek, 1)
        srow.addWidget(self.dur_lbl)
        bv.addLayout(srow)
        crow = QHBoxLayout()
        crow.setSpacing(px(4))
        self.play_btn = _tool("play", "Play / pause (Space)", win.toggle_play, "Play")
        crow.addWidget(self.play_btn)
        crow.addWidget(_tool("stop", "Stop", win.stop))
        crow.addWidget(_tool("prev", "Previous file", win.prev_file))
        crow.addWidget(_tool("next", "Next file", lambda: win.next_file(auto=False)))
        crow.addWidget(_tool("frame_back", "Frame back (,)", lambda: win.frame_step(False)))
        crow.addWidget(_tool("frame_fwd", "Frame forward (.)", lambda: win.frame_step(True)))
        crow.addSpacing(px(6))
        self.speed_btn = button("1.00×", None)
        self.speed_btn.setFocusPolicy(Qt.NoFocus)
        self.speed_btn.setToolTip("Speed: [ slower, ] faster, Backspace resets (pitch is kept)")
        self.speed_btn.clicked.connect(lambda _=False: win.reset_speed())
        crow.addWidget(self.speed_btn)
        self.ab_btn = button("A-B", None)
        self.ab_btn.setFocusPolicy(Qt.NoFocus)
        self.ab_btn.setToolTip("A-B loop (L): set A, set B, clear")
        self.ab_btn.clicked.connect(lambda _=False: win.cycle_ab())
        crow.addWidget(self.ab_btn)
        crow.addStretch(1)
        crow.addWidget(_tool("audio", "Audio track (A)", win.audio_menu))
        crow.addWidget(_tool("subtitles", "Subtitles (S cycle, V on/off)", win.subtitle_menu))
        crow.addWidget(_tool("camera", "Save screenshot (Ctrl+S)", win.screenshot))
        self.mute_btn = _tool("volume", "Mute (M)", win.toggle_mute)
        crow.addWidget(self.mute_btn)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setFixedWidth(px(110))
        self.vol.setFocusPolicy(Qt.NoFocus)
        self.vol.setAccessibleName("Volume")
        self.vol.valueChanged.connect(win.set_volume)
        crow.addWidget(self.vol)
        crow.addWidget(_tool("playlist", "Playlist / chapters (P)", win.toggle_drawer))
        crow.addWidget(_tool("fullscreen", "Full screen (F)", win.toggle_fullscreen))
        bv.addLayout(crow)
        col.addWidget(self.bar)

        # drawer
        self.drawer = GlassPanel("panel", 16)
        self.drawer.setFixedWidth(px(300))
        self.drawer.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        dv = QVBoxLayout(self.drawer)
        dv.setContentsMargins(pad(12), pad(12), pad(12), pad(12))
        dv.setSpacing(px(8))
        self.tabs = SegmentedControl([("playlist", "Playlist"), ("chapters", "Chapters")], win.drawer_tab)
        self.tabs.changed.connect(win.set_drawer_tab)
        dv.addWidget(self.tabs)
        self.list = QListWidget()
        self.list.setStyleSheet(list_style())
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(self._activated)
        self.list.itemClicked.connect(self._activated)
        dv.addWidget(self.list, 1)
        self.empty_lbl = label("", "faint", wrap=True)
        dv.addWidget(self.empty_lbl)
        mrow = QHBoxLayout()
        mrow.setSpacing(px(6))
        self.shuffle_btn = ibutton("Shuffle", "shuffle", None)
        self.shuffle_btn.setFocusPolicy(Qt.NoFocus)
        self.shuffle_btn.clicked.connect(lambda _=False: win.toggle_shuffle())
        self.repeat_btn = ibutton("Repeat: off", "repeat", None)
        self.repeat_btn.setFocusPolicy(Qt.NoFocus)
        self.repeat_btn.clicked.connect(lambda _=False: win.cycle_repeat())
        mrow.addWidget(self.shuffle_btn)
        mrow.addWidget(self.repeat_btn)
        dv.addLayout(mrow)
        root.addWidget(self.drawer)
        self.refresh()

    # ---- state -> widgets --------------------------------------------------------------------------------
    def refresh(self):
        w = self.win
        b = w.backend
        self.title.setText(os.path.basename(w.current_path) if w.current_path else "No video open")
        self.engine_chip.setText(w.engine_label())
        hw = b.hwdec_current() if (b is not None and w.current_path) else ""
        self.hw_chip.setText(f"Hardware: {hw.upper()}" if hw else ("Software decode" if w.current_path and
                                                                 b is not None and b.name == "mpv" else ""))
        self.hw_chip.setVisible(bool(self.hw_chip.text()))
        self.refresh_time()
        self.refresh_transport()
        self.refresh_drawer()

    def refresh_time(self):
        b = self.win.backend
        pos, dur = (b.position, b.duration) if b is not None and self.win.current_path else (0.0, 0.0)
        hours = dur >= 3600
        self.pos_lbl.setText(fmt_time(pos, hours))
        self.dur_lbl.setText(fmt_time(dur, hours))
        self.seek.set_state(pos, dur)

    def refresh_transport(self):
        w = self.win
        b = w.backend
        playing = b is not None and not b.paused and bool(w.current_path)
        self.play_btn.set_icon_name("pause" if playing else "play")
        self.play_btn.setToolTip("Pause (Space)" if playing else "Play (Space)")
        speed = b.speed if b is not None else 1.0
        self.speed_btn.setText(f"{speed:.2f}×")
        self.speed_btn.setProperty("variant", "primary" if abs(speed - 1.0) > 1e-6 else None)
        st = w.ab.state
        self.ab_btn.setText({"off": "A-B", "a": "A…", "active": "A-B ✓"}[st])
        self.ab_btn.setProperty("variant", "primary" if st != "off" else None)
        for btn in (self.speed_btn, self.ab_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.seek.set_loop(w.ab.a, w.ab.b)
        muted = w.settings.muted
        self.mute_btn.set_icon_name("mute" if muted else "volume")
        self.vol.blockSignals(True)
        self.vol.setValue(w.settings.volume)
        self.vol.blockSignals(False)
        self.seek.set_chapters(b.chapters() if b is not None and w.current_path else [])

    def refresh_drawer(self):
        w = self.win
        self.drawer.setVisible(w.settings.drawer_open and not w.is_fullscreen())
        self.list.clear()
        if self.tabs.current != w.drawer_tab:
            self.tabs.current = w.drawer_tab
            self.tabs.update()
        if w.drawer_tab == "playlist":
            pl = w.playlist
            items = pl.items if pl else []
            for i, path in enumerate(items):
                it = QListWidgetItem(("▶  " if pl and i == pl.index else "") + os.path.basename(path))
                it.setData(Qt.UserRole, ("file", i))
                it.setToolTip(path)
                self.list.addItem(it)
                if pl and i == pl.index:
                    it.setSelected(True)
            self.empty_lbl.setText("" if items else "Open a file or a folder: the other videos in that folder "
                                                    "line up here and play one after another.")
        else:
            chs = w.backend.chapters() if w.backend is not None and w.current_path else []
            cur = w.current_chapter_index()
            for c in chs:
                it = QListWidgetItem(f"{fmt_time(c.time)}   {c.label()}")
                it.setData(Qt.UserRole, ("chapter", c.index))
                self.list.addItem(it)
                if c.index == cur:
                    it.setSelected(True)
            self.empty_lbl.setText("" if chs else "This video has no chapters.")
        self.empty_lbl.setVisible(bool(self.empty_lbl.text()))
        pl = w.playlist
        self.shuffle_btn.setProperty("variant", "primary" if w.settings.shuffle else None)
        self.repeat_btn.setLabel({"off": "Repeat: off", "all": "Repeat: all", "one": "Repeat: one"}[w.settings.repeat])
        self.repeat_btn.setProperty("variant", "primary" if w.settings.repeat != "off" else None)
        for btn in (self.shuffle_btn, self.repeat_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        _ = pl

    def _activated(self, item):
        kind, idx = item.data(Qt.UserRole)
        if kind == "file":
            self.win.play_index(idx)
        else:
            self.win.go_chapter(idx)

    def set_chrome_visible(self, on: bool):
        self.bar.setVisible(on)
        self.header.setVisible(on and not self.win.is_fullscreen())
