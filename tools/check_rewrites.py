"""Measure Rewrite and Prove (R key, report cards) and write docs/RESULTS.md section "rewrite".

    python tools/check_rewrites.py            (writes the section)
    python tools/check_rewrites.py --no-write

What it measures, on this machine:
  - rules whose rewrite passed the rulebook check (no verdict words, every blank
    has an evidence line, a blank or "Remove")
  - every rule's template alone, re-checked with sample values in the blanks
  - the re-check on every line of: the rule tests' must-flag phrases, the 4a
    paraphrases GreenRay flags, and the 11 mock packs (team-made images)
  - every flag's evidence chain has its six fields filled
  - reports with cards reference nothing outside the file (src/href/script/url/import)
  - R to preview: median time from the R key to the drawn preview (Qt, offscreen)
  - S to cards: median time to write the report with its cards
Real packs: not run until the team has photographed at least 10 (tools/eval_real.py).
Exit code 0 when every gate passes, 1 otherwise. Numbers are written as measured.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from statistics import median

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, machine_name, today, write_section  # noqa: E402

from greenray import config  # noqa: E402

R_MAX_MS = 200
S_MAX_S = 2.0
EXTERNAL = re.compile(r"""(src|href)\s*=\s*["']?(https?:|//)|<link\b|<script\b|@import|url\(|<iframe|<object""",
                      re.I)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp"}
DATA = ROOT / "tests" / "data"


def real_pack_count() -> int:
    folder = ROOT / "real_packs"
    if not folder.is_dir():
        return 0
    return sum(1 for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT and ".back." not in p.name)


def template_checks(engine) -> dict:
    from greenray.ocr import normalize
    from greenray.rewrite import fill
    out = {"clean": 0, "same_rule_amber": 0, "remove": 0, "withheld": [], "n": 0}
    for r in engine.rules:
        for t in filter(None, [r.rewrite, r.rewrite_packaging]):
            t = t.replace("{noun}", "Bottle")
            out["n"] += 1
            if t.startswith("Remove"):
                out["remove"] += 1
                continue
            hits = engine.match_text(normalize(fill(t)))
            if not hits:
                out["clean"] += 1
            elif all(h.rule.id == r.id and h.rule.severity == "AMBER" for h in hits):
                out["same_rule_amber"] += 1
            else:
                out["withheld"].append(f"{r.id}: {t} -> {[h.rule.id for h in hits]}")
    return out


def status_counts(results) -> dict:
    counts: dict = {}
    for res in results:
        for rw in res.rewrites:
            counts[rw.status] = counts.get(rw.status, 0) + 1
    return counts


def measure(pipeline, engine, qt: bool = True) -> dict:
    from greenray.app import load_image
    from greenray.report import file_sha256, render, save_report
    from greenray.rewrite import evidence_chain
    m: dict = {"rules": len(engine.rules), "skipped_rewrites": list(engine.skipped_rewrites),
               "templates": template_checks(engine)}
    phrases = yaml.safe_load((DATA / "rule_phrases.yaml").read_text(encoding="utf-8"))
    para = yaml.safe_load((DATA / "paraphrases.yaml").read_text(encoding="utf-8"))
    texts = [t for t, _r in phrases["flagged"]] + para["dev"] + para["heldout"]
    typed = [pipeline.check_text(t) for t in dict.fromkeys(texts)]
    typed = [r for r in typed if r.state == "FLAGGED"]
    m["typed_lines"] = sum(len(r.rewrites) for r in typed)
    m["typed_status"] = status_counts(typed)
    m["typed_withheld"] = [f"{rw.line}: {', '.join(rw.recheck)}" for r in typed for rw in r.rewrites
                           if rw.status == "withheld"]
    mocks = sorted(config.MOCKS_DIR.glob("*.png"))
    scanned = [(p.name, pipeline.scan(load_image(p))) for p in mocks]
    flagged = [(n, r) for n, r in scanned if r.state == "FLAGGED"]
    m["mock_packs"] = len(scanned)
    m["mock_flagged"] = len(flagged)
    m["mock_lines"] = sum(len(r.rewrites) for _, r in flagged)
    m["mock_status"] = status_counts([r for _, r in flagged])
    m["mock_rows"] = [(n, rw.number, " / ".join(rw.struck), rw.text or "(withheld)", rw.status)
                      for n, r in flagged for rw in r.rewrites]
    rules_sha = file_sha256(config.RULES_PATH)
    all_flags = [(f, r) for _, r in flagged for f in r.flags] + [(f, r) for r in typed for f in r.flags]
    full = sum(1 for f, r in all_flags if all(v.strip() for _k, v in evidence_chain(f, r, rules_sha))
               and len(evidence_chain(f, r, rules_sha)) == 6)
    m["chain_full"], m["chain_total"] = full, len(all_flags)
    refs = 0
    for _, r in flagged:
        refs += len(EXTERNAL.findall(render(r)))
    for r in typed[:10]:
        refs += len(EXTERNAL.findall(render(r)))
    m["network_refs"] = refs
    m["cards"] = sum(render(r).count('class="card"') for _, r in flagged)
    m["mock_flags"] = sum(len(r.flags) for _, r in flagged)
    out_dir = Path(os.environ.get("TMPDIR", "/tmp")) / "greenray_check_rewrites"
    s_times = []
    for _ in range(3):
        for _, r in flagged:
            t0 = time.perf_counter()
            save_report(r, out_dir=out_dir)
            s_times.append(time.perf_counter() - t0)
    m["s_median_s"] = median(s_times)
    m["r_method"], m["r_times_ms"] = r_to_preview(pipeline, [r for _, r in flagged], qt)
    m["r_median_ms"] = median(m["r_times_ms"]) if m["r_times_ms"] else float("nan")
    m["real_packs"] = real_pack_count()
    return m


def r_to_preview(pipeline, results, qt: bool) -> tuple[str, list[float]]:
    """Milliseconds from the R key to the preview drawn on screen (offscreen Qt)."""
    times = []
    if qt:
        try:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QKeyEvent
            from PySide6.QtWidgets import QApplication
            from greenray.app import make_main_window
            app = QApplication.instance() or QApplication([])
            w = make_main_window(pipeline, None)
            w.resize(1600, 900)
            w.show()
            for r in results:
                for _ in range(5):
                    w.show_result(r)
                    app.processEvents()
                    t0 = time.perf_counter()
                    w.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_R, Qt.NoModifier))
                    w.overlay.repaint()
                    times.append((time.perf_counter() - t0) * 1000)
            w.close()
            return "R key to repainted preview, Qt offscreen window 1600x900", times
        except Exception as exc:          # no Qt: time the drawing alone
            times = []
            method = f"rewrite.preview() only (Qt not available: {exc.__class__.__name__})"
    else:
        method = "rewrite.preview() only"
    from greenray.rewrite import not_checked_line, preview
    for r in results:
        for _ in range(5):
            t0 = time.perf_counter()
            preview(r.image, r.flags, r.rewrites, 1, not_checked_line(r))
            times.append((time.perf_counter() - t0) * 1000)
    return method, times


def gates(m: dict) -> list[tuple[str, bool]]:
    return [
        (f"rewrites loaded {m['rules'] - len(m['skipped_rewrites'])}/{m['rules']}",
         not m["skipped_rewrites"]),
        (f"evidence chain six fields filled {m['chain_full']}/{m['chain_total']}",
         m["chain_full"] == m["chain_total"]),
        (f"network references in reports {m['network_refs']}", m["network_refs"] == 0),
        (f"one card per flag {m['cards']}/{m['mock_flags']}", m["cards"] == m["mock_flags"]),
        (f"R to preview median {m['r_median_ms']:.0f} ms <= {R_MAX_MS} ms", m["r_median_ms"] <= R_MAX_MS),
        (f"S to cards median {m['s_median_s']:.2f} s <= {S_MAX_S} s", m["s_median_s"] <= S_MAX_S),
    ]


def _counts(c: dict) -> str:
    order = ["rechecked", "needs_proof", "remove", "withheld", "none"]
    return ", ".join(f"{k} {c.get(k, 0)}" for k in order)


def to_markdown(m: dict, machine: str) -> str:
    t = m["templates"]
    out = ["## Rewrite and Prove (R key, report cards)", "",
           "Re-check: the blanks get sample values (70, PET, EN 13432 ...) and the line is run "
           "through the same rules again. rechecked = no rule flags it; needs_proof = only the same "
           "rule, AMBER (\"Biodegradable in 90 days under EN 13432\" still needs the test report); "
           "remove = the rewrite is \"Remove ...\"; withheld = a rule still flags it, so no rewrite "
           "is shown. GreenRay cannot see the evidence the blanks need.", "",
           f"- Date: {today()}",
           f"- Machine: {machine}",
           f"- Rewrites that passed the rulebook check: {m['rules'] - len(m['skipped_rewrites'])} of {m['rules']}",
           f"- Templates alone ({t['n']}, packaging variants included): clean {t['clean']}, "
           f"same-rule AMBER {t['same_rule_amber']}, remove {t['remove']}, withheld {len(t['withheld'])}",
           f"- Typed lines from the rule tests and paraphrase lists ({m['typed_lines']} lines): "
           f"{_counts(m['typed_status'])}",
           f"- Mock packs ({m['mock_flagged']} flagged of {m['mock_packs']}, team-made images, "
           f"{m['mock_lines']} lines): {_counts(m['mock_status'])}",
           f"- Real packs: not run: {m['real_packs']} real packs (needs {config.MIN_REAL_PACKS}; "
           "see docs/DISCLOSURES.md)",
           f"- Evidence chain with all six fields filled: {m['chain_full']} of {m['chain_total']} flags",
           f"- Network references in reports with cards (src/href/script/url/import): {m['network_refs']}",
           f"- Cards: {m['cards']} for {m['mock_flags']} flags on the flagged mock packs",
           f"- R to preview: median {m['r_median_ms']:.0f} ms over {len(m['r_times_ms'])} presses "
           f"({m['r_method']})",
           f"- S to report with cards: median {m['s_median_s']:.2f} s"]
    if t["withheld"]:
        out += ["", "Templates withheld by their own re-check:", ""] + [f"- {x}" for x in t["withheld"]]
    if m["typed_withheld"]:
        out += ["", "Typed lines whose rewrite was withheld:", ""] + [f"- {x}" for x in m["typed_withheld"]]
    if m["skipped_rewrites"]:
        out += ["", "Rewrites not shown:", ""] + [f"- {r}: {why}" for r, why in m["skipped_rewrites"]]
    out += ["", "| Mock pack | Line | Struck | Print instead | Status |", "|---|---|---|---|---|"]
    out += [f"| {n} | {k} | {s} | {t_.replace('|', '/')} | {st} |" for n, k, s, t_, st in m["mock_rows"]]
    g = gates(m)
    out += ["", "Acceptance: " + "; ".join(f"{'PASS' if ok else 'FAIL'} {name}" for name, ok in g)]
    return "\n".join(out)


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Measure Rewrite and Prove")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    ap.add_argument("--no-qt", action="store_true", help="time rewrite.preview() instead of the R key")
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    args = ap.parse_args(argv)
    from greenray import network_guard
    network_guard.install()
    from greenray.rule_engine import RuleEngine
    if pipeline is None:
        from greenray.pipeline import Pipeline
        pipeline = Pipeline(engine=RuleEngine())
    m = measure(pipeline, pipeline.engine, qt=not args.no_qt)
    md = to_markdown(m, args.machine or machine_name())
    print(md)
    print(network_guard.summary_line())
    if not args.no_write:
        write_section(args.results, "rewrite", md)
        print(f"Written to {args.results} (section 'rewrite').")
    return 0 if all(ok for _, ok in gates(m)) else 1


if __name__ == "__main__":
    sys.exit(main())
