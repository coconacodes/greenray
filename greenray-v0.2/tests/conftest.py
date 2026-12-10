"""Shared pytest fixtures. Qt runs offscreen when there is no display."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

MOCKS = ROOT / "mocks"


@pytest.fixture(scope="session")
def ocr():
    from greenray.ocr import RapidOCRWrapper
    w = RapidOCRWrapper()
    assert w.ready, w.error
    return w


@pytest.fixture(scope="session")
def engine():
    from greenray.rule_engine import RuleEngine
    return RuleEngine()


@pytest.fixture(scope="session")
def pipeline(ocr, engine):
    from greenray.pipeline import Pipeline
    return Pipeline(ocr=ocr, engine=engine)


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Logs and reports go to a temp folder in every test."""
    from greenray import config
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "NET_LOG", tmp_path / "logs" / "net.log")
    monkeypatch.setattr(config, "APP_LOG", tmp_path / "logs" / "greenray.log")
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path / "reports")
    yield


def mock_path(name: str) -> Path:
    p = MOCKS / name
    assert p.is_file(), f"missing mock {p}; run python tools/make_mock.py"
    return p


def load(name: str):
    from greenray.app import load_image
    return load_image(mock_path(name))
