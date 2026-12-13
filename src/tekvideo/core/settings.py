"""TekVideo's own settings (settings.json in the data folder). The look lives in appearance.json (glass kit)."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .paths import settings_path

ENGINES = ("auto", "mpv", "qt")
ENGINE_LABELS = {"auto": "Auto (libmpv → Qt)", "mpv": "libmpv", "qt": "Qt Multimedia"}
REPEAT_MODES = ("off", "all", "one")


@dataclass
class Settings:
    engine: str = "auto"
    hwdec: bool = True
    auto_resume: bool = True
    resume_min_pct: int = 5
    resume_max_pct: int = 95
    screenshot_dir: str = ""          # "" = Pictures/TekVideo
    sub_scale: float = 1.0
    sub_delay: float = 0.0
    volume: int = 80
    muted: bool = False
    shuffle: bool = False
    repeat: str = "off"
    drawer_open: bool = True
    last_dir: str = ""
    window_zoomed: bool = False
    single_instance: bool = True      # open files in the running window
    path: str = ""

    @classmethod
    def load(cls, path: str | os.PathLike | None = None) -> "Settings":
        p = Path(path) if path else settings_path()
        s = cls(path=str(p))
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        if isinstance(data, dict):
            for f in fields(cls):
                if f.name == "path" or f.name not in data:
                    continue
                cur, new = getattr(s, f.name), data[f.name]
                if isinstance(cur, float) and isinstance(new, (int, float)) and not isinstance(new, bool):
                    setattr(s, f.name, float(new))
                elif type(new) is type(cur):
                    setattr(s, f.name, new)
        s.clamp()
        return s

    def clamp(self) -> None:
        self.volume = max(0, min(100, self.volume))
        self.resume_min_pct = max(0, min(50, self.resume_min_pct))
        self.resume_max_pct = max(self.resume_min_pct + 1, min(100, self.resume_max_pct))
        self.sub_scale = round(max(0.3, min(4.0, self.sub_scale)), 2)
        self.sub_delay = round(max(-600.0, min(600.0, self.sub_delay)), 2)
        if self.engine not in ENGINES:
            self.engine = "auto"
        if self.repeat not in REPEAT_MODES:
            self.repeat = "off"

    def save(self) -> None:
        self.clamp()
        p = Path(self.path) if self.path else settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".settings-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({k: v for k, v in asdict(self).items() if k != "path"}, fh, indent=2)
        os.replace(tmp, p)
