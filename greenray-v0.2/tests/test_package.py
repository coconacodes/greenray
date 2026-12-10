"""Module 12: packaging config (the Windows .exe itself is built on the laptop)."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from tests.conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import package  # noqa: E402


def _frozen_paths(tmp_path):
    code = (f"import sys; sys.frozen = True; sys.executable = {str(tmp_path / 'GreenRay.exe')!r}; "
            "sys._MEIPASS = " + repr(str(tmp_path / "_internal")) + "; "
            "from greenray import config; print(config.LOGS_DIR); print(config.REPORTS_DIR); "
            "print(config.RULES_PATH)")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GREENRAY_")}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    return [line.strip() for line in out.stdout.splitlines()]


def test_frozen_build_writes_next_to_exe(tmp_path):
    logs, reports, rules = _frozen_paths(tmp_path)
    assert logs == str(tmp_path / "logs")
    assert reports == str(tmp_path / "reports")
    assert rules == str(tmp_path / "_internal" / "rulebook" / "rules.yaml")   # read-only data in bundle


def test_pyinstaller_args_bundle_everything():
    args = package.pyinstaller_args()
    joined = " ".join(args)
    for src, dst in package.DATA:
        assert f"{ROOT / src}{os.pathsep}{dst}" in args
    for flag in ("--onedir", "--windowed", "--noconfirm"):
        assert flag in args
    assert "rapidocr_onnxruntime" in joined
    i = args.index("--name")
    assert args[i + 1] == "GreenRay"
    assert "pkg_resources" in args                      # excluded (see package.py)


def test_pyinstaller_pinned():
    PyInstaller = pytest.importorskip("PyInstaller")
    assert PyInstaller.__version__ == package.PYINSTALLER_PIN


def test_headless_output_redirect_when_no_console(tmp_path):
    env = {**os.environ, "GREENRAY_LOGS": str(tmp_path / "logs")}
    code = ("import sys, runpy; sys.stdout = None; sys.stderr = None; "
            "sys.argv = ['GreenRay', '--image', " + repr(str(ROOT / "mocks" / "mock_01_water.png"))
            + ", '--headless']; runpy.run_path(" + repr(str(ROOT / "scripts" / "greenray_main.py"))
            + ", run_name='__main__')")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env=env, timeout=120)
    assert out.returncode == 0, out.stderr
    text = (tmp_path / "logs" / "headless_output.txt").read_text(encoding="utf-8")
    assert "r4a_001" in text and "Network guard: 0 calls attempted." in text


@pytest.mark.skipif(not package.EXE.is_file(), reason="no packaged build in dist/ (run scripts/package.py)")
def test_packaged_build_smoke():
    ok, secs, out = package.smoke_test()
    assert ok, out[-1500:]
