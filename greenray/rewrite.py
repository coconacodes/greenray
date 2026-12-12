"""Rewrite and Prove (R key): what to print instead of each flagged line, and why.

For every line with flagged wording GreenRay shows ONE rewrite, taken from the
rulebook (rules.yaml "rewrite"), never generated:

  template   wording with [blanks] the trader fills from their own evidence
             ("Bottle made with [__]% recycled [material]"); a 4a claim on a line
             that names a pack part ("bottle", "pouch") gets the packaging template
  remove     "Remove this wording" (4c offsets, 2a labels, 10a legal requirements),
             with the rule's condition

Re-check before showing: the blanks are filled with sample values ("70", "PET",
"EN 13432"), the flagged wording on the line is replaced by the filled rewrite,
and the line is run through the same 31 rules again:
  - no rule flags it                       -> shown, "Re-checked"
  - only the SAME rule, AMBER, with blanks -> shown, "Still needs proof: fill the blanks"
    ("Biodegradable in 90 days under EN 13432" still needs the test report)
  - any RED, or AMBER from another rule    -> withheld: GreenRay does not suggest
                                              wording its own rules would flag
Lines whose flags overlap ("100% sustainable" is both 4b and 4a) are merged:
one line, one rewrite.

GreenRay cannot see the evidence the blanks need. A rewrite is a starting point
for the trader and their lawyer, never artwork and never a verdict.

The evidence chain (six lines per flag) says where a flag comes from: the pixels,
the rule, the Annex I words, the source, how and when the quote was checked, and
the exact rulebook. It is the same in the side panel and the report cards.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from . import config
from .ocr import normalize

BLANK_RE = re.compile(r"\[[^\]]+\]")
PACK_NOUNS = ("bottle", "packaging", "pack", "box", "bag", "pouch", "cap", "jar", "tube", "carton",
              "wrap", "container", "label")
# Values put in the blanks only for the re-check. Never shown as a suggestion.
SAMPLES = {"[__]": "70", "[What is better]": "Plastic in the bottle cut", "[evidence]": "lab report 2026/14",
           "[material]": "PET", "[Part]": "Bottle", "[test standard]": "EN 13432",
           "[comparison product]": "our 2024 model"}
SEV_RANK = {"RED": 2, "AMBER": 1}

RECHECKED, NEEDS_PROOF, REMOVE, WITHHELD, NONE = "rechecked", "needs_proof", "remove", "withheld", "none"
STATUS_TITLE = {RECHECKED: "Re-checked", NEEDS_PROOF: "Still needs proof: fill the blanks",
                REMOVE: "Delete this wording", WITHHELD: "No rewrite shown", NONE: "No rewrite"}
NOT_FOUND_NOTE = "Text the reader never found can't be on this list."
PREVIEW_STAMP = "Rewrite preview on a webcam photo. Not print artwork."


@dataclass
class LineRewrite:
    number: int                     # 1-based, reading order (matches the numbers on the photo)
    flag_indexes: list[int]         # every flag on this line (indexes into the flags list)
    primary: int                    # the flag whose rewrite is used
    line: str                       # the line as read
    struck: list[str]               # the flagged wording, as matched
    text: str | None                # what to print instead; None when withheld or missing
    kind: str                       # template | remove | none
    status: str                     # rechecked | needs_proof | remove | withheld | none
    status_line: str
    blanks: list[str] = field(default_factory=list)
    evidence: list[tuple[str, str]] = field(default_factory=list)   # (blank, evidence needed)
    recheck: list[str] = field(default_factory=list)                # "r4a_017 AMBER", ...
    filled: str = ""                # the line as re-checked, sample values in the blanks
    note: str = ""

    @property
    def shown(self) -> bool:
        return self.text is not None


# ---------------------------------------------------------------------------- choosing
def pack_noun(phrase: str) -> str:
    """The first pack-part word on the line ("bottle"), or ""."""
    for w in normalize(phrase).split():
        if w in PACK_NOUNS:
            return w
    return ""


def template_for(flag: dict) -> str | None:
    """The rewrite for one flag: the packaging template when the line names a pack part."""
    text = flag.get("rewrite")
    if not text:
        return None
    if flag.get("rewrite_packaging"):
        noun = pack_noun(flag.get("phrase", ""))
        if noun:
            return flag["rewrite_packaging"].replace("{noun}", noun.capitalize())
    return text


def fill(text: str) -> str:
    for blank, value in SAMPLES.items():
        text = text.replace(blank, value)
    return BLANK_RE.sub("X", text)          # a blank with no sample value


def _clusters(spans: list[tuple[int, int, int]]) -> list[list[tuple[int, int, int]]]:
    """Group (start, end, flag index) spans that overlap."""
    out: list[list[tuple[int, int, int]]] = []
    for s in sorted(spans):
        if out and s[0] < max(e for _, e, _ in out[-1]):
            out[-1].append(s)
        else:
            out.append([s])
    return out


def _primary(flags: list[dict], indexes: list[int]) -> int:
    def key(i):
        f = flags[i]
        t = template_for(f)
        kind = 0 if t is None else (1 if t.startswith("Remove") else 2)
        return (kind, f["span"][1] - f["span"][0], SEV_RANK.get(f["severity"], 0), -i)
    return max(indexes, key=key)


def _line_key(flag: dict) -> tuple[int, int]:
    return (flag.get("phrase_index", 0), flag.get("lines", 1))


def plan(flags: list[dict], engine, rule_count: int | None = None) -> list[LineRewrite]:
    """One rewrite per line with flagged wording, in reading order, each re-checked."""
    groups: dict[tuple[int, int], list[int]] = {}
    for i, f in enumerate(flags):
        groups.setdefault(_line_key(f), []).append(i)
    n_rules = rule_count if rule_count is not None else len(getattr(engine, "rules", []))
    out = []
    for number, key in enumerate(sorted(groups), 1):
        out.append(_rewrite_line(number, flags, groups[key], engine, n_rules))
    return out


def _rewrite_line(number: int, flags: list[dict], indexes: list[int], engine, n_rules: int) -> LineRewrite:
    primary = _primary(flags, indexes)
    pf = flags[primary]
    line_norm = normalize(pf["phrase"])
    clusters = _clusters([(flags[i]["span"][0], flags[i]["span"][1], i) for i in indexes])
    # one struck wording per cluster: the longest match ("100% sustainable", not also "sustainable")
    struck = list(dict.fromkeys(
        flags[max(c, key=lambda s: (s[1] - s[0], -s[2]))[2]]["matched"] for c in clusters))
    template = template_for(pf)
    note = pf.get("rewrite_note") or ""
    if template is None:
        return LineRewrite(number, indexes, primary, pf["phrase"], struck, None, "none", NONE,
                           "No rewrite for this rule: its template failed the rulebook check "
                           "(listed in RuleEngine.skipped_rewrites).", note=note)
    kind = "remove" if template.startswith("Remove") else "template"
    # the line after the change: the primary's cluster replaced, every other flagged span removed
    filled_text = "" if kind == "remove" else fill(template)
    pieces, pos = [], 0
    for c in clusters:
        start, end = min(s for s, _, _ in c), max(e for _, e, _ in c)
        pieces.append(line_norm[pos:start])
        if any(i == primary for _, _, i in c):
            pieces.append(f" {filled_text} ")
        pos = end
    pieces.append(line_norm[pos:])
    filled = normalize("".join(pieces))
    blanks = list(dict.fromkeys(BLANK_RE.findall(template)))
    evidence = [(b, (pf.get("evidence_needed") or {}).get(b, "")) for b in blanks]
    hits = engine.match_text(filled) if filled else []
    recheck = [f"{h.rule.id} {h.rule.severity}" for h in hits]
    if kind == "remove":
        status, text = REMOVE, template
        # RED: delete. AMBER: the rule's condition decides (offsets? required by law?)
        status_line = (f"Delete it. {pf.get('fix', '')}" if pf["severity"] == "RED"
                       else f"Check, then delete if it applies: {pf.get('fix', '')}").strip()
        if hits:
            status_line += (" Other wording left on this line is still flagged: "
                            + ", ".join(recheck) + ".")
    elif any(h.rule.severity == "RED" or h.rule.id != pf["rule_id"] for h in hits):
        status, text = WITHHELD, None
        status_line = ("No rewrite shown: re-checked with sample numbers in the blanks, our own "
                       f"rules still flag it ({', '.join(recheck)}).")
    elif hits:
        status, text = NEEDS_PROOF, template
        status_line = (f"Still needs proof: fill the blanks. Re-checked with sample numbers, rule "
                       f"{pf['rule_id']} still asks for evidence (AMBER); no other rule flags it.")
    else:
        status, text = RECHECKED, template
        status_line = (f"Re-checked: with sample numbers in the blanks, none of our {n_rules} rules "
                       "flags this line. Fill every blank with your own evidence first.")
    if note:
        status_line = f"{note} {status_line}"
    return LineRewrite(number, indexes, primary, pf["phrase"], struck, text, kind, status,
                       status_line, blanks, evidence, recheck, filled, note)


def for_flag(rewrites: list[LineRewrite], index: int) -> LineRewrite | None:
    return next((r for r in rewrites if index in r.flag_indexes), None)


# ---------------------------------------------------------------------------- proof
def evidence_chain(flag: dict, result, rules_sha: str, short: bool = False) -> list[tuple[str, str]]:
    """Six lines: Pixels, Rule, Quote, Source, Checked, Rulebook. Never empty."""
    def cut(h: str) -> str:
        return (h[:16] + "…") if short and len(h) > 16 else h
    if getattr(result, "source", "image") == "typed":
        pixels = "none: typed text, not a pack photo"
    else:
        x1, y1, x2, y2 = (round(v) for v in flag["box"])
        pixels = (f"box ({x1}, {y1}) to ({x2}, {y2}) px in the frozen frame, "
                  f"SHA-256 {cut(result.image_sha256 or '(none)')}")
    sev = flag["severity"]
    before = flag.get("severity_before_context")
    rule = f"{flag['rule_id']} · Annex I point {flag['annex_point']} · {sev}"
    if before and before != sev:
        rule += f" (rule says {before}; {flag.get('context_note') or 'changed by context'})"
    checked = (f"quote checked by hand on {flag.get('quote_verified_date') or '(no date)'} "
               f"({flag.get('quote_verified_by') or 'no name recorded'}); machine check: "
               f"{flag.get('quote_machine_check') or 'not run'}. Wording matched by {flag['method']}: "
               f"“{flag['matched']}”.")
    rulebook = f"version {result.rulebook_version or '?'} · rules.yaml SHA-256 {cut(rules_sha)}"
    return [("Pixels", pixels), ("Rule", rule), ("Quote", f"“{flag['quote']}”"),
            ("Source", f"{flag['quote_url']} (printed as text, not opened)"),
            ("Checked", checked), ("Rulebook", rulebook)]


def not_checked(result) -> list[dict]:
    """Lines read too unclearly for the rules to check them."""
    return list(getattr(result, "unreadable_phrases", []) or [])


def not_checked_line(result) -> str:
    n = len(not_checked(result))
    return f"Not checked on this pack: {n} line{'s' if n != 1 else ''} read too unclearly. {NOT_FOUND_NOTE}"


# ---------------------------------------------------------------------------- preview
_RED = (211, 47, 47)
_AMBER = (176, 106, 0)          # darker amber: readable on white
_INK = (17, 17, 17)
_GREY = (85, 85, 85)
_PAPER = (255, 255, 255)
_PICK = (255, 243, 196)


def _font(px: int, bold: bool = True):
    from PIL import ImageFont
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(str(config.FONTS_DIR / name), px)
    except OSError:
        return ImageFont.load_default()


def _tokens(text: str) -> list[str]:
    """Words split at spaces, except spaces inside a [blank] ("[What is better]")."""
    return re.findall(r"(?:\[[^\]]*\]|[^\s\[])+", text)


def _segments(word: str, colour: tuple) -> list[tuple[str, tuple]]:
    """A word in pieces: [blanks] in amber, the rest in its own colour ("[__]%")."""
    return [(part, _AMBER if part.startswith("[") else colour)
            for part in re.split(r"(\[[^\]]*\])", word) if part]


def _wrap(draw, tokens: list[tuple[str, tuple, bool]], font, width: float) -> list[list[tuple[str, tuple, bool]]]:
    """Greedy word wrap of (word, colour, strike) tokens."""
    lines, cur, x = [], [], 0.0
    space = draw.textlength(" ", font=font)
    for tok in tokens:
        w = draw.textlength(tok[0], font=font)
        if cur and x + space + w > width:
            lines.append(cur)
            cur, x = [], 0.0
        x += (space if cur else 0) + w
        cur.append(tok)
    if cur:
        lines.append(cur)
    return lines


def _strike_rows(flag: dict) -> list[float]:
    x1, y1, x2, y2 = flag["box"]
    h = y2 - y1
    return [y1 + h * 0.3, y1 + h * 0.72] if flag.get("lines", 1) == 2 else [y1 + h * 0.5]


def preview(image: np.ndarray, flags: list[dict], rewrites: list[LineRewrite],
            selected: int | None = None, footer: str = "") -> np.ndarray:
    """The photo with every flagged span struck through and numbered, and a band
    underneath with one numbered rewrite per line (blanks in amber). BGR in, BGR out.
    The photo keeps its pixel coordinates: the band is added below it."""
    from PIL import Image, ImageDraw
    h, w = image.shape[:2]
    photo = Image.fromarray(np.ascontiguousarray(image[:, :, ::-1]))
    d = ImageDraw.Draw(photo)
    for rw in rewrites:
        for i in rw.flag_indexes:
            f = flags[i]
            x1, y1, x2, y2 = f["box"]
            thick = max(3, round((y2 - y1) * (0.07 if f.get("lines", 1) == 2 else 0.11)))
            for y in _strike_rows(f):
                d.line([(x1, y), (x2, y)], fill=_RED, width=thick)
        f = flags[rw.flag_indexes[0]]
        x1, y1, _, y2 = f["box"]
        r = max(12, min(26, round((y2 - y1) * 0.45)))
        cx = x1 - r - 4 if x1 - 2 * r - 4 >= 0 else x1 + r
        cy = max(r, min(h - r, (y1 + y2) / 2 if f.get("lines", 1) == 1 else y1 + r))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_RED, outline=_PAPER, width=2)
        num_font = _font(round(r * 1.2))
        d.text((cx, cy), str(rw.number), font=num_font, fill=_PAPER, anchor="mm")

    body_px = max(22, round(w / 40))
    small_px = max(16, round(body_px * 0.62))
    pad = round(body_px * 0.6)
    body, bold_small, small = _font(body_px), _font(small_px), _font(small_px, bold=False)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []                                   # (kind, payload, height, selected)
    title = f"PRINT THIS INSTEAD  ·  {PREVIEW_STAMP}"
    rows.append(("title", _wrap(probe, [(t, _INK, False) for t in title.split()], bold_small, w - 2 * pad),
                 small_px, False))
    num_w = body_px * 1.6
    for rw in rewrites:
        toks = [(t, _RED, True) for t in " / ".join(rw.struck).split()] + [("→", _INK, False)]
        if rw.text:
            toks += [(t, _INK, False) for t in _tokens(rw.text)]
        else:
            toks += [(t, _GREY, False) for t in "(no rewrite shown)".split()]
        main = _wrap(probe, toks, body, w - 2 * pad - num_w)
        status = rw.status_line
        sub = _wrap(probe, [(t, _GREY, False) for t in status.split()], small, w - 2 * pad - num_w)
        rows.append(("rewrite", (rw, main, sub), 0, selected is not None and rw.number == selected))
    if not rewrites:
        rows.append(("empty", _wrap(probe, [(t, _GREY, False) for t in
                                            "Nothing flagged: nothing to rewrite.".split()], body,
                                    w - 2 * pad), body_px, False))
    if footer:
        rows.append(("footer", _wrap(probe, [(t, _GREY, False) for t in footer.split()], small,
                                     w - 2 * pad), small_px, False))
    line_h = round(body_px * 1.3)
    small_h = round(small_px * 1.35)
    band_h = pad
    for kind, payload, _hgt, _sel in rows:
        if kind == "rewrite":
            _rw, main, sub = payload
            band_h += len(main) * line_h + len(sub) * small_h + pad
        else:
            band_h += len(payload) * (small_h if kind in ("title", "footer") else line_h) + pad // 2
    band = Image.new("RGB", (w, band_h), _PAPER)
    bd = ImageDraw.Draw(band)
    bd.line([(0, 1), (w, 1)], fill=_RED, width=3)
    y = pad
    space_b, space_s = bd.textlength(" ", font=body), bd.textlength(" ", font=small)
    for kind, payload, _hgt, sel in rows:
        if kind == "rewrite":
            rw, main, sub = payload
            top = y
            height = len(main) * line_h + len(sub) * small_h
            if sel:
                bd.rectangle([0, top - pad // 3, w, top + height + pad // 3], fill=_PICK)
            r = body_px * 0.55
            bd.ellipse([pad, top + line_h / 2 - r, pad + 2 * r, top + line_h / 2 + r], fill=_RED)
            bd.text((pad + r, top + line_h / 2), str(rw.number), font=_font(round(body_px * 0.7)),
                    fill=_PAPER, anchor="mm")
            for line in main:
                x = pad + num_w
                for word, colour, strike in line:
                    sx = x
                    for part, pcol in _segments(word, colour):
                        bd.text((sx, y + line_h / 2), part, font=body, fill=pcol, anchor="lm")
                        sx += bd.textlength(part, font=body)
                    tw = bd.textlength(word, font=body)
                    if strike:
                        bd.line([(x, y + line_h / 2), (x + tw, y + line_h / 2)], fill=_RED,
                                width=max(2, body_px // 9))
                    x += tw + space_b
                y += line_h
            for line in sub:
                x = pad + num_w
                for word, colour, _s in line:
                    bd.text((x, y + small_h / 2), word, font=small, fill=colour, anchor="lm")
                    x += bd.textlength(word, font=small) + space_s
                y += small_h
            y += pad
        else:
            font, lh = {"title": (bold_small, small_h), "footer": (small, small_h)}.get(kind, (body, line_h))
            for line in payload:
                x = pad
                for word, colour, _s in line:
                    bd.text((x, y + lh / 2), word, font=font, fill=colour, anchor="lm")
                    x += bd.textlength(word, font=font) + bd.textlength(" ", font=font)
                y += lh
            y += pad // 2
    out = Image.new("RGB", (w, h + band_h), _PAPER)
    out.paste(photo, (0, 0))
    out.paste(band, (0, h))
    return np.ascontiguousarray(np.asarray(out)[:, :, ::-1])
