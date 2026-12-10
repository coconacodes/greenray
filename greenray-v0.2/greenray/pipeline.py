"""The GreenRay pipeline: image(s) -> OCR -> phrases -> rules -> context -> verdict.

Verdict states (never a compliance verdict):
  FLAGGED          at least one rule matched a phrase read at confidence >= 0.55
  UNREADABLE       no text; or every phrase below 0.55; or nothing matched and
                   no phrase reached 0.75 (GreenRay will not say "nothing
                   flagged" about text it could not read confidently)
  NOTHING_FLAGGED  no rule matched and at least one phrase reached 0.75
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

import numpy as np

from . import config
from .ocr import LOW_CONFIDENCE, READABLE, UNREADABLE, PhraseBuilder, classify_confidence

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
        if hasattr(self.ocr, "read_with_glare_retry"):
            items = self.ocr.read_with_glare_retry(frames)
        else:
            items = self.ocr.read(frames[0]) if len(frames) == 1 else self.ocr.read_three(frames)
        raw = list(self.ocr.last_raw)
        t1 = time.perf_counter()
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
        elif any(p["conf_class"] == READABLE for p in phrases):
            state = NOTHING_FLAGGED
        else:
            state, reason = STATE_UNREADABLE, "low_confidence"
        if state == STATE_UNREADABLE:
            flags = []  # no verdict on a pack we could not read

        return ScanResult(
            state=state, flags=flags, phrases=phrases, raw=raw, image=frames[0],
            seconds={"ocr": t1 - t0, "rules": t2 - t1, "total": t2 - t0},
            unreadable_reason=reason, image_sha256=image_sha256(frames[0]),
            rulebook_version=getattr(self.engine, "version", ""),
            rule_count=len(getattr(self.engine, "rules", [])), frames_used=len(frames),
            ocr_retry=list(getattr(self.ocr, "retry_used", [])))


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
