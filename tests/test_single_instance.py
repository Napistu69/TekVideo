"""One window per user: a second launch hands its files to the running TekVideo and exits."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import pytest

from conftest import pump

pytest.importorskip("PySide6.QtWidgets")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def start_gui(*args, env_extra=None):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=os.path.join(ROOT, "src"))
    env.update(env_extra or {})
    return subprocess.Popen([sys.executable, "-m", "tekvideo", *args], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_listening(name, secs=20) -> bool:
    from PySide6.QtNetwork import QLocalSocket
    end = time.monotonic() + secs
    while time.monotonic() < end:
        s = QLocalSocket()
        s.connectToServer(name)
        if s.waitForConnected(200):
            s.abort()
            return True
        time.sleep(0.1)
    return False


def history_paths():
    import sqlite3
    db = os.path.join(os.environ["TEKVIDEO_DATA_DIR"], "history.db")
    if not os.path.exists(db):
        return set()
    c = sqlite3.connect(db)
    try:
        return {os.path.basename(r[0]) for r in c.execute("select path from history")}
    finally:
        c.close()


@pytest.fixture
def name(qapp):
    from tekvideo.gui.single_instance import server_name
    return server_name()


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


def test_server_names_differ_for_portable_installed_and_user(monkeypatch, tmp_path):
    from tekvideo.core import paths
    from tekvideo.gui import single_instance as si
    monkeypatch.delenv("TEKVIDEO_DATA_DIR", raising=False)
    monkeypatch.setattr(paths, "is_portable", lambda: False)
    installed = si.server_name()
    monkeypatch.setattr(paths, "is_portable", lambda: True)
    portable = si.server_name()
    assert installed != portable and installed.endswith("-installed") and "-portable-" in portable
    monkeypatch.setattr(si, "_user", lambda: "someone-else")
    assert si.server_name() != portable


def test_second_launch_hands_file_over_and_exits(qapp, name, media, tmp_path):
    marker = tmp_path / "handed.txt"
    first = start_gui(str(media / "sample.mkv"), env_extra={"TEKVIDEO_TEST_MARKER": str(marker)})
    second = None
    try:
        assert wait_listening(name), "first instance did not start listening"
        second = start_gui(str(media / "sample.mp4"))
        assert second.wait(30) == 0, "second launch should hand over and exit 0"
        assert first.poll() is None, "first instance keeps running"
        # the running window now plays the handed-over file: it is the one saved in the resume history on close
    finally:
        stop(first)
        if second:
            stop(second)
    handed = [json.loads(l) for l in marker.read_text(encoding="utf-8").splitlines()]
    assert len(handed) == 1 and [os.path.basename(p) for p in handed[0]] == ["sample.mp4"]


def test_second_launch_hands_over_folder_and_several_files(qapp, name, media, tmp_path):
    folder = tmp_path / "clips"
    folder.mkdir()
    for f in ("sample.mkv", "sample.mp4"):
        (folder / f).write_bytes((media / f).read_bytes())
    first = start_gui(str(media / "sample.mkv"))
    try:
        assert wait_listening(name)
        p = start_gui(str(folder))
        assert p.wait(30) == 0
        p = start_gui(str(folder / "sample.mp4"), str(folder / "sample.mkv"))
        assert p.wait(30) == 0
        assert first.poll() is None
    finally:
        stop(first)


def test_toggle_off_opens_its_own_window(qapp, name, media):
    data = os.environ["TEKVIDEO_DATA_DIR"]
    with open(os.path.join(data, "settings.json"), "w", encoding="utf-8") as fh:
        json.dump({"single_instance": False}, fh)
    first = start_gui(str(media / "sample.mkv"))
    second = None
    try:
        assert wait_listening(name)
        second = start_gui(str(media / "sample.mp4"))
        time.sleep(6)
        assert second.poll() is None, "with the toggle off the second launch keeps its own window"
    finally:
        stop(first)
        if second:
            stop(second)


def test_stale_socket_is_recovered(qapp, name, media):
    if sys.platform == "win32":
        pytest.skip("named pipes disappear with the process; no stale socket on Windows")
    # a listener that dies without cleaning up leaves its socket file behind
    code = ("import sys, os, time; from PySide6.QtCore import QCoreApplication; from PySide6.QtNetwork import QLocalServer;"
            "app = QCoreApplication([]); s = QLocalServer(); assert s.listen(sys.argv[1]); print('up', flush=True); time.sleep(60)")
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    dead = subprocess.Popen([sys.executable, "-c", code, name], env=env, stdout=subprocess.PIPE, text=True)
    assert dead.stdout.readline().strip() == "up"
    dead.kill()
    dead.wait()
    from PySide6.QtNetwork import QLocalServer
    first = start_gui(str(media / "sample.mkv"))
    try:
        assert wait_listening(name), "the first instance did not recover the stale socket"
        p = start_gui(str(media / "sample.mp4"))
        assert p.wait(30) == 0, "a later launch is accepted by the recovered instance"
        assert first.poll() is None
    finally:
        stop(first)
    QLocalServer.removeServer(name)


def test_diagnose_and_version_are_not_blocked_by_running_instance(qapp, name, media):
    first = start_gui(str(media / "sample.mkv"))
    try:
        assert wait_listening(name)
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        for args in (["--version"], ["--diagnose"]):
            p = subprocess.run([sys.executable, "-m", "tekvideo", *args], env=env, capture_output=True, text=True, timeout=60)
            assert p.returncode == 0, p.stderr
        assert first.poll() is None
    finally:
        stop(first)
