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
     joined  the same, when the OCR also glued the claim to the next or previous
             word ("100%sustainablecotton", "madewithsustainable"): accepted only
             for patterns of 6+ letters, when the glued-on part is 4+ letters, is
             not a word ending ("-ness", "-kan") or a negation ("anti", "tidak"),
             and the glued run is long enough not to be one ordinary word
             ("evergreen", "greenhouse" and "unsustainable" never match).
  2. fuzzy   rapidfuzz partial_ratio >= 90 on the space-free text, snapped to
             word boundaries, for patterns of 6+ letters (OCR typos: "Eco-frlendly"),
             and at most one changed letter (two for patterns of 16+ letters), so a
             different word ("unstainable" for "sustainable") is not a typo.
  3. regex   for the two 2a label rules, and for an exact rule's optional
             also_regex list: word families that a list of phrases would miss
             ("kind to the planet", "good for our earth"). Regexes are never fuzzy,
             so "plant safe" does not match "planet safe".
  A match right after a negation ("non", "not", "isn't", "bukan", "tidak", ...) is skipped.
  Optional per-rule exclusions: exclude_if_contains (inside the match),
  exclude_if_phrase_has (anywhere in the phrase: "Taman Lestari" is an address)
  and exclude_if_followed_by (right after the match: "net zero by 2040" is a
  company target).
  A match inside a longer match for the SAME annex point is dropped (the more
  specific rule wins); matches for different points are all kept, except for
  rules marked standalone_only (bare "eco"), which are dropped inside any other match.

Rewrites ("Print this instead", R key)
  Every rule carries a rewrite: a template with blanks ("[__]% recycled [material]")
  or wording that starts with "Remove". Each blank needs an evidence line (the
  rulebook's top-level "blanks" table, or the rule's own evidence_needed). A rewrite
  that is missing, has no blank and no "Remove", names a blank with no evidence line,
  or uses a verdict word ("compliant", "approved", "safe" ...) is not shown: the rule
  still loads and the problem is listed in RuleEngine.skipped_rewrites.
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

NEGATIONS = {"non", "not", "no", "never", "isnt", "arent", "wasnt", "werent", "doesnt", "dont",
             "bukan", "bukannya", "tidak", "tak", "tiada"}
# A word glued in front of a claim that negates it ("antisustainable", "tidaklestari").
GLUE_NEGATIONS = ("anti", "non", "not", "no", "never", "bukan", "tidak", "tak", "tiada", "tanpa")
# Word endings: "sustainableness", "lestarikan" are one word, not a claim glued to the next word.
GLUE_SUFFIX = re.compile(r"(?:ness|nesses|ment|ments|ity|ities|ism|isms|ist|ists|ion|ions|ings|ingly|"
                         r"ably|ibly|edly|ized|ised|izes|ises|ization|isation|kan|kannya|annya|nya|lah)")
# Ordinary words a multi-word pattern's last (or first) word can run into.
GLUE_REAL_WORDS = {"greenhouse", "greenhouses", "greenwood", "greenland", "greenery", "evergreen",
                   "wintergreen", "freestyle", "freeway", "freehold", "freelance", "freeware"}
SEVERITIES = {"RED", "AMBER"}
BLANK_RE = re.compile(r"\[[^\]]+\]")
# Words a rewrite must never use: they would read as a verdict or a promise.
REWRITE_FORBIDDEN = ("compliant", "illegal", "lawful", "approved", "safe", "certified", "validated",
                     "print-ready", "print ready", "world's first", "99%", "greener",
                     "reduces co2", "reduces co₂")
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
    phrase_excludes: list[re.Pattern] = field(default_factory=list)
    followed_excludes: list[re.Pattern] = field(default_factory=list)
    standalone_only: bool = False
    also_patterns: list[str] = field(default_factory=list)
    also_regexes: list[re.Pattern] = field(default_factory=list)
    rewrite: str | None = None              # None: no rewrite shown (see skipped_rewrites)
    rewrite_packaging: str | None = None    # 4a: used when the line names a pack part
    rewrite_note: str = ""
    evidence: dict = field(default_factory=dict)   # blank -> what evidence fills it
    quote_verified_date: str = ""
    quote_verified_by: str = ""
    quote_machine_check: str = ""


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
    if not words:
        return False
    if words[-1] in NEGATIONS:
        return True
    # "isn't" is normalised to "isn t": a lone "t" after a word ending in "n" is "n't"
    return words[-1] == "t" and len(words) >= 2 and words[-2].endswith("n")


def _run_before(text: str, i: int, alnum: bool = False) -> str:
    """The letters (or letters and digits) directly before position i."""
    ok = str.isalnum if alnum else _is_letter
    j = i
    while j > 0 and ok(text[j - 1]):
        j -= 1
    return text[j:i]


def _run_after(text: str, i: int, alnum: bool = False) -> str:
    """The letters (or letters and digits) from position i on."""
    ok = str.isalnum if alnum else _is_letter
    j = i
    while j < len(text) and ok(text[j]):
        j += 1
    return text[i:j]


def _joined(text: str, start: int, end: int, pattern: str) -> bool:
    """True when a space-free match failed the word-boundary test only because the
    OCR glued it to a neighbouring word (see the module docstring)."""
    compact = pattern.replace(" ", "")
    if len(compact) < config.JOIN_MIN_PATTERN_LEN:
        return False
    words = pattern.split()
    if start > 0 and _is_letter(text[start - 1]):            # glued on the left
        left = _run_before(text, start)
        head = left + _run_after(text, start, alnum=True)     # glued part + first pattern word
        if len(left) < config.JOIN_MIN_GLUED or len(head) < config.JOIN_MIN_RUN:
            return False
        if left.endswith(GLUE_NEGATIONS) or head in GLUE_REAL_WORDS:
            return False
    if end < len(text) and _is_letter(text[end]):            # glued on the right
        right = _run_after(text, end)
        tail = _run_before(text, end, alnum=True) + right     # last pattern word + glued part
        if len(right) < config.JOIN_MIN_GLUED or GLUE_SUFFIX.fullmatch(right):
            return False
        if tail in GLUE_REAL_WORDS:
            return False
        if len(words) == 1 and len(tail) < config.JOIN_MIN_RUN:
            return False
    return True


class RuleEngine:
    def __init__(self, rules_path: Path = config.RULES_PATH,
                 quotes_path: Path = config.QUOTES_PATH) -> None:
        self.rules: list[Rule] = []
        self.skipped: list[tuple[str, str]] = []
        self.skipped_rewrites: list[tuple[str, str]] = []
        data = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8")) or {}
        qdata = json.loads(Path(quotes_path).read_text(encoding="utf-8"))
        self.version = str(data.get("rulebook_version", "unversioned"))
        self.quotes: dict = qdata.get("quotes", {})
        self.blanks: dict = {str(k): str(v) for k, v in (data.get("blanks") or {}).items()}
        seen: set[str] = set()
        for order, raw in enumerate(data.get("rules") or []):
            rid = str(raw.get("id", f"#{order}"))
            problem = self._validate(raw, seen)
            if problem:
                self.skipped.append((rid, problem))
                log.warning("rule %s not loaded: %s", rid, problem)
                continue
            seen.add(rid)
            rule = self._build(raw, order)
            self._attach_rewrite(rule, raw)
            self.rules.append(rule)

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
        also = raw.get("also_regex") or []
        if not isinstance(also, list):
            return "also_regex must be a list"
        for key in ("exclude_if_phrase_has", "exclude_if_followed_by", "also_regex"):
            try:
                for p in raw.get(key) or []:
                    re.compile(p)
            except re.error as exc:
                return f"bad regex in {key}: {exc}"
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
                    exclude=[normalize(e).replace(" ", "") for e in raw.get("exclude_if_contains") or []],
                    phrase_excludes=[re.compile(p) for p in raw.get("exclude_if_phrase_has") or []],
                    followed_excludes=[re.compile(p) for p in raw.get("exclude_if_followed_by") or []],
                    standalone_only=bool(raw.get("standalone_only", False)),
                    also_patterns=list(raw.get("also_regex") or []),
                    quote_verified_date=str(q.get("verified_date", "")),
                    quote_verified_by=str(q.get("verified_by", "")),
                    quote_machine_check=str(q.get("machine_check", "")))
        rule.also_regexes = [re.compile(p) for p in rule.also_patterns]
        if rule.pattern_type == "regex":
            rule.regexes = [re.compile(p) for p in rule.patterns]
        return rule

    def _attach_rewrite(self, rule: Rule, raw: dict) -> None:
        evidence = {**self.blanks, **{str(k): str(v) for k, v in (raw.get("evidence_needed") or {}).items()}}
        problems = []
        for key in ("rewrite", "rewrite_packaging"):
            text = raw.get(key)
            if text is None:
                if key == "rewrite":
                    problems.append("no rewrite")
                continue
            why = rewrite_problem(str(text), evidence)
            if why:
                problems.append(f"{key}: {why}")
        note = str(raw.get("rewrite_note") or "")
        if note and _forbidden_in(note):
            problems.append(f"rewrite_note uses {_forbidden_in(note)}")
        if problems:
            self.skipped_rewrites.append((rule.id, "; ".join(problems)))
            log.warning("rule %s rewrite not shown: %s", rule.id, "; ".join(problems))
            return
        rule.rewrite = str(raw["rewrite"])
        rule.rewrite_packaging = str(raw["rewrite_packaging"]) if raw.get("rewrite_packaging") else None
        rule.rewrite_note = note
        used = set(BLANK_RE.findall(rule.rewrite + " " + (rule.rewrite_packaging or "")))
        rule.evidence = {b: evidence[b] for b in sorted(used)}

    # ------------------------------------------------------------------ matching
    def match_text(self, text: str) -> list[Hit]:
        """All rule hits in one normalised text, after same-point de-duplication."""
        hits: list[Hit] = []
        compact, index = _compact(text)
        for rule in self.rules:
            candidates = []
            for pattern in rule.patterns:
                if rule.pattern_type == "regex":
                    found = [(m.start(), m.end(), "regex") for m in
                             rule.regexes[rule.patterns.index(pattern)].finditer(text)]
                else:
                    found = self._exact(pattern, text, compact, index)
                    if not found and rule.fuzzy:
                        found = self._fuzzy(pattern, text, compact, index)
                candidates += [(s, e, m, pattern) for s, e, m in found]
            for pattern, rx in zip(rule.also_patterns, rule.also_regexes):
                candidates += [(m.start(), m.end(), "regex", pattern) for m in rx.finditer(text)]
            for start, end, method, pattern in candidates:
                if _negated(text, start):
                    continue
                span_compact = text[start:end].replace(" ", "")
                if any(x in span_compact for x in rule.exclude):
                    continue
                if any(rx.search(text) for rx in rule.phrase_excludes):
                    continue
                after = text[end:].lstrip()
                if any(rx.match(after) for rx in rule.followed_excludes):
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
            elif _joined(text, start, end, pattern):
                out.append((start, end, "joined"))
            pos = i + 1

    @staticmethod
    def _fuzzy(pattern, text, compact, index):
        from rapidfuzz import fuzz
        from rapidfuzz.distance import Levenshtein
        pc = pattern.replace(" ", "")
        max_edits = 1 if len(pc) < config.FUZZY_TWO_EDITS_FROM else 2
        if len(pc) < config.FUZZY_MIN_PATTERN_LEN or not compact:
            return []
        if pc in compact:
            # The exact pattern is there but failed the word-boundary test, so it
            # sits inside a longer word ("unsustainable"): not an OCR error.
            return []
        if len(compact) <= len(pc):
            if (fuzz.ratio(pc, compact) >= config.FUZZY_CUTOFF
                    and Levenshtein.distance(pc, compact) <= max_edits):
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
        if Levenshtein.distance(pc, span) > max_edits:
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
        # a standalone-only rule (bare "eco") says nothing new inside another match
        # ("eco certified" is already a 2a seal flag)
        return [h for h in kept if not (h.rule.standalone_only and any(
            k is not h and k.start <= h.start and h.end <= k.end for k in kept))]

    def match(self, phrases: list[dict]) -> list[dict]:
        """Flags for a list of phrases (PhraseBuilder output, reading order)."""
        flags: list[dict] = []
        for i, ph in enumerate(phrases):
            for h in self.match_text(ph["norm"]):
                flags.append(self._flag(h, ph, i, ph["norm"], sub_box=True))
        # claims split over two stacked lines ("Carbon" / "neutral")
        stacked: list[dict] = []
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
                f = self._flag(h, merged, i, combined, sub_box=False)
                f["stacked_cut"] = cut
                f["lines"] = 2
                stacked.append(f)
        if stacked:
            # A one-line flag that is part of a two-line claim for the same point
            # ("Eco-" / "friendly": bare "eco" on line 1) is the same claim twice.
            def inside(f: dict) -> bool:
                for s in stacked:
                    if s["annex_point"] != f["annex_point"] and not f.get("standalone_only"):
                        continue
                    a, b = s["span"]
                    cut = s["stacked_cut"]
                    if f["phrase_index"] == s["phrase_index"] and a <= f["span"][0] and f["span"][1] <= cut:
                        return True
                    if (f["phrase_index"] == s["phrase_index"] + 1
                            and cut + 1 + f["span"][0] >= a and cut + 1 + f["span"][1] <= b):
                        return True
                return False
            flags = [f for f in flags if not inside(f)] + stacked
        for f in flags:
            f.pop("stacked_cut", None)
            f.pop("standalone_only", None)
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
                "phrase_index": index, "span": [h.start, h.end], "context_note": "",
                "standalone_only": r.standalone_only, "lines": 1,
                "rewrite": r.rewrite, "rewrite_packaging": r.rewrite_packaging,
                "rewrite_note": r.rewrite_note, "evidence_needed": dict(r.evidence),
                "quote_verified_date": r.quote_verified_date,
                "quote_verified_by": r.quote_verified_by,
                "quote_machine_check": r.quote_machine_check}


def _stacked(a: dict, b: dict) -> bool:
    """b sits directly under a and overlaps it horizontally.

    Measured along the text lines ("frame_box") so that a tilted page counts too.
    """
    ra, rb = a.get("frame_box") or a["box"], b.get("frame_box") or b["box"]
    ah = ra[3] - ra[1]
    gap = rb[1] - ra[3]
    overlap = min(ra[2], rb[2]) - max(ra[0], rb[0])
    return -0.3 * ah <= gap <= 0.8 * ah and overlap > 0


def _worst(a: str | None, b: str | None) -> str:
    order = ["UNREADABLE", "LOW_CONFIDENCE", "READABLE"]
    vals = [v for v in (a, b) if v in order] or ["READABLE"]
    return min(vals, key=order.index)


def _forbidden_in(text: str) -> str:
    low = text.lower()
    for w in REWRITE_FORBIDDEN:
        if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low):
            return w
    return ""


def rewrite_problem(text: str, evidence: dict) -> str | None:
    """Why a rewrite template may not be shown, or None when it may."""
    text = text.strip()
    if not text:
        return "empty"
    blanks = BLANK_RE.findall(text)
    if not blanks and not text.startswith("Remove"):
        return "needs a [blank] or must start with 'Remove'"
    bad = _forbidden_in(text)
    if bad:
        return f"uses {bad!r}"
    missing = [b for b in blanks if b not in evidence]
    if missing:
        return f"no evidence line for {missing}"
    return None
