"""Time labels like 1:02:03 or 4:05."""
from __future__ import annotations


def fmt_time(seconds: float | None, force_hours: bool = False) -> str:
    if seconds is None or seconds != seconds or seconds < 0:
        seconds = 0.0
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h or force_hours:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"
