"""Webcam capture: open with fallback indexes, lock exposure/white balance/focus,
freeze three frames and return the sharpest first, reconnect after unplug.

On Windows the DirectShow backend (CAP_DSHOW) is used because it honours
manual exposure on most USB webcams and opens faster than MSMF.

A capture_factory can be injected (tests, or --camera-file to rehearse with a
photo): it takes an index and returns an object with the cv2.VideoCapture
methods isOpened(), read(), set(), get(), release().
"""
from __future__ import annotations

import logging
import sys
import time
from typing import Callable

import numpy as np

from . import config

log = logging.getLogger(__name__)

# Read-back tolerance per locked property (drivers round values).
_LOCK_TOLERANCE = {
    "CAP_PROP_AUTO_EXPOSURE": 0.01,
    "CAP_PROP_EXPOSURE": 0.5,
    "CAP_PROP_AUTO_WB": 0.01,
    "CAP_PROP_WB_TEMPERATURE": 150,
    "CAP_PROP_AUTOFOCUS": 0.01,
    "CAP_PROP_FOCUS": 5,
}


def sharpness(frame: np.ndarray) -> float:
    """Variance of the Laplacian: higher means sharper."""
    import cv2
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def stack_halves(top: np.ndarray, bottom: np.ndarray, width: int = config.CAMERA_WIDTH) -> np.ndarray:
    """Two-half capture: scale both halves to the same width and stack them.

    Two 1280x720 frames become one 1280x1440 image, for packs taller than the frame.
    """
    import cv2

    def fit(img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        return img if w == width else cv2.resize(img, (width, round(h * width / w)),
                                                 interpolation=cv2.INTER_AREA)
    return np.vstack([fit(top), fit(bottom)])


def _default_factory(index: int):
    import cv2
    if sys.platform.startswith("win"):
        return cv2.VideoCapture(index, cv2.CAP_DSHOW)
    return cv2.VideoCapture(index)


class Camera:
    """A webcam with a three-frame freeze. Auto focus and exposure by default;
    lock=True requests the manual values in config.CAMERA_LOCKS instead."""

    def __init__(self, width: int = config.CAMERA_WIDTH, height: int = config.CAMERA_HEIGHT,
                 capture_factory: Callable[[int], object] | None = None,
                 lock: bool = config.CAMERA_LOCK_DEFAULT) -> None:
        self.width = width
        self.height = height
        self.lock = bool(lock)
        self.cap = None
        self.index: int | None = None
        self.preferred_index = 0
        self.locks_honored: bool | None = None
        self.lock_report: dict[str, tuple[float, float]] = {}
        self._factory = capture_factory or _default_factory

    # ------------------------------------------------------------------
    @property
    def is_open(self) -> bool:
        return self.cap is not None and bool(self.cap.isOpened())

    def open(self, index: int = 0) -> bool:
        """Open the preferred index, then the others in CAMERA_INDEXES order."""
        import cv2
        self.preferred_index = index
        order = [index] + [i for i in config.CAMERA_INDEXES if i != index]
        for i in order:
            cap = self._factory(i)
            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.release()
                continue
            self.cap, self.index = cap, i
            if self.lock:
                self._apply_locks()
                self.verify_locks()
            else:
                self._apply_auto()
            log.info("camera %d open at %dx%d", i, frame.shape[1], frame.shape[0])
            return True
        self.cap, self.index = None, None
        return False

    def _apply_auto(self) -> None:
        """Hand focus, exposure and white balance back to the webcam."""
        import cv2
        for name, value in config.CAMERA_AUTO.items():
            prop = getattr(cv2, name, None)
            if prop is not None:
                self.cap.set(prop, value)
        self.locks_honored, self.lock_report = None, {}

    def _apply_locks(self) -> None:
        import cv2
        for name, value in config.CAMERA_LOCKS.items():
            prop = getattr(cv2, name, None)
            if prop is not None:
                self.cap.set(prop, value)

    def verify_locks(self) -> bool:
        """Read the locked properties back. Many webcams ignore some of them."""
        import cv2
        self.lock_report = {}
        honored = True
        for name, want in config.CAMERA_LOCKS.items():
            prop = getattr(cv2, name, None)
            if prop is None:
                continue
            got = float(self.cap.get(prop))
            self.lock_report[name] = (float(want), got)
            if abs(got - float(want)) > _LOCK_TOLERANCE[name]:
                honored = False
        if not honored:
            log.warning("camera ignored some manual locks: %s", self.lock_report)
        self.locks_honored = honored
        return honored

    # ------------------------------------------------------------------
    def capture_frame(self) -> np.ndarray | None:
        """One BGR frame, or None when the camera is gone."""
        if not self.is_open:
            return None
        ok, frame = self.cap.read()
        return frame if ok and frame is not None else None

    def capture_three(self, gap_s: float = config.CAMERA_FRAME_GAP_S) -> list[np.ndarray]:
        """Three frames gap_s apart, sorted sharpest first.

        Returns fewer frames if the camera drops out mid-capture.
        """
        frames: list[np.ndarray] = []
        for k in range(3):
            frame = self.capture_frame()
            if frame is None:
                break
            frames.append(frame)
            if k < 2:
                time.sleep(gap_s)
        frames.sort(key=sharpness, reverse=True)
        return frames

    def capture_two_half(self, wait_for_space: Callable[[str], object]) -> np.ndarray | None:
        """Prompt for the top half, then the bottom half; return them stacked.

        wait_for_space(prompt) must block until the user presses SPACE (the CLI
        tools pass input(); the app uses its own non-blocking key state instead).
        """
        wait_for_space("Photograph the top half, then the bottom half. Top half: press SPACE.")
        top = self.capture_three()
        if not top:
            return None
        wait_for_space("Bottom half: press SPACE.")
        bottom = self.capture_three()
        if not bottom:
            return None
        return stack_halves(top[0], bottom[0])

    def reconnect(self, timeout_s: float = config.RECONNECT_TIMEOUT_S) -> bool:
        """Close and reopen (after a USB unplug/replug). True when back in time."""
        index = self.index if self.index is not None else self.preferred_index
        self.release()
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.open(index):
                return True
            time.sleep(0.25)
        return False

    def release(self) -> None:
        if self.cap is not None:
            try:
                self.cap.release()
            finally:
                self.cap = None


class FileCapture:
    """A fake capture device that serves one image, for rehearsal without a webcam.

    Used by `python -m greenray.app --camera-file PATH` and by the tests.
    """

    def __init__(self, image: np.ndarray) -> None:
        self.image = image
        self.opened = True
        self.props: dict[int, float] = {}

    def isOpened(self) -> bool:  # noqa: N802 - mirrors cv2 API
        return self.opened

    def read(self):
        if not self.opened:
            return False, None
        return True, self.image.copy()

    def set(self, prop, value) -> bool:
        self.props[prop] = float(value)
        return True

    def get(self, prop) -> float:
        return self.props.get(prop, 0.0)

    def release(self) -> None:
        self.opened = False
