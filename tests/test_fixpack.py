"""Pack the Fix (P key): the folder for a supplier or a lawyer."""
from __future__ import annotations

import subprocess
import sys

import pytest
from PySide6.QtCore import Qt

from greenray import config
from greenray.fixpack import CLOSING, FILES, letter_words, make_fixpack, supplier_request, verify
from tests.conftest import ROOT, load
from tests.test_report import EXTERNAL


def test_fixpack_files_and_sums(pipeline, tmp_path):
    r = pipeline.scan(load("mock_03_soap.png"))
    folder = make_fixpack(r, out_dir=tmp_path)
    assert folder.name.startswith("fix_")
    assert sorted(p.name for p in folder.iterdir()) == sorted([*FILES, "SHA256SUMS.txt"])
    assert verify(folder) == []
    assert (folder / "rewrite_preview.pdf").read_bytes().startswith(b"%PDF-")
    assert not EXTERNAL.search((folder / "cards.html").read_text(encoding="utf-8"))
    (folder / "supplier_request.txt").write_text("changed", encoding="utf-8")
    assert verify(folder) == ["supplier_request.txt"]          # tampering shows


def test_fixpack_same_second_does_not_overwrite(pipeline, tmp_path):
    import datetime as dt
    r = pipeline.scan(load("mock_01_water.png"))
    now = dt.datetime(2026, 12, 17, 9, 0, 0)
    a = make_fixpack(r, out_dir=tmp_path, now=now)
    b = make_fixpack(r, out_dir=tmp_path, now=now)
    assert a != b and a.is_dir() and b.is_dir()


def test_supplier_letter_shape(pipeline):
    r = pipeline.scan(load("mock_04_coffee.png"))
    text = supplier_request(r)
    assert text.startswith("Dear [supplier name],") and "Best regards,\n[your name]" in text
    assert text.rstrip().endswith(CLOSING)
    assert letter_words(text) <= 150
    rw = next(x for x in r.rewrites if x.blanks)
    for b, _t in rw.evidence:
        assert f"- Line {rw.number}, {b}:" in text
    assert "We will also delete 2 other claims" in text


def test_supplier_letter_stays_short_with_many_lines(pipeline):
    text = supplier_request(pipeline.check_text("\n".join(
        ["Eco-friendly pouch", "Sustainable formula", "Planet friendly box", "Green product",
         "Climate friendly", "Go green", "Earth friendly bag", "Nature friendly jar",
         "Environmentally friendly tube", "Green choice", "Eco-conscious brand", "Biodegradable film"])))
    assert letter_words(text) <= 150 and "more lines: see cards.html" in text


def test_remove_only_letter_asks_for_nothing(pipeline):
    text = supplier_request(pipeline.scan(load("mock_02_snack.png")))
    assert "no document is needed from you" in text and "- Line" not in text


def test_nothing_flagged_has_no_fixpack(pipeline, tmp_path):
    with pytest.raises(ValueError):
        make_fixpack(pipeline.scan(load("clean_01_greentea.png")), out_dir=tmp_path)


@pytest.fixture
def window(qtbot, pipeline, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from greenray.app import make_main_window
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url) or True))
    w = make_main_window(pipeline, camera=None)
    w.opened = opened
    qtbot.addWidget(w)
    w.resize(1600, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_p_key_writes_and_opens_local_folder(window, qtbot):
    window.scan_image(load("mock_01_water.png"))
    qtbot.keyClick(window, Qt.Key_P)
    folder = window.last_fixpack
    assert folder.parent == config.REPORTS_DIR and verify(folder) == []
    assert window.opened and window.opened[0].isLocalFile()
    assert "nothing was sent" in window.note.text()


def test_p_key_without_flags_says_why(window, qtbot):
    qtbot.keyClick(window, Qt.Key_P)
    assert window.last_fixpack is None and "scan a pack with flags first" in window.note.text()


def test_cli_text_fixpack(tmp_path):
    env = {**__import__("os").environ, "GREENRAY_REPORTS": str(tmp_path), "GREENRAY_LOGS": str(tmp_path)}
    out = subprocess.run([sys.executable, "-m", "greenray.app", "--text", "Eco-friendly pouch",
                          "--headless", "--fixpack"], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "Typed text, not a pack photo." in out.stdout and "Fix pack saved:" in out.stdout
    assert len(list(tmp_path.glob("fix_*"))) == 1
