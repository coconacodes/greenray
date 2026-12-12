"""Turned and tilted packs: page turn, tilt-aware lines, two-line claims, OCR look-alikes."""
from __future__ import annotations

import math

import cv2
import numpy as np
import pytest

from greenray.ocr import PhraseBuilder, normalize, page_turn

from .conftest import load


def _quad(cx, cy, w, h, deg=0.0, about=(640.0, 360.0)):
    """Corners (top-left first, clockwise) of a w x h text box centred at (cx, cy),
    with the whole layout rotated by deg about `about` (negative = rising to the right)."""
    a = math.radians(deg)
    ox, oy = about
    pts = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        x, y = cx + dx - ox, cy + dy - oy
        pts.append([ox + x * math.cos(a) - y * math.sin(a), oy + x * math.sin(a) + y * math.cos(a)])
    return pts


def _items(lines, deg):
    return [{"text": t, "confidence": 0.99, "box": _quad(cx, cy, w, h, deg)}
            for t, cx, cy, w, h in lines]


# ---------------------------------------------------------------- page turn
WIDE = [[0, 0], [200, 0], [200, 40], [0, 40]]
TALL = [[0, 0], [40, 0], [40, 200], [0, 200]]


@pytest.mark.parametrize("boxes, cls, turn", [
    ([WIDE] * 3, [["180", 0.99]] * 3, 180),                       # upside down
    ([TALL] * 3, [["180", 0.99]] * 3, 90),                        # reads bottom to top
    ([TALL] * 3, [["0", 0.99]] * 3, 270),                         # reads top to bottom
    ([WIDE] * 3, [["0", 0.99]] * 3, 0),                           # upright
    ([WIDE] * 5, [["180", 0.99]] * 2 + [["0", 0.99]] * 3, 0),     # a minority of flipped lines
    ([WIDE], [["180", 0.99]], 0),                                 # one line is not a page
    ([WIDE] * 3, [["180", 0.80]] * 3, 0),                         # classifier not sure
    (None, None, 0),
    ([WIDE] * 2, [["180", 0.99]], 0),                             # lists that do not line up
])
def test_page_turn_votes(boxes, cls, turn):
    assert page_turn(boxes, cls) == turn


@pytest.mark.parametrize("code", [cv2.ROTATE_180, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE])
def test_turned_mock_reads_like_upright(pipeline, code):
    img = load("mock_04_coffee.png")
    upright = pipeline.scan(img)
    r = pipeline.scan(cv2.rotate(img, code))
    assert r.state == upright.state == "FLAGGED"
    assert sorted(f["rule_id"] for f in r.flags) == sorted(f["rule_id"] for f in upright.flags)
    assert any("read upright" in note for note in r.ocr_retry)
    assert np.array_equal(r.image, img)          # shown and hashed the right way up
    assert r.image_sha256 == upright.image_sha256


@pytest.mark.parametrize("name", ["clean_02_rice.png", "mock_01_water.png", "mock_05_shirt.png"])
def test_upright_packs_are_never_turned(pipeline, name):
    r = pipeline.scan(load(name))
    assert not any("read upright" in note for note in r.ocr_retry)


@pytest.mark.parametrize("code", [None, cv2.ROTATE_180, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE])
def test_blurred_pack_is_never_nothing_flagged_at_any_turn(pipeline, code):
    img = load("unreadable_blur.png")
    r = pipeline.scan(img if code is None else cv2.rotate(img, code))
    assert r.state == "UNREADABLE"


# ---------------------------------------------------------------- tilted page
STACKED = [("Carbon", 640, 160, 290, 66), ("neutral", 640, 265, 300, 66),
           ("Fresh juice 1 L", 640, 345, 220, 38)]


@pytest.mark.parametrize("deg", [0, -8, -20, 15])
def test_two_line_claim_on_tilted_pack(engine, deg):
    phrases = PhraseBuilder().merge(_items(STACKED, deg))
    assert [p["text"] for p in phrases][:2] == ["Carbon", "neutral"]
    flags = engine.match(phrases)
    assert [f["rule_id"] for f in flags] == ["r4c_001"]


def test_tilted_words_stay_on_their_line():
    """Letter-spaced 'ECO - FRIENDLY' read as two pieces, page tilted 8 degrees."""
    lines = [("BAMBOO BRUSH", 640, 160, 500, 60), ("ECO", 470, 250, 120, 50),
             ("FRIENDLY", 700, 250, 300, 50), ("Pack of 4", 640, 320, 150, 34)]
    phrases = PhraseBuilder().merge(_items(lines, -8))
    assert [p["text"] for p in phrases] == ["BAMBOO BRUSH", "ECO FRIENDLY", "Pack of 4"]


def test_level_page_keeps_image_boxes():
    phrases = PhraseBuilder().merge(_items(STACKED, 0))
    assert all(p["frame_box"] == p["box"] for p in phrases)


def test_tilted_page_boxes_stay_in_image_pixels():
    items = _items(STACKED, -20)
    phrases = PhraseBuilder().merge(items)
    xs = [x for it in items[:1] for x, _ in it["box"]]
    ys = [y for it in items[:1] for _, y in it["box"]]
    assert phrases[0]["box"] == pytest.approx([min(xs), min(ys), max(xs), max(ys)])


# ---------------------------------------------------------------- OCR look-alikes
@pytest.mark.parametrize("text, norm", [
    ("10o% sustainable cotton", "100% sustainable cotton"),
    ("l00% Sustainable", "100% sustainable"),
    ("1oo %", "100 %"),
    ("Solo% off", "solo% off"),          # not a number
    ("o%", "o%"),
    ("Polo 10%", "polo 10%"),
])
def test_percent_lookalikes(text, norm):
    assert normalize(text) == norm


def test_misread_percent_still_flags_whole_product_claim(engine):
    assert "r4b_001" in {h.rule.id for h in engine.match_text(normalize("10o%sustainablecotton"))}
