"""Type to Check (T key): typed wording, same rules as a scanned pack."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from greenray import config
from greenray.pipeline import render_text
from tests.conftest import load


def _pairs(flags):
    return sorted((f["rule_id"], f["severity"]) for f in flags)


def test_typed_text_flags_like_a_pack_line(pipeline):
    r = pipeline.check_text("Eco-friendly bottle")
    assert r.source == "typed" and r.state == "FLAGGED" and _pairs(r.flags) == [("r4a_001", "RED")]
    assert r.image_sha256 == ""                       # no photo, nothing to fingerprint
    assert r.rewrites and r.rewrites[0].text.startswith("Bottle made with")


def test_typed_lines_keep_two_line_claims(pipeline):
    r = pipeline.check_text("Carbon\nneutral")
    assert _pairs(r.flags) == [("r4c_001", "AMBER")]


def test_typed_context_rules_apply(pipeline):
    r = pipeline.check_text("Carbon neutral coffee\nCO2 offset via forest projects")
    assert _pairs(r.flags) == [("r4c_001", "RED")]    # offsetting wording upgrades 4c


def test_typed_mock_lines_match_the_scan(pipeline):
    scan = pipeline.scan(load("mock_03_soap.png"))
    typed = pipeline.check_text("\n".join(p["text"] for p in scan.phrases))
    assert _pairs(typed.flags) == _pairs(scan.flags)


@pytest.mark.parametrize("text,state", [("Jasmine green tea", "NOTHING_FLAGGED"), ("", "UNREADABLE")])
def test_typed_states(pipeline, text, state):
    assert pipeline.check_text(text).state == state


def test_render_text_boxes_cover_the_words():
    img, items = render_text("Eco-friendly pouch\n\nNet 250 g")
    assert img.shape[1] >= 1280 and [i["text"] for i in items] == ["Eco-friendly pouch", "Net 250 g"]
    (x1, y1), (x2, _), (_, y2) = items[0]["box"][0], items[0]["box"][1], items[0]["box"][2]
    ink = img[int(y1):int(y2), int(x1):int(x2)]
    assert (ink < 100).any()                           # the words are drawn inside the box
    assert (img[:, int(x2) + 5:] > 250).all()          # and nothing to the right of it


@pytest.fixture
def window(qtbot, pipeline):
    from greenray.app import make_main_window
    w = make_main_window(pipeline, camera=None)
    qtbot.addWidget(w)
    w.resize(1600, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_t_key_opens_bar_and_checks_after_debounce(window, qtbot):
    qtbot.keyClick(window, Qt.Key_T)
    assert window.type_bar.isVisible() and window.type_bar.edit.hasFocus()
    qtbot.keyClicks(window.type_bar.edit, "Climate neutral")
    qtbot.waitUntil(lambda: window.result is not None and window.result.source == "typed",
                    timeout=2000)
    assert window.stack.currentWidget() is window.result_page
    assert _pairs(window.result.flags) == [("r4c_002", "AMBER")]
    assert "typed text" in window.type_bar.status.text()


def test_keys_typed_into_the_bar_are_text_not_shortcuts(window, qtbot):
    qtbot.keyClick(window, Qt.Key_T)
    qtbot.keyClicks(window.type_bar.edit, "rs c")      # R, S, SPACE, C must not trigger anything
    assert window.type_bar.edit.text() == "rs c" and not window.rewrite_mode
    assert window.last_report is None and not window.compare_mode


def test_esc_closes_bar_first_then_window(window, qtbot):
    qtbot.keyClick(window, Qt.Key_T)
    window.type_bar.edit.setText("Eco-friendly pouch")
    window.check_typed()
    qtbot.keyClick(window.type_bar.edit, Qt.Key_Escape)
    assert not window.type_bar.isVisible() and window.isVisible()
    assert window.result.source == "typed"              # the typed result stays on screen


def test_typed_result_rewrite_and_card(window, qtbot):
    from greenray.report import render
    qtbot.keyClick(window, Qt.Key_T)
    window.type_bar.edit.setText("Biodegradable capsules")
    window.check_typed()
    window.close_type_bar()
    qtbot.keyClick(window, Qt.Key_R)
    assert window.rewrite_mode
    assert "Pixels:</b> none: typed text, not a pack photo" in window.panel.chain.text()
    html = render(window.result)
    assert "Typed text" in html and "No photo: typed text, not a pack photo." in html


def test_debounce_is_config_value(window):
    assert window.type_timer.interval() == config.TYPE_DEBOUNCE_MS == 50
