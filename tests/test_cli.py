"""Command line: --version, --diagnose (JSON and plain), and that no display is needed for either."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from tekvideo import APP_VERSION


def run(*args, env_extra=None):
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("QT_QPA_PLATFORM", None)                  # prove no window system is needed
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-m", "tekvideo", *args], capture_output=True, text=True, env=env,
                          timeout=120)


def test_version():
    p = run("--version")
    assert p.returncode == 0 and p.stdout.strip() == f"TekVideo {APP_VERSION}"


def test_diagnose_json(tmp_path):
    out = tmp_path / "diag.json"
    p = run("--diagnose", str(out))
    assert p.returncode == 0, p.stdout + p.stderr
    r = json.loads(out.read_text(encoding="utf-8"))
    assert json.loads(p.stdout) == r
    assert r["app"] == "TekVideo" and r["version"] == APP_VERSION and r["ok"] is True
    assert r["privacy"] == {"network_code": False, "telemetry": False, "update_check": False}
    assert r["engine"]["active"] in ("mpv", "qt") and r["engine"]["preference"] == "auto"
    assert r["qt"]["qt"].startswith("6.") and r["qt_multimedia"]["available"] is True
    assert r["paths"]["data_dir"] == os.environ["TEKVIDEO_DATA_DIR"]
    assert r["paths"]["history"].endswith("history.db") and r["paths"]["portable"] is False
    lm = r["libmpv"]
    if lm["available"]:
        assert lm["version"].startswith("mpv") and lm["license"] in ("LGPL", "GPL") and r["engine"]["active"] == "mpv"
        if lm["license"] == "GPL":
            assert any("GPL build that came from this system" in n for n in r["notes"])


def test_diagnose_plain_and_engine_preference(tmp_path):
    (tmp_path / "settings.json").write_text('{"engine": "qt"}', encoding="utf-8")
    p = run("--diagnose", "--plain", env_extra={"TEKVIDEO_DATA_DIR": str(tmp_path)})
    assert p.returncode == 0
    assert "TekVideo" in p.stdout and "Engine: qt (preference qt)" in p.stdout
    assert "Network code: none" in p.stdout


def test_diagnose_without_libmpv(tmp_path):
    p = run("--diagnose", env_extra={"TEKVIDEO_LIBMPV": str(tmp_path / "missing" / "libmpv-2.dll"),
                                     "LD_LIBRARY_PATH": str(tmp_path)})
    r = json.loads(p.stdout)
    assert p.returncode == 0 and r["engine"]["active"] in ("qt", "mpv")


def test_help():
    p = run("--help")
    assert p.returncode == 0 and "--diagnose" in p.stdout
