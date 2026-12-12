"""Central configuration for GreenRay: paths, thresholds and UI constants.

Every number that changes a verdict lives here, so a reviewer can find and
question it in one place. Changing a threshold to make a gate pass is not
allowed (see docs/DISCLOSURES.md); change it only with a measured reason.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
# PROJECT_ROOT is the folder that holds greenray/, rulebook/, mocks/ ...
# GREENRAY_HOME lets tests and packaged builds point somewhere else.
if getattr(sys, "frozen", False):  # PyInstaller build: data sits next to the exe
    PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(os.environ.get("GREENRAY_HOME", PROJECT_ROOT))

PACKAGE_DIR = Path(__file__).resolve().parent
RULEBOOK_DIR = PROJECT_ROOT / "rulebook"
RULES_PATH = RULEBOOK_DIR / "rules.yaml"
QUOTES_PATH = RULEBOOK_DIR / "quotes.json"
WORDS_PATH = RULEBOOK_DIR / "words.txt"   # known English/Malay words (greenray/words.py)
SOURCES_DIR = RULEBOOK_DIR / "sources"
MOCKS_DIR = PROJECT_ROOT / "mocks"
DOCS_DIR = PROJECT_ROOT / "docs"
RESULTS_PATH = DOCS_DIR / "RESULTS.md"
DISCLOSURES_PATH = DOCS_DIR / "DISCLOSURES.md"
FONTS_DIR = PROJECT_ROOT / "assets" / "fonts"
MODELS_CACHE = PACKAGE_DIR / "models_cache"

# Writable folders. Tests override these with GREENRAY_LOGS / GREENRAY_REPORTS.
# A packaged build writes them next to GreenRay.exe, never inside its bundle.
FROZEN = bool(getattr(sys, "frozen", False))
WRITABLE_ROOT = Path(sys.executable).resolve().parent if FROZEN else PROJECT_ROOT
LOGS_DIR = Path(os.environ.get("GREENRAY_LOGS", WRITABLE_ROOT / "logs"))
REPORTS_DIR = Path(os.environ.get("GREENRAY_REPORTS", WRITABLE_ROOT / "reports"))
NET_LOG = LOGS_DIR / "net.log"
APP_LOG = LOGS_DIR / "greenray.log"

# Official source of Directive (EU) 2024/825 (downloaded by setup, never by the app).
DIRECTIVE_HTML_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202400825"
DIRECTIVE_PDF_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=OJ:L_202400825"
DIRECTIVE_ELI = "http://data.europa.eu/eli/dir/2024/825/oj"

# --------------------------------------------------------------------------
# OCR and verdict thresholds
# --------------------------------------------------------------------------
UNREADABLE_BELOW = 0.55   # phrase confidence below this -> UNREADABLE
READABLE_FROM = 0.75      # phrase confidence at or above this -> READABLE
# Between the two: LOW_CONFIDENCE (shown, marked in the UI).

VOTE_MIN_CONF = 0.70      # three-frame vote: a frame "supports" a phrase above this
VOTE_MIN_FRAMES = 2       # ... and a phrase needs this many supporting frames
VOTE_MATCH_RATIO = 85     # rapidfuzz ratio for "same phrase" across frames
VOTE_MAX_CENTER_SHIFT = 0.08  # max centre shift between frames, as a share of image width

OCR_RESIZE_WIDTH = 960    # downscale wider images before OCR (speed); 0 = off
OCR_KEEP_SCORE = 0.0      # keep every recognised string; GreenRay classifies confidence itself
GLARE_RETRY_BELOW = 0.60  # Module 9: retry with upscale when merged confidence is below this

GLARE_RETRY_MAX_WIDTH = 1920  # the upscale retry never reads wider than this (1.5 x webcam width)
MIRROR_CHECK_BELOW = 0.90 # also read the mirrored frame when merged confidence is below this
MIRROR_MIN_GAIN = 0.05    # ... and keep it only if its merged confidence is this much higher
TURN_MIN_SHARE = 0.60    # turn the page upright when this share of the text (by line length) reads turned
TILT_MIN_DEG = 3.0       # group lines along the text angle when the page is tilted at least this much
CLS_FLIP_SCORE = 0.90    # RapidOCR's own threshold for '180' from its direction classifier
MIN_IMAGE_SIDE = 32       # smaller images cannot hold readable text: UNREADABLE without OCR
PARTIAL_MIN_CHARS = 3     # an unclear phrase of this many letters/digits blocks "nothing flagged"

FUZZY_CUTOFF = 90         # rapidfuzz partial_ratio needed for a fuzzy rule match
FUZZY_MIN_PATTERN_LEN = 6 # shorter patterns (e.g. "eco") only match exactly
FUZZY_TWO_EDITS_FROM = 16 # fuzzy allows 1 changed letter, or 2 for patterns this long
JOIN_MIN_PATTERN_LEN = 6  # a claim glued to a neighbouring word ("sustainablecotton") ...
JOIN_MIN_GLUED = 4        # ... counts only if the glued-on part has this many letters
JOIN_MIN_RUN = 12         # ... and the glued run is this long ("evergreen" is not a glue)
CONTEXT_WINDOW_CHARS = 20 # "specific quantifier nearby" window

EXPECTED_RULE_COUNT = 31
REWRITE_ENABLED = True    # R key, report cards, P key (greenray/rewrite.py, greenray/fixpack.py)
TYPE_DEBOUNCE_MS = 50     # T key: check the typed text this long after the last keystroke
LOADABLE_STATUS = "VERIFIED-EXCERPT"

# --------------------------------------------------------------------------
# Evaluation and benchmark gates (tools/eval_real.py, tools/bench.py)
# --------------------------------------------------------------------------
MIN_REAL_PACKS = 10
BENCH_MAX_MEDIAN_S = 5.0

# --------------------------------------------------------------------------
# Camera
# --------------------------------------------------------------------------
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_INDEXES = (0, 1, 2)
CAMERA_FRAME_GAP_S = 0.10     # capture_three(): gap between frames
PREVIEW_FPS = 15
RECONNECT_TIMEOUT_S = 5.0

# By default the webcam runs on its own autofocus, auto exposure and auto white
# balance: the fixed values below were never tuned on a real webcam and left
# packs blurry on a laptop camera. They are requested only with --lock-camera.
# Auto is requested explicitly because many drivers keep the last manual setting.
CAMERA_LOCK_DEFAULT = False
CAMERA_AUTO = {
    "CAP_PROP_AUTOFOCUS": 1,
    "CAP_PROP_AUTO_EXPOSURE": 0.75,  # 0.75 = auto on DirectShow
    "CAP_PROP_AUTO_WB": 1,
}

# Manual locks (--lock-camera only); verify_locks() reads them back.
CAMERA_LOCKS = {
    "CAP_PROP_AUTO_EXPOSURE": 0.25,  # 0.25 = manual on DirectShow
    "CAP_PROP_EXPOSURE": -6,
    "CAP_PROP_AUTO_WB": 0,
    "CAP_PROP_WB_TEMPERATURE": 4500,
    "CAP_PROP_AUTOFOCUS": 0,
    "CAP_PROP_FOCUS": 40,
}

# --------------------------------------------------------------------------
# UI (readable from 1.5 m; colour-blind safe letters on every box)
# --------------------------------------------------------------------------
BODY_PT = 28
NUMBER_PT = 60
FOOTER_PT = 20
LETTER_PT = 24
BOX_PX = 4
COLOR_RED = "#d32f2f"
COLOR_AMBER = "#f9a825"
COLOR_GREY = "#9e9e9e"
PANEL_BG = "#eeeeee"
PANEL_FG = "#111111"
SIDE_PANEL_SHARE = 0.30

FOOTER_TEXT = ("Not legal advice. Pre-check only. GreenRay flags wording to check; "
               "it never gives a compliance verdict.")
OFFLINE_TEXT = "Offline — verified by network guard."
TILT_HINT = ("Glare or angle — try tilting the pack 15° away from the light, "
             "or press H for two-half capture.")
HALF_TOP_PROMPT = "Two-half capture. Top half of the pack in the box: press SPACE.  (ESC cancels)"
HALF_BOTTOM_PROMPT = "Bottom half of the pack in the box: press SPACE.  (ESC cancels)"
HALF_NEEDS_CAMERA = "Two-half capture needs the webcam. Press L to load a photo."

SEVERITY_BADGE = {"RED": "RESTRICTED", "AMBER": "CHECK EVIDENCE", "UNREADABLE": "UNREADABLE"}
SEVERITY_LETTER = {"RED": "R", "AMBER": "A", "UNREADABLE": "?"}

# Words GreenRay must never print as a verdict (checked by tests and final_check).
FORBIDDEN_VERDICT_WORDS = ("compliant", "illegal", "world's first", "99%", "validated",
                           "reduces co2", "reduces co₂")
