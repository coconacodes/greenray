"""OCR layer: RapidOCR (PP-OCRv4 det + rec, ONNX Runtime, CPU) plus phrase building.

The OCR model is the only neural part of GreenRay. It turns pixels into text
boxes with a confidence score. It makes no legal judgement: the rule engine
does that, deterministically, from rulebook/rules.yaml.

Output format of RapidOCRWrapper.read():
    [{"text": str, "box": [[x, y] * 4], "confidence": float}, ...]
Output format of PhraseBuilder.merge():
    [{"text": str, "norm": str, "box": [x1, y1, x2, y2], "frame_box": [x1, y1, x2, y2],
      "confidence": float, "min_confidence": float, "voted": bool, "parts": int}, ...]
    (reading order). "box" is in image pixels (for drawing); "frame_box" is the
    same phrase measured along the text lines, which differs from "box" only
    when the page is tilted by TILT_MIN_DEG or more.

Page orientation: RapidOCR's direction classifier turns each line the right way
up before reading it. RapidOCRWrapper.read() also records how the whole page is
turned (last_turn: 0, 90, 180 or 270 degrees clockwise to make it upright), so
the pipeline can read the page again upright, with lines in reading order.
"""
from __future__ import annotations

import logging
import math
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
        self.last_turn = 0
        self._det_boxes = None
        self._cls_res = None
        model_kwargs = _model_kwargs(models_dir)
        self.model_source = "models_cache" if model_kwargs else "rapidocr package"
        try:
            from rapidocr_onnxruntime import RapidOCR
            # text_score=0 keeps low-confidence strings: GreenRay needs them to
            # show the UNREADABLE state honestly instead of an empty screen.
            self.engine = RapidOCR(text_score=config.OCR_KEEP_SCORE, print_verbose=False,
                                   **model_kwargs)
            self.ready = True
            self._hook_orientation()
        except Exception as exc:  # pragma: no cover - reported to the user
            self.error = f"{type(exc).__name__}: {exc}"
            log.error("RapidOCR failed to load: %s", self.error)

    def _hook_orientation(self) -> None:
        """Record the text boxes and the direction classifier's labels of each read.

        RapidOCR uses them internally and returns neither; page_turn() needs both.
        Without these attributes (another RapidOCR version) last_turn stays 0.
        """
        eng = self.engine
        det, cls = getattr(eng, "auto_text_det", None), getattr(eng, "text_cls", None)
        if not callable(det) or not callable(cls):
            return

        def det_hook(img, _det=det):
            boxes, elapse = _det(img)
            self._det_boxes = boxes
            return boxes, elapse

        def cls_hook(imgs, _cls=cls):
            out = _cls(imgs)
            self._cls_res = out[1]
            return out

        eng.auto_text_det = det_hook
        eng.text_cls = cls_hook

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
        self._det_boxes = self._cls_res = None
        result, _elapse = self.engine(img)
        self.last_turn = page_turn(self._det_boxes, self._cls_res)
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
        reads = [self.read(frames[0])]
        turn = self.last_turn             # the sharpest frame decides the page turn
        reads += [self.read(f) for f in frames[1:]]
        width = float(frames[0].shape[1])
        out = vote(reads, width)
        self.last_raw = reads[0]
        self.last_turn = turn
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
    turn = getattr(ocr, "last_turn", 0)   # crops read below must not change the page turn
    ocr.retry_used = []
    if items and merged_confidence(items) < config.GLARE_RETRY_BELOW:
        # Retry 1: 1.5x upscale of the sharpest frame, with the speed downscale off,
        # but never wider than GLARE_RETRY_MAX_WIDTH (a 12 MP photo would take minutes).
        w0 = frames[0].shape[1]
        scale = min(1.5, config.GLARE_RETRY_MAX_WIDTH / float(w0))
        up = cv2.resize(frames[0], None, fx=scale, fy=scale,
                        interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA)
        saved, ocr.resize_width = ocr.resize_width, 0
        try:
            retry = ocr.read(up)
        finally:
            ocr.resize_width = saved
        for r in retry:
            r["box"] = [[x / scale, y / scale] for x, y in r["box"]]
            r["voted"] = len(frames) == 1   # one frame's reading never passes the 3-frame vote
        if merged_confidence(retry) > merged_confidence(items):
            items = retry
            ocr.retry_used.append("upscale x1.5" if scale == 1.5 else f"re-read at {up.shape[1]} px")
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
        # a re-read must complete the cut-off text, not swap in a shorter neighbour word
        need = len(normalize(it["text"].replace("\u2026", "").replace("...", "")))
        for variant, how in ((crop, "wider crop"), (crop[:, ::-1].copy(), "mirrored crop")):
            for cand in ocr.read(variant):
                if any(e in cand["text"] for e in ELLIPSIS) or len(normalize(cand["text"])) < need:
                    continue
                if cand["confidence"] > best["confidence"]:
                    best = {**it, "text": cand["text"], "confidence": cand["confidence"]}
                    ocr.retry_used.append(how)
        items[k] = best
    ocr.last_raw = raw if not ocr.retry_used else items
    if hasattr(ocr, "last_turn"):
        ocr.last_turn = turn
    return items


# ----------------------------------------------------------------------
# Page orientation
# ----------------------------------------------------------------------
def page_turn(boxes, cls_res) -> int:
    """Clockwise turn (0, 90, 180 or 270 degrees) that makes the page upright.

    RapidOCR turns a tall text box 90 degrees counter-clockwise before reading it,
    and its direction classifier then says "180" for any crop that is upside
    down. So each line votes: wide and not flipped -> 0, wide and flipped ->
    180, tall and not flipped -> 270, tall and flipped -> 90. Votes are weighted
    by line length. The page is turned only when one non-zero turn has at
    least TURN_MIN_SHARE of the weight and at least two lines.
    """
    if boxes is None or cls_res is None or len(boxes) != len(cls_res):
        return 0
    weight = {0: 0.0, 90: 0.0, 180: 0.0, 270: 0.0}
    lines = dict.fromkeys(weight, 0)
    for box, res in zip(boxes, cls_res):
        try:
            p = np.asarray(box, dtype=float).reshape(4, 2)
            label, score = str(res[0]), float(res[1])
        except (TypeError, ValueError, IndexError):
            continue
        w = max(np.linalg.norm(p[0] - p[1]), np.linalg.norm(p[2] - p[3]))
        h = max(np.linalg.norm(p[0] - p[3]), np.linalg.norm(p[1] - p[2]))
        flipped = "180" in label and score > config.CLS_FLIP_SCORE
        if h >= 1.5 * max(w, 1.0):
            turn = 90 if flipped else 270
        else:
            turn = 180 if flipped else 0
        weight[turn] += max(w, h)
        lines[turn] += 1
    total = sum(weight.values())
    best = max(weight, key=weight.get)
    if best and total and weight[best] >= config.TURN_MIN_SHARE * total and lines[best] >= 2:
        return best
    return 0


def turn_frames(frames: Sequence[np.ndarray], turn: int) -> list[np.ndarray]:
    """The frames turned clockwise by turn (90, 180 or 270 degrees)."""
    import cv2
    code = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
            270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(turn)
    return list(frames) if code is None else [cv2.rotate(f, code) for f in frames]


def _points(box) -> list[tuple[float, float]] | None:
    """The four corner points of an OCR box, or None for an [x1, y1, x2, y2] rect."""
    if len(box) == 4 and isinstance(box[0], (list, tuple, np.ndarray)):
        return [(float(p[0]), float(p[1])) for p in box]
    return None


def _corners(rect: Sequence[float]) -> list[tuple[float, float]]:
    x1, y1, x2, y2 = rect
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def _text_angle(boxes: Sequence) -> float:
    """Tilt of the text lines in radians (0 when below TILT_MIN_DEG).

    Weighted median of the top-edge angle of clearly horizontal lines (at least
    twice as long as tall), weighted by length; steeper than 45 degrees is ignored.
    """
    angles: list[float] = []
    weights: list[float] = []
    for box in boxes:
        pts = _points(box)
        if pts is None:
            continue
        (x0, y0), (x1, y1), _, (x3, y3) = pts
        w, h = math.hypot(x1 - x0, y1 - y0), math.hypot(x3 - x0, y3 - y0)
        if w < 2 * h or w < 1:
            continue
        a = math.atan2(y1 - y0, x1 - x0)
        if a > math.pi / 2:
            a -= math.pi
        elif a <= -math.pi / 2:
            a += math.pi
        if abs(a) > math.pi / 4:
            continue
        angles.append(a)
        weights.append(w)
    if not angles:
        return 0.0
    half, acc, med = sum(weights) / 2, 0.0, 0.0
    for k in sorted(range(len(angles)), key=angles.__getitem__):
        acc += weights[k]
        if acc >= half:
            med = angles[k]
            break
    return med if abs(math.degrees(med)) >= config.TILT_MIN_DEG else 0.0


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
# A percentage the OCR read with a letter for a digit: "10o%", "l00%".
_PERCENT = re.compile(r"(?<![^\W\d_])(?<!\d)([0-9oil]{1,3})(?=\s?%)")
_DIGIT_LOOKALIKES = str.maketrans({"o": "0", "i": "1", "l": "1"})


def _fix_percent(m: re.Match) -> str:
    s = m.group(1)
    return s.translate(_DIGIT_LOOKALIKES) if any(c.isdigit() for c in s) else s


def normalize(text: str) -> str:
    """Lowercase, hyphens to spaces, strip punctuation (keeps %), collapse spaces.

    "Eco-Friendly," -> "eco friendly";  "100% Sustainable!" -> "100% sustainable"
    A percentage holding a digit has letter look-alikes fixed: "10o%" -> "100%".
    """
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = _PERCENT.sub(_fix_percent, t)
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
        results = [r for r in ocr_results if (r.get("text") or "").strip()]
        # On a tilted page, lines are grouped and ordered along the text angle;
        # "rect" is then measured in that frame, "img_rect" stays in image pixels.
        theta = _text_angle([r["box"] for r in results])
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        items = []
        for r in results:
            img_rect = to_rect(r["box"])
            rect = img_rect
            if theta:
                pts = _points(r["box"]) or _corners(img_rect)
                rect = to_rect([[x * cos_t + y * sin_t, -x * sin_t + y * cos_t] for x, y in pts])
            items.append({"text": r["text"].strip(), "rect": rect, "img_rect": img_rect,
                          "confidence": float(r["confidence"]),
                          "voted": bool(r.get("voted", True)),
                          "h": max(1.0, rect[3] - rect[1])})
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

        phrases.sort(key=lambda p: (round(((p["frame_box"][1] + p["frame_box"][3]) / 2) / 8),
                                    p["frame_box"][0]))
        return phrases

    @staticmethod
    def _join(group: list[dict]) -> dict:
        text = " ".join(g["text"] for g in group)
        weights = [max(1, len(g["text"])) for g in group]
        conf = sum(g["confidence"] * w for g, w in zip(group, weights)) / sum(weights)
        box = [min(g["img_rect"][0] for g in group), min(g["img_rect"][1] for g in group),
               max(g["img_rect"][2] for g in group), max(g["img_rect"][3] for g in group)]
        frame_box = [min(g["rect"][0] for g in group), min(g["rect"][1] for g in group),
                     max(g["rect"][2] for g in group), max(g["rect"][3] for g in group)]
        return {"text": text, "norm": normalize(text), "box": box, "frame_box": frame_box,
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
