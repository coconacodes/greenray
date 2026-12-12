# GreenRay architecture

GreenRay is a local-first pipeline. A neural OCR model reads the pack; a
deterministic, versioned rulebook makes every judgement. No step calls a
network service, a cloud API or a language model.

```
[Webcam 1280x720] -> freeze 3 frames, sharpest first           (camera.py)
        |            or --image PATH / L key (photo fallback; PNG, JPG, BMP, WEBP, TIFF)
        |            or H: top half + bottom half stacked to 1280x1440
        |            image under 32 px a side -> UNREADABLE at once (no OCR)
        |            or T / --text: typed wording drawn as a clean white image,
        |            one line per typed line (pipeline.check_text, render_text)
        v
RapidOCR (PP-OCRv4 det + cls + rec, ONNX Runtime, CPU)         (ocr.py)
  -> text boxes + confidence; 3-frame vote (2 of 3 above 0.70)
  glare retry: merged confidence < 0.60 -> re-read sharpest frame at 1.5x
  (never wider than 1920 px), kept only if it reads better;
  a phrase cut off with "..." -> wider crop
  mirror check: merged confidence < 0.90 -> also read the mirrored frame,
  kept (un-mirrored) only if it reads clearly better
  page turn: the direction classifier's votes show the pack upside down or
  sideways -> the image is turned upright and read again        (pipeline.py)
        v
Phrase builder: merge boxes on one line, normalise              (ocr.py)
  (lowercase, hyphens -> spaces, punctuation stripped, % kept,
  "10o%" -> "100%"); on a page tilted 3+ degrees, lines are grouped and
  ordered along the text angle
        v
Rule engine: exact / joined -> fuzzy -> regex                    (rule_engine.py)
  exact ignores spaces inside a pattern; joined accepts a claim glued to a
  neighbour word; fuzzy is partial_ratio >= 90 with at most 1 changed letter
  (2 from 16 letters); also_regex word families on some 4a rules ("kind to
  the planet", "planet-safe") are regex only, never fuzzy; claims split over
  two stacked lines are joined;
  per-rule exclusions (company names, addresses, "net zero by 2040")
  rules.yaml + quotes.json; rules without a VERIFIED-EXCERPT quote do not load
  -> RED / AMBER flags, each with Annex I point, reason, fix, quote
        v
Context rules                                                    (context.py)
  EU Ecolabel + licence code      -> 4a RED down to AMBER
  specific quantifier within 20 ch -> 4a RED down to AMBER
  offset wording on the claim line, on an emissions line, or on
  the next line starting "through" / "via" / "melalui" ...    -> 4c AMBER up to RED
        v
Verdict merger                                                   (pipeline.py)
  FLAGGED / UNREADABLE / NOTHING FLAGGED  (never a compliance verdict)
  photos and typed text share this step (_verdict)
        v
Rewrite plan, FLAGGED only                                       (rewrite.py)
  one rewrite per flagged line from the rule's template; blanks filled with
  sample values and the text run through the same rules again:
  RECHECKED (no rule fires) / NEEDS_PROOF (same rule, AMBER) / REMOVE /
  WITHHELD (another rule fires: no rewrite shown)
        v
Overlay + side panel (PySide6)                                   (overlay.py)
  boxes 4 px, letters R / A / ? on every box (colour-blind safe),
  side panel: reason, fix, Annex point, quote, source URL (copied, not opened)
        v
Tilt hint bar when any phrase < 0.60                            (app.py)
        v
Rewrite mode (R): struck lines, rewrite, evidence per blank, and the
  six-field chain (pixels, rule, quote, source, checked, rulebook)  (app.py, overlay.py)
        v
Comparison (C): two ScanResults -> counts per pack, never a rank (compare.py)
        v
HTML report on Save (S): one self-contained file, image as base64 (report.py)
  image SHA-256, rules.yaml / quotes.json SHA-256, rulebook version, time;
  no scripts, fonts or links; opened as a local file
        v
Fix pack (P): reports/fix_<time>/ with rewrite_preview.png and .pdf,
  cards.html (one card per flag, crop SHA-256), supplier_request.txt
  (template letter; nothing is sent) and SHA256SUMS.txt     (fixpack.py)

Network guard (network_guard.py), installed before anything else:
every non-loopback socket connect / sendto / sendmsg / DNS lookup raises and
is logged to logs/net.log (patched functions plus a Python audit hook, so raw
_socket calls are caught too).
```

## Verdict states

| State | When | What the screen says |
|---|---|---|
| FLAGGED | at least one rule matched a phrase read with confidence >= 0.55 | boxes + side panel with the cited rule |
| UNREADABLE | nothing matched and: the image is too small; no text (or only specks of 1-2 letters or digits); every phrase below 0.55; no phrase at 0.75+; a line of 3+ letters or digits stayed below 0.75; or no clearly read line holds a known English or Malay word | "Unreadable..." with the reason, plus the raw text that was read |
| NOTHING FLAGGED | no rule matched, every phrase of 3+ letters or digits at 0.75+, and the text holds known words | "Nothing flagged by our 31 rules. This is not a compliance certificate..." plus the phrases read, and a note that a claim missing from them was too small or blurred to read |

The UNREADABLE cases after the first two are deliberately conservative:
GreenRay does not say "nothing flagged" about text it could not read
confidently. The known-word check (greenray/words.py, a fixed list from
rulebook/words.txt, not a classifier) stops a blurred photo that the OCR read
as confident nonsense ("AOUAPURA") from being called "nothing flagged".

## Severity

* **RED**: restricted wording, no exception visible on the pack.
* **AMBER**: lawful only with evidence the camera cannot see (licence,
  substantiation, product category), or a seal whose owner is unknown.

## Files

| File | Role |
|---|---|
| `greenray/config.py` | paths, thresholds, UI constants |
| `greenray/camera.py` | webcam open (indexes 0-2), locks, 3-frame freeze, reconnect |
| `greenray/ocr.py` | RapidOCR wrapper, 3-frame vote, phrase builder, confidence classes |
| `greenray/rule_engine.py` | loads and validates the rulebook, matches phrases |
| `greenray/context.py` | context rules that adjust severity |
| `greenray/pipeline.py` | image or typed text -> ScanResult (state, flags, phrases, timings, rewrites), mirror check, page turn |
| `greenray/rewrite.py` | rewrite plan and re-check, evidence chain, "not checked" line, rewrite preview image |
| `greenray/fixpack.py` | fix pack folder: preview PNG/PDF, cards, supplier letter, SHA-256 sums |
| `greenray/words.py` | known-word check for NOTHING FLAGGED (rulebook/words.txt, wordfreq, CC BY-SA 4.0) |
| `greenray/overlay.py` | PySide6 result views |
| `greenray/app.py` | entry point, keyboard (SPACE, 1-9, R, T, P, S, C, H, L, F11, ESC), camera loop |
| `greenray/compare.py` | two-pack wording comparison and its wording check |
| `greenray/report.py` | offline HTML report and evidence cards (Jinja2, autoescaped) |
| `greenray/network_guard.py` | blocks and logs non-loopback network use |
| `greenray/setup_models.py` | one-time setup and checks (called by setup.ps1) |
| `greenray/verify_quotes.py` | checks quotes.json against the EUR-Lex HTML |
| `rulebook/rules.yaml` | 31 rules with their rewrite templates and the evidence each blank needs, versioned data |
| `rulebook/quotes.json` | the five Annex I excerpts and their sources |
| `scripts/package.py` | PyInstaller 6.6.0 one-folder build + smoke test |
| `tests/data/` | team-written phrase lists: rule traps and must-flags, point 4a paraphrases (dev, held-out, look-alikes) |
| `tools/` | mock packs, evaluation, benchmark, tests runner, rehearsal, submission, final check, and the v0.3 checks (paraphrases, rewrites, typed check, fix pack) |
