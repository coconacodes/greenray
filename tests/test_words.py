"""Known-word check: no NOTHING FLAGGED on confident nonsense from a blurred photo."""
from __future__ import annotations

import re

import numpy as np
import pytest

from greenray import config, words


@pytest.fixture(autouse=True)
def fresh_word_cache():
    words.known_words.cache_clear()
    yield
    words.known_words.cache_clear()


class _FixedOCR:
    def __init__(self, lines):
        self.lines = lines
        self.last_raw = []

    def read(self, _img):
        self.last_raw = [{"text": t, "confidence": c, "voted": True,
                          "box": [[0, 50 * i], [300, 50 * i], [300, 50 * i + 40], [0, 50 * i + 40]]}
                         for i, (t, c) in enumerate(self.lines)]
        return [dict(r) for r in self.last_raw]


def _scan(engine, lines):
    from greenray.pipeline import Pipeline
    return Pipeline(ocr=_FixedOCR(lines), engine=engine).scan(np.full((400, 600, 3), 255, np.uint8))


def test_word_list_loads_without_header():
    w = words.known_words()
    assert len(w) > 40000
    assert not any(x.startswith("#") for x in w)
    assert {"fresh", "milk", "rice", "susu", "beras", "garam", "teh", "lestari", "mesra"} <= w


def test_word_list_names_source_and_licence():
    head = config.WORDS_PATH.read_text(encoding="utf-8").split("\n", 8)[:6]
    text = "\n".join(head)
    assert "wordfreq" in text and "CC BY-SA 4.0" in text


@pytest.mark.parametrize("text, expected", [
    ("Susu Segar", True), ("Fresh juice 1 L", True), ("Teh Hijau Melati", True),
    ("Premiumgrade", True), ("Storeinacooldryplace", True), ("GaramLautHalus", True),
    ("AOUAPURA", False), ("OUA", False), ("SS IMBIYWE", False), ("WABEL 42", False),
    ("100%%", False), ("H", False), ("5 kg", False), ("", False),
])
def test_has_words(text, expected):
    assert words.has_words(text) is expected


def test_long_glued_run_is_quick():
    import time
    t = time.perf_counter()
    assert words.has_words("x" * 5000) is False       # too long to split: not a word
    words.has_words("ab" * 30)                         # longest run that is split
    words.has_words("zq" * 30)
    assert time.perf_counter() - t < 0.5


@pytest.mark.parametrize("lines", [
    [("AOUAPURA", 0.94)],
    [("WABEL 42", 0.95), ("SS IMBIYWE", 0.90)],
    [("OUA", 0.89), ("i", 0.39)],
])
def test_nonsense_is_unreadable_not_nothing_flagged(engine, lines):
    r = _scan(engine, lines)
    assert r.state == "UNREADABLE" and r.unreadable_reason == "no_words"


def test_brand_and_glued_words_still_nothing_flagged(engine):
    r = _scan(engine, [("GOLDENLEIELD", 0.98), ("Premiumgrade", 0.97), ("5 kg", 0.99)])
    assert r.state == "NOTHING_FLAGGED"


def test_flags_do_not_need_the_word_check(engine):
    r = _scan(engine, [("XQZV", 0.95), ("Eco-friendly", 0.96)])
    assert r.state == "FLAGGED"


def test_missing_word_list_turns_the_check_off(engine, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "WORDS_PATH", tmp_path / "missing.txt")
    words.known_words.cache_clear()
    assert not words.available()
    assert _scan(engine, [("AOUAPURA", 0.94)]).state == "NOTHING_FLAGGED"


def test_every_unreadable_reason_has_screen_and_report_text():
    from pathlib import Path

    from greenray.overlay import UnreadableView
    from greenray.report import REASON_TEXT
    src = (Path(config.PACKAGE_DIR) / "pipeline.py").read_text(encoding="utf-8")
    reasons = set(re.findall(r'STATE_UNREADABLE,\s*"([a-z_]+)"', src))
    reasons |= set(re.findall(r'unreadable_reason="([a-z_]+)"', src))
    assert {"no_text", "no_words", "partly_unreadable", "image_too_small"} <= reasons
    assert reasons <= set(UnreadableView.REASONS)
    assert reasons <= set(REASON_TEXT)
