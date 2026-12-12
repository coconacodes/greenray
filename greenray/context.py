"""Context rules: adjust a flag's severity from other text on the same pack.

Applied after rule matching. A rule opts in through its `context:` list.

  ecolabel_downgrade    "EU Ecolabel" and a licence/registration code are on the
                        pack -> 4a RED becomes AMBER ("verify the licence code").
  quantifier_downgrade  a specific quantifier ("80% recycled PET", "30% less
                        plastic") within 20 characters of the claim -> 4a RED
                        becomes AMBER ("verify the substantiation").
  offset_upgrade        offsetting wording on the pack -> 4c AMBER becomes RED
                        (offset-based neutral claim). The offset word counts only
                        if it is not negated ("not offset", "without offsetting")
                        and it is about emissions: on the claim's own line, on a
                        line that names emissions/CO2/carbon/climate ("We offset all
                        emissions"), or on the line right after the claim starting
                        with a link word ("through offsetting"). "Payment
                        compensation policy" or "offset printing" do not count.
"""
from __future__ import annotations

import re

from . import config

ECOLABEL = re.compile(r"\beu\s?ecolabel\b|\becolabel\b")
LICENCE_CODE = re.compile(r"\b[A-Z]{2}\s?[-/]\s?\d{3}\s?[-/]\s?\d{3}\b|\b[A-Z]{2}\s?-\s?\d{5,6}\b")
QUANTIFIER = re.compile(
    r"\b\d{1,3}(?:[.,]\d+)?\s?%\s?(?:recycled|recyclable|renewable|less|lower|reduced|fewer|"
    r"post\s?consumer|plant\s?based|bio\s?based|kitar\s?semula)\b")
OFFSET = re.compile(r"\b(?:offset|offsets|offsetting|offsetted|compensation|compensated|"
                    r"compensate|compensating)\b")
EMISSIONS = re.compile(r"\b(?:emission|emissions|co2|carbon|climate|greenhouse|ghg|footprint|"
                       r"karbon|pelepasan|iklim)\b")
LINK_START = re.compile(r"(?:through|via|by|with|using|thanks to|melalui|dengan|secara)\b")
OFFSET_NEGATIONS = {"not", "no", "without", "never", "non", "zero", "tanpa", "tidak", "bukan", "tak"}

NOTE_ECOLABEL = "EU Ecolabel licence present; verify the licence code."
NOTE_QUANTIFIER = "Specific quantifier present; verify the substantiation."
NOTE_OFFSET = "Offset-based neutral claim; EU rule 4c restricts this."


class ContextRules:
    def __init__(self, window: int = config.CONTEXT_WINDOW_CHARS) -> None:
        self.window = window

    def apply(self, matches: list[dict], all_phrases: list[dict]) -> list[dict]:
        page, offsets = _page(all_phrases)
        raw_page = " ".join(p["text"] for p in all_phrases)
        has_ecolabel = bool(ECOLABEL.search(page)) and bool(LICENCE_CODE.search(raw_page))
        quantifiers = [(m.start(), m.end()) for m in QUANTIFIER.finditer(page)]

        out = []
        for f in matches:
            f = dict(f)
            ctx = f.get("context") or []
            start = offsets[f["phrase_index"]] + f["span"][0] if f["phrase_index"] < len(offsets) else -1
            end = offsets[f["phrase_index"]] + f["span"][1] if start >= 0 else -1
            if f["severity"] == "RED" and "ecolabel_downgrade" in ctx and has_ecolabel:
                f.update(severity="AMBER", context_note=NOTE_ECOLABEL, severity_before_context="RED")
            elif (f["severity"] == "RED" and "quantifier_downgrade" in ctx and start >= 0
                  and any(_gap((start, end), q) <= self.window for q in quantifiers)):
                f.update(severity="AMBER", context_note=NOTE_QUANTIFIER, severity_before_context="RED")
            elif (f["severity"] == "AMBER" and "offset_upgrade" in ctx
                  and _offset_backs(f, all_phrases)):
                f.update(severity="RED", context_note=NOTE_OFFSET, severity_before_context="AMBER")
            out.append(f)
        return out


def _offset_words(norm: str) -> bool:
    """True when the line has an offset word that is not negated."""
    for m in OFFSET.finditer(norm):
        before = norm[:m.start()].split()[-2:]
        if any(w in OFFSET_NEGATIONS for w in before):
            continue
        if before[-1:] == ["t"] and len(before) == 2 and before[0].endswith("n"):  # doesn't, isn't
            continue
        return True
    return False


def _offset_backs(flag: dict, phrases: list[dict]) -> bool:
    """Is there offsetting wording on the pack that backs this neutral claim?"""
    i = flag.get("phrase_index", -1)
    if not 0 <= i < len(phrases):
        return False
    last = i + 1 if flag["span"][1] > len(phrases[i]["norm"]) and i + 1 < len(phrases) else i
    for j, p in enumerate(phrases):
        norm = p["norm"]
        if not _offset_words(norm):
            continue
        if i <= j <= last:                                   # on the claim's own line(s)
            return True
        if EMISSIONS.search(norm):                           # "We offset all emissions"
            return True
        if j == last + 1 and LINK_START.match(norm):         # "Carbon neutral" / "through offsetting"
            return True
    return False


def _page(phrases: list[dict]) -> tuple[str, list[int]]:
    """Join phrase norms in reading order; return the text and each phrase's offset."""
    offsets, parts, pos = [], [], 0
    for p in phrases:
        offsets.append(pos)
        parts.append(p["norm"])
        pos += len(p["norm"]) + 1
    return " ".join(parts), offsets


def _gap(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Characters between two spans (0 when they touch or overlap)."""
    if a[1] <= b[0]:
        return b[0] - a[1]
    if b[1] <= a[0]:
        return a[0] - b[1]
    return 0
