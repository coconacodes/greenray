"""Overlay, side panel and state tests (Modules 4, 5, 11), with pytest-qt."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QLabel, QPushButton

from greenray import config
from greenray.app import make_main_window
from tests.conftest import load


@pytest.fixture
def window(qtbot, pipeline):
    w = make_main_window(pipeline, camera=None)
    qtbot.addWidget(w)
    w.resize(1600, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def _visible_labels(widget):
    return [lab for lab in widget.findChildren(QLabel) if lab.isVisibleTo(widget) and lab.text()]


# ---------------------------------------------------------------- Module 4
def test_overlay_loads_mock_01(window):
    window.scan_image(load("mock_01_water.png"))
    assert window.stack.currentWidget() is window.result_page
    items = window.overlay.box_items()
    assert [(i["severity"], i["letter"]) for i in items] == [("RED", "R")]


def test_overlay_shows_side_panel(window, qtbot):
    window.scan_image(load("mock_04_coffee.png"))
    flags = window.result.flags
    target = window.overlay.box_items()[2]          # click the third box
    qtbot.mouseClick(window.overlay, Qt.LeftButton, pos=target["rect"].center().toPoint())
    f = flags[2]
    assert window.overlay.selected == 2
    assert window.panel.reason.text() == f["reason"]
    assert window.panel.fix.text() == f["fix"]
    assert f["quote"] in window.panel.quote.text()
    assert f"Annex I point {f['annex_point']}" in window.panel.point.text()
    assert window.panel.badge.text().strip().endswith(config.SEVERITY_BADGE[f["severity"]])


def test_overlay_source_link_copied_not_opened(window, qtbot):
    from PySide6.QtGui import QGuiApplication
    window.scan_image(load("mock_01_water.png"))
    qtbot.mouseClick(window.panel.source_btn, Qt.LeftButton)
    assert QGuiApplication.clipboard().text() == window.result.flags[0]["quote_url"]
    assert "Not opened" in window.panel.copied.text()


def test_overlay_footer_present(window):
    window.scan_image(load("mock_01_water.png"))
    assert window.footer.isVisible()
    assert "Not legal advice" in window.footer.disclaimer.text()
    assert window.footer.disclaimer.font().pointSize() == config.FOOTER_PT


def test_overlay_font_size(window):
    window.scan_image(load("mock_04_coffee.png"))
    sizes = {"body": [], "number": [], "title": []}
    for w in window.findChildren(QLabel) + window.findChildren(QPushButton):
        role = w.property("role")
        if role in sizes:
            sizes[role].append(w.font().pointSize())
    assert min(sizes["body"]) >= config.BODY_PT == 28
    assert min(sizes["number"]) >= config.NUMBER_PT == 60
    assert window.panel.red_num.font().pointSize() == 60


def test_overlay_colorblind_letters(window):
    window.scan_image(load("mock_03_soap.png"))
    items = window.overlay.box_items()
    assert len(items) == len(window.result.flags) >= 4
    for it in items:
        assert it["letter"] == {"RED": "R", "AMBER": "A", "UNREADABLE": "?"}[it["severity"]]
        assert it["text"].startswith(it["letter"])


def test_overlay_letter_tabs_do_not_cover_boxes(window):
    window.scan_image(load("mock_03_soap.png"))
    items = window.overlay.box_items()
    for a in items:
        for b in items:
            if a is not b:
                assert not a["tab"].intersects(b["rect"]), (a["text"], b["text"])


def test_overlay_escape_closes(window, qtbot):
    window.scan_image(load("mock_01_water.png"))
    qtbot.keyClick(window, Qt.Key_Escape)
    assert not window.isVisible()


def test_overlay_keyboard_navigation(window, qtbot):
    window.scan_image(load("mock_04_coffee.png"))
    qtbot.keyClick(window, Qt.Key_3)
    assert window.overlay.selected == 2
    qtbot.keyClick(window, Qt.Key_1)
    assert window.overlay.selected == 0
    assert window.panel.position.text() == f"Flag 1 of {len(window.result.flags)}"
    qtbot.keyClick(window, Qt.Key_9)                  # no 9th flag: selection unchanged
    assert window.overlay.selected == 0


def test_overlay_f11_toggles_fullscreen(window, qtbot):
    qtbot.keyClick(window, Qt.Key_F11)
    assert window.isFullScreen()
    qtbot.keyClick(window, Qt.Key_F11)
    assert not window.isFullScreen()


def test_ui_never_says_compliant(window):
    for name in ("mock_04_coffee.png", "clean_01_greentea.png", "unreadable_blur.png"):
        window.scan_image(load(name))
        text = " ".join(lab.text().lower() for lab in window.findChildren(QLabel))
        for word in config.FORBIDDEN_VERDICT_WORDS:
            assert word not in text, (name, word)


# ---------------------------------------------------------------- Module 5
def test_unreadable_state(window):
    window.scan_image(load("unreadable_blur.png"))
    assert window.result.state == "UNREADABLE"
    assert window.stack.currentWidget() is window.unreadable
    assert window.unreadable.message.text().startswith("Unreadable.")
    assert window.result.flags == []                       # no verdict shown
    assert not window.result_page.isVisible()
    buttons = [b.text() for b in window.unreadable.findChildren(QPushButton)]
    assert "Try again (Space)" in buttons and "Load photo (L)" in buttons


def test_unreadable_shows_raw_text(window):
    window.scan_image(load("unreadable_blur.png"))
    raw = window.result.raw
    assert raw and all(r["confidence"] < 0.55 for r in raw)
    shown = window.unreadable.items.text()
    for r in raw:
        assert r["text"] in shown and f"{r['confidence']:.2f}" in shown


def test_nothing_flagged_state(window):
    window.scan_image(load("clean_01_greentea.png"))
    assert window.result.state == "NOTHING_FLAGGED"
    assert window.stack.currentWidget() is window.nothing
    msg = window.nothing.message.text()
    assert msg.startswith("Nothing flagged by our 31 rules.")
    assert "This is not a compliance certificate." in msg
    assert "may carry claims our rules do not yet cover" in msg


def test_nothing_flagged_shows_phrases(window):
    window.scan_image(load("clean_01_greentea.png"))
    shown = window.nothing.items.text()
    for p in window.result.phrases:
        assert p["text"] in shown
    assert "Jasmine Green Tea" in shown


def test_nothing_flagged_see_limits(window, qtbot):
    window.scan_image(load("clean_01_greentea.png"))
    see = [b for b in window.nothing.findChildren(QPushButton) if b.text() == "See limits"][0]
    qtbot.mouseClick(see, Qt.LeftButton)
    assert window.stack.currentWidget() is window.limits
    assert "Checking whether a claim is true" in window.limits.items.text()
    qtbot.keyClick(window, Qt.Key_Space)                  # back to the result
    assert window.stack.currentWidget() is window.nothing


def test_low_confidence_only_is_unreadable_not_nothing_flagged(pipeline):
    """Text read only between 0.55 and 0.75 never earns 'nothing flagged'."""
    import numpy as np

    class FakeOCR:
        last_raw = []

        def read(self, _img):
            self.last_raw = [{"text": "Fresh Milk", "box": [[0, 0], [200, 0], [200, 40], [0, 40]],
                              "confidence": 0.62}]
            return self.last_raw

    from greenray.pipeline import Pipeline
    p = Pipeline(ocr=FakeOCR(), engine=pipeline.engine)
    r = p.scan(np.zeros((100, 300, 3), np.uint8))
    assert r.state == "UNREADABLE" and r.unreadable_reason == "low_confidence"


def test_space_from_result_returns_to_preview(window, qtbot):
    window.scan_image(load("mock_01_water.png"))
    qtbot.keyClick(window, Qt.Key_Space)
    assert window.stack.currentWidget() is window.preview


# ---------------------------------------------------------------- Module 11 (S key report)
@pytest.fixture
def no_browser(monkeypatch):
    """S opens the report in the default browser; tests record the URL instead."""
    from PySide6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url) or True))
    return opened


def test_report_saves(window, qtbot, no_browser):
    window.scan_image(load("mock_01_water.png"))
    before = set(config.REPORTS_DIR.glob("*.html")) if config.REPORTS_DIR.exists() else set()
    qtbot.keyClick(window, Qt.Key_S)
    new = set(config.REPORTS_DIR.glob("*.html")) - before
    assert len(new) == 1
    assert no_browser and no_browser[0].isLocalFile()


def test_report_contains_hash(window, qtbot, no_browser):
    import re
    window.scan_image(load("mock_04_coffee.png"))
    qtbot.keyClick(window, Qt.Key_S)
    html = window.last_report.read_text(encoding="utf-8")
    assert re.search(r"\b[0-9a-f]{64}\b", html)
    assert window.result.image_sha256 in html
    assert "version 1.1" in html


def test_report_no_network(window, qtbot, no_browser):
    from greenray import network_guard
    network_guard.install(config.NET_LOG)
    try:
        window.scan_image(load("mock_04_coffee.png"))
        qtbot.keyClick(window, Qt.Key_S)
        assert window.last_report.is_file()
        assert not config.NET_LOG.exists() or config.NET_LOG.read_text(encoding="utf-8") == ""
        assert network_guard.blocked_count() == 0
    finally:
        network_guard.uninstall()


# ---------------------------------------------------------------- brutal-test regressions
class _FixedOCR:
    """read() returns fixed phrases (text, confidence), one per line."""

    def __init__(self, lines):
        self.lines = lines
        self.last_raw = []

    def read(self, _img):
        self.last_raw = [{"text": t, "confidence": c, "voted": True,
                          "box": [[0, 50 * i], [300, 50 * i], [300, 50 * i + 40], [0, 50 * i + 40]]}
                         for i, (t, c) in enumerate(self.lines)]
        return [dict(r) for r in self.last_raw]


def _scan_fixed(pipeline, lines, shape=(400, 600, 3)):
    import numpy as np
    from greenray.pipeline import Pipeline
    return Pipeline(ocr=_FixedOCR(lines), engine=pipeline.engine).scan(np.full(shape, 255, np.uint8))


def test_unclear_line_blocks_nothing_flagged(pipeline):
    """Brand read clearly but the claim line unclear: no 'nothing flagged'."""
    r = _scan_fixed(pipeline, [("GRANOLA", 0.99), ("Mde wth sstnbl frmng", 0.62)])
    assert r.state == "UNREADABLE" and r.unreadable_reason == "partly_unreadable"


def test_specks_do_not_block_or_earn_nothing_flagged(pipeline):
    r = _scan_fixed(pipeline, [("Jasmine rice", 0.97), ("e", 0.40), ("5 V", 0.60)])
    assert r.state == "NOTHING_FLAGGED"
    r = _scan_fixed(pipeline, [("A", 0.99), ("E", 0.23)])
    assert r.state == "UNREADABLE" and r.unreadable_reason == "no_text"


def test_tiny_image_is_unreadable_without_ocr(pipeline):
    import numpy as np
    from greenray.pipeline import Pipeline

    class NoOCR:
        last_raw = []

        def read(self, _img):
            raise AssertionError("OCR must not run on a 1x1 image")
    r = Pipeline(ocr=NoOCR(), engine=pipeline.engine).scan(np.zeros((1, 1, 3), np.uint8))
    assert r.state == "UNREADABLE" and r.unreadable_reason == "image_too_small"


def test_mirrored_camera_image_is_read_unmirrored(pipeline):
    """A webcam that mirrors its image: the text reads as confident nonsense unless un-mirrored."""
    img = load("mock_01_water.png")
    r = pipeline.scan(img[:, ::-1].copy())
    assert r.state == "FLAGGED" and "mirrored image" in r.ocr_retry
    assert any(f["rule_id"] == "r4a_001" for f in r.flags)
    assert (r.image == img).all()                     # shown and hashed un-mirrored


def test_normal_pack_never_takes_mirrored_reading(pipeline):
    for name in ("mock_01_water.png", "clean_02_rice.png", "unreadable_blur.png"):
        assert "mirrored image" not in pipeline.scan(load(name)).ocr_retry, name


def test_bad_photo_file_shows_message_not_crash(window, tmp_path):
    from greenray.app import LOAD_FAILED, load_image
    empty = tmp_path / "empty.jpg"
    empty.write_bytes(b"")
    junk = tmp_path / "junk.png"
    junk.write_text("not an image")
    for p in (empty, junk, tmp_path / "missing.png"):
        with pytest.raises(FileNotFoundError):
            load_image(p)
        assert window.scan_path(str(p)) is None
        assert window.note.isVisible() and window.note.text() == LOAD_FAILED


def test_cli_bad_image_exits_cleanly(tmp_path):
    import subprocess
    import sys
    from tests.conftest import ROOT
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"\xff\xd8\xff\xe0garbage")
    out = subprocess.run([sys.executable, "-m", "greenray.app", "--image", str(bad), "--headless"],
                         cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert out.returncode == 2 and "Traceback" not in out.stderr
    assert "Could not open that file as an image" in out.stdout
