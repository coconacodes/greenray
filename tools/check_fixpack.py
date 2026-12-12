"""Measure Pack the Fix (P key) and write docs/RESULTS.md section "fixpack".

    python tools/check_fixpack.py            (writes the section)
    python tools/check_fixpack.py --no-write

For every flagged mock pack (team-made images) and a set of typed lines, it builds
the fix folder and checks: the five files are there; SHA256SUMS.txt matches every
file; the PDF is a PDF; the PNG keeps the photo's width and adds the rewrite band;
the supplier letter opens "Dear [supplier name]," closes with "[your name]" and the
not-legal-advice line, has at most 150 words plus one line per blank, and lists every
blank; cards.html references nothing outside the file; and the time from P to the
folder written. Exit code 0 when every check passes.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import machine_name, today, write_section  # noqa: E402

from greenray import config  # noqa: E402

P_MAX_S = 2.0
EXTERNAL = re.compile(r"""(src|href)\s*=\s*["']?(https?:|//)|<link\b|<script\b|@import|url\(|<iframe|<object""",
                      re.I)
TYPED = ["Eco-friendly pouch\nCarbon neutral", "100% sustainable cotton",
         "Biodegradable capsules\nEnergy saving lamp", "Kind to the planet\nCFC-free spray",
         "Green Earth Approved\nBio-based plastic\nClimate compensated"]


def check_folder(folder: Path, result) -> list[str]:
    from greenray.fixpack import CLOSING, FILES, MAX_LETTER_WORDS, letter_words, verify
    problems = []
    names = {p.name for p in folder.iterdir()}
    missing = [n for n in (*FILES, "SHA256SUMS.txt") if n not in names]
    if missing:
        return [f"missing {missing}"]
    if verify(folder):
        problems.append(f"SHA256SUMS mismatch {verify(folder)}")
    if not (folder / "rewrite_preview.pdf").read_bytes().startswith(b"%PDF-"):
        problems.append("PDF header")
    import cv2
    import numpy as np
    png = cv2.imdecode(np.frombuffer((folder / "rewrite_preview.png").read_bytes(), np.uint8),
                       cv2.IMREAD_COLOR)
    h, w = result.image.shape[:2]
    if png is None or png.shape[1] != w or png.shape[0] <= h:
        problems.append("preview size")
    letter = (folder / "supplier_request.txt").read_text(encoding="utf-8")
    if not letter.startswith("Dear [supplier name],") or "[your name]" not in letter:
        problems.append("letter greeting or signature")
    if not letter.rstrip().endswith(CLOSING):
        problems.append("letter closing line")
    if letter_words(letter) > MAX_LETTER_WORDS:
        problems.append(f"letter {letter_words(letter)} words")
    for rw in result.rewrites:
        for b, _t in rw.evidence:
            if f"- Line {rw.number}, {b}:" not in letter:
                problems.append(f"letter misses line {rw.number} {b}")
    if EXTERNAL.search((folder / "cards.html").read_text(encoding="utf-8")):
        problems.append("cards.html references something outside the file")
    return problems


def measure(pipeline) -> dict:
    from greenray.app import load_image
    from greenray.fixpack import letter_words, make_fixpack
    results = []
    for p in sorted(config.MOCKS_DIR.glob("*.png")):
        r = pipeline.scan(load_image(p))
        if r.state == "FLAGGED":
            results.append((p.name, r))
    results += [(f"typed: {t.splitlines()[0]}", pipeline.check_text(t)) for t in TYPED]
    rows, times = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for name, r in results:
            for k in range(3):
                t0 = time.perf_counter()
                folder = make_fixpack(r, out_dir=Path(tmp) / f"{len(rows)}_{k}")
                times.append(time.perf_counter() - t0)
            letter = (folder / "supplier_request.txt").read_text(encoding="utf-8")
            blank_lines = sum(1 for ln in letter.splitlines() if ln.startswith("- Line "))
            rows.append({"name": name, "problems": check_folder(folder, r),
                         "words": letter_words(letter), "blank_lines": blank_lines,
                         "lines": len(r.rewrites)})
    return {"rows": rows, "p_median_s": median(times), "p_max_s": max(times), "n_times": len(times)}


def gates(m: dict) -> list[tuple[str, bool]]:
    bad = [r for r in m["rows"] if r["problems"]]
    return [(f"fix folders with every check passed {len(m['rows']) - len(bad)}/{len(m['rows'])}", not bad),
            (f"P to folder median {m['p_median_s']:.2f} s <= {P_MAX_S} s", m["p_median_s"] <= P_MAX_S)]


def to_markdown(m: dict, machine: str) -> str:
    out = ["## Pack the Fix (P key)", "",
           "Each fix folder holds rewrite_preview.png and .pdf (stamped \"Rewrite preview on a webcam "
           "photo. Not print artwork.\"), supplier_request.txt, cards.html and SHA256SUMS.txt. Mock "
           "packs are team-made images; typed lines are team-written. Not run on real packs: 0 real "
           "packs.", "",
           f"- Date: {today()}",
           f"- Machine: {machine}",
           f"- P to folder written: median {m['p_median_s']:.2f} s, max {m['p_max_s']:.2f} s over "
           f"{m['n_times']} builds", "",
           "| Source | Lines | Letter words (max 150) | Blank lines | Problems |", "|---|---|---|---|---|"]
    out += [f"| {r['name']} | {r['lines']} | {r['words']} | {r['blank_lines']} | "
            f"{'; '.join(r['problems']) or 'none'} |" for r in m["rows"]]
    out += ["", "Acceptance: " + "; ".join(f"{'PASS' if ok else 'FAIL'} {n}" for n, ok in gates(m))]
    return "\n".join(out)


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Measure Pack the Fix")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    args = ap.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from greenray import network_guard
    network_guard.install()
    if pipeline is None:
        from greenray.pipeline import Pipeline
        from greenray.rule_engine import RuleEngine
        pipeline = Pipeline(engine=RuleEngine())
    m = measure(pipeline)
    md = to_markdown(m, args.machine or machine_name())
    print(md)
    print(network_guard.summary_line())
    if not args.no_write:
        write_section(args.results, "fixpack", md)
        print(f"Written to {args.results} (section 'fixpack').")
    return 0 if all(ok for _, ok in gates(m)) else 1


if __name__ == "__main__":
    sys.exit(main())
