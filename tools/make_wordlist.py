"""Write rulebook/words.txt, the known-word list for the NOTHING FLAGGED gate.

    pip install wordfreq==3.1.1        (build time only; not part of the app)
    python tools/make_wordlist.py

Takes the most frequent English (EN_TOP) and Malay (MS_TOP) words from
wordfreq 3.1.1 by Robyn Speer, keeps words of 3 or more letters a-z, and
writes them sorted, one per line, after a header that names the source and
the licence. The wordfreq word data is CC BY-SA 4.0, so rulebook/words.txt
is shared under the same licence, with that attribution.

The app only reads the finished file (greenray/words.py); it never imports
wordfreq.
"""
from __future__ import annotations

import re
import sys

from _common import ROOT

EN_TOP = 40000
MS_TOP = 20000
OUT = ROOT / "rulebook" / "words.txt"

HEADER = """\
# GreenRay known-word list (English and Malay), used only to decide whether
# the text read from a pack looks like words before saying NOTHING FLAGGED.
# Source: wordfreq 3.1.1 by Robyn Speer, https://github.com/rspeer/wordfreq
#   top {en} English and top {ms} Malay words, letters a-z, 3+ letters.
# Licence: CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/),
#   as required by wordfreq's data licence. Regenerate: tools/make_wordlist.py
"""


def build() -> list[str]:
    try:
        from wordfreq import top_n_list
    except ImportError:
        sys.exit("wordfreq is not installed: pip install wordfreq==3.1.1 (build time only)")
    words: set[str] = set()
    for lang, n in (("en", EN_TOP), ("ms", MS_TOP)):
        words |= {w for w in top_n_list(lang, n) if re.fullmatch(r"[a-z]{3,}", w)}
    return sorted(words)


def main() -> int:
    words = build()
    OUT.write_text(HEADER.format(en=EN_TOP, ms=MS_TOP) + "\n".join(words) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(words)} words")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
