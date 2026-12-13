"""Start TekVideo: the Qt application, the glass look (appearance.json) and the main window.

    TekVideo.exe [video-or-folder]
    TekVideo.exe --smoke-screenshot out.png [--theme jungle] [--video f] [--drawer chapters] [--settings] [--about]
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

from .. import APP_NAME, APP_USER_MODEL_ID, APP_VERSION


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:  # noqa: BLE001  (cosmetic only)
        pass


def _opt(argv: list[str], name: str, default: str | None = None) -> str | None:
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            return argv[i + 1]
    return default


def make_app():
    # Crisp 4K: Qt 6 is per-monitor DPI aware; keep fractional scale factors (150 %) exact instead of rounding.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication([sys.argv[0] if sys.argv else APP_NAME])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("TekTribe")
    app.setStyle("Fusion")
    from .window import asset_path
    if os.path.isfile(asset_path("tekvideo.png")):
        app.setWindowIcon(QIcon(asset_path("tekvideo.png")))
    if sys.platform.startswith("linux"):
        import locale
        try:
            locale.setlocale(locale.LC_NUMERIC, "C")      # libmpv needs C number formatting
        except locale.Error:
            pass
    return app


def pump(app, secs: float = 0.2):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def smoke_screenshot(argv: list[str]) -> int:
    out = _opt(argv, "--smoke-screenshot")
    theme = _opt(argv, "--theme", "ember")
    size = _opt(argv, "--size", "1600x900")
    video = _opt(argv, "--video")
    w, h = (int(x) for x in size.lower().split("x"))
    os.environ.setdefault("TEKVIDEO_DATA_DIR", tempfile.mkdtemp(prefix="tekvideo-smoke-"))
    app = make_app()
    from .theme import Appearance, ThemeManager, set_manager
    from .theme.manager import manager
    from .theme.wheel import install_wheel_router
    set_manager(ThemeManager(Appearance(theme=theme), None))
    manager().apply(app)
    install_wheel_router()
    from ..core.settings import Settings
    from .window import PlayerWindow
    win = PlayerWindow(Settings.load(), headless=True, interactive=False)
    win.resize(w, h)
    win.show()
    pump(app, 0.3)
    if video:
        win.open_any(video)
        pump(app, 1.2)
        win.backend.pause()
        win.seek(float(_opt(argv, "--at", "2.0")))
        pump(app, 0.8)
        if "--ab" in argv:
            win.seek(1.0); pump(app, 0.3); win.cycle_ab(); win.seek(6.0); pump(app, 0.3); win.cycle_ab()
            win.seek(float(_opt(argv, "--at", "2.0"))); pump(app, 0.5)
    tab = _opt(argv, "--drawer")
    if tab:
        win.set_drawer_tab(tab)
    if "--settings" in argv:
        win.open_settings(_opt(argv, "--settings", "appearance") or "appearance")
    if "--about" in argv:
        win.navigate("about")
    pump(app, 0.6)
    img = win.grab()
    ok = img.save(out)
    print(f"{'wrote' if ok else 'FAILED to write'} {out} ({img.width()}x{img.height()}) engine={win.engine_label()}")
    win.close()
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--smoke-screenshot" in argv:
        return smoke_screenshot(argv)
    set_windows_app_id()
    app = make_app()
    from ..core.paths import data_dir
    from ..core.settings import Settings
    from .theme.manager import install
    from .theme.wheel import install_wheel_router
    install(data_dir())
    install_wheel_router()
    from .window import PlayerWindow
    settings = Settings.load()
    targets = [os.path.abspath(a) for a in argv if not a.startswith("--") and os.path.exists(a)]
    from .single_instance import InstanceServer, server_name, send_to_running
    name = server_name()
    if settings.single_instance and send_to_running(name, targets):
        return 0                                   # handed over to the running window
    server = InstanceServer(name)
    if not server.listen() and settings.single_instance and send_to_running(name, targets):
        return 0                                   # another launch won the race and is listening now
    win = PlayerWindow(settings)
    server.received.connect(win.open_from_other_instance)
    win.instance_server = server
    app.aboutToQuit.connect(server.close)
    win.showMaximized() if settings.window_zoomed else win.show()
    if targets:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(50, lambda: win.handle_drop(targets) if len(targets) > 1 else win.open_any(targets[0]))
    return app.exec()
