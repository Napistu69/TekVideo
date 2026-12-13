"""Where TekVideo keeps its own files.

Installed:  Windows %APPDATA%\\TekVideo    Linux/macOS ~/.config/tekvideo
Portable:   ./data beside the program, when a file named portable.flag sits next to the exe or --portable is given
TEKVIDEO_DATA_DIR overrides both (tests).
Nothing outside this folder is written, apart from screenshots in the folder you choose."""
from __future__ import annotations

import os
import sys
from pathlib import Path

PORTABLE_FLAG = "portable.flag"
_portable_forced = False


def set_portable(on: bool) -> None:
    global _portable_forced
    _portable_forced = bool(on)


def program_dir() -> Path:
    """Folder of TekVideo.exe when frozen, else the source checkout root (where app.py lives)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def is_portable() -> bool:
    return _portable_forced or (program_dir() / PORTABLE_FLAG).is_file()


def data_dir() -> Path:
    env = os.environ.get("TEKVIDEO_DATA_DIR")
    if env:
        p = Path(env)
    elif is_portable():
        p = program_dir() / "data"
    elif sys.platform == "win32":
        p = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "TekVideo"
    else:
        p = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tekvideo"
    p.mkdir(parents=True, exist_ok=True)
    return p


def settings_path() -> Path:
    return data_dir() / "settings.json"


def history_path() -> Path:
    return data_dir() / "history.db"


def playlists_dir() -> Path:
    p = data_dir() / "playlists"
    p.mkdir(parents=True, exist_ok=True)
    return p


def pictures_dir() -> Path:
    """The user's Pictures folder (follows a moved/OneDrive Pictures folder on Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            # FOLDERID_Pictures {33E28130-4E1E-4676-835A-98395C3BC3BB}
            fid = GUID(0x33E28130, 0x4E1E, 0x4676, (ctypes.c_ubyte * 8)(0x83, 0x5A, 0x98, 0x39, 0x5C, 0x3B, 0xC3, 0xBB))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path:
                    return Path(path)
        except Exception:  # noqa: BLE001  (fall back to the usual place)
            pass
    return Path.home() / "Pictures"


def default_screenshot_dir() -> Path:
    return pictures_dir() / "TekVideo"
