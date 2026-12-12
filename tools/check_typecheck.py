"""Measure Type to Check (T key) and write docs/RESULTS.md section "typecheck".

    python tools/check_typecheck.py            (writes the section)
    python tools/check_typecheck.py --no-write

Agreement: typed wording must get exactly the flags the same wording gets when
read from a pack.
  phrases  every phrase in tests/data (rule tests and paraphrase lists): the flags
           from Pipeline.check_text() == the rule engine + context rules on the
           same phrase as one OCR line ((rule, severity) pairs)
  mocks    every mock pack GreenRay can read: its OCR lines, typed one per line,
           give the same (rule, severity, wording) flags as the scan
Keystroke: time from a change in the typed text to the result on screen
(Pipeline.check_text + show_result + repaint, Qt offscreen), not counting the
50 ms debounce that waits for the typing to pause.
Exit code 0 when agreement is 100% and the median keystroke is <= 50 ms.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import median

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, machine_name, today, write_section  # noqa: E402

from greenray import config  # noqa: E402
from greenray.ocr import normalize  # noqa: E402

KEY_MAX_MS = 50
DATA = ROOT / "tests" / "data"


def _phrase(text: str) -> list[dict]:
    return [{"text": text, "norm": normalize(text), "box": [0, 0, 600, 50],
             "confidence": 1.0, "conf_class": "READABLE"}]


def _pairs(flags) -> Counter:
    return Counter((f["rule_id"], f["severity"]) for f in flags)


def _triples(flags) -> Counter:
    return Counter((f["rule_id"], f["severity"], f["matched"].replace(" ", "")) for f in flags)


def phrase_texts() -> list[str]:
    phrases = yaml.safe_load((DATA / "rule_phrases.yaml").read_text(encoding="utf-8"))
    para = yaml.safe_load((DATA / "paraphrases.yaml").read_text(encoding="utf-8"))
    texts = phrases["not_flagged"] + [t for t, _ in phrases["flagged"]]
    for key in ("dev", "heldout", "heldout_malay", "clean"):
        texts += para[key]
    return list(dict.fromkeys(texts))


def measure(pipeline, qt: bool = True) -> dict:
    from greenray.app import load_image
    engine, context = pipeline.engine, pipeline.context
    m: dict = {"phrase_n": 0, "phrase_agree": 0, "phrase_diff": []}
    for t in phrase_texts():
        ph = _phrase(t)
        ref = engine.match(ph)
        if context is not None:
            ref = context.apply(ref, ph)
        got = pipeline.check_text(t).flags
        m["phrase_n"] += 1
        if _pairs(ref) == _pairs(got):
            m["phrase_agree"] += 1
        else:
            m["phrase_diff"].append(f"{t}: pack line {sorted(_pairs(ref))} vs typed {sorted(_pairs(got))}")
    m["mock_n"], m["mock_agree"], m["mock_diff"], m["mock_skipped"] = 0, 0, [], []
    for p in sorted(config.MOCKS_DIR.glob("*.png")):
        scan = pipeline.scan(load_image(p))
        if scan.state == "UNREADABLE":
            m["mock_skipped"].append(p.name)
            continue
        typed = pipeline.check_text("\n".join(ph["text"] for ph in scan.phrases))
        m["mock_n"] += 1
        if _triples(scan.flags) == _triples(typed.flags):
            m["mock_agree"] += 1
        else:
            m["mock_diff"].append(f"{p.name}: scan {sorted(_triples(scan.flags))} vs typed "
                                  f"{sorted(_triples(typed.flags))}")
    m["key_method"], m["key_ms"] = keystrokes(pipeline, qt)
    m["key_median_ms"] = median(m["key_ms"]) if m["key_ms"] else float("nan")
    return m


SAMPLE = "Eco-friendly bottle, 100% sustainable, carbon neutral"


def keystrokes(pipeline, qt: bool) -> tuple[str, list[float]]:
    """Type SAMPLE one character at a time; time each check after the debounce."""
    times = []
    if qt:
        try:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            from PySide6.QtWidgets import QApplication
            from greenray.app import make_main_window
            app = QApplication.instance() or QApplication([])
            w = make_main_window(pipeline, None)
            w.resize(1600, 900)
            w.show()
            w.open_type_bar()
            for i in range(1, len(SAMPLE) + 1):
                w.type_bar.edit.setText(SAMPLE[:i])
                w.type_timer.stop()                      # the debounce is not counted
                t0 = time.perf_counter()
                w.check_typed()
                app.processEvents()
                w.repaint()
                times.append((time.perf_counter() - t0) * 1000)
            w.close()
            return "typed text to result on screen, Qt offscreen window 1600x900", times
        except Exception as exc:
            times = []
            method = f"Pipeline.check_text() only (Qt not available: {exc.__class__.__name__})"
    else:
        method = "Pipeline.check_text() only"
    for i in range(1, len(SAMPLE) + 1):
        t0 = time.perf_counter()
        pipeline.check_text(SAMPLE[:i])
        times.append((time.perf_counter() - t0) * 1000)
    return method, times


def gates(m: dict) -> list[tuple[str, bool]]:
    return [(f"phrases agree {m['phrase_agree']}/{m['phrase_n']}", m["phrase_agree"] == m["phrase_n"]),
            (f"mock packs agree {m['mock_agree']}/{m['mock_n']}", m["mock_agree"] == m["mock_n"]),
            (f"keystroke median {m['key_median_ms']:.1f} ms <= {KEY_MAX_MS} ms",
             m["key_median_ms"] <= KEY_MAX_MS)]


def to_markdown(m: dict, machine: str) -> str:
    out = ["## Type to Check (T key)", "",
           "Typed wording goes through the same path as a scanned pack (phrases -> rules -> context "
           "-> verdict) with confidence 1.0. Agreement compares the flags; the mock packs are "
           "team-made images, typed line by line from what the OCR read.", "",
           f"- Date: {today()}",
           f"- Machine: {machine}",
           f"- Phrases from the rule tests and paraphrase lists: {m['phrase_agree']} of {m['phrase_n']} "
           "get the same (rule, severity) flags typed as read from a pack line",
           f"- Mock packs: {m['mock_agree']} of {m['mock_n']} get the same (rule, severity, wording) "
           f"flags typed as scanned (skipped as unreadable: {', '.join(m['mock_skipped']) or 'none'})",
           f"- Keystroke to result: median {m['key_median_ms']:.1f} ms, max {max(m['key_ms']):.1f} ms over "
           f"{len(m['key_ms'])} keystrokes ({m['key_method']}); the {config.TYPE_DEBOUNCE_MS} ms "
           "debounce comes on top, by design"]
    for d in m["phrase_diff"] + m["mock_diff"]:
        out.append(f"- DIFFERENT: {d}")
    out += ["", "Acceptance: " + "; ".join(f"{'PASS' if ok else 'FAIL'} {n}" for n, ok in gates(m))]
    return "\n".join(out)


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Measure Type to Check")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    ap.add_argument("--no-qt", action="store_true")
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    args = ap.parse_args(argv)
    from greenray import network_guard
    network_guard.install()
    if pipeline is None:
        from greenray.pipeline import Pipeline
        from greenray.rule_engine import RuleEngine
        pipeline = Pipeline(engine=RuleEngine())
    m = measure(pipeline, qt=not args.no_qt)
    md = to_markdown(m, args.machine or machine_name())
    print(md)
    print(network_guard.summary_line())
    if not args.no_write:
        write_section(args.results, "typecheck", md)
        print(f"Written to {args.results} (section 'typecheck').")
    return 0 if all(ok for _, ok in gates(m)) else 1


if __name__ == "__main__":
    sys.exit(main())
