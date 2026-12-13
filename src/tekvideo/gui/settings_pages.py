"""TekVideo's own settings sections (Appearance, with Ember / Jungle / custom colours, font and size, comes from
the glass kit). Every change saves at once."""
from __future__ import annotations

from ..core.settings import ENGINE_LABELS, ENGINES
from .theme.flowlayout import FlowLayout
from .theme.layout import px
from .theme.settings_kit import APPEARANCE, Section, SettingRow, combo, section
from .theme.widgets import ToggleSwitch, button, label
from PySide6.QtWidgets import QWidget


def _switch(on: bool, name: str, cb):
    t = ToggleSwitch(on)
    t.setAccessibleName(name)
    t.toggled.connect(cb)
    return t


def _buttons(*pairs):
    holder = QWidget()
    row = FlowLayout(spacing=px(8))
    row.setContentsMargins(0, 0, 0, 0)
    for text, cb in pairs:
        b = button(text, None)
        b.clicked.connect(lambda _=False, c=cb: c())
        row.addWidget(b)
    holder.setLayout(row)
    return holder


def _choice(items: list[str], cur: int, name: str, cb, width: int = 220):
    c = combo(items, cur, width)
    c.setAccessibleName(name)
    c.currentIndexChanged.connect(cb)
    return c


def sections(win) -> list[Section]:
    s = win.settings

    def playback():
        eng = _choice([ENGINE_LABELS[e] for e in ENGINES], ENGINES.index(s.engine), "Playback engine",
                      lambda i: win.set_engine(ENGINES[i]))
        mins = [0, 2, 5, 10]
        maxs = [90, 95, 98]
        win.w_history = label(win.history_text(), "caption", wrap=True)
        return section("Playback", [
            SettingRow("Playback engine", "Auto uses libmpv (best subtitles, chapters, hardware decoding) and falls "
                       f"back to Qt Multimedia when libmpv is missing. In use now: {win.engine_label()}.", eng),
            SettingRow("Hardware decoding", "Lets the graphics card decode video (D3D11 on Windows). Turns itself off "
                       "for any file the card can't handle.", _switch(s.hwdec, "Hardware decoding",
                                                                      lambda on: win.set_hwdec(on))),
            SettingRow("Resume where you left off", "Remembers the spot, audio and subtitle track and speed for each "
                       "file, on this computer only.", _switch(s.auto_resume, "Resume", lambda on:
                                                                win.update_setting(auto_resume=on))),
            SettingRow("Resume only between", "Very early or nearly finished files start from the beginning.",
                       _resume_range(win, mins, maxs)),
            SettingRow("Open files in the running window", "When TekVideo is already open, a file opened from Explorer, "
                       "\"Open with\" or the command line plays in that window and brings it to the front. Off: every "
                       "launch opens its own window.", _switch(s.single_instance, "Open files in the running window",
                                                               lambda on: win.update_setting(single_instance=on))),
            SettingRow("History", "", _buttons(("Clear history", win.clear_history))), win.w_history,
        ])

    def subtitles():
        scales = [0.6, 0.8, 1.0, 1.2, 1.5, 2.0]
        cur = min(range(len(scales)), key=lambda i: abs(scales[i] - s.sub_scale))
        sc = _choice([f"{int(x * 100)}%" for x in scales], cur, "Subtitle size",
                     lambda i: win.set_sub_scale(scales[i]), 140)
        delays = [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]
        dcur = min(range(len(delays)), key=lambda i: abs(delays[i] - s.sub_delay))
        dl = _choice([f"{d:+.1f} s" if d else "0.0 s" for d in delays], dcur, "Default subtitle delay",
                     lambda i: win.update_setting(sub_delay=delays[i]), 140)
        return section("Subtitles", [
            SettingRow("Default subtitle size", "Z / X nudge the delay by 0.1 s while watching.", sc),
            SettingRow("Default subtitle delay", "Applied when a file opens.", dl),
            SettingRow("Matching subtitle files", "Files next to the video with the same name (movie.srt, "
                       "movie.en.ass, Subs/movie.vtt) load automatically.", None),
        ])

    def screenshots():
        win.w_shot_dir = label(win.screenshot_dir(), "caption", wrap=True)
        return section("Screenshots", [
            SettingRow("Screenshot folder", "Ctrl+S saves a lossless PNG of the current frame here.",
                       _buttons(("Change…", win.choose_screenshot_dir), ("Open folder", win.open_screenshot_dir))),
            win.w_shot_dir,
        ])

    return [Section("playback", "Playback", "film", playback),
            Section("subtitles", "Subtitles", "subtitles", subtitles),
            Section("screenshots", "Screenshots", "camera", screenshots),
            Section(APPEARANCE, "Appearance", "palette")]


def _resume_range(win, mins, maxs):
    s = win.settings
    holder = QWidget()
    row = FlowLayout(spacing=px(8))
    row.setContentsMargins(0, 0, 0, 0)
    lo = combo([f"{m}%" for m in mins], mins.index(s.resume_min_pct) if s.resume_min_pct in mins else 2, 100)
    hi = combo([f"{m}%" for m in maxs], maxs.index(s.resume_max_pct) if s.resume_max_pct in maxs else 1, 100)
    lo.setAccessibleName("Resume from")
    hi.setAccessibleName("Resume until")
    lo.currentIndexChanged.connect(lambda i: win.update_setting(resume_min_pct=mins[i]))
    hi.currentIndexChanged.connect(lambda i: win.update_setting(resume_max_pct=maxs[i]))
    row.addWidget(lo)
    row.addWidget(label("and", "caption"))
    row.addWidget(hi)
    holder.setLayout(row)
    return holder
