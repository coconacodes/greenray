"""Module 9: glare retry, two-half capture, tilt hint."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import Qt

from greenray import config
from greenray.camera import Camera, FileCapture, stack_halves
from greenray.ocr import _read_glare_retry, merged_confidence
from tests.conftest import load


# ---------------------------------------------------------------- stacking
def test_stack_halves_shape():
    top = np.zeros((720, 1280, 3), np.uint8)
    bottom = np.full((720, 1280, 3), 255, np.uint8)
    out = stack_halves(top, bottom)
    assert out.shape == (1440, 1280, 3)
    assert out[:720].max() == 0 and out[720:].min() == 255


def test_stack_halves_rescales_other_widths():
    out = stack_halves(np.zeros((480, 640, 3), np.uint8), np.zeros((720, 1280, 3), np.uint8))
    assert out.shape == (960 + 720, 1280, 3)


def test_capture_two_half_prompts_and_stacks():
    img = np.full((720, 1280, 3), 200, np.uint8)
    cam = Camera(capture_factory=lambda _i: FileCapture(img))
    assert cam.open(0)
    prompts: list[str] = []
    out = cam.capture_two_half(prompts.append)
    assert out.shape == (1440, 1280, 3)
    assert len(prompts) == 2 and "Top half" in prompts[0] and "Bottom half" in prompts[1]


def test_capture_two_half_camera_lost():
    cam = Camera(capture_factory=lambda _i: FileCapture(np.zeros((720, 1280, 3), np.uint8)))
    assert cam.open(0)
    out = cam.capture_two_half(lambda _p: cam.release())   # unplugged while waiting
    assert out is None


# ---------------------------------------------------------------- glare retry (fake OCR)
class FakeOCR:
    """read() returns a fixed confidence per image width (upscaled images are wider)."""

    def __init__(self, conf_small: float, conf_big: float, text: str = "Carbon neutral"):
        self.conf_small, self.conf_big, self.text = conf_small, conf_big, text
        self.resize_width = 960
        self.last_raw: list[dict] = []
        self.retry_used: list[str] = []
        self.calls: list[tuple[int, int]] = []

    def read(self, image):
        h, w = image.shape[:2]
        self.calls.append((w, self.resize_width))
        conf = self.conf_big if w > 1000 else self.conf_small
        scale = w / 800
        items = [{"text": self.text, "confidence": conf,
                  "box": [[100 * scale, 100 * scale], [300 * scale, 100 * scale],
                          [300 * scale, 130 * scale], [100 * scale, 130 * scale]]}]
        self.last_raw = items
        return items

    def read_three(self, frames):
        return self.read(frames[0])


FRAME = np.zeros((600, 800, 3), np.uint8)


def test_glare_retry_triggers_below_threshold_and_keeps_better():
    ocr = FakeOCR(conf_small=0.50, conf_big=0.80)
    items = _read_glare_retry(ocr, [FRAME])
    assert ocr.retry_used == ["upscale x1.5"]
    assert items[0]["confidence"] == pytest.approx(0.80)
    # boxes are mapped back to the original frame
    assert items[0]["box"][0] == pytest.approx([100.0, 100.0])
    # the retry read the upscaled frame with the speed downscale off, then restored it
    assert ocr.calls[1] == (1200, 0)
    assert ocr.resize_width == 960


def test_glare_retry_discarded_when_not_better():
    ocr = FakeOCR(conf_small=0.50, conf_big=0.40)
    items = _read_glare_retry(ocr, [FRAME])
    assert ocr.retry_used == []
    assert items[0]["confidence"] == pytest.approx(0.50)


def test_glare_retry_not_triggered_when_readable():
    ocr = FakeOCR(conf_small=config.GLARE_RETRY_BELOW + 0.05, conf_big=0.99)
    _read_glare_retry(ocr, [FRAME])
    assert ocr.retry_used == [] and len(ocr.calls) == 1


def test_glare_retry_single_frame_retry_not_voted_with_three_frames():
    ocr = FakeOCR(conf_small=0.50, conf_big=0.90)
    items = _read_glare_retry(ocr, [FRAME, FRAME, FRAME])
    assert ocr.retry_used == ["upscale x1.5"]
    assert items[0]["voted"] is False     # one frame's re-read cannot pass the 3-frame vote


def test_glare_retry_ellipsis_wider_crop():
    class Cut(FakeOCR):
        def read(self, image):
            items = super().read(image)
            if image.shape[1] < 400:                       # a crop
                items[0]["text"], items[0]["confidence"] = "Carbon neutral coffee", 0.93
            else:
                items[0]["text"] = "Carbon neutral cof…"
            return items
    ocr = Cut(conf_small=0.80, conf_big=0.80)
    items = _read_glare_retry(ocr, [np.zeros((600, 800, 3), np.uint8)])
    assert items[0]["text"] == "Carbon neutral coffee"
    assert "wider crop" in ocr.retry_used


def test_merged_confidence_length_weighted():
    assert merged_confidence([]) == 0.0
    assert merged_confidence([{"text": "ab", "confidence": 1.0},
                              {"text": "abcdef", "confidence": 0.0}]) == pytest.approx(0.25)


# ---------------------------------------------------------------- real OCR on mocks
def test_mock_01_no_retry_needed(pipeline):
    r = pipeline.scan(load("mock_01_water.png"))
    assert r.ocr_retry == []
    assert not r.show_tilt_hint


def test_blurred_pack_still_unreadable_after_retry(pipeline):
    r = pipeline.scan(load("unreadable_blur.png"))
    assert r.state == "UNREADABLE"
    assert r.flags == []
    assert r.show_tilt_hint


def test_stacked_halves_scan_as_one_pack(pipeline):
    top, bottom = load("mock_01_water.png"), load("mock_02_snack.png")
    r = pipeline.scan(stack_halves(top, bottom))
    matched = {f["rule_id"] for f in r.flags}
    assert "r4a_001" in matched and "r4c_001" in matched      # a flag from each half


# ---------------------------------------------------------------- app: hint + H key
@pytest.fixture
def cam_window(qtbot, pipeline):
    from greenray.app import make_main_window
    img = load("mock_01_water.png")
    cam = Camera(capture_factory=lambda _i: FileCapture(img))
    assert cam.open(0)
    w = make_main_window(pipeline, camera=cam)
    w.timer.stop()                      # no live preview ticks in tests
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_tilt_hint_shown_on_unreadable_and_hidden_on_clean_read(cam_window):
    cam_window.scan_image(load("unreadable_blur.png"))
    assert cam_window.hint.isVisible()
    assert cam_window.hint.text() == config.TILT_HINT
    assert cam_window.hint.font().pointSize() >= config.BODY_PT
    cam_window.scan_image(load("mock_01_water.png"))
    assert not cam_window.hint.isVisible()


def test_h_key_two_half_flow(cam_window, qtbot):
    qtbot.keyClick(cam_window, Qt.Key_H)
    assert cam_window.half_mode == "top"
    assert cam_window.preview.status == config.HALF_TOP_PROMPT
    qtbot.keyClick(cam_window, Qt.Key_Space)
    assert cam_window.half_mode == "bottom"
    assert cam_window.preview.status == config.HALF_BOTTOM_PROMPT
    qtbot.keyClick(cam_window, Qt.Key_Space)
    assert cam_window.half_mode is None
    assert cam_window.result.image.shape == (1440, 1280, 3)
    assert cam_window.result.frames_used == 3
    assert cam_window.stack.currentWidget() is cam_window.result_page


def test_h_key_escape_cancels_not_closes(cam_window, qtbot):
    qtbot.keyClick(cam_window, Qt.Key_H)
    qtbot.keyClick(cam_window, Qt.Key_Escape)
    assert cam_window.half_mode is None
    assert cam_window.isVisible()


def test_h_key_without_webcam(qtbot, pipeline):
    from greenray.app import make_main_window
    w = make_main_window(pipeline, camera=None)
    qtbot.addWidget(w)
    w.show()
    qtbot.keyClick(w, Qt.Key_H)
    assert w.half_mode is None
    assert w.preview.status == config.HALF_NEEDS_CAMERA


# ---------------------------------------------------------------- brutal-test regressions
def test_glare_retry_never_reads_wider_than_cap():
    """A 12 MP photo used to be re-read at 6000 px (minutes); now at most 1920 px."""
    class Photo(FakeOCR):          # the full photo reads poorly, the re-read better
        def read(self, image):
            items = super().read(image)
            items[0]["confidence"] = 0.50 if image.shape[1] == 4032 else 0.80
            return items
    ocr = Photo(conf_small=0.50, conf_big=0.80)
    big = np.zeros((3024, 4032, 3), np.uint8)
    items = _read_glare_retry(ocr, [big])
    assert len(ocr.calls) == 2 and ocr.calls[1][0] <= config.GLARE_RETRY_MAX_WIDTH
    assert ocr.retry_used == [f"re-read at {config.GLARE_RETRY_MAX_WIDTH} px"]
    # boxes are mapped back to the photo's own coordinates
    assert items[0]["box"][0] == pytest.approx([100 * 4032 / 800, 100 * 4032 / 800], rel=1e-3)


def test_glare_retry_ellipsis_ignores_shorter_neighbour_word():
    class Cut(FakeOCR):
        def read(self, image):
            items = super().read(image)
            if image.shape[1] < 400:                       # the crop reads a short neighbour word
                items[0]["text"], items[0]["confidence"] = "Net", 0.99
            else:
                items[0]["text"] = "Carbon neutral cof…"
            return items
    ocr = Cut(conf_small=0.80, conf_big=0.80)
    items = _read_glare_retry(ocr, [np.zeros((600, 800, 3), np.uint8)])
    assert items[0]["text"] == "Carbon neutral cof…"
