"""Module 13: the 60-second rehearsal tool and the demo script stay in sync."""
from __future__ import annotations

import sys

from tests.conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import rehearse  # noqa: E402


def test_script_fits_60_seconds():
    steps = rehearse.script()
    assert steps[0].start == 0 and steps[-1].end == rehearse.TOTAL_S == 60
    assert rehearse.check_timing(steps) == []


def test_spoken_lines_match_demo_script():
    doc = (ROOT / "docs" / "DEMO_SCRIPT.md").read_text(encoding="utf-8")
    for step in rehearse.script():
        assert f'"{step.say}"' in doc, step.say
        assert f"| {step.start:.0f}-{step.end:.0f} s |" in doc


def test_spoken_lines_never_give_a_verdict():
    from greenray import config
    for step in rehearse.script():
        low = step.say.lower()
        for w in config.FORBIDDEN_VERDICT_WORDS + ("certified", "greener"):
            assert w not in low, (w, step.say)


def test_timing_check_catches_long_line():
    steps = rehearse.script()
    steps[1].say = " ".join(["word"] * 40)
    assert any("step 2" in w for w in rehearse.check_timing(steps))


def test_speaker_never_speaks_when_sped_up():
    assert rehearse.Speaker(silent=False, rate_factor=10).mode == "print"
    assert rehearse.Speaker(silent=True).mode == "print"


def test_rehearsal_runs_fast(qtbot, pipeline, capsys):
    code = rehearse.main(["--speed", "20", "--no-open", "--hidden"], pipeline=pipeline)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Rehearsal PASS" in out
    for expected in ("FLAGGED", "REWRITE", "FIXPACK fix_", "card(s)", "TYPED FLAGGED", "UNREADABLE",
                     "report "):
        assert expected in out
    assert "Network guard: 0 calls attempted." in out


def test_rehearsal_through_webcam_path(qtbot, pipeline, capsys):
    code = rehearse.main(["--speed", "20", "--no-open", "--hidden", "--camera-file",
                          str(ROOT / "mocks" / "mock_01_water.png")], pipeline=pipeline)
    assert code == 0, capsys.readouterr().out
