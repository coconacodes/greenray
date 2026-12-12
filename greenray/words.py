"""Known-word check for the NOTHING FLAGGED verdict.

A badly blurred or shaken photo can make the OCR read confident nonsense
("AOUAPURA", "SS IMBIYWE") at a high confidence score. GreenRay says "nothing
flagged" only when at least one clearly read line holds a known English or
Malay word; otherwise the scan is UNREADABLE ("no_words"). This is a fixed
word-list lookup, not a classifier.

rulebook/words.txt holds the most frequent English and Malay words from
wordfreq 3.1.1 (Robyn Speer; data CC BY-SA 4.0), written by
tools/make_wordlist.py. A run of letters the OCR glued together
("Premiumgrade", "Storeinacooldryplace") counts when it splits completely
into known words, at least one of them 3+ letters long.
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache

from . import config

log = logging.getLogger(__name__)

# Short words that may sit between longer ones in a glued run ("store in a cool ...").
SHORT_WORDS = frozenset("a i an as at be by do go if in is it me my no of on or so to up us we "
                        "di ke ya".split())
MAX_RUN = 60          # longer letter runs are not split (they are not plain words)
MAX_PIECE = 20
_LETTER_RUNS = re.compile(r"[^\W\d_]+")


@lru_cache(maxsize=1)
def known_words() -> frozenset[str]:
    """The word list (empty if rulebook/words.txt is missing or unreadable)."""
    try:
        text = config.WORDS_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        log.warning("word list not loaded (%s): the no-words check is off", exc)
        return frozenset()
    return frozenset(w.strip() for w in text.splitlines() if w.strip() and not w.startswith("#"))


def available() -> bool:
    return bool(known_words())


def is_word_run(run: str) -> bool:
    """A run of letters is a known word, or splits completely into known words."""
    run = run.lower()
    words = known_words()
    if len(run) < 3 or not words:
        return False
    if run in words:
        return True
    if len(run) > MAX_RUN:
        return False
    # reach[i]: ways to split run[:i] -> {has a 3+ letter piece}
    reach: list[set[bool]] = [set() for _ in range(len(run) + 1)]
    reach[0].add(False)
    for i in range(len(run)):
        if not reach[i]:
            continue
        for j in range(i + 1, min(len(run), i + MAX_PIECE) + 1):
            piece = run[i:j]
            if len(piece) >= 3 and piece in words:
                reach[j].add(True)
            elif piece in SHORT_WORDS:
                reach[j] |= reach[i]
    return True in reach[len(run)]


def has_words(text: str) -> bool:
    """True when the text holds at least one known (or glued known) word."""
    return any(is_word_run(run) for run in _LETTER_RUNS.findall(text or ""))
