"""Pack the Fix (P key): one folder to send to a supplier or a lawyer.

reports/fix_YYYY-MM-DD_HH-MM-SS/
    rewrite_preview.png   the photo with the flagged wording struck, numbered rewrites
                          underneath; stamped "Rewrite preview on a webcam photo. Not
                          print artwork."
    rewrite_preview.pdf   the same image as a one-page PDF (Pillow, no other tool)
    supplier_request.txt  a short letter asking for the evidence each blank needs:
                          at most 150 words, plus one line per blank
    cards.html            the offline report with one card per flag (greenray/report.py)
    SHA256SUMS.txt        SHA-256 of the four files above (sha256sum format)

Everything is written locally; nothing is sent anywhere. Whether the evidence the
supplier sends is enough is for the trader's lawyer to decide.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from . import config
from .report import render
from .rewrite import PREVIEW_STAMP, not_checked_line, preview

FILES = ("rewrite_preview.png", "rewrite_preview.pdf", "supplier_request.txt", "cards.html")
MAX_LETTER_WORDS = 150
CLOSING = ("A pre-check, not legal advice. Whether this evidence is enough is for your lawyer "
           "to decide.")


def fix_dir(out_dir: Path | None = None, now: dt.datetime | None = None) -> Path:
    out_dir = Path(out_dir or config.REPORTS_DIR)
    now = now or dt.datetime.now()
    base = f"fix_{now.strftime('%Y-%m-%d_%H-%M-%S')}"
    path, k = out_dir / base, 2
    while path.exists():                       # two packs in the same second
        path, k = out_dir / f"{base}_{k}", k + 1
    return path


def _words(text: str) -> int:
    return len(text.split())


def supplier_request(result) -> str:
    """A letter of at most 150 words, plus one line per blank to fill."""
    lines = [rw for rw in result.rewrites if rw.text and rw.blanks]
    removed = [rw for rw in result.rewrites if rw.kind == "remove"]
    blank_lines = [f"- Line {rw.number}, {b}: {t}" for rw in lines for b, t in rw.evidence]
    source = ("typed wording" if getattr(result, "source", "image") == "typed"
              else "the pack of [product name]")

    def plural(n: int, word: str) -> str:
        return f"{n} {word}{'s' if n != 1 else ''}"

    def letter(shown: list) -> str:
        intro = (f"We are changing environmental wording on {source} before it is sold in the EU "
                 "(Directive (EU) 2024/825).")
        parts = ["Dear [supplier name],", ""]
        if not lines:
            parts += [f"{intro} We will delete {plural(len(removed), 'flagged claim')}, so no "
                      "document is needed from you. This note is for your records.",
                      "", "Best regards,", "[your name]", "", CLOSING]
            return "\n".join(parts)
        parts += [f"{intro} Please send the documents listed below for these lines, or tell us "
                  "if you cannot:", ""]
        parts += [f"Line {rw.number}: “{' / '.join(rw.struck)}” becomes “{rw.text}”" for rw in shown]
        if len(shown) < len(lines):
            parts.append(f"(and {len(lines) - len(shown)} more lines: see cards.html)")
        if removed:
            parts += ["", f"We will also delete {plural(len(removed), 'other claim')}; no document "
                      "is needed for those." if len(removed) != 1 else
                      "We will also delete 1 other claim; no document is needed for it."]
        parts += ["", "Please reply by [date].", "", "Best regards,", "[your name]", "", CLOSING]
        return "\n".join(parts)

    shown = list(lines)
    text = letter(shown)
    while _words(text) > MAX_LETTER_WORDS and shown:
        shown.pop()
        text = letter(shown)
    if blank_lines:
        head, tail = text.split("\n\nPlease reply by", 1)
        text = head + "\n\nEvidence needed, one line per blank:\n" + "\n".join(blank_lines) + \
            "\n\nPlease reply by" + tail
    return text + "\n"


def letter_words(text: str) -> int:
    """Words in the letter, not counting the one-line-per-blank list."""
    return _words("\n".join(ln for ln in text.splitlines() if not ln.startswith("- Line ")))


def make_fixpack(result, out_dir: Path | None = None, now: dt.datetime | None = None) -> Path:
    """Write the fix folder for a flagged result and return its path."""
    import cv2
    from PIL import Image
    if result.state != "FLAGGED" or not result.flags:
        raise ValueError("nothing flagged: no fix to pack")
    now = now or dt.datetime.now()
    folder = fix_dir(out_dir, now)
    folder.mkdir(parents=True, exist_ok=False)
    img = preview(result.image, result.flags, result.rewrites, footer=not_checked_line(result))
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise ValueError("could not encode the rewrite preview")
    (folder / FILES[0]).write_bytes(buf.tobytes())
    rgb = Image.fromarray(img[:, :, ::-1].copy())
    rgb.save(folder / FILES[1], "PDF", resolution=150.0, title=PREVIEW_STAMP)
    (folder / FILES[2]).write_text(supplier_request(result), encoding="utf-8")
    (folder / FILES[3]).write_text(render(result, now=now), encoding="utf-8")
    sums = [f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}" for name in FILES]
    (folder / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return folder


def verify(folder: Path) -> list[str]:
    """Files whose SHA-256 no longer matches SHA256SUMS.txt (empty: all match)."""
    bad = []
    for line in (Path(folder) / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        path = Path(folder) / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            bad.append(name)
    return bad
