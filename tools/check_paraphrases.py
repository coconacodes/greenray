"""Measure the wider 4a patterns and write the numbers to docs/RESULTS.md.

    python tools/check_paraphrases.py            (writes section "paraphrases")
    python tools/check_paraphrases.py --no-write

Lists (tests/data/paraphrases.yaml, tests/data/rule_phrases.yaml):
    dev            12 paraphrases found missing on 2026-12-11; the patterns were built from these
    heldout        committed before the patterns changed; never used to tune them
    heldout_malay  Malay paraphrases; Malay patterns were not widened (measured, disclosed)
    clean          look-alike wording that must not be flagged
    not_flagged    the rule tests' trap phrases (names, addresses, negations, near-words)
    flagged        the rule tests' must-flag phrases (each with its rule)
Plus the 11 mock packs, scanned end to end (team-made images, not an accuracy figure).

A paraphrase counts as caught when any Annex I point 4a rule flags it, RED or AMBER.
Exit code 0 when clean, traps and mock packs have no false flag and every must-flag
phrase still flags; 1 otherwise. The held-out catch rate is reported, never gated.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, machine_name, today, write_section  # noqa: E402

from greenray import config  # noqa: E402
from greenray.ocr import normalize  # noqa: E402

DATA = ROOT / "tests" / "data"


def _phrase(text: str) -> list[dict]:
    return [{"text": text, "norm": normalize(text), "box": [0, 0, 600, 50],
             "confidence": 0.99, "conf_class": "READABLE"}]


def flags_for(engine, text: str) -> list[dict]:
    return engine.match(_phrase(text))


def caught_4a(engine, text: str) -> list[str]:
    return [f"{f['rule_id']} {f['severity']}" for f in flags_for(engine, text)
            if f["annex_point"] == "4a"]


def measure(engine, pipeline=None) -> dict:
    para = yaml.safe_load((DATA / "paraphrases.yaml").read_text(encoding="utf-8"))
    phrases = yaml.safe_load((DATA / "rule_phrases.yaml").read_text(encoding="utf-8"))
    m: dict = {}
    for key in ("dev", "heldout", "heldout_malay"):
        rows = [(t, caught_4a(engine, t)) for t in para[key]]
        m[key] = {"n": len(rows), "caught": sum(1 for _, c in rows if c),
                  "missed": [t for t, c in rows if not c], "rows": rows}
    clean_false = [(t, [f["rule_id"] for f in flags_for(engine, t)]) for t in para["clean"]]
    m["clean"] = {"n": len(clean_false), "false": [(t, f) for t, f in clean_false if f]}
    trap_false = [(t, [f["rule_id"] for f in flags_for(engine, t)]) for t in phrases["not_flagged"]]
    m["traps"] = {"n": len(trap_false), "false": [(t, f) for t, f in trap_false if f]}
    lost = [(t, r) for t, r in phrases["flagged"]
            if r not in {f["rule_id"] for f in flags_for(engine, t)}]
    m["must_flag"] = {"n": len(phrases["flagged"]), "lost": lost}
    if pipeline is not None:
        sys.path.insert(0, str(ROOT / "tools"))
        from eval_real import evaluate
        ev = evaluate(config.MOCKS_DIR, pipeline, "mock")
        m["mocks"] = {"n": ev["n"], "expected": ev["expected"], "found": ev["found"],
                      "false": [(r["pack"], r["false"]) for r in ev["rows"] if r["false"]],
                      "missed": [(r["pack"], r["missed"]) for r in ev["rows"] if r["missed"]]}
    return m


def passed(m: dict) -> bool:
    ok = not m["clean"]["false"] and not m["traps"]["false"] and not m["must_flag"]["lost"]
    if "mocks" in m:
        ok = ok and not m["mocks"]["false"] and not m["mocks"]["missed"]
    return ok


def _pct(a: int, b: int) -> str:
    return f"{a} of {b} ({100 * a / b:.0f}%)" if b else "0 of 0"


def to_markdown(m: dict, machine: str) -> str:
    h, mal = m["heldout"], m["heldout_malay"]
    out = ["## Paraphrase check for point 4a (team-written phrases, NOT real packs)", "",
           "The GreenRay team wrote every list below. The held-out list was committed before the "
           "patterns changed and was not used to tune them, so it checks for over-fitting; it is "
           "not an independent benchmark. Caught = any point 4a rule flags it (RED or AMBER).", "",
           f"- Date: {today()}",
           f"- Machine: {machine}",
           f"- Dev list (patterns built from these): {_pct(m['dev']['caught'], m['dev']['n'])}",
           f"- Held-out list (English): {_pct(h['caught'], h['n'])}",
           f"- Held-out Malay list (Malay patterns not widened): {_pct(mal['caught'], mal['n'])}",
           f"- Look-alike clean list falsely flagged: {len(m['clean']['false'])} of {m['clean']['n']}",
           f"- Rule-test trap phrases falsely flagged: {len(m['traps']['false'])} of {m['traps']['n']}",
           f"- Rule-test must-flag phrases no longer flagged: "
           f"{len(m['must_flag']['lost'])} of {m['must_flag']['n']}"]
    if "mocks" in m:
        mk = m["mocks"]
        out.append(f"- Mock packs ({mk['n']}): {mk['found']} of {mk['expected']} labelled claims "
                   f"flagged; false flags {sum(len(f) for _, f in mk['false'])}")
    out += ["", "Missed, and disclosed in docs/DISCLOSURES.md:", ""]
    out += [f"- dev: {t}" for t in m["dev"]["missed"]]
    out += [f"- held-out: {t}" for t in h["missed"]]
    out += [f"- held-out Malay: {t}" for t in mal["missed"]]
    for label, rows in (("clean", m["clean"]["false"]), ("trap", m["traps"]["false"])):
        out += [f"- FALSE FLAG ({label}): {t} -> {', '.join(f)}" for t, f in rows]
    out += [f"- NO LONGER FLAGGED: {t} ({r})" for t, r in m["must_flag"]["lost"]]
    out += ["", "| Held-out phrase | Flagged by |", "|---|---|"]
    out += [f"| {t} | {', '.join(c) or 'missed'} |" for t, c in h["rows"]]
    out += ["", f"Acceptance: {'PASS' if passed(m) else 'FAIL'} (0 false flags on clean, trap and "
            "mock lists; every must-flag phrase still flagged). The held-out rate is reported, not gated."]
    return "\n".join(out)


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Paraphrase check for the point 4a patterns")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--machine", default=None, help="machine label, if auto-detection is wrong")
    ap.add_argument("--no-mocks", action="store_true", help="skip the 11 mock-pack scans")
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    args = ap.parse_args(argv)
    from greenray import network_guard
    network_guard.install()
    from greenray.rule_engine import RuleEngine
    engine = RuleEngine()
    if pipeline is None and not args.no_mocks:
        from greenray.pipeline import Pipeline
        pipeline = Pipeline(engine=engine)
    m = measure(engine, None if args.no_mocks else pipeline)
    md = to_markdown(m, args.machine or machine_name())
    print(md)
    print(network_guard.summary_line())
    if not args.no_write:
        write_section(args.results, "paraphrases", md)
        print(f"Written to {args.results} (section 'paraphrases').")
    return 0 if passed(m) else 1


if __name__ == "__main__":
    sys.exit(main())
