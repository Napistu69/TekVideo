"""Pick the playback engine: Auto tries libmpv first, then Qt Multimedia."""
from __future__ import annotations

import os

from . import mpv_ctypes


def mpv_available() -> bool:
    return mpv_ctypes.load_library() is not None


def qt_available() -> bool:
    from .qt_backend import AVAILABLE
    return AVAILABLE


def headless_platform() -> bool:
    """No real windowing system (tests, --smoke-screenshot): libmpv runs headless and frames are painted."""
    plat = os.environ.get("QT_QPA_PLATFORM", "")
    if plat.split(":")[0] in ("offscreen", "minimal", "vnc"):
        return True
    try:
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.platformName() in ("offscreen", "minimal")
    except Exception:  # noqa: BLE001
        return False


def resolve(preference: str) -> str:
    """'mpv' or 'qt' for a preference of auto / mpv / qt (falls back when the wanted engine is missing)."""
    if preference in ("auto", "mpv") and mpv_available():
        return "mpv"
    if qt_available():
        return "qt"
    return "mpv" if mpv_available() else "none"


def create(preference: str, parent=None, wid: int | None = None, hwdec: bool = True, headless: bool | None = None):
    kind = resolve(preference)
    notes = []
    if preference == "mpv" and kind != "mpv":
        notes.append("libmpv was not found, so TekVideo is using Qt Multimedia.")
    if kind == "mpv":
        from .mpv_backend import MpvBackend
        hl = headless_platform() if headless is None else headless
        try:
            return MpvBackend(parent, wid=None if hl else wid, headless=hl, hwdec=hwdec), notes
        except Exception as exc:  # noqa: BLE001
            notes.append(f"libmpv failed to start ({exc}); using Qt Multimedia.")
            if not qt_available():
                raise
    from .qt_backend import QtMultimediaBackend
    return QtMultimediaBackend(parent), notes
