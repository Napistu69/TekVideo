"""External subtitles: find matching files beside a video, and a small SRT/VTT/ASS reader for the Qt fallback.

libmpv renders subtitles itself (libass: full ASS styling, SRT, WebVTT, PGS). The reader below is only used when
TekVideo runs on the Qt Multimedia fallback, which cannot load external subtitle files on its own."""
from __future__ import annotations

import os
import re
from bisect import bisect_right
from dataclasses import dataclass

SUB_EXTS = frozenset({".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup"})
SUB_FOLDERS = ("subs", "subtitles", "sub")


def is_subtitle(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUB_EXTS


def find_external_subs(video: str) -> list[str]:
    """Subtitle files whose name starts with the video's name (movie.srt, movie.en.srt, movie.English.ass),
    in the video's folder or a Subs/Subtitles folder next to it. Sorted, exact name first."""
    folder = os.path.dirname(os.path.abspath(video))
    stem = os.path.splitext(os.path.basename(video))[0].casefold()
    found: list[str] = []
    dirs = [folder]
    try:
        dirs += [os.path.join(folder, d) for d in os.listdir(folder)
                 if d.casefold() in SUB_FOLDERS and os.path.isdir(os.path.join(folder, d))]
    except OSError:
        return []
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            base, ext = os.path.splitext(n)
            if ext.lower() not in SUB_EXTS:
                continue
            b = base.casefold()
            if b == stem or any(b.startswith(stem + sep) for sep in (".", "_", " ", "-")):
                found.append(os.path.join(d, n))
    return sorted(set(found), key=lambda p: (os.path.splitext(os.path.basename(p))[0].casefold() != stem,
                                             os.path.dirname(p) != folder, p.casefold()))


@dataclass
class Cue:
    start: float
    end: float
    text: str


_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def _ts(s: str) -> float:
    m = _TS.search(s)
    if not m:
        raise ValueError(s)
    h, mi, se, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def _read_text(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc == "utf-16" and not raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


_TAG = re.compile(r"<[^>]+>|\{[^}]*\}")


def parse_srt_vtt(text: str) -> list[Cue]:
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = [ln for ln in block.strip().split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            if "-->" in ln:
                a, b = ln.split("-->", 1)
                try:
                    start, end = _ts(a), _ts(b)
                except ValueError:
                    break
                body = _TAG.sub("", "\n".join(lines[i + 1:])).strip()
                if body:
                    cues.append(Cue(start, end, body))
                break
    return sorted(cues, key=lambda c: c.start)


def parse_ass(text: str) -> list[Cue]:
    cues: list[Cue] = []
    fmt: list[str] | None = None
    for ln in text.replace("\r\n", "\n").split("\n"):
        if ln.startswith("Format:") and fmt is None and "Text" in ln and "Start" in ln:
            fmt = [f.strip().lower() for f in ln[7:].split(",")]
        elif ln.startswith("Dialogue:") and fmt:
            parts = ln[9:].split(",", len(fmt) - 1)
            if len(parts) < len(fmt):
                continue
            rec = dict(zip(fmt, parts))
            body = _TAG.sub("", rec.get("text", "")).replace("\\N", "\n").replace("\\n", "\n").strip()
            try:
                cues.append(Cue(_ts(rec["start"]), _ts(rec["end"]), body))
            except (KeyError, ValueError):
                continue
    return sorted(cues, key=lambda c: c.start)


def load_cues(path: str) -> list[Cue]:
    ext = os.path.splitext(path)[1].lower()
    text = _read_text(path)
    if ext in (".ass", ".ssa"):
        return parse_ass(text)
    if ext in (".srt", ".vtt"):
        return parse_srt_vtt(text)
    return []


class CueTrack:
    """Fast lookup of the cue text showing at a given time (with a delay in seconds)."""

    def __init__(self, cues: list[Cue], name: str = ""):
        self.cues = cues
        self.name = name
        self.starts = [c.start for c in cues]

    def text_at(self, t: float, delay: float = 0.0) -> str:
        t -= delay
        i = bisect_right(self.starts, t)
        out = []
        for c in self.cues[max(0, i - 8):i]:
            if c.start <= t < c.end:
                out.append(c.text)
        return "\n".join(out)
