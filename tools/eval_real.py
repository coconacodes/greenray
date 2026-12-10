"""Measure GreenRay on labelled pack photos and write the numbers to docs/RESULTS.md.

    python tools/eval_real.py --dir real_packs/
    python tools/eval_real.py --dir mocks/ --dataset mock      (self-check only)

The folder holds, per pack:
    NN_name.png               front (required)
    NN_name.back.png          back (optional, scanned too)
    NN_name.labels.json       the team's labels, made by reading the pack:
                              [{"phrase": "eco-friendly", "expected_severity": "RED"}, ...]
                              or {"expect_state": "UNREADABLE", "flags": [...]}

Metrics
    recall          expected claims GreenRay flagged / all expected claims
                    (claims on a pack it could not read count as missed)
    severity match  share of found claims where a flag has the expected severity
    false flags     flags matching no labelled claim, per 10 packs
    unreadable      packs whose result was UNREADABLE (front and back)
    median seconds  per pack, OCR + rules, on this machine

Refuses to report anything with fewer than 10 packs. Never writes to the
real-pack section from mock images. Exit code: 0 acceptance met, 1 not met
(numbers still written), 3 refused (too few packs), 2 usage error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, machine_name, today, write_section  # noqa: E402

from greenray import config  # noqa: E402
from greenray.ocr import normalize  # noqa: E402

ACCEPTANCE = {  # (min recall, max false flags per 10 packs, max unreadable per 10, max median s)
    "real": (0.70, 2.0, 3.0, config.BENCH_MAX_MEDIAN_S),
    "mock": (0.85, 1.0, None, config.BENCH_MAX_MEDIAN_S),
}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp"}


def compact(text: str) -> str:
    return normalize(text).replace(" ", "")


def claim_matches(expected: str, flag: dict) -> bool:
    """Does this flag correspond to the labelled claim?"""
    from rapidfuzz import fuzz
    e = compact(expected)
    candidates = [compact(flag.get("matched", "")), compact(flag.get("phrase", ""))]
    for c in candidates:
        if not c or not e:
            continue
        if e in c or c in e:
            return True
        if len(e) >= 6 and fuzz.partial_ratio(e, c) >= config.FUZZY_CUTOFF:
            return True
    return False


def load_labels(path: Path) -> tuple[list[dict], str | None]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return list(data.get("flags", [])), data.get("expect_state")
    return list(data), None


def find_packs(folder: Path) -> tuple[list[tuple[Path, Path | None, Path]], list[str]]:
    packs, problems = [], []
    for img in sorted(folder.iterdir()):
        if img.suffix.lower() not in IMAGE_EXT or ".back" in img.suffixes or img.stem.endswith(".back"):
            continue
        labels = img.with_name(img.stem + ".labels.json")
        if not labels.is_file():
            problems.append(f"{img.name}: no {labels.name}, skipped")
            continue
        back = next((img.with_name(img.stem + ".back" + ext) for ext in IMAGE_EXT
                     if img.with_name(img.stem + ".back" + ext).is_file()), None)
        packs.append((img, back, labels))
    return packs, problems


def evaluate(folder: Path, pipeline, dataset: str) -> dict:
    from greenray.app import load_image
    packs, problems = find_packs(folder)
    rows, expected_total, found_total, sev_ok, false_total, unreadable, times = [], 0, 0, 0, 0, 0, []
    state_checks = []
    for front, back, labels_path in packs:
        expected, expect_state = load_labels(labels_path)
        results = [pipeline.scan(load_image(front))]
        if back is not None:
            results.append(pipeline.scan(load_image(back)))
        flags = [f for r in results for f in r.flags]
        seconds = sum(r.seconds["total"] for r in results)
        times.append(seconds)
        is_unreadable = all(r.state == "UNREADABLE" for r in results)
        unreadable += is_unreadable
        state = "UNREADABLE" if is_unreadable else ("FLAGGED" if flags else "NOTHING_FLAGGED")
        if expect_state:
            state_checks.append(state == expect_state)
        found, missed = [], []
        for e in expected:
            hits = [f for f in flags if claim_matches(e["phrase"], f)]
            if hits:
                found.append(e["phrase"])
                sev_ok += any(f["severity"] == e["expected_severity"] for f in hits)
            else:
                missed.append(e["phrase"])
        false = [f for f in flags if not any(claim_matches(e["phrase"], f) for e in expected)]
        expected_total += len(expected)
        found_total += len(found)
        false_total += len(false)
        rows.append({"pack": front.name, "state": state, "expected": len(expected),
                     "found": len(found), "missed": missed,
                     "false": [f"{f['matched']} ({f['rule_id']})" for f in false],
                     "seconds": seconds})
    n = len(rows)
    return {
        "dataset": dataset, "n": n, "problems": problems, "rows": rows,
        "expected": expected_total, "found": found_total,
        "recall": found_total / expected_total if expected_total else float("nan"),
        "severity_match": sev_ok / found_total if found_total else float("nan"),
        "false_flags": false_total,
        "false_per_10": false_total / n * 10 if n else float("nan"),
        "unreadable": unreadable,
        "unreadable_per_10": unreadable / n * 10 if n else float("nan"),
        "state_checks": (sum(state_checks), len(state_checks)),
        "median_s": median(times) if times else float("nan"),
    }


def acceptance(m: dict) -> list[tuple[str, bool]]:
    rec, fp, unr, med = ACCEPTANCE[m["dataset"]]
    checks = [(f"recall {m['recall']:.2f} {'>=' if m['dataset'] == 'real' else '>'} {rec:.2f}",
               m["recall"] >= rec if m["dataset"] == "real" else m["recall"] > rec),
              (f"false flags {m['false_per_10']:.1f} per 10 packs <= {fp:.1f}", m["false_per_10"] <= fp),
              (f"median {m['median_s']:.2f} s <= {med:.1f} s", m["median_s"] <= med)]
    if unr is not None:
        checks.append((f"unreadable {m['unreadable_per_10']:.1f} per 10 packs <= {unr:.1f}",
                       m["unreadable_per_10"] <= unr))
    return checks


def to_markdown(m: dict, machine: str) -> str:
    if m["dataset"] == "real":
        title = "## Real-pack evaluation"
        note = "Real retail packs photographed and labelled by the team."
    else:
        title = "## Mock-pack self-check (team-made images, NOT an accuracy figure)"
        note = ("These images and their labels were made by the GreenRay team, so this checks "
                "that the pipeline works end to end. It says nothing about real packs.")
    sc_ok, sc_n = m["state_checks"]
    lines = [title, "", note, "",
             f"- Date: {today()}",
             f"- Machine: {machine}",
             f"- Packs (N): {m['n']}",
             f"- Recall: {m['recall'] * 100:.1f}% ({m['found']} of {m['expected']} labelled claims flagged)",
             f"- Severity matches label: {m['severity_match'] * 100:.1f}% of flagged claims",
             f"- False flags: {m['false_flags']} in total, {m['false_per_10']:.1f} per 10 packs",
             f"- Unreadable packs: {m['unreadable']} of {m['n']}",
             f"- Median time per pack: {m['median_s']:.2f} s (OCR + rules, photo mode, one frame per side)"]
    if sc_n:
        lines.append(f"- Expected-state checks (e.g. blurred pack shows UNREADABLE): {sc_ok} of {sc_n}")
    lines += ["", "| Pack | State | Labelled claims | Flagged | Missed | False flags | Seconds |",
              "|---|---|---|---|---|---|---|"]
    for r in m["rows"]:
        lines.append(f"| {r['pack']} | {r['state']} | {r['expected']} | {r['found']} | "
                     f"{', '.join(r['missed']) or '-'} | {', '.join(r['false']) or '-'} | {r['seconds']:.2f} |")
    lines += ["", "Acceptance (" + m["dataset"] + "): " +
              "; ".join(f"{'PASS' if ok else 'FAIL'} {txt}" for txt, ok in acceptance(m))]
    return "\n".join(lines)


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate GreenRay on labelled pack photos")
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--dataset", choices=["real", "mock"], default=None,
                    help="default: 'mock' if the folder holds mock_/clean_ files, else 'real'")
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    ap.add_argument("--machine", default=None, help="laptop model, if auto-detection is wrong")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)

    if not args.dir.is_dir():
        print(f"Folder not found: {args.dir}")
        return 2
    names = [p.name for p in args.dir.iterdir()]
    looks_mock = any(n.startswith(("mock_", "clean_", "unreadable_")) for n in names)
    dataset = args.dataset or ("mock" if looks_mock else "real")
    if dataset == "real" and looks_mock:
        print("This folder holds team-made mock packs. They cannot be reported as real packs.")
        return 2
    packs, problems = find_packs(args.dir)
    for p in problems:
        print("WARNING:", p)
    if len(packs) < config.MIN_REAL_PACKS:
        print(f"Need at least {config.MIN_REAL_PACKS} {'real ' if dataset == 'real' else ''}packs; "
              f"got {len(packs)}. Cannot report accuracy.")
        return 3

    from greenray import network_guard
    network_guard.install()
    if pipeline is None:
        from greenray.app import build_pipeline
        pipeline = build_pipeline()
    m = evaluate(args.dir, pipeline, dataset)
    machine = args.machine or machine_name()
    md = to_markdown(m, machine)
    print(md)
    print(network_guard.summary_line())
    if not args.no_write:
        write_section(args.results, dataset, md)
        print(f"Written to {args.results} (section '{dataset}').")
    return 0 if all(ok for _, ok in acceptance(m)) else 1


if __name__ == "__main__":
    sys.exit(main())
