"""Run the whole test suite and write the "tests" section of docs/RESULTS.md.

    python tools/run_tests.py [--machine "Lenovo IdeaPad 5"] [--no-write]

The section records the pass / fail / skip counts, why tests were skipped,
the GreenRay version and the rulebook actually loaded (version, rules loaded,
rules refused). tools/make_submission.py takes these numbers from RESULTS.md,
so the submission never quotes a test count or rule count typed by hand.

Exit code: pytest's (0 when every test passed).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from _common import ROOT, machine_name, today, write_section


def run_pytest(extra: list[str] | None = None) -> tuple[int, dict, float]:
    """Run pytest on tests/ and return (exit code, counts, seconds)."""
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "junit.xml"
        t0 = time.perf_counter()
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", str(ROOT / "tests"),
                               f"--junitxml={xml_path}", *(extra or [])], cwd=ROOT)
        secs = time.perf_counter() - t0
        counts = {"tests": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0, "skip_reasons": Counter()}
        if xml_path.is_file():
            root = ET.parse(xml_path).getroot()
            for case in root.iter("testcase"):
                counts["tests"] += 1
                if case.find("failure") is not None:
                    counts["failed"] += 1
                elif case.find("error") is not None:
                    counts["errors"] += 1
                elif (sk := case.find("skipped")) is not None:
                    counts["skipped"] += 1
                    counts["skip_reasons"][(sk.get("message") or "").strip()] += 1
                else:
                    counts["passed"] += 1
    return proc.returncode, counts, secs


def rulebook_line() -> str:
    sys.path.insert(0, str(ROOT))
    from greenray import __version__
    from greenray.rule_engine import RuleEngine
    engine = RuleEngine()
    return (f"- GreenRay version: {__version__}\n"
            f"- Rulebook: version {engine.version}, {len(engine.rules)} rules loaded, "
            f"{len(engine.skipped)} refused (missing or unverified excerpt)")


def to_markdown(code: int, c: dict, secs: float, machine: str) -> str:
    lines = ["## Automated tests", "",
             f"- Date: {today()}", f"- Machine: {machine}",
             f"- Result: {c['passed']} passed, {c['failed']} failed, {c['errors']} errors, "
             f"{c['skipped']} skipped, of {c['tests']} tests ({secs:.0f} s)",
             f"- pytest exit code: {code}", rulebook_line()]
    if c["skip_reasons"]:
        lines.append("- Skipped, and why:")
        for reason, n in sorted(c["skip_reasons"].items()):
            lines.append(f"  - {n} x {reason.removeprefix('Skipped: ')}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    ap.add_argument("--no-write", action="store_true", help="print only, do not write RESULTS.md")
    args = ap.parse_args(argv)
    code, counts, secs = run_pytest()
    md = to_markdown(code, counts, secs, args.machine or machine_name())
    print("\n" + md)
    if counts["tests"] == 0:
        print("No test results were collected; RESULTS.md not written.")
        return code or 1
    if not args.no_write:
        write_section(ROOT / "docs" / "RESULTS.md", "tests", md)
        print(f"Written to {ROOT / 'docs' / 'RESULTS.md'} (section 'tests').")
    return code


if __name__ == "__main__":
    sys.exit(main())
