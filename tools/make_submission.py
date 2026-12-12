"""Generate the submission package from docs/RESULTS.md (Module 14).

    python tools/make_submission.py [--out submission] [--results docs/RESULTS.md]

Writes six files to submission/:

    abstract.md     about 300 words; every measured number comes from RESULTS.md
    pitch.md        the 20-word pitch
    prior_art.md    from docs/PRIOR_ART.md
    disclosures.md  from docs/DISCLOSURES.md, plus the disclosure paragraph
    sources.md      external facts with their sources, and where each measured number comes from
    scoring_map.md  honest self-score; the Prototype score follows the real-pack result

It refuses to write anything when RESULTS.md is missing, contains "TBD", or
lacks the mock, speed or tests sections; when a number in the abstract, pitch
or disclosures cannot be traced to RESULTS.md or to the cited facts below; or
when any file would contain a forbidden phrase.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from _common import ROOT

# ---------------------------------------------------------------------------
# External facts. Each is quoted with its source; none is measured by GreenRay.
# Links were not opened during the build (no internet in the build container):
# check each one before submitting.
EXTERNAL = {
    "directive": {"text": "Directive (EU) 2024/825",
                  "source": "Official Journal of the European Union, L series; EUR-Lex: "
                            "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202400825"},
    "applies_from": {"text": "27 September 2026",
                     "source": "Directive (EU) 2024/825, Article 4: member states apply the measures "
                               "from 27 September 2026"},
    "ec_vague": {"text": "53.3%",
                 "source": "European Commission press release IP/23/1692: 53.3% of "
                           "environmental claims examined were vague, misleading or unfounded; "
                           "https://ec.europa.eu/commission/presscorner/detail/en/ip_23_1692"},
    "eu_my_imports": {"text": "€30.3 billion",
                      "source": "European Commission, DG Trade, EU-Malaysia trade relations page: "
                                "EU imports of goods from Malaysia, 2025; "
                                "https://policy.trade.ec.europa.eu/eu-trade-relationships-country-and-region/"
                                "countries-and-regions/malaysia_en"},
    "quotes_checked": {"text": "10 December 2026",
                       "source": "rulebook/quotes.json: excerpts checked by the team against the EUR-Lex "
                                 "Official Journal PDF on 10 December 2026"},
}
OTHER_SOURCES = [
    "European Commission Q&A on Directive (EU) 2024/825 (empowering consumers for the green transition)",
    "Freshfields, \"EmpCo goes live\" (May 2026): infringement proceedings over transposition",
    "Bird & Bird on the adoption of the Directive: examples of generic environmental claims",
    "RapidOCR (https://github.com/RapidAI/RapidOCR): Apache-2.0 licence for the code and the converted models",
    "wordfreq 3.1.1 by Robyn Speer (https://github.com/rspeer/wordfreq): the English and Malay "
    "word list in rulebook/words.txt, CC BY-SA 4.0",
    "climatebert/environmental_claims dataset card: labels are claim / not claim, which is why "
    "GreenRay has no vagueness score",
    "Prior art: EcoClaim, Veridex, greenwashing-detection-app, greenwashing-check (see prior_art.md)",
]

PITCH = ("Hold a package to the webcam: GreenRay marks wording restricted by the EU's new "
         "green-claims law, cites the rule, offline.")
TITLE = "GreenRay: an offline greenwash X-ray for product packaging"

FORBIDDEN = ("compliant", "world's first", "world’s first", "99%", "reduces co₂", "reduces co2",
             "fully packaged", "validated", "certified", "illegal", "greener")

# Self-score from the final plan. Prototype follows the real-pack result.
WEIGHTS = [("Creativity", 0.20, 7, "Live, offline, cited flags on the judge's pick; a cloud tool exists for uploads"),
           ("Relevance", 0.20, 9, "Law applies since 27 September 2026; Malaysian factories print packs sold in the EU"),
           ("Impact", 0.20, 6, "No CO2 claim; information integrity only"),
           ("Clarity", 0.25, 9, "The judge's own pick lights up with the cited rule")]
PROTOTYPE_WEIGHT = 0.15
PROTOTYPE_SCORES = {
    "none": (5, "Works end to end, with rewrites, fix pack, typed check, comparison and report, but untested on real packs"),
    "pass": (7, "Works end to end and passed the real-pack acceptance test (see RESULTS.md)"),
    "fail": (3, "Works end to end, but failed the real-pack acceptance test (see RESULTS.md)"),
}


class SubmissionError(Exception):
    """Raised when the package must not be generated."""


# ---------------------------------------------------------------------------
def section(text: str, key: str) -> str | None:
    m = re.search(rf"<!-- BEGIN {re.escape(key)} -->(.*?)<!-- END {re.escape(key)} -->", text, re.S)
    return m.group(1) if m else None


def _find(pattern: str, text: str, what: str) -> re.Match:
    m = re.search(pattern, text)
    if not m:
        raise SubmissionError(f"RESULTS.md: cannot find {what}")
    return m


def read_results(path: Path) -> dict:
    """The numbers the submission may use, parsed from RESULTS.md."""
    if not path.is_file():
        raise SubmissionError(f"{path} does not exist. Run tools/run_tests.py, tools/eval_real.py "
                              "and tools/bench.py first.")
    text = path.read_text(encoding="utf-8")
    if "TBD" in text:
        raise SubmissionError(f"{path} contains 'TBD'. Measure the number or remove the line.")
    missing = [k for k in ("mock", "speed", "tests") if section(text, k) is None]
    if missing:
        raise SubmissionError(f"RESULTS.md has no {', '.join(missing)} section(s). Run "
                              + ", ".join({"mock": "tools/eval_real.py --dir mocks",
                                           "speed": "tools/bench.py",
                                           "tests": "tools/run_tests.py"}[k] for k in missing) + ".")
    mock, speed, tests = section(text, "mock"), section(text, "speed"), section(text, "tests")
    r = {"text": text}
    r["mock_n"] = _find(r"Packs \(N\): (\d+)", mock, "mock pack count").group(1)
    m = _find(r"\((\d+) of (\d+) labelled claims flagged\)", mock, "mock recall")
    r["mock_found"], r["mock_expected"] = m.group(1), m.group(2)
    r["mock_false"] = _find(r"False flags: (\d+) in total", mock, "mock false flags").group(1)
    r["speed_machine"] = _find(r"- Machine: (.+)", speed, "speed machine").group(1).strip()
    r["photo_median"] = _find(r"\| Photo mode[^|]*\| \d+ \| ([\d.]+) \|", speed, "photo median").group(1)
    r["camera_median"] = _find(r"\| Camera mode[^|]*\| \d+ \| ([\d.]+) \|", speed, "camera median").group(1)
    m = _find(r"Result: (\d+) passed, (\d+) failed, (\d+) errors, (\d+) skipped, of (\d+) tests", tests,
              "test counts")
    r.update(tests_passed=m.group(1), tests_failed=m.group(2), tests_errors=m.group(3),
             tests_skipped=m.group(4), tests_total=m.group(5))
    r["version"] = _find(r"GreenRay version: ([\d.]+)", tests, "GreenRay version").group(1)
    m = _find(r"Rulebook: version ([\d.]+), (\d+) rules loaded", tests, "rule count")
    r["rulebook_version"], r["rule_count"] = m.group(1), m.group(2)
    if r["tests_failed"] != "0" or r["tests_errors"] != "0":
        raise SubmissionError(f"RESULTS.md records {r['tests_failed']} failed and {r['tests_errors']} "
                              "erroring tests. Fix them and run tools/run_tests.py again.")
    real = section(text, "real")
    r["real"] = None
    if real is not None:
        m = _find(r"\((\d+) of (\d+) labelled claims flagged\)", real, "real-pack recall")
        r["real"] = {
            "n": _find(r"Packs \(N\): (\d+)", real, "real pack count").group(1),
            "recall": _find(r"Recall: ([\d.]+)%", real, "real recall").group(1),
            "found": m.group(1), "expected": m.group(2),
            "false_per_10": _find(r"False flags: \d+ in total, ([\d.]+) per 10 packs", real,
                                  "real false flags").group(1),
            "machine": _find(r"- Machine: (.+)", real, "real machine").group(1).strip(),
            "date": _find(r"- Date: (.+)", real, "real date").group(1).strip(),
            "accepted": "FAIL" not in _find(r"Acceptance \(real\): (.+)", real, "real acceptance").group(1),
        }
    pkg = section(text, "package")
    r["windows_build"] = bool(pkg and "(win32)" in pkg and "Smoke test" in pkg and ": PASS" in pkg)
    return r


# ---------------------------------------------------------------------------
def real_sentence(r: dict) -> str:
    real = r["real"]
    if real is None:
        return "Not yet tested on real retail packs, so we report no accuracy figure."
    verdict = "meeting" if real["accepted"] else "below"
    return (f"On {real['n']} real retail packs photographed and labelled by the team, it flagged "
            f"{real['found']} of {real['expected']} labelled claims ({real['recall']}% recall) with "
            f"{real['false_per_10']} false flags per 10 packs, {verdict} our acceptance threshold.")


def abstract(r: dict) -> str:
    e = {k: v["text"] for k, v in EXTERNAL.items()}
    build = ("packaged as a one-folder Windows build" if r["windows_build"]
             else "the Windows packaged build is not yet tested")
    body = f"""GreenRay is an offline Windows app that reads green claims on product packaging through a laptop webcam and marks wording restricted by {e['directive']}, which member states apply from {e['applies_from']}. The Directive bans generic claims such as "eco-friendly" unless the trader can demonstrate recognised excellent environmental performance (Annex I point 4a), product claims of neutral or reduced greenhouse-gas impact based on offsetting (point 4c), and sustainability labels not based on a certification scheme or set up by public authorities (point 2a). A European Commission study found that {e['ec_vague']} of environmental claims examined in the EU were vague, misleading or unfounded. The EU imported {e['eu_my_imports']} of goods from Malaysia in 2025, and packaging teams lack a private tool to check artwork before printing.

GreenRay runs a neural OCR model (RapidOCR) on the CPU and passes the text to a versioned rulebook: {r['rule_count']} rules in English and Malay, each tied to an Annex I point and a quote from the Directive. Rules, not a model, make every judgement, so each flag is reproducible and explainable. Flags are RED (restricted wording with no exception visible) or AMBER (lawful only with evidence the tool cannot see). GreenRay never gives a compliance verdict: it shows "unreadable" when OCR confidence is low and "nothing flagged" when no rule matches. A network guard blocks every non-loopback connection. It also proposes wording to print instead, with blanks for the trader's evidence, re-checked by the same rules, and saves an offline report.

Status: prototype v{r['version']}; {build}. {r['tests_passed']} automated tests pass ({r['tests_skipped']} skipped). On {r['mock_n']} team-made mock pack images it flagged {r['mock_found']} of {r['mock_expected']} labelled claims; median time was {r['photo_median']} s per photo and {r['camera_median']} s per three-frame camera scan. Timing machine: {r['speed_machine']}. {real_sentence(r)} GreenRay is a pre-check, not legal advice, and makes no claim about emissions."""
    return f"# {TITLE}\n\n## Abstract\n\n{body}\n"


def disclosure_paragraph(r: dict) -> str:
    real = r["real"]
    tested = (f"It has been tested on {real['n']} real retail packs (see the measured result in the abstract) "
              f"and on {r['mock_n']} team-made mock pack images."
              if real else
              f"It has been tested only on {r['mock_n']} team-made mock pack images, not on real retail "
              "products, so we report no accuracy figure.")
    build = ("" if r["windows_build"] else
             " The Windows packaged build is not yet tested on the demo laptop; the demo runs the "
             "development build (run_greenray.bat).")
    return (f"GreenRay v{r['version']} is a prototype. Its {r['rule_count']} rules quote excerpts of "
            f"{EXTERNAL['directive']['text']}, checked by the team against the EUR-Lex Official Journal "
            f"PDF on {EXTERNAL['quotes_checked']['text']}. {tested} It does not check whether a claim "
            "is true, does not give legal advice, and does not measure or lower emissions. A vagueness "
            f"score, a claim classifier and an installer wizard are not built.{build}")


def disclosures(r: dict) -> str:
    doc = (ROOT / "docs" / "DISCLOSURES.md").read_text(encoding="utf-8")
    keep = []
    for heading in ("Not yet built (disclosed)", "Out of scope", "Known limitations found while building",
                    "Read aloud before any judge interaction"):
        m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", doc, re.S | re.M)
        if m:
            keep.append(f"## {heading}\n{m.group(1).rstrip()}\n")
    return ("# Disclosures\n\n## Disclosure paragraph\n\n" + disclosure_paragraph(r) + "\n\n"
            + "\n".join(keep) + "\nFull list, kept current: docs/DISCLOSURES.md.\n")


def prior_art() -> str:
    doc = (ROOT / "docs" / "PRIOR_ART.md").read_text(encoding="utf-8")
    return doc.replace("# Prior art", "# Prior art (submission copy of docs/PRIOR_ART.md)", 1)


def sources(r: dict) -> str:
    lines = ["# Sources", "",
             "## External facts quoted in the abstract", "",
             "Links were not opened during the build (no internet in the build container). Check "
             "each before submitting.", ""]
    for v in EXTERNAL.values():
        lines.append(f"- **{v['text']}**: {v['source']}")
    lines += ["", "## Other sources", ""] + [f"- {s}" for s in OTHER_SOURCES]
    lines += ["", "## Numbers measured by GreenRay", "",
              "Every measured number in this package is copied from docs/RESULTS.md, which only the "
              "tools write:", "",
              f"- Rules ({r['rule_count']}), version and test counts: section 'tests' (tools/run_tests.py)",
              f"- Mock-pack self-check ({r['mock_found']} of {r['mock_expected']} claims, {r['mock_n']} packs): "
              "section 'mock' (tools/eval_real.py --dir mocks)",
              f"- Speed ({r['photo_median']} s photo, {r['camera_median']} s camera): section 'speed' "
              "(tools/bench.py)",
              "- Real packs: " + (f"section 'real' (tools/eval_real.py --dir real_packs), {r['real']['date']}"
                                  if r["real"] else "none measured yet")]
    return "\n".join(lines) + "\n"


def prototype_status(r: dict) -> str:
    if r["real"] is None:
        return "none"
    return "pass" if r["real"]["accepted"] else "fail"


def weighted_total(prototype_score: int) -> float:
    return round(sum(w * s for _, w, s, _ in WEIGHTS) + PROTOTYPE_WEIGHT * prototype_score, 2)


def scoring_map(r: dict) -> str:
    status = prototype_status(r)
    p_score, p_why = PROTOTYPE_SCORES[status]
    rows = WEIGHTS + [("Prototype", PROTOTYPE_WEIGHT, p_score, p_why)]
    total = weighted_total(p_score)
    lines = ["# Scoring map (self-assessed)", "",
             "Our own honest score against the judging criteria. Not a judge's score.", "",
             "| Criterion | Weight | Honest score | Weighted | Why |", "|---|---|---|---|---|"]
    for name, w, s, why in rows:
        lines.append(f"| {name} | {w * 100:.0f}% | {s} | {w * s:.2f} | {why} |")
    lines.append(f"| **Weighted total** | 100% | | **{total:.2f}** | "
                 + " + ".join(f"{w * s:.2f}" for _, w, s, _ in rows) + " |")
    lines += ["", "The Prototype score follows the real-pack test: 5 before it runs, 7 if it meets the "
              "acceptance threshold, 3 if it does not. "
              f"Today: {'not run' if status == 'none' else ('passed' if status == 'pass' else 'failed')}."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*")
# Names, not measurements: the Directive's number, Annex I point and Article numbers,
# SHA-256, and the "net zero by 2040" example of a future claim.
ALWAYS_OK = {"2024", "825", "2", "4", "6", "10", "256", "2040"}


def _config_numbers() -> str:
    """Design thresholds from greenray/config.py (set by design, not measured)."""
    sys.path.insert(0, str(ROOT))
    from greenray import config
    vals = (config.UNREADABLE_BELOW, config.READABLE_FROM, config.GLARE_RETRY_BELOW, config.VOTE_MIN_CONF)
    return " ".join(f"{v:.2f}" for v in vals)


def untraced_numbers(text: str, r: dict) -> list[str]:
    """Numbers in text found neither in RESULTS.md, nor in an EXTERNAL fact, nor in config."""
    pool = " ".join([r["text"], _config_numbers()]
                    + [v["text"] + " " + v["source"] for v in EXTERNAL.values()])
    bad = []
    for n in NUM.findall(text):
        if n in ALWAYS_OK or re.search(rf"(?<![\d.]){re.escape(n)}(?![\d]|\.\d)", pool):
            continue
        bad.append(n)
    return bad


def forbidden_in(text: str) -> list[str]:
    low = text.lower()
    return [w for w in FORBIDDEN if w in low]


def build(results_path: Path) -> dict[str, str]:
    """All six files as {name: text}; raises SubmissionError instead of writing a bad package."""
    r = read_results(results_path)
    files = {"abstract.md": abstract(r), "pitch.md": f"# Pitch\n\n{PITCH}\n",
             "prior_art.md": prior_art(), "disclosures.md": disclosures(r),
             "sources.md": sources(r), "scoring_map.md": scoring_map(r)}
    words = len(PITCH.split())
    if words != 20:
        raise SubmissionError(f"the pitch has {words} words, not 20")
    for name in ("abstract.md", "pitch.md", "disclosures.md"):
        bad = untraced_numbers(files[name], r)
        if bad:
            raise SubmissionError(f"{name}: numbers not traceable to RESULTS.md or a cited source: {bad}")
    for name, text in files.items():
        bad = forbidden_in(text)
        if bad:
            raise SubmissionError(f"{name} contains forbidden wording {bad}. Remove it and regenerate.")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "submission")
    ap.add_argument("--results", type=Path, default=ROOT / "docs" / "RESULTS.md")
    args = ap.parse_args(argv)
    try:
        files = build(args.results)
    except SubmissionError as e:
        print(f"REFUSED: {e}")
        print("Nothing was written.")
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (args.out / name).write_text(text, encoding="utf-8")
        print(f"wrote {args.out / name}")
    words = len(re.sub(r"^#.*$", "", files["abstract.md"], flags=re.M).split())
    print(f"Abstract: {words} words. Pitch: {len(PITCH.split())} words. No forbidden phrases; "
          "every number traced to RESULTS.md or a cited source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
