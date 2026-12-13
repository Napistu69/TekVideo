"""Local resume history in SQLite (history.db in the data folder). Never leaves this computer.

One row per file, keyed by its full path plus its size, so a replaced file with the same name starts fresh."""
from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    key TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    size INTEGER NOT NULL,
    position REAL NOT NULL DEFAULT 0,
    duration REAL NOT NULL DEFAULT 0,
    aid TEXT NOT NULL DEFAULT '',
    sid TEXT NOT NULL DEFAULT '',
    speed REAL NOT NULL DEFAULT 1.0,
    updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS history_updated ON history(updated);
"""


@dataclass
class Entry:
    path: str
    position: float
    duration: float
    aid: str
    sid: str
    speed: float
    updated: float

    @property
    def fraction(self) -> float:
        return self.position / self.duration if self.duration > 0 else 0.0


def file_key(path: str) -> str:
    full = os.path.normcase(os.path.abspath(path))
    try:
        size = os.path.getsize(path)
    except OSError:
        size = -1
    return f"{full}|{size}"


def should_resume(position: float, duration: float, min_pct: float = 5, max_pct: float = 95) -> bool:
    """Resume only when the saved spot is past min_pct and before max_pct of the file."""
    if duration <= 0 or position <= 0:
        return False
    pct = 100.0 * position / duration
    return min_pct <= pct <= max_pct


class History:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path))
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def save(self, path: str, position: float, duration: float, aid: str = "", sid: str = "",
             speed: float = 1.0) -> None:
        try:
            size = os.path.getsize(path)
        except OSError:
            size = -1
        self.db.execute(
            "INSERT INTO history(key, path, size, position, duration, aid, sid, speed, updated) "
            "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET position=excluded.position, "
            "duration=excluded.duration, aid=excluded.aid, sid=excluded.sid, speed=excluded.speed, "
            "updated=excluded.updated",
            (file_key(path), os.path.abspath(path), size, float(position), float(duration), str(aid), str(sid),
             float(speed), time.time()))
        self.db.commit()

    def get(self, path: str) -> Entry | None:
        row = self.db.execute("SELECT path, position, duration, aid, sid, speed, updated FROM history WHERE key=?",
                              (file_key(path),)).fetchone()
        return Entry(*row) if row else None

    def recent(self, limit: int = 20) -> list[Entry]:
        rows = self.db.execute("SELECT path, position, duration, aid, sid, speed, updated FROM history "
                               "ORDER BY updated DESC LIMIT ?", (limit,)).fetchall()
        return [Entry(*r) for r in rows]

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM history").fetchone()[0]

    def clear(self) -> None:
        self.db.execute("DELETE FROM history")
        self.db.commit()
