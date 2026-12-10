"""Module 10: two-pack comparison (wording only, never a ranking)."""
from __future__ import annotations

import subprocess
import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from greenray import config
from greenray.compare import COMPARE_FORBIDDEN, DISCLAIMER, check_wording, compare
from tests.conftest import ROOT, load


def _scan(pipeline, name):
    return pipeline.scan(load(name))


def _no_forbidden(text: str):
    low = text.lower()
    for w in COMPARE_FORBIDDEN + config.FORBIDDEN_VERDICT_WORDS:
        assert w not in low, (w, text)


def test_compare_two_packs(pipeline):
    c = compare(_scan(pipeline, "mock_01_water.png"), _scan(pipeline, "mock_02_snack.png"))
    assert (c.a.red, c.a.amber) == (1, 0)
    assert (c.b.red, c.b.amber) == (0, 1)
    assert (c.a.unreadable, c.b.unreadable) == (0, 0)
    rows = {r[0]: r[1:] for r in c.table()}
    assert rows["RED flags"] == ("1", "0")
    assert rows["AMBER flags"] == ("0", "1")
    assert rows["UNREADABLE phrases"] == ("0", "0")
    assert rows["Claims found"] == ("eco friendly (R)", "carbon neutral (A)")
    assert "Pack A has 1 more RED flag than Pack B." in c.summary
    assert "Pack A has 1 fewer AMBER flag than Pack B." in c.summary
    assert c.summary.endswith(DISCLAIMER)
    _no_forbidden(c.summary + c.console())


def test_compare_same_counts(pipeline):
    r = _scan(pipeline, "mock_02_snack.png")
    c = compare(r, r)
    assert "same number of RED flags (0)" in c.summary
    assert "same number of AMBER flags (1)" in c.summary


def test_compare_never_says_greener(pipeline):
    names = ["mock_01_water.png", "mock_03_soap.png", "mock_04_coffee.png",
             "clean_01_greentea.png", "unreadable_blur.png"]
    results = {n: _scan(pipeline, n) for n in names}
    for a in names:
        for b in names:
            c = compare(results[a], results[b])
            _no_forbidden(c.summary + "\n" + c.console())
            assert DISCLAIMER in c.summary


def test_compare_handles_one_pack_unreadable(pipeline):
    c = compare(_scan(pipeline, "mock_01_water.png"), _scan(pipeline, "unreadable_blur.png"))
    assert "Pack B: unreadable." in c.summary
    assert "fewer" not in c.summary and "more RED" not in c.summary   # no count claim
    assert c.b.headline() == "Pack B: unreadable."
    assert c.b.unreadable == 1
    rows = {r[0]: r[1:] for r in c.table()}
    assert rows["RED flags"] == ("1", "unreadable")


def test_compare_nothing_flagged_is_not_a_certificate(pipeline):
    c = compare(_scan(pipeline, "clean_01_greentea.png"), _scan(pipeline, "mock_01_water.png"))
    assert "nothing flagged by our 31 rules (not a certificate)" in c.a.headline()


def test_check_wording_rejects_ranking():
    with pytest.raises(ValueError):
        check_wording("Pack A is greener than Pack B.")
    with pytest.raises(ValueError):
        check_wording("Pack B is the better choice.")


# ---------------------------------------------------------------- app
@pytest.fixture
def window(qtbot, pipeline):
    from greenray.app import make_main_window
    w = make_main_window(pipeline, camera=None)
    qtbot.addWidget(w)
    w.resize(1600, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_c_key_compare_flow(window, qtbot):
    qtbot.keyClick(window, Qt.Key_C)
    assert window.compare_mode and window.stack.currentWidget() is window.preview
    window.scan_image(load("mock_01_water.png"))
    assert window.stack.currentWidget() is window.preview        # waiting for Pack B
    assert "Now Pack B" in window.preview.status
    window.scan_image(load("mock_02_snack.png"))
    assert window.stack.currentWidget() is window.compare_view
    v = window.compare_view
    assert (v.pack_a.red_num.text(), v.pack_b.red_num.text()) == ("1", "0")
    assert (v.pack_a.amber_num.text(), v.pack_b.amber_num.text()) == ("0", "1")
    assert DISCLAIMER in v.summary.text()


def test_c_key_uses_current_result_as_pack_a(window, qtbot):
    window.scan_image(load("mock_04_coffee.png"))
    qtbot.keyClick(window, Qt.Key_C)
    window.scan_image(load("mock_01_water.png"))
    assert window.stack.currentWidget() is window.compare_view
    assert window.comparison.a.red == 2 and window.comparison.b.red == 1


def test_compare_view_large_fonts(window):
    window.start_compare()
    window.scan_image(load("mock_01_water.png"))
    window.scan_image(load("mock_03_soap.png"))
    labels = [lab for lab in window.compare_view.findChildren(QLabel) if lab.text()]
    assert labels
    for lab in labels:
        assert lab.font().pointSize() >= config.BODY_PT, (lab.text(), lab.font().pointSize())
    assert window.compare_view.pack_a.red_num.font().pointSize() == config.NUMBER_PT
    _no_forbidden(" ".join(lab.text() for lab in labels))


def test_escape_exits_compare_not_app(window, qtbot):
    window.start_compare()
    window.scan_image(load("mock_01_water.png"))
    window.scan_image(load("mock_02_snack.png"))
    qtbot.keyClick(window, Qt.Key_Escape)
    assert not window.compare_mode
    assert window.isVisible()
    assert window.stack.currentWidget() is window.preview
    # back to normal: a scan shows a single result again
    window.scan_image(load("mock_01_water.png"))
    assert window.stack.currentWidget() is window.result_page


def test_escape_while_waiting_for_pack_b(window, qtbot):
    window.start_compare()
    window.scan_image(load("mock_01_water.png"))
    qtbot.keyClick(window, Qt.Key_Escape)
    assert not window.compare_mode and window.isVisible()


def test_cli_compare_headless():
    out = subprocess.run([sys.executable, "-m", "greenray.app", "--compare",
                          str(ROOT / "mocks/mock_01_water.png"), str(ROOT / "mocks/mock_02_snack.png"),
                          "--headless"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "Comparison (wording only):" in out.stdout
    assert DISCLAIMER in out.stdout
    assert "Network guard: 0 calls attempted." in out.stdout
