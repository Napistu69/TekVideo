# PyInstaller spec for TekVideo (one-folder build, windowed).
#   pyinstaller packaging/tekvideo.spec --noconfirm
# Put the verified LGPL libmpv-2.dll and its DLLs in vendor/libmpv/bin first (CI does this; see release.yml).
import glob
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
VENDOR = os.environ.get("TEKVIDEO_VENDOR", os.path.join(ROOT, "vendor", "libmpv", "bin"))

binaries = [(p, ".") for p in sorted(glob.glob(os.path.join(VENDOR, "*.dll")))]
datas = [
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "LICENSE"), "."),
    (os.path.join(ROOT, "NOTICE"), "."),
    (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "."),
    (os.path.join(ROOT, "README.md"), "."),
    (os.path.join(ROOT, "CHANGELOG.md"), "."),
]
lic = os.path.join(ROOT, "vendor", "licenses")
if os.path.isdir(lic):
    datas.append((lic, "licenses"))

# Qt parts TekVideo never uses. (QtNetwork stays: Qt Multimedia needs it as a library, TekVideo never calls it.)
excludes = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
            "PySide6.QtWebSockets", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSql",
            "PySide6.QtPdf", "PySide6.QtHttpServer", "PySide6.QtRemoteObjects", "urllib3", "requests"]

a = Analysis([os.path.join(ROOT, "app.py")], pathex=[os.path.join(ROOT, "src")], binaries=binaries, datas=datas,
             hiddenimports=["PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtSvg"],
             excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="TekVideo", console=False,
          icon=os.path.join(ROOT, "assets", "tekvideo.ico"), version=None, upx=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="tekvideo-cli", console=True,
          icon=os.path.join(ROOT, "assets", "tekvideo.ico"), upx=False)
coll = COLLECT(exe, cli, a.binaries, a.datas, name="TekVideo", upx=False)
