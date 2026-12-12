"""Module 14: the submission package is generated only from measured numbers."""
from __future__ import annotations

import re
import sys

import pytest

from tests.conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import make_submission as ms  # noqa: E402

RESULTS = ROOT / "docs" / "RESULTS.md"
FILES = {"abstract.md", "pitch.md", "prior_art.md", "disclosures.md", "sources.md", "scoring_map.md"}

# A synthetic real-pack section, used only inside these tests' temp folders.
REAL = """<!-- BEGIN real -->
## Real-pack evaluation

- Date: 2027-01-20
- Machine: Test fixture machine
- Packs (N): 12
- Recall: {recall}% ({found} of 20 labelled claims flagged)
- False flags: 2 in total, 1.7 per 10 packs

Acceptance (real): {verdict} recall {r2} >= 0.70; PASS false flags 1.7 per 10 packs <= 2.0
<!-- END real -->
"""


def _passing_text() -> str:
    """docs/RESULTS.md as the tools wrote it, with the recorded test run shown as passing.

    These tests check how the package is generated, not the outcome of the last
    recorded test run: that record is about to be replaced by the run these tests
    are part of, and a recorded failure must not make every later run fail too.
    tools/final_check.py still generates the package from the real file.
    """
    text = RESULTS.read_text(encoding="utf-8")
    text = re.sub(r"(Result: \d+ passed, )\d+ failed, \d+ errors", r"\g<1>0 failed, 0 errors", text)
    return re.sub(r"pytest exit code: \d+", "pytest exit code: 0", text)


@pytest.fixture
def results(tmp_path):
    p = tmp_path / "RESULTS_passing.md"
    p.write_text(_passing_text(), encoding="utf-8")
    return p


def _results(tmp_path, extra: str = "", replace: tuple[str, str] | None = None):
    text = _passing_text()
    if replace:
        text = text.replace(*replace)
    p = tmp_path / "RESULTS.md"
    p.write_text(text + extra, encoding="utf-8")
    return p


def test_generates_six_files(tmp_path, results):
    out = tmp_path / "submission"
    assert ms.main(["--out", str(out), "--results", str(results)]) == 0
    assert {p.name for p in out.iterdir()} == FILES


def test_refuses_without_results(tmp_path, capsys):
    out = tmp_path / "submission"
    assert ms.main(["--out", str(out), "--results", str(tmp_path / "missing.md")]) == 1
    assert not out.exists()
    assert "REFUSED" in capsys.readouterr().out


def test_refuses_tbd(tmp_path):
    out = tmp_path / "submission"
    p = _results(tmp_path, extra="\n- Real-pack recall: TBD\n")
    assert ms.main(["--out", str(out), "--results", str(p)]) == 1
    assert not out.exists()


def test_refuses_missing_section(tmp_path):
    text = _passing_text()
    text = re.sub(r"<!-- BEGIN speed -->.*?<!-- END speed -->", "", text, flags=re.S)
    p = tmp_path / "RESULTS.md"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ms.SubmissionError, match="speed"):
        ms.build(p)


def test_refuses_failed_tests(tmp_path):
    p = _results(tmp_path, replace=(" 0 failed,", " 1 failed,"))
    with pytest.raises(ms.SubmissionError, match="failed"):
        ms.build(p)


def test_no_forbidden_phrases(results):
    for name, text in ms.build(results).items():
        low = text.lower()
        for w in ("compliant", "world's first", "99%", "reduces co₂", "reduces co2", "fully packaged",
                  "validated", "certified", "illegal"):
            assert w not in low, (name, w)


def test_forbidden_phrase_stops_generation(results, monkeypatch):
    monkeypatch.setattr(ms, "PITCH", "Hold a package to the webcam and GreenRay tells you the "
                                     "pack is fully compliant with the EU law, offline, now.")
    with pytest.raises(ms.SubmissionError):
        ms.build(results)


def test_pitch_and_abstract_length(results):
    files = ms.build(results)
    pitch = files["pitch.md"].splitlines()[-1]
    assert len(pitch.split()) == 20
    words = len(re.sub(r"^#.*$", "", files["abstract.md"], flags=re.M).split())
    assert 270 <= words <= 330, words


def test_every_abstract_number_traced(results):
    r = ms.read_results(results)
    files = ms.build(results)
    for name in ("abstract.md", "pitch.md", "disclosures.md"):
        assert ms.untraced_numbers(files[name], r) == [], name
    assert r["mock_n"] in files["abstract.md"] and r["tests_passed"] in files["abstract.md"]
    assert r["photo_median"] in files["abstract.md"] and r["camera_median"] in files["abstract.md"]


def test_untraced_number_detected(results):
    r = ms.read_results(results)
    assert ms.untraced_numbers("It reached 87.5% recall on 4321 packs.", r) == ["87.5", "4321"]


def test_no_real_packs_said_plainly(results):
    files = ms.build(results)
    assert "Not yet tested on real retail packs" in files["abstract.md"]
    assert "not on real retail products" in files["disclosures.md"]


@pytest.mark.parametrize("verdict,score,total", [(None, 5, 7.40), ("PASS", 7, 7.70), ("FAIL", 3, 7.10)])
def test_prototype_score_follows_real_packs(tmp_path, verdict, score, total):
    extra = "" if verdict is None else "\n" + REAL.format(
        recall="75.0" if verdict == "PASS" else "50.0", found=15 if verdict == "PASS" else 10,
        verdict=verdict, r2="0.75" if verdict == "PASS" else "0.50")
    files = ms.build(_results(tmp_path, extra=extra))
    assert f"| Prototype | 15% | {score} |" in files["scoring_map.md"]
    assert f"**{total:.2f}**" in files["scoring_map.md"]
    if verdict:
        assert "On 12 real retail packs" in files["abstract.md"]
        assert ("meeting" if verdict == "PASS" else "below") in files["abstract.md"]


def test_weighted_total_matches_plan():
    assert ms.weighted_total(5) == 7.4
    assert ms.weighted_total(3) == 7.1
