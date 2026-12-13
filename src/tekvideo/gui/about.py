"""About: what TekVideo is, the active playback engine, the MIT licence, the parts it is built on, and the GitHub
/ overseer.ae links. Nothing here goes online; the links open in your browser only when clicked."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from .. import APP_VERSION
from .theme.brand import AppLogo, SplitTitle
from .theme.flowlayout import FlowLayout
from .theme.layout import SideBySide, pad, px, scroll_page
from .theme.widgets import AppMark, GlassPanel, button, label

MIT_SUMMARY = ("MIT licence: free to use, copy, change and share, also commercially, as long as the copyright "
               "notice stays with it. No warranty.")


class AboutPage(QWidget):
    BUILT_ON = [("libmpv (LGPL build)", "LGPL-2.1+", "Plays the video: decoding, subtitles, chapters, HDR"),
                ("FFmpeg (LGPL build)", "LGPL", "Reads and decodes the files (inside libmpv)"),
                ("Qt for Python (PySide6)", "LGPL-3.0", "The window, the controls, and the fallback player"),
                ("Python", "PSF", "The language TekVideo is written in")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        root = scroll_page(self, 8)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        panel = GlassPanel("panel", 20)
        panel.setMaximumWidth(px(800))
        panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        wrap.addWidget(panel, 100)
        wrap.addStretch(1)
        root.addLayout(wrap)
        root.addStretch(1)
        v = QVBoxLayout(panel)
        side = min(pad(24), 28)
        v.setContentsMargins(side, pad(28), side, pad(26))
        v.setSpacing(px(8))
        logo = AppLogo(win.logo_path, 68)
        col_holder = QWidget()
        col = QVBoxLayout(col_holder)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        row = FlowLayout(spacing=10)
        a, b = win.title_roles()
        self.title = SplitTitle("Tek", "Video", first_role=a, second_role=b)
        self.title.setProperty("role", "h1")
        row.addWidget(self.title)
        row.addWidget(label(f"v{APP_VERSION}", chip="accent"))
        col.addLayout(row)
        col.addWidget(label("A fast video player for the Tribe. Plays almost anything, with styled subtitles, "
                            "audio tracks, chapters, A-B loop, frame stepping, speed with natural pitch, resume and "
                            "folder playlists. 100% offline: no account, no tracking, no update pings.", "dim",
                            wrap=True))
        v.addWidget(SideBySide(logo if logo.has_image() else AppMark(68, "film"), col_holder, min_main=300,
                               spacing=20))
        v.addSpacing(px(10))
        v.addWidget(label("PLAYBACK ENGINE", "eyebrow", wrap=True))
        self.engine = label("", "title", wrap=True)
        self.engine.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.engine)
        self.engine_detail = label("", "caption", wrap=True)
        self.engine_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.engine_detail)
        v.addSpacing(px(8))
        v.addWidget(label("THIS COMPUTER", "eyebrow", wrap=True))
        self.computer = label("", "caption", wrap=True)
        self.computer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.computer)
        v.addSpacing(px(8))
        v.addWidget(label("BUILT ON", "eyebrow", wrap=True))
        for name, lic, why in self.BUILT_ON:
            r = FlowLayout(spacing=px(14))
            r.setContentsMargins(0, px(5), 0, px(5))
            r.addWidget(label(name, "title", wrap=True))
            r.addWidget(label(why, "caption", wrap=True))
            r.addWidget(label(lic, chip="accent"))
            holder = QWidget()
            holder.setLayout(r)
            v.addWidget(holder)
        v.addSpacing(px(6))
        v.addWidget(label(MIT_SUMMARY, "faint", wrap=True))
        v.addWidget(label("The LGPL parts are separate files next to TekVideo.exe, so you may swap them for your own "
                          "builds. TekVideo never goes online.", "faint", wrap=True))
        v.addSpacing(px(10))
        row = FlowLayout(spacing=10)
        row.setContentsMargins(0, 0, 0, 0)
        self.gh = button("GitHub", "primary")
        self.gh.clicked.connect(lambda _=False: win.open_url(win.URL_GITHUB))
        self.ov = button("overseer.ae", None)
        self.ov.clicked.connect(lambda _=False: win.open_url(win.URL_OVERSEER))
        self.notices_btn = button("Third-party notices", None)
        self.notices_btn.clicked.connect(lambda _=False: self.toggle_notices())
        self.copy = button("Copy details", None)
        self.copy.clicked.connect(lambda _=False: win.copy_details())
        for btn in (self.gh, self.ov, self.notices_btn, self.copy):
            row.addWidget(btn)
        holder = QWidget()
        holder.setLayout(row)
        v.addWidget(holder)
        self.notices = QPlainTextEdit()
        self.notices.setReadOnly(True)
        self.notices.setMinimumHeight(px(260))
        self.notices.setVisible(win.show_notices)
        v.addWidget(self.notices)
        self.refresh()

    def toggle_notices(self):
        self.win.show_notices = not self.win.show_notices
        if self.win.show_notices and not self.notices.toPlainText():
            self.notices.setPlainText(self.win.third_party_text())
        self.notices.setVisible(self.win.show_notices)

    def refresh(self):
        info = self.win.about_info()
        self.engine.setText(info["engine"])
        self.engine_detail.setText(info["engine_detail"])
        self.computer.setText(info["computer"])
        if self.win.show_notices and not self.notices.toPlainText():
            self.notices.setPlainText(self.win.third_party_text())
