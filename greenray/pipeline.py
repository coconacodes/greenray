"""The GreenRay pipeline: image(s) -> OCR -> phrases -> rules -> context -> verdict.

Verdict states (never a compliance verdict):
  FLAGGED          at least one rule matched a phrase read at confidence >= 0.55
  UNREADABLE       image too small to hold text; no text (or only specks of
                   1-2 letters/digits); every phrase below
                   0.55; or nothing matched and not all of the text was read
                   clearly: no phrase reached 0.75 ("low_confidence"), or some
                   phrase of 3+ letters/digits stayed below 0.75
                   ("partly_unreadable"); or no clearly read line holds a
                   known English or Malay word ("no_words": confident
                   nonsense from a blurred photo). GreenRay will not say
                   "nothing flagged" about text it could not read confidently.
  NOTHING_FLAGGED  no rule matched, every phrase of 3+ letters/digits reached 0.75,
                   and the text read holds known words

Mirrored camera: when the reading looks weak (merged confidence below 0.90),
the mirrored image is read too, and kept, un-mirrored, only if it reads clearly
better (some webcams mirror their image; mirrored text reads as confident nonsense).

Typed text (T key): check_text() draws the typed lines on a white image and sends
them through the same path as OCR output (phrases -> rules -> context -> verdict),
with confidence 1.0, so typed wording and a photographed pack get the same flags.

Turned page: when the OCR's direction classifier shows the pack was held upside
down or sideways, the image is turned upright and read again, so lines keep
their reading order ("Carbon" before "neutral") and words the classifier
misjudged line by line are read the right way up. The upright reading is kept
only if it then reads as upright.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

import numpy as np

from . import config, words
from .ocr import (LOW_CONFIDENCE, READABLE, UNREADABLE, PhraseBuilder, classify_confidence,
                  merged_confidence, turn_frames)

FLAGGED = "FLAGGED"
NOTHING_FLAGGED = "NOTHING_FLAGGED"
STATE_UNREADABLE = "UNREADABLE"


@dataclass
class ScanResult:
    state: str
    flags: list[dict]
    phrases: list[dict]
    raw: list[dict]
    image: np.ndarray
    seconds: dict = field(default_factory=dict)
    unreadable_reason: str = ""
    image_sha256: str = ""
    rulebook_version: str = ""
    rule_count: int = 0
    frames_used: int = 1
    ocr_retry: list = field(default_factory=list)
    source: str = "image"            # image | typed
    rewrites: list = field(default_factory=list)   # greenray.rewrite.LineRewrite, one per flagged line

    @property
    def show_tilt_hint(self) -> bool:
        """Any phrase below 0.60, or nothing read: suggest tilting / two-half capture."""
        return not self.phrases or any(p["confidence"] < config.GLARE_RETRY_BELOW for p in self.phrases)

    def count(self, severity: str) -> int:
        return sum(1 for f in self.flags if f["severity"] == severity)

    @property
    def unreadable_phrases(self) -> list[dict]:
        return [p for p in self.phrases if p["conf_class"] == UNREADABLE]

    @property
    def max_confidence(self) -> float:
        return max((p["confidence"] for p in self.phrases), default=0.0)


def image_sha256(image: np.ndarray) -> str:
    """SHA-256 of the PNG-encoded frozen frame (what the report shows)."""
    import cv2
    ok, buf = cv2.imencode(".png", image)
    return hashlib.sha256(buf.tobytes() if ok else image.tobytes()).hexdigest()


class Pipeline:
    """Holds the loaded OCR engine and rulebook; scan() is called per pack."""

    def __init__(self, ocr=None, engine=None, context=None, builder: PhraseBuilder | None = None):
        if ocr is None:
            from .ocr import RapidOCRWrapper
            ocr = RapidOCRWrapper()
        self.ocr = ocr
        self.engine = engine
        if context is None and engine is not None:
            from .context import ContextRules
            context = ContextRules()
        self.context = context
        self.builder = builder or PhraseBuilder()

    def scan(self, frames) -> ScanResult:
        """frames: one BGR image, or a list (sharpest first) from capture_three()."""
        if isinstance(frames, np.ndarray):
            frames = [frames]
        frames = [f for f in frames if f is not None]
        if not frames:
            raise ValueError("no image to scan")
        t0 = time.perf_counter()
        h, w = frames[0].shape[:2]
        if min(h, w) < config.MIN_IMAGE_SIDE:
            # Nothing that small holds readable text (and OCR on a 1x1 image is slow).
            return ScanResult(state=STATE_UNREADABLE, flags=[], phrases=[], raw=[], image=frames[0],
                              seconds={"ocr": 0.0, "rules": 0.0, "total": time.perf_counter() - t0},
                              unreadable_reason="image_too_small", image_sha256=image_sha256(frames[0]),
                              rulebook_version=getattr(self.engine, "version", ""),
                              rule_count=len(getattr(self.engine, "rules", [])), frames_used=len(frames))
        items = self._read(frames)
        raw = list(self.ocr.last_raw)
        retry = list(getattr(self.ocr, "retry_used", []))
        turn = getattr(self.ocr, "last_turn", 0)
        if items and merged_confidence(items) < config.MIRROR_CHECK_BELOW and hasattr(self.ocr, "read"):
            flipped = [f[:, ::-1].copy() for f in frames]
            look = self.ocr.read(flipped[0])
            mirrored_reads_clearly = (
                merged_confidence(look) >= config.READABLE_FROM
                and merged_confidence(look) >= merged_confidence(items) + config.MIRROR_MIN_GAIN
                and any(_chars(i["text"]) >= config.PARTIAL_MIN_CHARS for i in look))
            if mirrored_reads_clearly:
                items = self._read(flipped) if len(flipped) > 1 else look
                raw = list(self.ocr.last_raw)
                retry = ["mirrored image"] + list(getattr(self.ocr, "retry_used", []))
                turn = getattr(self.ocr, "last_turn", 0)
                frames = flipped          # show and hash the un-mirrored image
            else:
                if hasattr(self.ocr, "last_raw"):
                    self.ocr.last_raw = raw
                if hasattr(self.ocr, "last_turn"):
                    self.ocr.last_turn = turn
        if turn in (90, 180, 270) and items:
            upright = turn_frames(frames, turn)
            again = self._read(upright)
            if again and getattr(self.ocr, "last_turn", 0) == 0:
                items, raw = again, list(self.ocr.last_raw)
                retry = (["page upside down, read upright" if turn == 180
                          else "page sideways, read upright"]
                         + list(getattr(self.ocr, "retry_used", [])))
                frames = upright          # show and hash the upright image
            elif hasattr(self.ocr, "last_raw"):
                self.ocr.last_raw = raw
        if hasattr(self.ocr, "retry_used"):
            self.ocr.retry_used = retry
        t1 = time.perf_counter()
        return self._verdict(items, raw, frames, retry, t0, t1)

    def check_text(self, text: str) -> ScanResult:
        """Type to Check: the typed lines, drawn on a white image, through the same
        phrases -> rules -> context -> verdict path as a scanned pack."""
        t0 = time.perf_counter()
        image, items = render_text(text)
        result = self._verdict(items, [dict(i) for i in items], [image], [], t0, time.perf_counter())
        result.source = "typed"
        result.image_sha256 = ""     # no photo: nothing to fingerprint
        return result

    def _verdict(self, items, raw, frames, retry, t0, t1) -> ScanResult:
        phrases = self.builder.merge(items)
        for p in phrases:
            p["conf_class"] = classify_confidence(p)
        usable = [p for p in phrases if p["conf_class"] != UNREADABLE]
        flags: list[dict] = []
        if self.engine is not None and usable:
            flags = self.engine.match(usable)
            if self.context is not None:
                flags = self.context.apply(flags, usable)
        t2 = time.perf_counter()

        reason = ""
        if not phrases:
            state, reason = STATE_UNREADABLE, "no_text"
        elif not usable:
            state, reason = STATE_UNREADABLE, "all_below_threshold"
        elif flags:
            state = FLAGGED
        elif not any(_chars(p["text"]) >= config.PARTIAL_MIN_CHARS for p in phrases):
            state, reason = STATE_UNREADABLE, "no_text"      # only specks: "A", "e", "5 V"
        elif not any(p["conf_class"] == READABLE and _chars(p["text"]) >= config.PARTIAL_MIN_CHARS
                     for p in phrases):
            state, reason = STATE_UNREADABLE, "low_confidence"
        elif any(p["conf_class"] != READABLE and _chars(p["text"]) >= config.PARTIAL_MIN_CHARS
                 for p in phrases):
            # A line we could not read clearly may be the claim: no "nothing flagged".
            state, reason = STATE_UNREADABLE, "partly_unreadable"
        elif words.available() and not any(p["conf_class"] == READABLE and words.has_words(p["text"])
                                           for p in phrases):
            # Confident nonsense from a blurred or shaken photo ("AOUAPURA"): no verdict.
            state, reason = STATE_UNREADABLE, "no_words"
        else:
            state = NOTHING_FLAGGED
        if state == STATE_UNREADABLE:
            flags = []  # no verdict on a pack we could not read
        rewrites = []
        if flags and config.REWRITE_ENABLED:
            from .rewrite import plan
            rewrites = plan(flags, self.engine)
        t3 = time.perf_counter()

        return ScanResult(
            state=state, flags=flags, phrases=phrases, raw=raw, image=frames[0],
            seconds={"ocr": t1 - t0, "rules": t2 - t1, "rewrite": t3 - t2, "total": t3 - t0},
            unreadable_reason=reason, image_sha256=image_sha256(frames[0]),
            rulebook_version=getattr(self.engine, "version", ""),
            rule_count=len(getattr(self.engine, "rules", [])), frames_used=len(frames),
            ocr_retry=retry, rewrites=rewrites)

    def _read(self, frames):
        if hasattr(self.ocr, "read_with_glare_retry"):
            return self.ocr.read_with_glare_retry(frames)
        return self.ocr.read(frames[0]) if len(frames) == 1 else self.ocr.read_three(frames)


TYPED_PX = 44           # font size of typed text drawn for Type to Check
TYPED_MARGIN = 40


def render_text(text: str) -> tuple[np.ndarray, list[dict]]:
    """Typed text as a white BGR image plus one OCR-style item per line (confidence 1.0).
    Box widths come from the font, so flag boxes land on the drawn words."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype(str(config.FONTS_DIR / "DejaVuSans.ttf"), TYPED_PX)
    except OSError:
        font = ImageFont.load_default()
    lines = [ln.strip() for ln in (text or "").replace("\r", "").split("\n")]
    line_h = round(TYPED_PX * 1.25)
    widths = [font.getlength(ln) for ln in lines]
    w = int(max([1280.0] + [x + 2 * TYPED_MARGIN for x in widths]))
    h = max(2 * TYPED_MARGIN + line_h * len(lines), 240)
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    items = []
    for k, (ln, lw) in enumerate(zip(lines, widths)):
        y = TYPED_MARGIN + k * line_h
        if not ln:
            continue
        d.text((TYPED_MARGIN, y), ln, font=font, fill=(17, 17, 17))
        x1, y1, x2, y2 = TYPED_MARGIN, y, TYPED_MARGIN + lw, y + TYPED_PX * 1.1
        items.append({"text": ln, "confidence": 1.0, "voted": True,
                      "box": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]})
    return np.ascontiguousarray(np.asarray(img)[:, :, ::-1]), items


def _chars(text: str) -> int:
    """Letters and digits in a phrase (OCR specks such as "e" or "5 V" do not count)."""
    return sum(1 for c in text if c.isalnum())


def format_console(result: ScanResult) -> str:
    """Plain-text summary printed by the app and the tools."""
    lines = [f"State: {result.state}"
             + (f" ({result.unreadable_reason})" if result.unreadable_reason else ""),
             f"Phrases read: {len(result.phrases)}  (OCR {result.seconds.get('ocr', 0):.2f} s, "
             f"total {result.seconds.get('total', 0):.2f} s, frames {result.frames_used}"
             + (f", retry: {', '.join(result.ocr_retry)}" if result.ocr_retry else "") + ")"]
    for p in result.phrases:
        lines.append(f"  [{p['conf_class']:<14}] {p['confidence']:.2f}  {p['text']}")
    if result.flags:
        lines.append(f"Flags: {result.count('RED')} RED, {result.count('AMBER')} AMBER")
        for i, f in enumerate(result.flags, 1):
            lines.append(f"  {i}. {f['severity']:<5} Annex I point {f['annex_point']:<3} "
                         f"{f['rule_id']}  '{f['matched']}'  in '{f['phrase']}'")
            if f.get("context_note"):
                lines.append(f"       context: {f['context_note']}")
    elif result.state == NOTHING_FLAGGED:
        lines.append(f"Nothing flagged by our {result.rule_count} rules. This is not a "
                     "compliance certificate.")
    return "\n".join(lines)
