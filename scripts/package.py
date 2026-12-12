"""Build the packaged app with PyInstaller 6.6.0 (Module 12).

    venv\\Scripts\\python scripts\\package.py            build dist\\GreenRay\\GreenRay.exe, then smoke-test it
    venv\\Scripts\\python scripts\\package.py --no-test  build only

One-folder, windowed build (no console window). The rulebook, mock packs,
fonts, docs and the OCR models are bundled, so the app runs with no Python
installed and no network. logs\\ and reports\\ are written next to GreenRay.exe.

The smoke test runs the built app on mocks/mock_01_water.png with --headless
--fixpack and checks for the RED flag, a complete fix pack folder (deleted
afterwards) and "Network guard: 0 calls attempted." The result goes to the
"package" section of docs/RESULTS.md.

If the build fails twice, do not keep retrying on demo day: ship the
development build (run_greenray.bat) and say so in docs/DISCLOSURES.md.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools._common import machine_name, today, write_section  # noqa: E402

PYINSTALLER_PIN = "6.6.0"
NAME = "GreenRay"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
EXE = DIST / NAME / (f"{NAME}.exe" if sys.platform.startswith("win") else NAME)
DATA = [("rulebook", "rulebook"), ("mocks", "mocks"), ("assets", "assets"), ("docs", "docs"),
        ("greenray/models_cache", "greenray/models_cache")]
# pkg_resources: unused by GreenRay; its PyInstaller 6.6 runtime hook crashes with newer
# setuptools ("No module named 'jaraco'"), so it is left out of the bundle.
EXCLUDES = ["pkg_resources", "tkinter", "matplotlib", "IPython", "pytest", "pytestqt", "PyInstaller",
            "onnxruntime.transformers", "onnxruntime.quantization", "onnxruntime.tools",
            "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
            "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtPdf"]


def check_ready() -> list[str]:
    problems = []
    try:
        import PyInstaller
        if PyInstaller.__version__ != PYINSTALLER_PIN:
            problems.append(f"PyInstaller {PyInstaller.__version__} installed; pinned {PYINSTALLER_PIN}")
    except ImportError:
        problems.append(f"PyInstaller missing: pip install pyinstaller=={PYINSTALLER_PIN}")
    models = ROOT / "greenray" / "models_cache"
    if not models.is_dir() or len(list(models.glob("*.onnx"))) < 3:
        problems.append("greenray/models_cache is empty: run python -m greenray.setup_models")
    if sys.version_info[:2] != (3, 11):
        problems.append(f"Python {sys.version.split()[0]}; GreenRay is pinned to 3.11")
    return problems


def pyinstaller_args() -> list[str]:
    sep = os.pathsep
    args = [str(ROOT / "scripts" / "greenray_main.py"), "--name", NAME, "--onedir", "--windowed",
            "--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(BUILD),
            "--specpath", str(BUILD), "--paths", str(ROOT),
            "--collect-data", "rapidocr_onnxruntime", "--collect-submodules", "greenray",
            "--hidden-import", "PySide6.QtSvg"]
    for src, dst in DATA:
        args += ["--add-data", f"{ROOT / src}{sep}{dst}"]
    for mod in EXCLUDES:
        args += ["--exclude-module", mod]
    return args


def build() -> tuple[bool, float, str]:
    import PyInstaller.__main__
    t0 = time.perf_counter()
    try:
        PyInstaller.__main__.run(pyinstaller_args())
    except SystemExit as e:              # PyInstaller exits on error
        if e.code not in (0, None):
            return False, time.perf_counter() - t0, f"PyInstaller exited with {e.code}"
    except Exception as e:  # noqa: BLE001 - report any build error
        return False, time.perf_counter() - t0, f"{type(e).__name__}: {e}"
    ok = EXE.is_file()
    return ok, time.perf_counter() - t0, "" if ok else f"{EXE} was not created"


def folder_size_mb(path: Path) -> float:
    return sum(f.lstat().st_size for f in path.rglob("*")
               if f.is_file() and not f.is_symlink()) / 2**20


def smoke_test() -> tuple[bool, float, str]:
    """Run the built app headless on mock_01; return (ok, seconds, output)."""
    logs = EXE.parent / "logs"
    shutil.rmtree(logs, ignore_errors=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GREENRAY_")}
    reports = EXE.parent / "reports"
    shutil.rmtree(reports, ignore_errors=True)
    t0 = time.perf_counter()
    proc = subprocess.run([str(EXE), "--image", str(EXE.parent / "_internal" / "mocks" / "mock_01_water.png"),
                           "--headless", "--fixpack"], capture_output=True, text=True, timeout=300, env=env,
                          cwd=str(EXE.parent))
    secs = time.perf_counter() - t0
    out = proc.stdout + proc.stderr
    headless_file = logs / "headless_output.txt"     # windowed Windows build: no console
    if headless_file.is_file():
        out += headless_file.read_text(encoding="utf-8")
    net_log = logs / "net.log"
    fix = sorted(reports.glob("fix_*"))           # the fix pack (P) needs the fonts and the PDF writer
    fix_ok = bool(fix) and all((fix[0] / n).is_file() for n in
                               ("rewrite_preview.png", "rewrite_preview.pdf", "supplier_request.txt",
                                "cards.html", "SHA256SUMS.txt"))
    if not fix_ok:
        out += "\nFix pack missing or incomplete in " + str(reports)
    shutil.rmtree(reports, ignore_errors=True)    # never ship a test fix pack inside dist/
    ok = (proc.returncode == 0 and "RED" in out and "r4a_001" in out and fix_ok
          and "Network guard: 0 calls attempted." in out
          and (not net_log.exists() or net_log.read_text(encoding="utf-8").strip() == ""))
    return ok, secs, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-test", action="store_true", help="build only, skip the smoke test")
    ap.add_argument("--no-results", action="store_true", help="do not write docs/RESULTS.md")
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    args = ap.parse_args(argv)
    machine = args.machine or machine_name()

    problems = check_ready()
    if problems:
        for p in problems:
            print("NOT READY:", p)
        return 2

    attempts, ok, secs, err = 0, False, 0.0, ""
    while attempts < 2 and not ok:
        attempts += 1
        print(f"PyInstaller build, attempt {attempts} of 2 ...", flush=True)
        ok, secs, err = build()
        if not ok:
            print(f"Build attempt {attempts} failed: {err}")
    if not ok:
        print("Packaging FAILED twice. Use the development build (run_greenray.bat) and disclose "
              "'Development build (run_greenray.bat); packaged installer in v0.2.' in docs/DISCLOSURES.md.")
        if not args.no_results:
            write_section(ROOT / "docs" / "RESULTS.md", "package",
                          f"## Packaged build\n\n- Date: {today()}\n- Machine: {machine}\n"
                          f"- Result: FAILED twice ({err}). Development build only.")
        return 1

    size = folder_size_mb(EXE.parent)
    print(f"Built {EXE} in {secs:.0f} s; folder {size:.0f} MB")
    lines = [f"## Packaged build ({sys.platform})", "",
             f"- Date: {today()}", f"- Machine: {machine}",
             f"- PyInstaller {PYINSTALLER_PIN}, one-folder, windowed; build attempts: {attempts}",
             f"- Output: dist/{NAME}/{EXE.name} ({size:.0f} MB folder)"]
    code = 0
    if not args.no_test:
        sok, ssecs, out = smoke_test()
        print(out[-2000:])
        print(f"Smoke test: {'PASS' if sok else 'FAIL'} ({ssecs:.1f} s including start-up and model load)")
        lines.append(f"- Smoke test (mock_01, --headless --fixpack, cold start incl. model load): "
                     f"{'PASS' if sok else 'FAIL'}, {ssecs:.1f} s")
        code = 0 if sok else 1
    if not sys.platform.startswith("win"):
        lines.append("- This is NOT the Windows build. Build GreenRay.exe on the Windows laptop "
                     "with the same command.")
    if not args.no_results:
        write_section(ROOT / "docs" / "RESULTS.md", "package", "\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
