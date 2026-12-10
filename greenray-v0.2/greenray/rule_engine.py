"""Deterministic rule engine: phrases -> RED / AMBER flags, each citing an Annex I point.

Loading
  rules.yaml and quotes.json are validated rule by rule. A rule loads only if
  its own verification_status AND its quote's status are VERIFIED-EXCERPT,
  its patterns are normalised (exact) or compile (regex), and its annex point
  has a quote. Every rejected rule is listed in RuleEngine.skipped with the reason.

Matching (per phrase, then per pair of stacked lines)
  1. exact   pattern found in the phrase, ignoring spaces inside the pattern
             (the OCR often drops spaces: "Carbonneutral"), with word
             boundaries at both ends ("unsustainable" does not match).
  2. fuzzy   rapidfuzz partial_ratio >= 90 on the space-free text, snapped to
             word boundaries, for patterns of 6+ letters (OCR typos: "Eco-frlendly").
  3. regex   for the two 2a label rules.
  A match right after a negation ("non", "not", "bukan", "tidak") is skipped.
  A match inside a longer match for the SAME annex point is dropped (the more
  specific rule wins); matches for different points are all kept.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import config
from .ocr import normalize

log = logging.getLogger(__name__)

NEGATIONS = {"non", "not", "bukan", "tidak"}
SEVERITIES = {"RED", "AMBER"}
REQUIRED_KEYS = ("id", "annex_point", "pattern_type", "pattern", "severity", "plain_reason",
                 "what_would_make_it_lawful", "source_quote_id", "verification_status")


@dataclass
class Rule:
    id: str
    annex_point: str
    group: str
    pattern_type: str
    patterns: list[str]
    severity: str
    reason: str
    fix: str
    quote_id: str
    quote: str
    quote_url: str
    order: int
    fuzzy: bool = True
    context: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    regexes: list[re.Pattern] = field(default_factory=list)


@dataclass
class Hit:
    rule: Rule
    start: int          # span in the (normalised) text that was searched
    end: int
    method: str         # exact | fuzzy | regex
    pattern: str


def _compact(text: str) -> tuple[str, list[int]]:
    """Text without spaces, plus the index of every kept char in the original."""
    chars, index = [], []
    for i, c in enumerate(text):
        if c != " ":
            chars.append(c)
            index.append(i)
    return "".join(chars), index


def _is_letter(c: str) -> bool:
    return c.isalpha()


def _bounded(text: str, start: int, end: int) -> bool:
    before_ok = start == 0 or not _is_letter(text[start - 1])
    after_ok = end >= len(text) or not _is_letter(text[end])
    return before_ok and after_ok


def _negated(text: str, start: int) -> bool:
    words = text[:start].split()
    return bool(words) and words[-1] in NEGATIONS


class RuleEngine:
    def __init__(self, rules_path: Path = config.RULES_PATH,
                 quotes_path: Path = config.QUOTES_PATH) -> None:
        self.rules: list[Rule] = []
        self.skipped: list[tuple[str, str]] = []
        data = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8")) or {}
        qdata = json.loads(Path(quotes_path).read_text(encoding="utf-8"))
        self.version = str(data.get("rulebook_version", "unversioned"))
        self.quotes: dict = qdata.get("quotes", {})
        seen: set[str] = set()
        for order, raw in enumerate(data.get("rules") or []):
            rid = str(raw.get("id", f"#{order}"))
            problem = self._validate(raw, seen)
            if problem:
                self.skipped.append((rid, problem))
                log.warning("rule %s not loaded: %s", rid, problem)
                continue
            seen.add(rid)
            self.rules.append(self._build(raw, order))

    # ------------------------------------------------------------------ loading
    def _validate(self, raw: dict, seen: set[str]) -> str | None:
        missing = [k for k in REQUIRED_KEYS if k not in raw]
        if missing:
            return f"missing keys {missing}"
        if raw["id"] in seen:
            return "duplicate id"
        if raw["verification_status"] != config.LOADABLE_STATUS:
            return f"verification_status is {raw['verification_status']!r}, not {config.LOADABLE_STATUS}"
        quote = self.quotes.get(str(raw["source_quote_id"]))
        if not quote:
            return f"no quote {raw['source_quote_id']!r} in quotes.json"
        if quote.get("status") != config.LOADABLE_STATUS:
            return f"quote {raw['source_quote_id']} status is {quote.get('status')!r}"
        if str(raw["annex_point"]) != str(raw["source_quote_id"]):
            return "annex_point and source_quote_id differ"
        if raw["severity"] not in SEVERITIES:
            return f"severity {raw['severity']!r} not RED/AMBER"
        patterns = raw["pattern"]
        if not isinstance(patterns, list) or not patterns:
            return "pattern must be a non-empty list"
        if raw["pattern_type"] == "exact":
            bad = [p for p in patterns if normalize(p) != p]
            if bad:
                return f"patterns not normalised: {bad}"
        elif raw["pattern_type"] == "regex":
            try:
                for p in patterns:
                    re.compile(p)
            except re.error as exc:
                return f"bad regex: {exc}"
        else:
            return f"unknown pattern_type {raw['pattern_type']!r}"
        return None

    def _build(self, raw: dict, order: int) -> Rule:
        q = self.quotes[str(raw["source_quote_id"])]
        rule = Rule(id=raw["id"], annex_point=str(raw["annex_point"]),
                    group=raw.get("group", ""), pattern_type=raw["pattern_type"],
                    patterns=list(raw["pattern"]), severity=raw["severity"],
                    reason=raw["plain_reason"], fix=raw["what_would_make_it_lawful"],
                    quote_id=str(raw["source_quote_id"]), quote=q["quote"], quote_url=q["url"],
                    order=order, fuzzy=bool(raw.get("fuzzy", True)),
                    context=list(raw.get("context") or []),
                    exclude=[normalize(e).replace(" ", "") for e in raw.get("exclude_if_contains") or []])
        if rule.pattern_type == "regex":
            rule.regexes = [re.compile(p) for p in rule.patterns]
        return rule

    # ------------------------------------------------------------------ matching
    def match_text(self, text: str) -> list[Hit]:
        """All rule hits in one normalised text, after same-point de-duplication."""
        hits: list[Hit] = []
        compact, index = _compact(text)
        for rule in self.rules:
            for pattern in rule.patterns:
                if rule.pattern_type == "regex":
                    found = [(m.start(), m.end(), "regex") for m in
                             rule.regexes[rule.patterns.index(pattern)].finditer(text)]
                else:
                    found = self._exact(pattern, text, compact, index)
                    if not found and rule.fuzzy:
                        found = self._fuzzy(pattern, text, compact, index)
                for start, end, method in found:
                    if _negated(text, start):
                        continue
                    span_compact = text[start:end].replace(" ", "")
                    if any(x in span_compact for x in rule.exclude):
                        continue
                    hits.append(Hit(rule, start, end, method, pattern))
        return self._dedupe(hits)

    @staticmethod
    def _exact(pattern, text, compact, index):
        pc = pattern.replace(" ", "")
        out, pos = [], 0
        while True:
            i = compact.find(pc, pos)
            if i < 0:
                return out
            start, end = index[i], index[i + len(pc) - 1] + 1
            if _bounded(text, start, end):
                out.append((start, end, "exact"))
            pos = i + 1

    @staticmethod
    def _fuzzy(pattern, text, compact, index):
        from rapidfuzz import fuzz
        pc = pattern.replace(" ", "")
        if len(pc) < config.FUZZY_MIN_PATTERN_LEN or not compact:
            return []
        if pc in compact:
            # The exact pattern is there but failed the word-boundary test, so it
            # sits inside a longer word ("unsustainable"): not an OCR error.
            return []
        if len(compact) <= len(pc):
            if fuzz.ratio(pc, compact) >= config.FUZZY_CUTOFF:
                return [(0, len(text), "fuzzy")]
            return []
        al = fuzz.partial_ratio_alignment(pc, compact, score_cutoff=config.FUZZY_CUTOFF)
        if al is None:
            return []
        start, end = index[al.dest_start], index[al.dest_end - 1] + 1
        # snap to word boundaries (at most 2 chars each way), then re-score
        for _ in range(2):
            if start > 0 and _is_letter(text[start - 1]):
                start -= 1
            if end < len(text) and _is_letter(text[end]):
                end += 1
        if not _bounded(text, start, end):
            return []
        span = text[start:end].replace(" ", "")
        # OCR errors change a word by about one character; a longer difference
        # means a different word, not a misread of this one.
        if abs(len(span) - len(pc)) > 1 or fuzz.ratio(pc, span) < config.FUZZY_CUTOFF:
            return []
        return [(start, end, "fuzzy")]

    @staticmethod
    def _dedupe(hits: list[Hit]) -> list[Hit]:
        hits.sort(key=lambda h: (h.start, -(h.end - h.start), h.rule.order))
        kept: list[Hit] = []
        for h in hits:
            covered = any(k.rule.annex_point == h.rule.annex_point and k.start <= h.start
                          and h.end <= k.end for k in kept)
            if not covered:
                kept.append(h)
        return kept

    def match(self, phrases: list[dict]) -> list[dict]:
        """Flags for a list of phrases (PhraseBuilder output, reading order)."""
        flags: list[dict] = []
        for i, ph in enumerate(phrases):
            for h in self.match_text(ph["norm"]):
                flags.append(self._flag(h, ph, i, ph["norm"], sub_box=True))
        # claims split over two stacked lines ("Carbon" / "neutral")
        for i in range(len(phrases) - 1):
            a, b = phrases[i], phrases[i + 1]
            if not _stacked(a, b):
                continue
            combined = f"{a['norm']} {b['norm']}"
            cut = len(a["norm"])
            for h in self.match_text(combined):
                if not (h.start < cut < h.end):
                    continue  # already found on a single line
                merged = {**a, "text": f"{a['text']} / {b['text']}",
                          "box": [min(a["box"][0], b["box"][0]), a["box"][1],
                                  max(a["box"][2], b["box"][2]), b["box"][3]],
                          "confidence": min(a["confidence"], b["confidence"]),
                          "conf_class": _worst(a.get("conf_class"), b.get("conf_class"))}
                flags.append(self._flag(h, merged, i, combined, sub_box=False))
        return flags

    @staticmethod
    def _flag(h: Hit, ph: dict, index: int, text: str, sub_box: bool) -> dict:
        box = list(ph["box"])
        if sub_box and text:
            # Proportional estimate of where the match sits inside the OCR line box,
            # padded by half an average character so the box does not clip glyphs.
            x1, _, x2, _ = box
            char_w = (x2 - x1) / len(text)
            box = [max(x1, x1 + char_w * (h.start - 0.5)), box[1],
                   min(x2, x1 + char_w * (h.end + 0.5)), box[3]]
        r = h.rule
        return {"phrase": ph["text"], "matched": text[h.start:h.end], "box": box,
                "rule_id": r.id, "annex_point": r.annex_point, "group": r.group,
                "severity": r.severity, "reason": r.reason, "fix": r.fix,
                "quote": r.quote, "quote_url": r.quote_url, "method": h.method,
                "pattern": h.pattern, "context": list(r.context),
                "confidence": float(ph.get("confidence", 1.0)),
                "conf_class": ph.get("conf_class", "READABLE"),
                "phrase_index": index, "span": [h.start, h.end], "context_note": ""}


def _stacked(a: dict, b: dict) -> bool:
    """b sits directly under a and overlaps it horizontally."""
    ah = a["box"][3] - a["box"][1]
    gap = b["box"][1] - a["box"][3]
    overlap = min(a["box"][2], b["box"][2]) - max(a["box"][0], b["box"][0])
    return -0.3 * ah <= gap <= 0.8 * ah and overlap > 0


def _worst(a: str | None, b: str | None) -> str:
    order = ["UNREADABLE", "LOW_CONFIDENCE", "READABLE"]
    vals = [v for v in (a, b) if v in order] or ["READABLE"]
    return min(vals, key=order.index)
