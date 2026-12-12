"""Rewrite and Prove: rulebook rewrites, re-check, preview, evidence chain, cards, R key."""
from __future__ import annotations

import base64
import hashlib
import re

import pytest
import yaml
from PySide6.QtCore import Qt

from greenray import config
from greenray.ocr import normalize
from greenray.report import render
from greenray.rewrite import (NEEDS_PROOF, PREVIEW_STAMP, RECHECKED, REMOVE, WITHHELD, evidence_chain,
                              for_flag, pack_noun, plan, preview, template_for)
from greenray.rule_engine import RuleEngine, rewrite_problem
from tests.conftest import load
from tests.test_report import EXTERNAL

VERDICT = ("compliant", "illegal", "lawful", "approved", "certified", "validated", "print-ready",
           "world's first", "99%", "greener", "reduces co2")


def _phr(*texts):
    return [{"text": t, "norm": normalize(t), "box": [0, i * 200, 600, i * 200 + 50],
             "confidence": 0.99, "conf_class": "READABLE"} for i, t in enumerate(texts)]


# ---------------------------------------------------------------- rulebook
def test_every_rule_has_a_checked_rewrite(engine):
    assert engine.skipped_rewrites == []
    assert all(r.rewrite for r in engine.rules) and len(engine.rules) == 31
    for r in engine.rules:
        for b in re.findall(r"\[[^\]]+\]", r.rewrite + (r.rewrite_packaging or "")):
            assert r.evidence.get(b), (r.id, b)


@pytest.mark.parametrize("text,ok", [
    ("Made with [__]% recycled [material]", True),
    ("Remove this wording", True),
    ("Sustainable packaging", False),                    # no blank, no "Remove"
    ("Approved by [evidence]", False),                   # verdict word
    ("Safe for the planet, [__]%", False),
    ("Made with [__]% [mystery]", False),                # blank without an evidence line
])
def test_rewrite_problem(engine, text, ok):
    assert (rewrite_problem(text, engine.blanks) is None) == ok, text


def test_bad_rewrite_still_loads_rule(tmp_path):
    rules = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    rules["rules"][0]["rewrite"] = "Certified green [__]%"
    p = tmp_path / "rules.yaml"
    p.write_text(yaml.safe_dump(rules, allow_unicode=True), encoding="utf-8")
    eng = RuleEngine(rules_path=p)
    assert len(eng.rules) == 31
    assert eng.skipped_rewrites[0][0] == "r4a_001" and "certified" in eng.skipped_rewrites[0][1]
    flags = eng.match(_phr("Eco-friendly formula"))
    rws = plan(flags, eng)
    assert rws[0].status == "none" and rws[0].text is None


# ---------------------------------------------------------------- choosing and re-checking
def test_pack_noun_picks_packaging_template(engine):
    flags = engine.match(_phr("Eco-friendly bottle"))
    assert pack_noun(flags[0]["phrase"]) == "bottle"
    assert template_for(flags[0]) == "Bottle made with [__]% recycled [material]"
    flags = engine.match(_phr("Eco-friendly formula"))
    assert template_for(flags[0]) == "[What is better] by [__]% ([evidence])"


def test_rechecked_needs_proof_and_remove(engine):
    [rw] = plan(engine.match(_phr("Eco-friendly bottle")), engine)
    assert rw.status == RECHECKED and rw.recheck == [] and "[__]" in rw.blanks
    [rw] = plan(engine.match(_phr("Biodegradable capsules")), engine)
    assert rw.status == NEEDS_PROOF and rw.recheck == ["r4a_017 AMBER"]
    assert rw.status_line.startswith("Still needs proof: fill the blanks")
    [rw] = plan(engine.match(_phr("Carbon neutral")), engine)
    assert rw.status == REMOVE and rw.text == "Remove this wording"


def test_rewrite_withheld_when_its_own_rules_flag_it(engine):
    flags = engine.match(_phr("Eco-friendly formula"))
    flags[0] = dict(flags[0], rewrite="Sustainable formula with [__]% less plastic",
                    rewrite_packaging=None)
    [rw] = plan(flags, engine)
    assert rw.status == WITHHELD and rw.text is None and "r4a_003 RED" in rw.recheck


def test_overlapping_flags_one_line_one_rewrite(engine):
    flags = engine.match(_phr("100% sustainable"))
    assert {f["rule_id"] for f in flags} == {"r4b_001", "r4a_003"}
    [rw] = plan(flags, engine)
    assert rw.text == "[Part] made from [__]% recycled [material]"
    assert rw.struck == ["100% sustainable"] and sorted(rw.flag_indexes) == [0, 1]


def test_two_claims_on_one_line_merged(engine):
    flags = engine.match(_phr("Eco-friendly and carbon neutral"))
    [rw] = plan(flags, engine)
    assert rw.struck == ["eco friendly", "carbon neutral"]
    assert rw.status == RECHECKED and "carbon neutral" not in rw.filled


def test_lines_numbered_in_reading_order(engine):
    rws = plan(engine.match(_phr("Carbon neutral", "Eco-friendly pouch")), engine)
    assert [r.number for r in rws] == [1, 2]
    assert rws[1].text.startswith("Pouch made with")


def test_no_verdict_words_in_any_rewrite_or_status(pipeline):
    for name in ("mock_01_water.png", "mock_02_snack.png", "mock_03_soap.png", "mock_04_coffee.png",
                 "mock_05_shirt.png"):
        for rw in pipeline.scan(load(name)).rewrites:
            low = f"{rw.text or ''} {rw.status_line}".lower()
            assert not [w for w in VERDICT if w in low], (name, rw.text, rw.status_line)


# ---------------------------------------------------------------- preview
def test_preview_strikes_and_band(pipeline):
    r = pipeline.scan(load("mock_01_water.png"))
    img = preview(r.image, r.flags, r.rewrites, selected=1, footer="Not checked on this pack: 0 lines")
    h, w = r.image.shape[:2]
    assert img.shape[1] == w and img.shape[0] > h + 80
    x1, y1, x2, y2 = (int(v) for v in r.flags[0]["box"])
    row = img[(y1 + y2) // 2 - 2:(y1 + y2) // 2 + 3, x1 + 5:x2 - 5]
    red = (row[:, :, 2] > 180) & (row[:, :, 1] < 80) & (row[:, :, 0] < 80)
    assert red.mean() > 0.5                          # the claim is struck through in red
    assert (img[:h, :x1 - 60] == r.image[:h, :x1 - 60]).all()   # left of it the photo is untouched


def test_preview_stamp_says_not_artwork():
    assert PREVIEW_STAMP == "Rewrite preview on a webcam photo. Not print artwork."


# ---------------------------------------------------------------- proof
def test_evidence_chain_six_fields(pipeline):
    from greenray.report import file_sha256
    r = pipeline.scan(load("mock_04_coffee.png"))
    sha = file_sha256(config.RULES_PATH)
    for f in r.flags:
        chain = evidence_chain(f, r, sha)
        assert [k for k, _ in chain] == ["Pixels", "Rule", "Quote", "Source", "Checked", "Rulebook"]
        assert all(v.strip() for _, v in chain)
        d = dict(chain)
        assert r.image_sha256 in d["Pixels"] and sha in d["Rulebook"]
        assert f["quote_url"] in d["Source"] and "2026-12-10" in d["Checked"]
        assert "pending" in d["Checked"]             # the machine check has not run yet


def test_evidence_chain_typed_has_no_pixels(pipeline):
    r = pipeline.check_text("Eco-friendly pouch")
    d = dict(evidence_chain(r.flags[0], r, "abc"))
    assert d["Pixels"] == "none: typed text, not a pack photo"


def test_report_one_card_per_flag_with_crop_hash(pipeline):
    r = pipeline.scan(load("mock_03_soap.png"))
    html = render(r)
    assert html.count('<section class="card">') == len(r.flags)
    assert not EXTERNAL.search(html)
    crops = re.findall(r'class="crop"[^>]*src="data:image/png;base64,([^"]+)"', html)
    shas = re.findall(r"Crop PNG SHA-256: <span class=\"mono\">([0-9a-f]{64})", html)
    assert len(crops) == len(shas) == len(r.flags)
    for b64, sha in zip(crops, shas):
        assert hashlib.sha256(base64.b64decode(b64)).hexdigest() == sha
    assert "Print this instead" in html and "Where this flag comes from" in html
    assert "Not checked on this pack" in html


def test_report_typed_card_has_no_photo(pipeline):
    html = render(pipeline.check_text("Carbon neutral"))
    assert "No photo: typed text, not a pack photo." in html and 'class="crop"' not in html


def test_rewrite_off_in_config(pipeline, monkeypatch):
    monkeypatch.setattr(config, "REWRITE_ENABLED", False)
    r = pipeline.scan(load("mock_01_water.png"))
    assert r.rewrites == [] and '<section class="card">' not in render(r)


# ---------------------------------------------------------------- R key
@pytest.fixture
def window(qtbot, pipeline):
    from greenray.app import make_main_window
    w = make_main_window(pipeline, camera=None)
    qtbot.addWidget(w)
    w.resize(1600, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_r_key_shows_rewrite_and_esc_leaves(window, qtbot):
    window.scan_image(load("mock_04_coffee.png"))
    qtbot.keyClick(window, Qt.Key_R)
    assert window.rewrite_mode and not window.overlay.boxes_visible
    assert window.panel.rw_title.isVisible() and not window.panel.fix.isVisible()
    assert window.last_preview.shape[0] > window.result.image.shape[0]
    qtbot.keyClick(window, Qt.Key_3)
    rw = for_flag(window.result.rewrites, 2)
    assert "Biodegradable in" in window.panel.rw_text.text()
    assert window.panel.rw_status.text() == rw.status_line
    assert "Pixels:" in window.panel.chain.text() and "Rulebook:" in window.panel.chain.text()
    assert window.panel.not_checked.text().startswith("Not checked on this pack:")
    qtbot.keyClick(window, Qt.Key_Escape)
    assert not window.rewrite_mode and window.isVisible() and window.overlay.boxes_visible
    assert window.panel.fix.isVisible()


def test_r_key_without_flags_says_why(window, qtbot):
    qtbot.keyClick(window, Qt.Key_R)
    assert not window.rewrite_mode and "scan a pack with flags first" in window.note.text()


def test_new_scan_leaves_rewrite_mode(window, qtbot):
    window.scan_image(load("mock_01_water.png"))
    qtbot.keyClick(window, Qt.Key_R)
    qtbot.keyClick(window, Qt.Key_Space)
    assert not window.rewrite_mode and window.stack.currentWidget() is window.preview
