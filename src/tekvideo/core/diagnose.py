"""No-window self-check: tekvideo --diagnose [out.json] [--plain]

Reports the app version, which playback engine would be used, libmpv (path, version, LGPL or GPL build, features),
Qt and Qt Multimedia, the data/history paths (portable or installed) and platform/DPI facts. Needs no display and
goes nowhere online. Exit 0 = at least one playback engine is usable."""
from __future__ import annotations

import json
import os
import platform
import sys
import time


def report() -> dict:
    from .. import APP_NAME, APP_VERSION, URL_GITHUB
    from . import paths
    from .settings import Settings
    r: dict = {"app": APP_NAME, "version": APP_VERSION, "time": time.strftime("%Y-%m-%d %H:%M:%S %z"),
               "python": platform.python_version(), "platform": platform.platform(), "machine": platform.machine(),
               "frozen": bool(getattr(sys, "frozen", False)), "source": URL_GITHUB,
               "privacy": {"network_code": False, "telemetry": False, "update_check": False}}
    settings = Settings.load()
    r["paths"] = {"portable": paths.is_portable(), "data_dir": str(paths.data_dir()),
                  "settings": str(paths.settings_path()), "history": str(paths.history_path()),
                  "playlists": str(paths.playlists_dir()), "program_dir": str(paths.program_dir())}
    # Qt (imports only; no window, no display needed)
    try:
        from PySide6 import QtCore, __version__ as pyside_version
        r["qt"] = {"qt": QtCore.qVersion(), "pyside6": pyside_version,
                   "high_dpi": "per-monitor DPI aware (Qt 6), scale factor rounding: PassThrough",
                   "env": {k: v for k, v in os.environ.items() if k.startswith("QT_") and "SCALE" in k}}
    except ImportError as exc:
        r["qt"] = {"error": str(exc)}
    from ..engine import mpv_ctypes, select
    try:
        r["qt_multimedia"] = {"available": select.qt_available()}
    except Exception as exc:  # noqa: BLE001
        r["qt_multimedia"] = {"available": False, "error": str(exc)}
    try:
        info = mpv_ctypes.build_info()
    except Exception as exc:  # noqa: BLE001
        info = {"available": mpv_ctypes.load_library() is not None, "error": f"{type(exc).__name__}: {exc}"}
    info.pop("configuration", None) if not info.get("configuration") else None
    r["libmpv"] = info
    if info.get("license") == "GPL":
        r.setdefault("notes", []).append("This libmpv is a GPL build that came from this system, not from TekVideo. "
                                         "TekVideo releases only ship an LGPL libmpv.")
    r["engine"] = {"preference": settings.engine, "active": select.resolve(settings.engine),
                   "hwdec": "auto-safe (d3d11va on Windows, software fallback)" if settings.hwdec else "off"}
    r["ok"] = r["engine"]["active"] in ("mpv", "qt")
    return r


def plain_text(r: dict) -> str:
    mpv = r.get("libmpv", {})
    lines = [f"{r.get('app')} {r.get('version')}",
             f"Engine: {r.get('engine', {}).get('active')} (preference {r.get('engine', {}).get('preference')})",
             f"libmpv: {mpv.get('version') or 'not found'} {('[' + mpv['license'] + ']') if mpv.get('license') else ''}",
             f"        {mpv.get('path', '')}",
             f"Qt: {r.get('qt', {}).get('qt')}  Qt Multimedia: {r.get('qt_multimedia', {}).get('available')}",
             f"Data folder: {r.get('paths', {}).get('data_dir')} (portable: {r.get('paths', {}).get('portable')})",
             f"Platform: {r.get('platform')}",
             "Network code: none. Telemetry: none. Update check: none.",
             f"OK: {r.get('ok')}"]
    return "\n".join(lines)


def run(out_path: str | None = None, plain: bool = False) -> int:
    try:
        r = report()
    except Exception as exc:  # noqa: BLE001
        r = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    text = json.dumps(r, indent=2, ensure_ascii=False)
    if out_path:
        try:
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
    try:
        sys.stdout.write((plain_text(r) if plain else text) + "\n")
        sys.stdout.flush()
    except (AttributeError, OSError, ValueError):   # windowed exe: no console
        pass
    return 0 if r.get("ok") else 2
