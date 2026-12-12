"""Final verification before submission (Module 15).

    python tools/final_check.py [--machine "Lenovo IdeaPad 5, 16 GB"]

Runs every check, even after one fails, then prints either ALL CHECKS PASSED
or the exact list of failures:

 1. tests       every pytest test passes (tools/run_tests.py; writes RESULTS.md 'tests')
 2. real packs  tools/eval_real.py on real_packs/: at least 10 packs, recall >= 0.70,
                at most 2 false flags per 10 packs (writes RESULTS.md 'real')
 3. speed       tools/bench.py: camera-mode median <= 5 s (writes RESULTS.md 'speed')
 4. demo flow   the app, off screen: mock 01 -> flags -> S report -> R rewrite ->
                P fix pack (checksums match) -> T typed "Carbon neutral" -> clean pack ->
                NOTHING FLAGGED -> blurred pack -> UNREADABLE
 5. network     logs/net.log is empty after the demo flow
 6. submission  tools/make_submission.py regenerates the 6 files with no forbidden phrase
 7. packaged    RESULTS.md 'package' shows a Windows build whose smoke test passed

Only when all seven pass does it print the closing line, with the measured
numbers from RESULTS.md. It never prints that line otherwise.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from _common import ROOT

RESULTS = ROOT / "docs" / "RESULTS.md"
REAL_DIR = ROOT / "real_packs"
SUBMISSION_DIR = ROOT / "submission"


def _section(key: str) -> str:
    text = RESULTS.read_text(encoding="utf-8") if RESULTS.is_file() else ""
    m = re.search(rf"<!-- BEGIN {key} -->(.*?)<!-- END {key} -->", text, re.S)
    return m.group(1) if m else ""


def _run_tool(script: str, *args: str) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, str(ROOT / "tools" / script), *args], cwd=ROOT,
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
def check_tests(machine: list[str]) -> tuple[bool, str]:
    code, out = _run_tool("run_tests.py", *machine)
    m = re.search(r"Result: (.+?) \(", out)
    summary = m.group(1) if m else out.strip().splitlines()[-1] if out.strip() else "no output"
    return code == 0, summary


def check_real_packs(machine: list[str]) -> tuple[bool, str]:
    if not REAL_DIR.is_dir():
        return False, (f"{REAL_DIR.name}/ not found. Photograph and label at least 10 real packs "
                       "(tools/collect_real.py), then run this again. Do not use mock packs.")
    code, out = _run_tool("eval_real.py", "--dir", str(REAL_DIR), "--dataset", "real", *machine)
    if code == 3:
        line = next((l for l in out.splitlines() if "Need at least" in l), "fewer than 10 real packs")
        return False, line.strip()
    acc = re.search(r"Acceptance \(real\): (.+)", out)
    return code == 0, acc.group(1).strip() if acc else out.strip().splitlines()[-1]


def check_speed(machine: list[str]) -> tuple[bool, str]:
    code, out = _run_tool("bench.py", *machine)
    m = re.search(r"\| Camera mode[^|]*\| \d+ \| ([\d.]+) \|", out)
    median = float(m.group(1)) if m else float("nan")
    ok = code == 0 and median <= 5.0
    return ok, (f"camera-mode median {median:.2f} s (limit 5.0 s)" if m
                else out.strip().splitlines()[-1] if out.strip() else "bench produced no output")


def demo_flow(reports_dir: Path) -> tuple[bool, str]:
    """The demo, in the real app window, off screen. Returns (ok, step-by-step detail)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT))
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication

    from greenray import config
    from greenray.app import build_pipeline, load_image, make_main_window

    app = QApplication.instance() or QApplication([])  # noqa: F841
    real_open = QDesktopServices.openUrl
    QDesktopServices.openUrl = staticmethod(lambda _url: True)   # no browser during the check
    saved_reports = config.REPORTS_DIR
    config.REPORTS_DIR = reports_dir
    steps: list[str] = []
    ok = True
    try:
        window = make_main_window(build_pipeline(), camera=None)
        window.show()

        def step(name: str, passed: bool, what: str) -> None:
            nonlocal ok
            ok = ok and passed
            steps.append(f"{'ok' if passed else 'FAIL'} {name}: {what}")

        window.scan_image(load_image(config.MOCKS_DIR / "mock_01_water.png"))
        r = window.result
        step("mock 01", r.state == "FLAGGED" and r.count("RED") >= 1
             and window.stack.currentWidget() is window.result_page,
             f"{r.state}, {r.count('RED')} RED")
        window.select_flag(0)
        step("flag 1", bool(window.panel.quote.text()), "quote shown in the side panel")
        path = window.save_report()
        step("S report", bool(path and path.is_file() and r.image_sha256 in path.read_text(encoding="utf-8")),
             path.name if path else "not saved")
        if config.REWRITE_ENABLED:
            window.toggle_rewrite()
            shown = [rw for rw in r.rewrites if rw.text]
            step("R rewrite", window.rewrite_mode and window.last_preview is not None and bool(shown),
                 f"{len(shown)} rewrite(s) shown, preview drawn")
            window.toggle_rewrite()
            from greenray.fixpack import verify
            fix = window.pack_fix()
            step("P fix pack", bool(fix and fix.is_dir() and not verify(fix)),
                 f"{fix.name}, checksums match" if fix else "not saved")
            window.open_type_bar()
            window.type_bar.edit.setText("Carbon neutral")
            typed = window.check_typed()
            window.close_type_bar()
            step("T typed", bool(typed and typed.source == "typed" and typed.state == "FLAGGED"),
                 f"{typed.state if typed else 'none'}, {typed.count('RED') if typed else 0} RED")
        window.scan_image(load_image(config.MOCKS_DIR / "clean_01_greentea.png"))
        step("clean pack", window.result.state == "NOTHING_FLAGGED"
             and window.stack.currentWidget() is window.nothing, window.result.state)
        window.scan_image(load_image(config.MOCKS_DIR / "unreadable_blur.png"))
        step("blurred pack", window.result.state == "UNREADABLE"
             and window.stack.currentWidget() is window.unreadable, window.result.state)
        window.close()
    except Exception as e:  # noqa: BLE001 - a crash is a failed demo
        ok = False
        steps.append(f"FAIL crash: {type(e).__name__}: {e}")
    finally:
        QDesktopServices.openUrl = real_open
        config.REPORTS_DIR = saved_reports
    return ok, "; ".join(steps)


def check_netlog() -> tuple[bool, str]:
    sys.path.insert(0, str(ROOT))
    from greenray import config, network_guard
    if not network_guard.verify():
        return False, "network guard was not active during the demo flow"
    if network_guard.blocked_count():
        return False, f"{network_guard.blocked_count()} network call(s) blocked during the demo flow"
    if config.NET_LOG.is_file() and config.NET_LOG.read_text(encoding="utf-8").strip():
        lines = config.NET_LOG.read_text(encoding="utf-8").strip().splitlines()
        return False, f"{config.NET_LOG} has {len(lines)} line(s): {lines[-1]}"
    return True, f"{config.NET_LOG.relative_to(ROOT) if config.NET_LOG.is_relative_to(ROOT) else config.NET_LOG} empty"


def check_submission() -> tuple[bool, str]:
    import make_submission as ms
    code = ms.main(["--out", str(SUBMISSION_DIR), "--results", str(RESULTS)])
    if code != 0:
        return False, "make_submission.py refused (see its message above)"
    missing = [f for f in ("abstract.md", "pitch.md", "prior_art.md", "disclosures.md", "sources.md",
                           "scoring_map.md") if not (SUBMISSION_DIR / f).is_file()]
    if missing:
        return False, f"missing: {', '.join(missing)}"
    bad = {f.name: ms.forbidden_in(f.read_text(encoding="utf-8")) for f in SUBMISSION_DIR.glob("*.md")}
    bad = {k: v for k, v in bad.items() if v}
    return (not bad), ("6 files, no forbidden phrases" if not bad else f"forbidden phrases: {bad}")


def check_packaged() -> tuple[bool, str]:
    pkg = _section("package")
    if not pkg:
        return False, "no 'package' section in RESULTS.md: run scripts/package.py on the Windows laptop"
    if "(win32)" not in pkg:
        return False, ("packaged build only tested on another platform; run scripts/package.py on the "
                       "Windows laptop (until then the demo uses run_greenray.bat, as disclosed)")
    if not re.search(r"Smoke test.*: PASS", pkg):
        return False, "Windows packaged build smoke test did not pass"
    return True, "Windows packaged build smoke test PASS"


# ---------------------------------------------------------------------------
def final_line() -> str:
    speed, real = _section("speed"), _section("real")
    median = re.search(r"\| Camera mode[^|]*\| \d+ \| ([\d.]+) \|", speed).group(1)
    n = re.search(r"Packs \(N\): (\d+)", real).group(1)
    recall = re.search(r"Recall: ([\d.]+)%", real).group(1)
    fp = re.search(r"([\d.]+) per 10 packs", real).group(1)
    return (f"GreenRay v1.0 is built, tested, packaged, and demo-ready. It runs offline, on a 16GB laptop, "
            f"in {median} seconds median. It has been tested on {n} real packs with {recall}% recall and "
            f"{fp} false flags per 10 packs. It never says 'compliant'. It is ready for WORTEC 2027.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--machine", default=None, help="machine label for RESULTS.md (passed to the tools)")
    args = ap.parse_args(argv)
    machine = ["--machine", args.machine] if args.machine else []

    sys.path.insert(0, str(ROOT))
    from greenray import config, network_guard
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    network_guard.install(config.NET_LOG)

    results: list[tuple[str, bool, str]] = []

    def run(name: str, fn, *a) -> None:
        print(f"[{len(results) + 1}/7] {name} ...", flush=True)
        try:
            ok, detail = fn(*a)
        except Exception as e:  # noqa: BLE001 - report, never hide, a crashing check
            ok, detail = False, f"{type(e).__name__}: {e}"
        results.append((name, ok, detail))
        print(f"      {'PASS' if ok else 'FAIL'}  {detail}", flush=True)

    run("All pytest tests pass", check_tests, machine)
    run("Real packs: >= 10, recall >= 0.70, <= 2 false flags per 10", check_real_packs, machine)
    run("Speed: camera median <= 5 s", check_speed, machine)
    with tempfile.TemporaryDirectory() as tmp:
        run("Demo flow: mock 01 -> flags -> S -> R -> P -> T -> clean -> blurred", demo_flow, Path(tmp))
    run("Network: logs/net.log empty after the demo flow", check_netlog)
    run("Submission: 6 files, no forbidden phrases", check_submission)
    run("Packaged Windows build tested", check_packaged)

    failed = [(n, d) for n, ok, d in results if not ok]
    print("")
    if failed:
        print(f"{len(failed)} of {len(results)} checks FAILED:")
        for name, detail in failed:
            print(f"  - {name}: {detail}")
        print("\nFix each one and run tools/final_check.py again. Any check that cannot pass must be "
              "disclosed in docs/DISCLOSURES.md; do not submit claims it does not support.")
        return 1
    print("ALL CHECKS PASSED")
    print(final_line())
    return 0


if __name__ == "__main__":
    sys.exit(main())
