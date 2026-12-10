"""Evaluation harness tests (Module 7): eval_real.py, bench.py, collect_real.py labelling."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import bench  # noqa: E402
import collect_real  # noqa: E402
import eval_real  # noqa: E402

from greenray import config  # noqa: E402


def test_eval_runs_on_mock(pipeline, tmp_path, capsys):
    results = tmp_path / "RESULTS.md"
    code = eval_real.main(["--dir", str(config.MOCKS_DIR), "--results", str(results)], pipeline=pipeline)
    out = capsys.readouterr().out
    assert "Mock-pack self-check" in out and "NOT an accuracy figure" in out
    m = eval_real.evaluate(config.MOCKS_DIR, pipeline, "mock")
    assert m["n"] == 11
    assert m["recall"] > 0.85
    assert m["false_per_10"] <= 1.0
    assert m["state_checks"] == (1, 1)          # the blurred pack is UNREADABLE
    assert code == 0
    text = results.read_text(encoding="utf-8")
    assert "<!-- BEGIN mock -->" in text and "<!-- BEGIN real -->" not in text


def test_eval_refuses_small_n(pipeline, tmp_path, capsys):
    small = tmp_path / "real_packs"
    small.mkdir()
    for name in ("mock_01_water", "mock_02_snack", "clean_02_rice"):
        for ext in (".png", ".labels.json"):
            shutil.copy(config.MOCKS_DIR / f"{name}{ext}", small / f"{name.split('_', 1)[1]}{ext}")
    results = tmp_path / "RESULTS.md"
    code = eval_real.main(["--dir", str(small), "--results", str(results)], pipeline=pipeline)
    assert code == 3
    assert "Need at least 10 real packs; got 3. Cannot report accuracy." in capsys.readouterr().out
    assert not results.exists()


def test_eval_refuses_mocks_as_real(pipeline, tmp_path):
    code = eval_real.main(["--dir", str(config.MOCKS_DIR), "--dataset", "real",
                           "--results", str(tmp_path / "R.md")], pipeline=pipeline)
    assert code == 2 and not (tmp_path / "R.md").exists()


def test_eval_counts_missed_and_false_flags():
    flag = {"matched": "eco friendly", "phrase": "Eco-friendly bottle", "severity": "RED"}
    assert eval_real.claim_matches("eco-friendly", flag)
    assert not eval_real.claim_matches("carbon neutral", flag)
    assert eval_real.claim_matches("100% sustainable", {"matched": "100%sustainable", "phrase": "100%sustainable"})


def test_bench_under_5s(pipeline, tmp_path, capsys):
    results = tmp_path / "RESULTS.md"
    code = bench.main(["--runs", "10", "--results", str(results)], pipeline=pipeline)
    out = capsys.readouterr().out
    median_line = [l for l in out.splitlines() if l.startswith("| Camera mode")][0]
    median_s = float(median_line.split("|")[3])
    assert median_s < config.BENCH_MAX_MEDIAN_S, f"camera-mode median {median_s:.2f} s"
    assert code == 0 and "## Speed" in results.read_text(encoding="utf-8")


def test_collect_real_labels_without_showing_flags(pipeline, tmp_path, capsys):
    """Scripted run of the labelling flow with a photo standing in for the webcam."""
    from greenray.app import load_image
    from greenray.camera import Camera, FileCapture
    img = load_image(config.MOCKS_DIR / "mock_01_water.png")
    cam = Camera(capture_factory=lambda i: FileCapture(img))
    assert cam.open(0)
    answers = iter(["n",                     # no back side
                    "", "", "r", "eco-friendly", "",   # 4 phrases: skip, skip, RED (+claim words), skip
                    "plastic-free cap", "a", ""])       # one claim the camera missed, then done
    path = collect_real.collect_one(cam, pipeline, "water", tmp_path, ask=lambda _p: next(answers),
                                    grab=lambda c, t: c.capture_three(gap_s=0)[0])
    labels = json.loads(path.read_text())
    assert labels == [{"phrase": "eco-friendly", "expected_severity": "RED"},
                      {"phrase": "plastic-free cap", "expected_severity": "AMBER"}]
    assert (tmp_path / "01_water.png").is_file()
    out = capsys.readouterr().out
    assert "RED" not in out.split("Phrases the camera read")[1].split("[1]")[0]  # no tool verdicts shown
