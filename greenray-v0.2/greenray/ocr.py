"""OCR layer: RapidOCR (PP-OCRv4 det + rec, ONNX Runtime, CPU) plus phrase building.

The OCR model is the only neural part of GreenRay. It turns pixels into text
boxes with a confidence score. It makes no legal judgement: the rule engine
does that, deterministically, from rulebook/rules.yaml.

Output format of RapidOCRWrapper.read():
    [{"text": str, "box": [[x, y] * 4], "confidence": float}, ...]
Output format of PhraseBuilder.merge():
    [{"text": str, "norm": str, "box": [x1, y1, x2, y2], "confidence": float,
      "min_confidence": float, "voted": bool, "parts": int}, ...]   (reading order)
"""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from pathlib import Path
from statistics import mean
from typing import Iterable, Sequence

import numpy as np

from . import config

log = logging.getLogger(__name__)

MODEL_FILES = {
    "det_model_path": "ch_PP-OCRv4_det_infer.onnx",
    "rec_model_path": "ch_PP-OCRv4_rec_infer.onnx",
    "cls_model_path": "ch_ppocr_mobile_v2.0_cls_infer.onnx",
}

READABLE = "READABLE"
LOW_CONFIDENCE = "LOW_CONFIDENCE"
UNREADABLE = "UNREADABLE"


def _model_kwargs(models_dir: Path | None) -> dict:
    """Use the local models cache when all three model files are present.

    setup_models copies the models shipped inside the rapidocr wheel into
    greenray/models_cache/, so the app never needs to download anything.
    """
    folder = Path(models_dir) if models_dir else config.MODELS_CACHE
    paths = {key: folder / name for key, name in MODEL_FILES.items()}
    if all(p.is_file() for p in paths.values()):
        return {key: str(p) for key, p in paths.items()}
    return {}


class RapidOCRWrapper:
    """Loads RapidOCR once and reads text boxes from BGR images.

    Attributes:
        ready: True when the ONNX models loaded.
        error: the load error as text when ready is False.
        model_source: "models_cache" or "rapidocr package".
        last_seconds: wall time of the last read() call.
    """

    def __init__(self, models_dir: Path | None = None,
                 resize_width: int = config.OCR_RESIZE_WIDTH) -> None:
        self.ready = False
        self.error: str | None = None
        self.engine = None
        self.resize_width = resize_width
        self.last_seconds = 0.0
        self.last_raw: list[dict] = []
        self.retry_used: list[str] = []
        model_kwargs = _model_kwargs(models_dir)
        self.model_source = "models_cache" if model_kwargs else "rapidocr package"
        try:
            from rapidocr_onnxruntime import RapidOCR
            # text_score=0 keeps low-confidence strings: GreenRay needs them to
            # show the UNREADABLE state honestly instead of an empty screen.
            self.engine = RapidOCR(text_score=config.OCR_KEEP_SCORE, print_verbose=False,
                                   **model_kwargs)
            self.ready = True
        except Exception as exc:  # pragma: no cover - reported to the user
            self.error = f"{type(exc).__name__}: {exc}"
            log.error("RapidOCR failed to load: %s", self.error)

    # ------------------------------------------------------------------
    def read(self, image_bgr: np.ndarray | None) -> list[dict]:
        """Run detection + recognition on one BGR image.

        Images wider than resize_width are downscaled first for speed; boxes
        are mapped back to the original image coordinates.
        """
        if not self.ready:
            raise RuntimeError(f"OCR engine not ready: {self.error}")
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return []
        import cv2

        start = time.perf_counter()
        img = image_bgr
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        scale = 1.0
        h, w = img.shape[:2]
        if self.resize_width and w > self.resize_width:
            scale = self.resize_width / float(w)
            img = cv2.resize(img, (self.resize_width, int(round(h * scale))),
                             interpolation=cv2.INTER_AREA)
        result, _elapse = self.engine(img)
        items: list[dict] = []
        for box, text, score in result or []:
            text = (text or "").strip()
            if not text:
                continue
            pts = [[float(x) / scale, float(y) / scale] for x, y in box]
            items.append({"text": text, "box": pts, "confidence": float(score)})
        self.last_seconds = time.perf_counter() - start
        self.last_raw = items
        return items

    # ------------------------------------------------------------------
    def read_three(self, frames: Sequence[np.ndarray]) -> list[dict]:
        """OCR up to three frames and keep phrases that agree across frames.

        frames[0] must be the sharpest frame (Camera.capture_three() returns
        it first). A phrase "survives" when it is read with confidence above
        VOTE_MIN_CONF in at least VOTE_MIN_FRAMES frames; its confidence is the
        mean of the supporting reads (agreement between near-identical frames
        is not used to inflate the score).

        Phrases from the sharpest frame that fail the vote are kept with
        voted=False, so the UI can still show them as low confidence instead
        of silently dropping text. classify_confidence() never rates a
        voted=False phrase as READABLE.
        """
        frames = [f for f in frames if f is not None]
        if not frames:
            return []
        reads = [self.read(f) for f in frames]
        width = float(frames[0].shape[1])
        out = vote(reads, width)
        self.last_raw = reads[0]
        return out

    def read_with_glare_retry(self, frames: Sequence[np.ndarray]) -> list[dict]:
        """read() / read_three(), then retries when the text was hard to read.

        If the merged confidence is below GLARE_RETRY_BELOW (0.60), the sharpest
        frame is read again at 1.5x without the speed downscale; the retry is
        kept only if it reads better. Phrases cut off with an ellipsis are
        re-read from a wider crop (and a mirrored one). self.retry_used lists
        what was used, for the console and the report.
        """
        return _read_glare_retry(self, frames)


def merged_confidence(items: Sequence[dict]) -> float:
    """Text-length-weighted mean confidence of a set of OCR results (0 if empty)."""
    weights = [max(1, len(i["text"])) for i in items]
    if not weights:
        return 0.0
    return sum(i["confidence"] * w for i, w in zip(items, weights)) / sum(weights)


ELLIPSIS = ("\u2026", "...")


def _read_glare_retry(ocr: "RapidOCRWrapper", frames: Sequence[np.ndarray]) -> list[dict]:
    """Implementation of RapidOCRWrapper.read_with_glare_retry (kept apart for testing)."""
    import cv2

    frames = [f for f in frames if f is not None]
    if not frames:
        return []
    items = ocr.read(frames[0]) if len(frames) == 1 else ocr.read_three(frames)
    raw = list(ocr.last_raw)
    ocr.retry_used = []
    if items and merged_confidence(items) < config.GLARE_RETRY_BELOW:
        # Retry 1: 1.5x upscale of the sharpest frame, with the speed downscale off.
        up = cv2.resize(frames[0], None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
        saved, ocr.resize_width = ocr.resize_width, 0
        try:
            retry = ocr.read(up)
        finally:
            ocr.resize_width = saved
        for r in retry:
            r["box"] = [[x / 1.5, y / 1.5] for x, y in r["box"]]
            r["voted"] = len(frames) == 1   # one frame's reading never passes the 3-frame vote
        if merged_confidence(retry) > merged_confidence(items):
            items = retry
            ocr.retry_used.append("upscale x1.5")
    # Retry 2: a phrase cut off with an ellipsis is re-read from a wider crop,
    # and from a mirrored crop (helps only when the webcam feed is mirrored).
    for k, it in enumerate(items):
        if not any(e in it["text"] for e in ELLIPSIS):
            continue
        h, w = frames[0].shape[:2]
        x1, y1, x2, y2 = to_rect(it["box"])
        pad = 0.25 * (x2 - x1)
        crop = frames[0][max(0, int(y1) - 4):min(h, int(y2) + 4), max(0, int(x1 - pad)):min(w, int(x2 + pad))]
        if crop.size == 0:
            continue
        best = it
        for variant, how in ((crop, "wider crop"), (crop[:, ::-1].copy(), "mirrored crop")):
            for cand in ocr.read(variant):
                if cand["confidence"] > best["confidence"]:
                    best = {**it, "text": cand["text"], "confidence": cand["confidence"]}
                    ocr.retry_used.append(how)
        items[k] = best
    ocr.last_raw = raw if not ocr.retry_used else items
    return items


def _center(pts: Sequence[Sequence[float]]) -> tuple[float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def vote(reads: Sequence[list[dict]], image_width: float) -> list[dict]:
    """Cluster the same phrase across frames and apply the 2-of-3 vote."""
    from rapidfuzz import fuzz

    max_shift = config.VOTE_MAX_CENTER_SHIFT * image_width
    clusters: list[list[tuple[int, dict]]] = []
    assigned: set[tuple[int, int]] = set()
    for fi, items in enumerate(reads):
        for ii, item in enumerate(items):
            if (fi, ii) in assigned:
                continue
            cluster = [(fi, item)]
            assigned.add((fi, ii))
            cx, cy = _center(item["box"])
            for fj in range(fi + 1, len(reads)):
                best, best_score = None, -1.0
                for jj, other in enumerate(reads[fj]):
                    if (fj, jj) in assigned:
                        continue
                    ox, oy = _center(other["box"])
                    if abs(ox - cx) > max_shift or abs(oy - cy) > max_shift:
                        continue
                    score = fuzz.ratio(item["text"].lower(), other["text"].lower())
                    if score >= config.VOTE_MATCH_RATIO and score > best_score:
                        best, best_score = jj, score
                if best is not None:
                    assigned.add((fj, best))
                    cluster.append((fj, reads[fj][best]))
            clusters.append(cluster)

    out: list[dict] = []
    for cluster in clusters:
        support = [it for _, it in cluster if it["confidence"] > config.VOTE_MIN_CONF]
        rep_frame, rep = cluster[0]
        if len(support) >= config.VOTE_MIN_FRAMES:
            out.append({**rep, "confidence": float(mean(i["confidence"] for i in support)),
                        "voted": True, "votes": len(support), "frames": len(reads)})
        elif rep_frame == 0:
            out.append({**rep, "voted": len(reads) < config.VOTE_MIN_FRAMES,
                        "votes": len(support), "frames": len(reads)})
    return out


# ----------------------------------------------------------------------
# Phrase building
# ----------------------------------------------------------------------
_DASHES = re.compile(r"[\-‐‑‒–—−_/]")
_NON_WORD = re.compile(r"[^\w%\s]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, hyphens to spaces, strip punctuation (keeps %), collapse spaces.

    "Eco-Friendly," -> "eco friendly";  "100% Sustainable!" -> "100% sustainable"
    """
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = _DASHES.sub(" ", t)
    t = _NON_WORD.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def to_rect(box) -> list[float]:
    """Four-point polygon (or rect) -> [x1, y1, x2, y2]."""
    if len(box) == 4 and not isinstance(box[0], (list, tuple, np.ndarray)):
        return [float(v) for v in box]
    xs = [float(p[0]) for p in box]
    ys = [float(p[1]) for p in box]
    return [min(xs), min(ys), max(xs), max(ys)]


class PhraseBuilder:
    """Merges OCR boxes that sit on the same text line into phrases."""

    def __init__(self, same_line_ratio: float = 0.5, max_gap_ratio: float = 1.0,
                 max_height_ratio: float = 1.6) -> None:
        self.same_line_ratio = same_line_ratio
        self.max_gap_ratio = max_gap_ratio
        self.max_height_ratio = max_height_ratio

    @staticmethod
    def normalize(phrase: str) -> str:
        return normalize(phrase)

    def merge(self, ocr_results: Iterable[dict]) -> list[dict]:
        items = []
        for r in ocr_results:
            rect = to_rect(r["box"])
            items.append({"text": r["text"].strip(), "rect": rect,
                          "confidence": float(r["confidence"]),
                          "voted": bool(r.get("voted", True)),
                          "h": max(1.0, rect[3] - rect[1])})
        items = [i for i in items if i["text"]]
        items.sort(key=lambda i: ((i["rect"][1] + i["rect"][3]) / 2, i["rect"][0]))

        # 1) group into lines: similar vertical centre and similar height
        lines: list[list[dict]] = []
        for it in items:
            cy = (it["rect"][1] + it["rect"][3]) / 2
            placed = False
            for line in lines:
                ly = mean((m["rect"][1] + m["rect"][3]) / 2 for m in line)
                lh = mean(m["h"] for m in line)
                tall, short = max(lh, it["h"]), min(lh, it["h"])
                if abs(cy - ly) < self.same_line_ratio * short and tall / short < self.max_height_ratio:
                    line.append(it)
                    placed = True
                    break
            if not placed:
                lines.append([it])

        # 2) within a line, merge neighbours separated by a small gap
        phrases: list[dict] = []
        for line in lines:
            line.sort(key=lambda i: i["rect"][0])
            group = [line[0]]
            for it in line[1:]:
                prev = group[-1]
                gap = it["rect"][0] - prev["rect"][2]
                if gap <= self.max_gap_ratio * max(prev["h"], it["h"]):
                    group.append(it)
                else:
                    phrases.append(self._join(group))
                    group = [it]
            phrases.append(self._join(group))

        phrases.sort(key=lambda p: (round(((p["box"][1] + p["box"][3]) / 2) / 8), p["box"][0]))
        return phrases

    @staticmethod
    def _join(group: list[dict]) -> dict:
        text = " ".join(g["text"] for g in group)
        weights = [max(1, len(g["text"])) for g in group]
        conf = sum(g["confidence"] * w for g, w in zip(group, weights)) / sum(weights)
        box = [min(g["rect"][0] for g in group), min(g["rect"][1] for g in group),
               max(g["rect"][2] for g in group), max(g["rect"][3] for g in group)]
        return {"text": text, "norm": normalize(text), "box": box,
                "confidence": float(conf),
                "min_confidence": float(min(g["confidence"] for g in group)),
                "voted": all(g["voted"] for g in group), "parts": len(group)}


def classify_confidence(phrase: dict) -> str:
    """READABLE / LOW_CONFIDENCE / UNREADABLE from the phrase confidence.

    A phrase that failed the three-frame vote is at best LOW_CONFIDENCE.
    """
    conf = float(phrase.get("confidence", 0.0))
    if conf < config.UNREADABLE_BELOW:
        return UNREADABLE
    if conf < config.READABLE_FROM or not phrase.get("voted", True):
        return LOW_CONFIDENCE
    return READABLE
