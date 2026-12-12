"""GreenRay entry point.

    python -m greenray.app                       webcam (index 0, falls back to 1, 2)
    python -m greenray.app --camera 1            prefer webcam 1
    python -m greenray.app --image pack.png      scan a photo
    python -m greenray.app --image p.png --headless      console only, no window
    python -m greenray.app --image p.png --screenshot out.png   render the result and exit
    python -m greenray.app --camera-file p.png   rehearse: serve a photo as if it were a webcam
    python -m greenray.app --compare a.png b.png [--headless]   compare the wording on two packs
    python -m greenray.app --image p.png --headless --report    also save reports/<time>.html

Keys: SPACE scan / new scan, 1-9 jump to flag N, L load photo, H two-half
capture (tall packs), C compare two packs, S save an offline HTML report,
F11 full screen, ESC cancel / exit
comparison / close.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import numpy as np

from . import config
from .camera import Camera, FileCapture, stack_halves

log = logging.getLogger("greenray")


def setup_logging() -> None:
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(config.APP_LOG, encoding="utf-8")])


PHOTO_TYPES = "Images (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)"
LOAD_FAILED = ("Could not open that file as an image. GreenRay reads PNG, JPG, BMP, WEBP and "
               "TIFF; export iPhone HEIC photos as JPG first.")


def load_image(path: str | Path) -> np.ndarray:
    """Read a photo (any path, including non-ASCII). FileNotFoundError if it is not an image."""
    import cv2
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise FileNotFoundError(f"cannot read image: {path} ({exc.strerror or exc})") from exc
    img = None
    if data.size:
        try:
            img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        except cv2.error:
            img = None
    if img is None:
        raise FileNotFoundError(f"cannot read image: {path}")
    return img


def build_pipeline():
    from .pipeline import Pipeline
    from .rule_engine import RuleEngine
    engine = RuleEngine()
    for rid, why in engine.skipped:
        print(f"WARNING: rule {rid} not loaded: {why}")
    return Pipeline(engine=engine)


_PIPELINE = None


def run_pipeline(frames: list[np.ndarray]):
    """Console path (--headless): scan and print."""
    global _PIPELINE
    from .pipeline import format_console
    if _PIPELINE is None:
        _PIPELINE = build_pipeline()
    print(f"captured {len(frames)} frames")
    result = _PIPELINE.scan(frames)
    print(format_console(result))
    return result


# ---------------------------------------------------------------------------
def make_main_window(pipeline, camera: Camera | None = None, camera_index: int = 0):
    """Create the Qt main window (imported lazily so --headless needs no Qt)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QMainWindow, QStackedWidget,
                                   QVBoxLayout, QWidget)

    from .compare import compare
    from .overlay import (CompareView, FlagOverlay, Footer, LimitsView, NothingFlaggedView,
                          PreviewView, SidePanel, UnreadableView, hint_bar, note_bar)
    from .pipeline import FLAGGED, NOTHING_FLAGGED, format_console

    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("GreenRay — greenwash X-ray (prototype, not legal advice)")
            self.pipeline = pipeline
            self.camera = camera
            self.camera_index = camera_index
            self.result = None
            self._last_reconnect = 0.0
            self.half_mode: str | None = None    # None, "top" or "bottom" (H key)
            self.half_top: list = []
            self.compare_mode = False            # C key
            self.compare_results: list = []
            self.comparison = None

            central = QWidget()
            v = QVBoxLayout(central)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            self.stack = QStackedWidget()
            self.footer = Footer()
            self.hint = hint_bar(config.TILT_HINT)
            self.hint.hide()
            self.note = note_bar()
            self.note.hide()
            self.last_report = None
            v.addWidget(self.stack, 1)
            v.addWidget(self.hint)
            v.addWidget(self.note)
            v.addWidget(self.footer)
            self.setCentralWidget(central)

            self.preview = PreviewView()
            self.overlay = FlagOverlay()
            self.panel = SidePanel()
            self.result_page = QWidget()
            h = QHBoxLayout(self.result_page)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(0)
            h.addWidget(self.overlay, round(100 * (1 - config.SIDE_PANEL_SHARE)))
            h.addWidget(self.panel, round(100 * config.SIDE_PANEL_SHARE))
            self.unreadable = UnreadableView()
            self.nothing = NothingFlaggedView()
            self.limits = LimitsView()
            self.compare_view = CompareView()
            for page in (self.preview, self.result_page, self.unreadable, self.nothing, self.limits,
                         self.compare_view):
                self.stack.addWidget(page)

            self.overlay.flagClicked.connect(self.select_flag)
            self.unreadable.tryAgain.connect(self.new_scan)
            self.unreadable.loadPhoto.connect(self.load_photo_dialog)
            self.nothing.newScan.connect(self.new_scan)
            self.nothing.showLimits.connect(lambda: self.stack.setCurrentWidget(self.limits))
            self.limits.back.connect(self._back_from_limits)
            self.compare_view.exit.connect(self.exit_compare)

            self.timer = QTimer(self)
            self.timer.timeout.connect(self._tick)
            if self.camera is not None:
                self.timer.start(int(1000 / config.PREVIEW_FPS))
            else:
                self.preview.set_status("No webcam. Press L to load a photo.")
            from . import network_guard
            self.footer.set_network_status(*network_guard.footer_status())
            self.resize(1600, 900)

        # -------------------------------------------------------------- camera
        def _tick(self):
            if self.stack.currentWidget() is not self.preview or self.camera is None:
                return
            frame = self.camera.capture_frame()
            if frame is not None:
                self.preview.set_image(frame)
                return
            self.preview.set_status("Camera lost — reconnecting...")
            now = time.monotonic()
            if now - self._last_reconnect > 1.0:  # try at most once a second, briefly
                self._last_reconnect = now
                if self.camera.open(self.camera.index if self.camera.index is not None
                                    else self.camera_index):
                    self.preview.set_status("Camera back. SPACE scan  ·  L load photo")

        def new_scan(self):
            self.result = None
            self.half_mode, self.half_top = None, []
            self.hint.hide()
            self.note.hide()
            self.stack.setCurrentWidget(self.preview)
            if self.camera is None or not self.camera.is_open:
                self.preview.set_status("No webcam. Press L to load a photo.")
            else:
                self.preview.set_status("Hold the pack in the box. SPACE scan  ·  L load photo")

        def scan_camera(self):
            if self.camera is None or not self.camera.is_open:
                self.preview.set_status("No webcam. Press L to load a photo.")
                return
            self.preview.set_status("Hold still — reading...")
            self.repaint()
            frames = self.camera.capture_three()
            if not frames:
                self.preview.set_status("Camera lost — reconnecting...")
                return
            self.scan_frames(frames)

        # -------------------------------------------------------------- two-half (H)
        def start_two_half(self):
            self.result = None
            self.hint.hide()
            self.stack.setCurrentWidget(self.preview)
            if self.camera is None or not self.camera.is_open:
                self.half_mode, self.half_top = None, []
                self.preview.set_status(config.HALF_NEEDS_CAMERA)
                return
            self.half_mode, self.half_top = "top", []
            self.preview.set_status(config.HALF_TOP_PROMPT)

        def cancel_two_half(self):
            self.half_mode, self.half_top = None, []
            self.new_scan()

        def two_half_step(self):
            """SPACE during two-half capture: freeze the top half, then the bottom half."""
            self.preview.set_status("Hold still — capturing...")
            self.repaint()
            frames = self.camera.capture_three() if self.camera is not None else []
            if not frames:
                self.half_mode, self.half_top = None, []
                self.preview.set_status("Camera lost — reconnecting...")
                return None
            if self.half_mode == "top":
                self.half_top = frames
                self.half_mode = "bottom"
                self.preview.set_status(config.HALF_BOTTOM_PROMPT)
                return None
            # bottom: pair sharpest-with-sharpest so the three-frame vote still runs
            stacked = [stack_halves(t, b) for t, b in zip(self.half_top, frames)]
            self.half_mode, self.half_top = None, []
            return self.scan_frames(stacked)

        # -------------------------------------------------------------- comparison (C)
        def start_compare(self):
            self.half_mode, self.half_top = None, []
            self.compare_mode = True
            self.comparison = None
            self.compare_results = [self.result] if self.result is not None else []
            self.hint.hide()
            self.stack.setCurrentWidget(self.preview)
            if self.compare_results:
                self.preview.set_status("Comparison: this result is Pack A. Now Pack B: "
                                        "SPACE scan  ·  L load photo  ·  ESC exit")
            else:
                self.preview.set_status("Comparison: show Pack A. SPACE scan  ·  L load photo  ·  ESC exit")

        def _compare_add(self, result):
            self.compare_results.append(result)
            if len(self.compare_results) < 2:
                self.stack.setCurrentWidget(self.preview)
                from .compare import summarize
                self.preview.set_status(f"{summarize(result, 'Pack A').headline()} Now Pack B: "
                                        "SPACE scan  ·  L load photo  ·  ESC exit")
                return
            self.show_comparison(compare(*self.compare_results[:2]))

        def show_comparison(self, comparison):
            self.comparison = comparison
            self.compare_mode = True
            print(comparison.console(), flush=True)
            self.compare_view.set_comparison(comparison)
            self.hint.setVisible(any(not p.readable for p in comparison.packs))
            self.note.hide()
            self.stack.setCurrentWidget(self.compare_view)

        def exit_compare(self):
            self.compare_mode, self.compare_results, self.comparison = False, [], None
            self.new_scan()

        # -------------------------------------------------------------- scanning
        def scan_image(self, image: np.ndarray):
            return self.scan_frames([image])

        def scan_frames(self, frames):
            from . import network_guard
            result = self.pipeline.scan(frames)
            print(format_console(result), flush=True)
            print(network_guard.summary_line(), flush=True)
            self.footer.set_network_status(*network_guard.footer_status())
            if self.compare_mode:
                self._compare_add(result)
            else:
                self.show_result(result)
            return result

        def show_result(self, result):
            self.result = result
            self.hint.setVisible(result.show_tilt_hint)
            self.note.hide()
            if result.state == FLAGGED:
                self.overlay.set_content(result.image, result.flags, result.unreadable_phrases)
                self.panel.set_counts(result.count("RED"), result.count("AMBER"))
                self.stack.setCurrentWidget(self.result_page)
                self.select_flag(0)
            elif result.state == NOTHING_FLAGGED:
                self.nothing.set_result(result)
                self.stack.setCurrentWidget(self.nothing)
            else:
                self.unreadable.set_result(result)
                self.stack.setCurrentWidget(self.unreadable)

        # -------------------------------------------------------------- report (S)
        def save_report(self):
            """Save the result (or the comparison) as an offline HTML file and open it."""
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            from .report import save_report
            page = self.stack.currentWidget()
            if page is self.compare_view and self.comparison is not None:
                c = self.comparison
                path = save_report([c.a.result, c.b.result], c)
            elif self.result is not None and page in (self.result_page, self.unreadable, self.nothing):
                path = save_report(self.result)
            else:
                self.note.setText("Nothing to save yet: scan a pack first.")
                self.note.show()
                return None
            self.last_report = path
            print(f"Report saved: {path}", flush=True)
            self.note.setText(f"Report saved: reports/{path.name}. Opened as a local file; "
                              "it loads nothing from the internet.")
            self.note.show()
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
            return path

        def select_flag(self, index: int):
            if not self.result or not (0 <= index < len(self.result.flags)):
                return
            self.overlay.select(index)
            self.panel.set_flag(self.result.flags[index], index, len(self.result.flags))

        def load_photo_dialog(self):
            path, _ = QFileDialog.getOpenFileName(self, "Load a pack photo", str(config.MOCKS_DIR),
                                                  PHOTO_TYPES)
            if path:
                self.scan_path(path)

        def scan_path(self, path):
            """Scan a photo file; a file that is not an image gets a message, not a crash."""
            try:
                image = load_image(path)
            except FileNotFoundError:
                log.warning("cannot read image %s", path)
                self.note.setText(LOAD_FAILED)
                self.note.show()
                return None
            return self.scan_image(image)

        def _back_from_limits(self):
            if self.result is not None:
                self.show_result(self.result)
            else:
                self.new_scan()

        def toggle_fullscreen(self):
            self.showNormal() if self.isFullScreen() else self.showFullScreen()

        # -------------------------------------------------------------- keys
        def keyPressEvent(self, ev):
            key, page = ev.key(), self.stack.currentWidget()
            if key == Qt.Key_Escape:
                if self.half_mode is not None:
                    self.cancel_two_half()
                elif self.compare_mode or page is self.compare_view:
                    self.exit_compare()
                else:
                    self.close()
            elif key == Qt.Key_F11:
                self.toggle_fullscreen()
            elif key == Qt.Key_Space:
                if page is self.preview and self.half_mode is not None:
                    self.two_half_step()
                elif page is self.preview:
                    self.scan_camera()
                elif page is self.limits:
                    self._back_from_limits()
                elif page is self.compare_view:
                    self.exit_compare()
                else:
                    self.new_scan()
            elif key == Qt.Key_L:
                self.half_mode, self.half_top = None, []
                self.load_photo_dialog()
            elif key == Qt.Key_H:
                self.start_two_half()
            elif key == Qt.Key_C:
                self.start_compare()
            elif key == Qt.Key_S:
                self.save_report()
            elif Qt.Key_1 <= key <= Qt.Key_9 and page is self.result_page:
                self.select_flag(key - Qt.Key_1)
            else:
                super().keyPressEvent(ev)

        def closeEvent(self, ev):
            self.timer.stop()
            if self.camera is not None:
                self.camera.release()
            super().closeEvent(ev)

    return MainWindow()


# ---------------------------------------------------------------------------
def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="greenray", description="GreenRay greenwash X-ray (prototype)")
    ap.add_argument("--image", help="scan this photo instead of the webcam")
    ap.add_argument("--camera", type=int, default=0, help="preferred webcam index (0-2)")
    ap.add_argument("--camera-file", help="rehearsal: serve this photo as if it were a webcam")
    ap.add_argument("--headless", action="store_true", help="no window: print the result and exit")
    ap.add_argument("--screenshot", help="render the window to this PNG after the scan, then exit")
    ap.add_argument("--fullscreen", action="store_true", help="start full screen")
    ap.add_argument("--compare", nargs=2, metavar=("PACK_A", "PACK_B"),
                    help="compare the flagged wording on two photos")
    ap.add_argument("--report", action="store_true",
                    help="with --headless: save an offline HTML report to reports/")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging()
    from . import network_guard
    network_guard.install()      # before any model or Qt code runs
    for p in [args.image, args.camera_file, *(args.compare or [])]:
        if p:
            try:
                load_image(p)
            except FileNotFoundError as exc:
                print(f"{exc}. {LOAD_FAILED}")
                return 2
    if args.headless:
        if args.compare:
            from .compare import compare
            a = run_pipeline([load_image(args.compare[0])])
            b = run_pipeline([load_image(args.compare[1])])
            c = compare(a, b)
            print(c.console())
            if args.report:
                from .report import save_report
                print(f"Report saved: {save_report([a, b], c)}")
            print(network_guard.summary_line())
            return 0
        if not args.image:
            print("--headless needs --image PATH or --compare A B")
            return 2
        result = run_pipeline([load_image(args.image)])
        if args.report:
            from .report import save_report
            print(f"Report saved: {save_report(result)}")
        print(network_guard.summary_line())
        return 0

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    pipeline = build_pipeline()
    camera = None
    if not args.image and not args.compare:
        factory = None
        if args.camera_file:
            img = load_image(args.camera_file)
            factory = lambda _i: FileCapture(img)  # noqa: E731
        camera = Camera(capture_factory=factory)
        if not camera.open(args.camera):
            print("No webcam found on indexes 0-2. Press L in the window to load a photo.")
            camera = None
        elif camera.locks_honored is False:
            print(f"WARNING: webcam ignored some manual locks: {camera.lock_report}")
    window = make_main_window(pipeline, camera, args.camera)
    window.showFullScreen() if args.fullscreen else window.show()
    if args.image:
        window.scan_image(load_image(args.image))
    elif args.compare:
        window.start_compare()
        window.scan_image(load_image(args.compare[0]))
        window.scan_image(load_image(args.compare[1]))
    if args.screenshot:
        def snap():
            window.grab().save(args.screenshot)
            print(f"screenshot saved: {args.screenshot}")
            window.close()
            app.quit()
        QTimer.singleShot(400, snap)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
