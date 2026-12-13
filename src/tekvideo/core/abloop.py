"""A-B loop as a tiny state machine: L sets A, then B, then clears. Pure logic, used by both engines."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ABLoop:
    a: float | None = None
    b: float | None = None

    @property
    def state(self) -> str:
        if self.a is None:
            return "off"
        return "a" if self.b is None else "active"

    def cycle(self, position: float) -> "ABLoop":
        """Off -> A set at position -> loop A..B active -> off. B before A swaps them; a zero-length loop is ignored."""
        if self.a is None:
            return ABLoop(a=max(0.0, position))
        if self.b is None:
            a, b = sorted((self.a, max(0.0, position)))
            if b - a < 0.05:
                return self
            return ABLoop(a, b)
        return ABLoop()

    def wrap(self, position: float) -> float | None:
        """Where to jump when playback reaches B (None = keep playing)."""
        if self.state == "active" and position >= self.b:
            return self.a
        return None

    def label(self) -> str:
        from .timefmt import fmt_time
        if self.state == "off":
            return "A-B loop: off"
        if self.state == "a":
            return f"A-B loop: A at {fmt_time(self.a)} (press L again for B)"
        return f"A-B loop: {fmt_time(self.a)} → {fmt_time(self.b)}"
