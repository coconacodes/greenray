"""Check rulebook/quotes.json against the downloaded text of Directive (EU) 2024/825.

    python -m greenray.verify_quotes [--html rulebook/sources/directive_2024_825.html] [--write]

A quote is an excerpt: "[...]" marks cut text. Each piece between cuts must
appear in the Directive, in order, after whitespace and quote-mark
normalisation. With --write, any quote that does not match is set to status
"MISMATCH", so the rules that cite it stop loading (RuleEngine only loads
VERIFIED-EXCERPT). Nothing here touches the network.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from . import config

CUT = "[...]"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag in ("p", "div", "td", "tr", "li", "br"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def clean(text: str) -> str:
    text = (text.replace(" ", " ").replace("’", "'").replace("‘", "'")
            .replace("“", '"').replace("”", '"').replace("‑", "-"))
    return re.sub(r"\s+", " ", text).strip()


def html_to_text(path: Path) -> str:
    parser = _TextExtractor()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    return clean(" ".join(parser.parts))


def check_quote(quote: str, text: str) -> tuple[bool, str]:
    pos = 0
    for piece in [clean(p) for p in quote.split(CUT)]:
        if not piece:
            continue
        idx = text.find(piece, pos)
        if idx < 0:
            from rapidfuzz import fuzz
            al = fuzz.partial_ratio_alignment(piece, text[pos:], score_cutoff=0)
            near = text[pos + al.dest_start: pos + al.dest_end] if al else ""
            return False, f"piece not found: {piece!r}; closest text: {near!r}"
        pos = idx + len(piece)
    return True, "all pieces found in order"


def verify_quotes(html_path: Path, quotes_path: Path = config.QUOTES_PATH) -> dict:
    text = html_to_text(html_path)
    quotes = json.loads(quotes_path.read_text(encoding="utf-8"))["quotes"]
    return {qid: check_quote(q["quote"], text) for qid, q in quotes.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check Annex I quotes against EUR-Lex text")
    ap.add_argument("--html", type=Path, default=config.SOURCES_DIR / "directive_2024_825.html")
    ap.add_argument("--write", action="store_true", help="mark mismatching quotes MISMATCH")
    args = ap.parse_args(argv)
    if not args.html.is_file():
        print(f"Source not found: {args.html}. Run setup.ps1 with internet, or save the "
              f"EUR-Lex HTML of Directive 2024/825 there.")
        return 2
    report = verify_quotes(args.html)
    bad = 0
    for qid, (ok, detail) in report.items():
        print(f"{qid}: {'OK' if ok else 'MISMATCH'} - {detail}")
        bad += not ok
    if args.write and bad:
        data = json.loads(config.QUOTES_PATH.read_text(encoding="utf-8"))
        for qid, (ok, _) in report.items():
            if not ok:
                data["quotes"][qid]["status"] = "MISMATCH"
        config.QUOTES_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
        print(f"Marked {bad} quote(s) MISMATCH; their rules will not load.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
