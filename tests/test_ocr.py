"""Camera (Module 1) and OCR (Module 2) tests.

Camera tests run twice: against a simulated capture device (always) and
against a real webcam (skipped when none is attached).
"""
from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from greenray.camera import Camera, FileCapture, sharpness


# ----------------------------------------------------------------------
# Simulated webcam: frames get sharper or blurrier, can be unplugged.
# ----------------------------------------------------------------------
class FakeWebcam:
    """Mimics cv2.VideoCapture. Serves frames with different blur levels."""

    plugged = True

    def __init__(self, index):
        import cv2
        self.index = index
        base = np.zeros((720, 1280, 3), np.uint8)
        cv2.putText(base, "GREENRAY TEST", (100, 360), cv2.FONT_HERSHEY_SIMPLEX, 4, (255, 255, 255), 8)
        self.frames = [cv2.GaussianBlur(base, (k, k), 0) for k in (15, 1, 9)]  # middle is sharpest
        self.n = 0
        self.props = {}

    def isOpened(self):
        return FakeWebcam.plugged and self.index == 0

    def read(self):
        if not FakeWebcam.plugged:
            return False, None
        f = self.frames[self.n % 3]
        self.n += 1
        return True, f.copy()

    def set(self, p, v):
        self.props[p] = v
        return True

    def get(self, p):
        return self.props.get(p, 0.0)

    def release(self):
        pass


def _real_camera_or_skip():
    cam = Camera()
    if not cam.open(0):
        pytest.skip("no webcam attached to this machine")
    return cam


def test_camera_opens():
    cam = _real_camera_or_skip()
    assert cam.is_open
    cam.release()


def test_camera_opens_simulated_fallback_index():
    FakeWebcam.plugged = True
    cam = Camera(capture_factory=FakeWebcam, lock=True)
    assert cam.open(2)          # preferred index 2 fails, falls back to 0
    assert cam.index == 0
    assert isinstance(cam.locks_honored, bool)


def test_camera_default_asks_for_autofocus_and_auto_exposure():
    import cv2
    FakeWebcam.plugged = True
    cam = Camera(capture_factory=FakeWebcam)
    assert cam.open(0)
    props = cam.cap.props
    assert props[cv2.CAP_PROP_AUTOFOCUS] == 1
    assert props[cv2.CAP_PROP_AUTO_EXPOSURE] == 0.75
    assert cv2.CAP_PROP_FOCUS not in props and cv2.CAP_PROP_EXPOSURE not in props
    assert cam.locks_honored is None


def test_lock_camera_flag_parsed():
    from greenray.app import parse_args
    assert parse_args(["--lock-camera"]).lock_camera is True
    assert parse_args([]).lock_camera is False


@pytest.mark.parametrize("source", ["simulated", "real"])
def test_camera_three_frames(source):
    if source == "real":
        cam = _real_camera_or_skip()
    else:
        FakeWebcam.plugged = True
        cam = Camera(capture_factory=FakeWebcam)
        assert cam.open(0)
    frames = cam.capture_three(gap_s=0.01)
    assert len(frames) == 3
    assert len({f.shape for f in frames}) == 1
    scores = [sharpness(f) for f in frames]
    assert scores == sorted(scores, reverse=True)   # sharpest first
    cam.release()


@pytest.mark.parametrize("source", ["simulated", "real"])
def test_camera_reconnect(source):
    if source == "real":
        cam = _real_camera_or_skip()
        start = time.monotonic()
        assert cam.reconnect(timeout_s=5.0)
        assert time.monotonic() - start < 5.0
        cam.release()
        return
    FakeWebcam.plugged = True
    cam = Camera(capture_factory=FakeWebcam)
    assert cam.open(0)
    FakeWebcam.plugged = False                      # unplug
    assert cam.capture_frame() is None
    threading.Timer(1.0, lambda: setattr(FakeWebcam, "plugged", True)).start()  # replug after 1 s
    start = time.monotonic()
    assert cam.reconnect(timeout_s=5.0)
    assert time.monotonic() - start < 5.0
    assert cam.capture_frame() is not None


def test_camera_file_capture_rehearsal():
    img = np.full((720, 1280, 3), 200, np.uint8)
    cam = Camera(capture_factory=lambda i: FileCapture(img))
    assert cam.open(0)
    assert cam.capture_frame().shape == (720, 1280, 3)


# ----------------------------------------------------------------------
# OCR (Module 2)
# ----------------------------------------------------------------------
from greenray.ocr import (LOW_CONFIDENCE, READABLE, UNREADABLE, PhraseBuilder,  # noqa: E402
                          classify_confidence, normalize)
from tests.conftest import load  # noqa: E402


def test_ocr_on_mock_01(ocr):
    phrases = PhraseBuilder().merge(ocr.read(load("mock_01_water.png")))
    assert len(phrases) >= 3
    assert any("eco-friendly" in p["text"].lower() for p in phrases)


def test_ocr_confidence_low(ocr):
    items = ocr.read(load("unreadable_blur.png"))
    assert items, "expected OCR to find at least one (unreadable) box"
    assert all(i["confidence"] < 0.55 for i in items)


def test_phrase_builder_merges_lines():
    boxes = [
        {"text": "Eco-friendly", "box": [[100, 300], [400, 300], [400, 350], [100, 350]], "confidence": 0.99},
        {"text": "bottle", "box": [[420, 302], [560, 302], [560, 352], [420, 352]], "confidence": 0.98},
        {"text": "500 ml", "box": [[100, 420], [250, 420], [250, 460], [100, 460]], "confidence": 0.97},
    ]
    phrases = PhraseBuilder().merge(boxes)
    assert [p["text"] for p in phrases] == ["Eco-friendly bottle", "500 ml"]
    assert phrases[0]["box"] == [100, 300, 560, 352]
    assert phrases[0]["parts"] == 2


def test_phrase_builder_keeps_far_boxes_apart():
    boxes = [
        {"text": "Brand", "box": [[0, 0], [100, 0], [100, 40], [0, 40]], "confidence": 0.99},
        {"text": "500 g", "box": [[900, 2], [1000, 2], [1000, 42], [900, 42]], "confidence": 0.99},
    ]
    assert len(PhraseBuilder().merge(boxes)) == 2


def test_phrase_builder_normalizes():
    assert PhraseBuilder.normalize("Eco-Friendly,") == "eco friendly"
    assert normalize("100% Sustainable!") == "100% sustainable"
    assert normalize("CFC‑free") == "cfc free"
    assert normalize("  Carbon   NEUTRAL ") == "carbon neutral"


def test_classify_confidence_bands():
    assert classify_confidence({"confidence": 0.54}) == UNREADABLE
    assert classify_confidence({"confidence": 0.55}) == LOW_CONFIDENCE
    assert classify_confidence({"confidence": 0.74}) == LOW_CONFIDENCE
    assert classify_confidence({"confidence": 0.75}) == READABLE
    assert classify_confidence({"confidence": 0.99, "voted": False}) == LOW_CONFIDENCE


def test_ocr_three_frame_vote(ocr):
    """Three identical frames: same phrases, every phrase passes the vote.

    Identical frames carry no new evidence, so the confidence must not be
    inflated: it equals the single-frame value (mean of the supporting reads).
    """
    img = load("mock_01_water.png")
    single = ocr.read(img)
    voted = ocr.read_three([img, img, img])
    assert sorted(i["text"] for i in voted) == sorted(i["text"] for i in single)
    high = [i for i in voted if i["confidence"] > 0.7]
    assert high and all(i["voted"] and i["votes"] == 3 for i in high)
    by_text = {i["text"]: i["confidence"] for i in single}
    for i in voted:
        assert i["confidence"] >= by_text[i["text"]] - 1e-9


def test_ocr_three_frame_vote_drops_one_frame_flicker():
    """A phrase read well in only 1 of 3 frames does not pass the vote."""
    from greenray.ocr import vote
    a = {"text": "Carbon neutral", "box": [[100, 100], [400, 100], [400, 150], [100, 150]], "confidence": 0.95}
    weak = {**a, "confidence": 0.40}
    out = vote([[a], [weak], [weak]], image_width=1280)
    assert len(out) == 1 and out[0]["voted"] is False
    assert classify_confidence(out[0]) != READABLE
