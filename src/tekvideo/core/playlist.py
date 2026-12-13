"""Folder playlists: natural sorting ("Episode 2" before "Episode 10"), shuffle and repeat."""
from __future__ import annotations

import os
import random
import re
from dataclasses import dataclass, field

VIDEO_EXTS = frozenset(
    ".mp4 .m4v .mkv .webm .mov .avi .wmv .flv .mpg .mpeg .m2ts .mts .ts .vob .ogv .3gp .3g2 .divx .asf .rm .rmvb "
    ".f4v .mxf .y4m".split())
AUDIO_EXTS = frozenset(".mp3 .m4a .aac .flac .wav .ogg .opus .wma .mka".split())
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS
_NUM = re.compile(r"(\d+)")


def natural_key(name: str) -> tuple:
    """Sort key that compares the numbers inside names as numbers, case-insensitively."""
    base = os.path.basename(name)
    parts = _NUM.split(base.casefold())
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts if p != "")


def is_media(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in MEDIA_EXTS


def folder_media(folder: str) -> list[str]:
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    files = [os.path.join(folder, n) for n in names if is_media(n) and os.path.isfile(os.path.join(folder, n))]
    return sorted(files, key=natural_key)


@dataclass
class Playlist:
    items: list[str] = field(default_factory=list)
    index: int = -1
    shuffle: bool = False
    repeat: str = "off"            # off | all | one
    seed: int = 0
    _order: list[int] = field(default_factory=list, repr=False)

    @classmethod
    def for_file(cls, path: str, **kw) -> "Playlist":
        """The file plus its media siblings in the same folder, naturally sorted; the file is current."""
        items = folder_media(os.path.dirname(os.path.abspath(path))) or [os.path.abspath(path)]
        ap = os.path.abspath(path)
        if ap not in items:
            items = sorted(items + [ap], key=natural_key)
        pl = cls(items=items, **kw)
        pl.index = items.index(ap)
        pl._reorder()
        return pl

    @classmethod
    def for_folder(cls, folder: str, **kw) -> "Playlist":
        pl = cls(items=folder_media(folder), **kw)
        pl.index = 0 if pl.items else -1
        pl._reorder()
        return pl

    @property
    def current(self) -> str | None:
        return self.items[self.index] if 0 <= self.index < len(self.items) else None

    def set_shuffle(self, on: bool, seed: int | None = None) -> None:
        self.shuffle = on
        if seed is not None:
            self.seed = seed
        self._reorder()

    def _reorder(self) -> None:
        order = list(range(len(self.items)))
        if self.shuffle and order:
            rest = [i for i in order if i != self.index]
            random.Random(self.seed).shuffle(rest)
            order = ([self.index] if 0 <= self.index < len(self.items) else []) + rest
        self._order = order

    def _pos(self) -> int:
        try:
            return self._order.index(self.index)
        except ValueError:
            return -1

    def next_index(self, auto: bool = True) -> int | None:
        """Index to play after the current one. auto=True means the file ended by itself (repeat-one applies)."""
        if not self.items:
            return None
        if auto and self.repeat == "one":
            return self.index
        pos = self._pos() + 1
        if pos >= len(self._order):
            if self.repeat == "all" or (self.repeat == "one" and not auto):
                return self._order[0]
            return None
        return self._order[pos]

    def prev_index(self) -> int | None:
        if not self.items:
            return None
        pos = self._pos() - 1
        if pos < 0:
            return self._order[-1] if self.repeat == "all" else None
        return self._order[pos]

    def go(self, index: int | None) -> str | None:
        if index is None or not 0 <= index < len(self.items):
            return None
        self.index = index
        return self.current
