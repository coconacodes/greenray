"""Module 11: self-contained offline HTML report."""
from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys

import pytest
from PySide6.QtCore import Qt

from greenray import config, network_guard
from greenray.compare import compare
from greenray.report import annotate, file_sha256, render, save_report
from tests.conftest import ROOT, load

EXTERNAL = re.compile(r"""(src|href)\s*=\s*["']?(https?:|//)|<link\b|<script\b|@import|url\(|<iframe|<object""",
                      re.I)


def test_report_saves(pipeline):
    r = pipeline.scan(load("mock_04_coffee.png"))
    path = save_report(r)
    assert path.parent == config.REPORTS_DIR
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.html", path.name)
    html = path.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert r.image_sha256 in html                          # frozen-frame hash
    assert file_sha256(config.RULES_PATH) in html          # rulebook hash
    assert file_sha256(config.QUOTES_PATH) in html
    assert "version 1.0 · 31 rules" in html
    assert config.FOOTER_TEXT in html
    assert "data:image/png;base64," in html
    for f in r.flags:
        assert f["rule_id"] in html
        assert f"Annex I point {f['annex_point']}" in html


def test_report_flag_details_escaped(pipeline):
    r = pipeline.scan(load("mock_03_soap.png"))
    html = render(r)
    from markupsafe import escape        # the escaper Jinja2 uses
    for f in r.flags:
        assert str(escape(f["fix"])) in html
        assert str(escape(f["quote"])) in html
        assert f["quote_url"] in html


def test_report_self_contained(pipeline):
    for name in ("mock_04_coffee.png", "clean_01_greentea.png", "unreadable_blur.png"):
        html = render(pipeline.scan(load(name)))
        assert not EXTERNAL.search(html), EXTERNAL.search(html).group(0)
        assert "<a " not in html                            # URLs are text, not links


def test_report_no_forbidden_words(pipeline):
    for name in ("mock_01_water.png", "mock_05_shirt.png", "clean_02_rice.png", "unreadable_blur.png"):
        low = render(pipeline.scan(load(name))).lower()
        for w in config.FORBIDDEN_VERDICT_WORDS + ("certified",):
            assert w not in low, (name, w)


def test_report_unreadable_and_nothing_flagged(pipeline):
    html = render(pipeline.scan(load("unreadable_blur.png")))
    assert "Pack: unreadable" in html and "gives no result" in html
    assert "RESTRICTED" not in html
    html = render(pipeline.scan(load("clean_01_greentea.png")))
    assert "Nothing flagged by our 31 rules. This is not a compliance certificate." in html


def test_report_comparison(pipeline):
    a, b = pipeline.scan(load("mock_01_water.png")), pipeline.scan(load("mock_02_snack.png"))
    c = compare(a, b)
    html = render([a, b], c)
    assert "Pack A: flagged wording" in html and "Pack B: flagged wording" in html
    assert c.summary in html
    assert a.image_sha256 in html and b.image_sha256 in html


def test_report_same_second_does_not_overwrite(pipeline):
    r = pipeline.scan(load("mock_01_water.png"))
    now = dt.datetime(2026, 12, 10, 9, 0, 0)
    p1, p2 = save_report(r, now=now), save_report(r, now=now)
    assert p1 != p2 and p1.exists() and p2.exists()
    assert p2.name == "2026-12-10_09-00-00_2.html"


def test_annotate_draws_boxes(pipeline):
    r = pipeline.scan(load("mock_01_water.png"))
    out = annotate(r.image, r.flags, [])
    assert out.shape == r.image.shape
    assert (out != r.image).any()
    assert (r.image == load("mock_01_water.png")).all()     # original untouched


def test_report_makes_no_network_calls(pipeline):
    network_guard.install(config.NET_LOG)
    try:
        save_report(pipeline.scan(load("mock_04_coffee.png")))
        assert network_guard.blocked_count() == 0
        assert not config.NET_LOG.exists() or config.NET_LOG.read_text() == ""
    finally:
        network_guard.uninstall()


def test_cli_headless_report(tmp_path):
    env = {**__import__("os").environ, "GREENRAY_REPORTS": str(tmp_path / "r"),
           "GREENRAY_LOGS": str(tmp_path / "l")}
    out = subprocess.run([sys.executable, "-m", "greenray.app", "--image",
                          str(ROOT / "mocks/mock_01_water.png"), "--headless", "--report"],
                         cwd=ROOT, capture_output=True, text=True, timeout=120, env=env)
    assert out.returncode == 0, out.stderr
    assert "Report saved:" in out.stdout
    assert len(list((tmp_path / "r").glob("*.html"))) == 1
    assert not (tmp_path / "l" / "net.log").exists()


# ---------------------------------------------------------------- app S key
@pytest.fixture
def window(qtbot, pipeline, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from greenray.app import make_main_window
    opened: list = []
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url) or True))
    w = make_main_window(pipeline, camera=None)
    w.opened = opened
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_s_key_saves_and_opens_local_file(window, qtbot):
    window.scan_image(load("mock_04_coffee.png"))
    qtbot.keyClick(window, Qt.Key_S)
    path = window.last_report
    assert path is not None and path.exists() and path.parent == config.REPORTS_DIR
    assert len(window.opened) == 1
    url = window.opened[0]
    assert url.isLocalFile() and url.scheme() == "file"
    assert url.toLocalFile().endswith(path.name)
    assert window.note.isVisible() and "Report saved" in window.note.text()


def test_s_key_on_comparison(window, qtbot):
    window.start_compare()
    window.scan_image(load("mock_01_water.png"))
    window.scan_image(load("mock_03_soap.png"))
    qtbot.keyClick(window, Qt.Key_S)
    html = window.last_report.read_text(encoding="utf-8")
    assert "Comparison (wording only)" in html and "Pack B" in html


def test_s_key_with_nothing_scanned(window, qtbot):
    qtbot.keyClick(window, Qt.Key_S)
    assert window.last_report is None and window.opened == []
    assert "Nothing to save" in window.note.text()
