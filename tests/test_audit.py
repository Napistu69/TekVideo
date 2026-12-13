"""Licence and network audit: TekVideo itself must stay MIT, offline and free of GPL parts."""
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src", "tekvideo")


def py_files():
    for d, _, files in os.walk(SRC):
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(d, f)


NET = re.compile(r"^\s*(import|from)\s+(socket|ssl|urllib|http|requests|httpx|aiohttp|ftplib|smtplib|websocket|"
                 r"PySide6\.QtNetwork|PySide6\.QtWebEngine\w*|PySide6\.QtWebSockets)\b", re.M)
# QtNetwork also holds QLocalServer/QLocalSocket: named pipes and Unix sockets between programs on this computer,
# never a network connection. Only this one file may import QtNetwork, and only those two names.
LOCAL_IPC = re.compile(r"^from PySide6\.QtNetwork import QLocalServer, QLocalSocket$", re.M)


def test_no_network_code_in_tekvideo():
    hits = [p for p in py_files() if NET.search(open(p, encoding="utf-8").read())]
    assert [os.path.basename(p) for p in hits] in ([], ["single_instance.py"]), hits
    for p in hits:
        t = open(p, encoding="utf-8").read()
        assert LOCAL_IPC.search(t), p
        for banned in ("QTcpSocket", "QTcpServer", "QUdpSocket", "QHostAddress", "QNetworkProxy", "QSslSocket"):
            assert banned not in t, (p, banned)
    for p in py_files():
        t = open(p, encoding="utf-8").read()
        assert "QNetworkAccessManager" not in t and "QWebEngine" not in t, p


def test_no_python_mpv_or_gpl_python_deps():
    for p in py_files():
        assert not re.search(r"^\s*(import mpv|from mpv )", open(p, encoding="utf-8").read(), re.M), p
    deps = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    block = deps.split("dependencies", 1)[1].split("]", 1)[0]
    names = sorted(re.findall(r'"([A-Za-z0-9_.-]+)', block))
    assert names == ["PySide6-Addons", "PySide6-Essentials"], names
    reqs = open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read().lower()
    assert "python-mpv" not in reqs and "mpv" not in reqs.replace("libmpv", "")


def test_imports_do_not_pull_network_modules():
    # PySide6.QtMultimedia's binding loads the QtNetwork module as a type dependency; TekVideo never uses it
    # (test_no_network_code_in_tekvideo checks the source). Everything that could actually talk to the web is checked here.
    code = ("import sys, os; os.environ['QT_QPA_PLATFORM']='offscreen';"
            "import tekvideo.entry, tekvideo.gui.window, tekvideo.engine.mpv_backend, tekvideo.engine.qt_backend;"
            "bad=[m for m in ('ssl','urllib.request','http.client','requests','PySide6.QtWebEngineCore') if m in sys.modules];"
            "print(','.join(bad))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "", "network modules imported: " + out.stdout


def test_license_files_and_notices():
    lic = open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read()
    assert lic.startswith("MIT License") and "Napištu" in lic
    tp = open(os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), encoding="utf-8").read()
    for name in ("libmpv", "FFmpeg", "libplacebo", "libass", "dav1d", "PySide6", "LGPL-3.0", "LGPL-2.1"):
        assert name in tp, name
    for f in ("README.md", "CHANGELOG.md", "NOTICE"):
        assert os.path.getsize(os.path.join(ROOT, f)) > 100
    import tekvideo
    assert "## " + tekvideo.APP_VERSION in open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()


def test_libmpv_build_recipe_is_lgpl_and_offline():
    lines = [l for l in open(os.path.join(ROOT, "scripts", "build_libmpv.sh"), encoding="utf-8")
             if not l.lstrip().startswith("#")]
    body = "".join(lines)
    assert "-Dgpl=false" in body and "--disable-network" in body
    for bad in ("--enable-gpl", "--enable-nonfree", "--enable-version3", "-Drubberband=enabled", "-Dlibcurl=enabled"):
        assert bad not in body, bad
    for off in ("-Drubberband=disabled", "-Dlibcurl=disabled", "-Dlua=disabled", "-Djavascript=disabled"):
        assert off in body, off
    wf = open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8").read()
    assert "check_libmpv.py" in wf and "--enable-gpl" not in wf


def test_installer_is_per_user_and_reversible():
    iss = open(os.path.join(ROOT, "packaging", "tekvideo.iss"), encoding="utf-8").read()
    assert "PrivilegesRequired=lowest" in iss and "HKLM" not in iss and "HKCR" not in iss
    assert 'Name: "openwith"' in iss and "Flags: unchecked" in iss and "uninsdelete" in iss


@pytest.mark.mpv
def test_release_gate_passes_on_lgpl_build():
    lib = os.environ.get("TEKVIDEO_LGPL_LIBMPV")
    if not lib or not os.path.exists(lib):
        pytest.skip("set TEKVIDEO_LGPL_LIBMPV to the LGPL libmpv build")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_libmpv.py"), lib],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr


def test_release_gate_refuses_a_missing_dll_instead_of_using_another(tmp_path):
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_libmpv.py"),
                          str(tmp_path / "vendor" / "libmpv-2.dll")], capture_output=True, text=True, timeout=120)
    assert out.returncode != 0
    assert "no file at" in out.stdout + out.stderr


def test_test_media_is_in_the_repository():
    """CI only has what git tracks: an ignore rule once hid tests/data and every media test broke there."""
    import shutil
    if shutil.which("git") is None or not os.path.isdir(os.path.join(ROOT, ".git")):
        pytest.skip("not a git checkout")
    for f in ("tests/data/sample.mkv", "tests/data/sample.mp4"):
        out = subprocess.run(["git", "check-ignore", "--no-index", "-q", f], cwd=ROOT)
        assert out.returncode == 1, f"{f} is ignored by .gitignore"
