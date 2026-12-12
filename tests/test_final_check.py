"""Module 15: the final gate prints its closing line only when every check passes."""
from __future__ import annotations

import sys

import pytest

from tests.conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import final_check as fc  # noqa: E402

CHECKS = ["check_tests", "check_real_packs", "check_speed", "demo_flow", "check_netlog",
          "check_submission", "check_packaged"]


@pytest.fixture(autouse=True)
def _guard_off():
    yield
    from greenray import network_guard
    network_guard.uninstall()


def test_demo_flow_headless(tmp_path, qtbot):
    ok, detail = fc.demo_flow(tmp_path)
    assert ok, detail
    for step in ("mock 01", "flag 1", "S report", "R rewrite", "P fix pack", "T typed",
                 "clean pack", "blurred pack"):
        assert f"ok {step}" in detail
    assert len(list(tmp_path.glob("*.html"))) == 1
    assert len(list(tmp_path.glob("fix_*/SHA256SUMS.txt"))) == 1


def test_real_packs_missing_folder_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "REAL_DIR", tmp_path / "real_packs")
    ok, detail = fc.check_real_packs([])
    assert not ok and "at least 10 real packs" in detail


def test_real_packs_too_few_fails(tmp_path, monkeypatch):
    d = tmp_path / "real_packs"
    d.mkdir()
    monkeypatch.setattr(fc, "REAL_DIR", d)
    ok, detail = fc.check_real_packs(["--machine", "test"])
    assert not ok and "10" in detail


def test_packaged_requires_windows_pass(tmp_path, monkeypatch):
    p = tmp_path / "RESULTS.md"
    monkeypatch.setattr(fc, "RESULTS", p)
    p.write_text("<!-- BEGIN package -->\n## Packaged build (linux)\n- Smoke test (x): PASS, 1 s\n"
                 "<!-- END package -->\n", encoding="utf-8")
    assert fc.check_packaged()[0] is False
    p.write_text("<!-- BEGIN package -->\n## Packaged build (win32)\n- Smoke test (x): PASS, 1 s\n"
                 "<!-- END package -->\n", encoding="utf-8")
    assert fc.check_packaged()[0] is True


def _fake_checks(monkeypatch, failing: str | None):
    for name in CHECKS:
        ok = name != failing
        monkeypatch.setattr(fc, name, lambda *a, _ok=ok, _n=name: (_ok, f"{_n} {'fine' if _ok else 'broken'}"))


def test_no_closing_line_when_a_check_fails(monkeypatch, capsys):
    for failing in CHECKS:
        _fake_checks(monkeypatch, failing)
        assert fc.main([]) == 1
        out = capsys.readouterr().out
        assert "ALL CHECKS PASSED" not in out
        assert "GreenRay v1.0 is built" not in out
        assert f"{failing} broken" in out


def test_closing_line_uses_measured_numbers(monkeypatch, capsys, tmp_path):
    p = tmp_path / "RESULTS.md"
    p.write_text("<!-- BEGIN speed -->\n| Camera mode (3 frames + vote) | 30 | 1.23 | 1.5 | 1.6 |\n"
                 "<!-- END speed -->\n<!-- BEGIN real -->\n- Packs (N): 14\n- Recall: 78.6% (11 of 14)\n"
                 "- False flags: 1 in total, 0.7 per 10 packs\n<!-- END real -->\n", encoding="utf-8")
    monkeypatch.setattr(fc, "RESULTS", p)
    _fake_checks(monkeypatch, None)
    assert fc.main([]) == 0
    out = capsys.readouterr().out
    assert "ALL CHECKS PASSED" in out
    assert "in 1.23 seconds median" in out and "on 14 real packs with 78.6% recall" in out
    assert "0.7 false flags per 10 packs" in out


def test_final_checklist_has_every_item():
    text = (ROOT / "docs" / "FINAL_CHECKLIST.md").read_text(encoding="utf-8")
    for item in ("All pytest tests pass", "Real-pack test run on at least 10 packs",
                 "Speed benchmark median ≤ 5 s", "Demo flow rehearsed 20 times, recorded once",
                 "Network guard verified with Wi-Fi off", "Submission package generated with real numbers only",
                 "No forbidden phrases in any file", "Backup laptop with the same build, tested",
                 "Backup camera (USB) tested", "Demo basket with 8 real packs",
                 "Printed hostile questions + answers", "Theme change email sent and replied",
                 "Wi-Fi physically off during demo rehearsal"):
        assert f"- [ ] {item}" in text, item
