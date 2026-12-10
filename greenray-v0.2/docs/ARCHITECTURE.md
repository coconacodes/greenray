# GreenRay architecture

GreenRay is a local-first pipeline. A neural OCR model reads the pack; a
deterministic, versioned rulebook makes every judgement. No step calls a
network service, a cloud API or a language model.

```
[Webcam 1280x720] -> freeze 3 frames, sharpest first           (camera.py)
        |            or --image PATH / L key (photo fallback)
        |            or H: top half + bottom half stacked to 1280x1440
        v
RapidOCR (PP-OCRv4 det + rec, ONNX Runtime, CPU)               (ocr.py)
  -> text boxes + confidence; 3-frame vote (2 of 3 above 0.70)
  glare retry: merged confidence < 0.60 -> re-read sharpest frame at 1.5x,
  kept only if it reads better; a phrase cut off with "..." -> wider crop
        v
Phrase builder: merge boxes on one line, normalise              (ocr.py)
  (lowercase, hyphens -> spaces, punctuation stripped, % kept)
        v
Rule engine: exact -> fuzzy (partial_ratio >= 90) -> regex      (rule_engine.py)
  rules.yaml + quotes.json; rules without a VERIFIED-EXCERPT quote do not load
  -> RED / AMBER flags, each with Annex I point, reason, fix, quote
        v
Context rules                                                    (context.py)
  EU Ecolabel + licence code      -> 4a RED down to AMBER
  specific quantifier within 20 ch -> 4a RED down to AMBER
  offset / compensation on pack    -> 4c AMBER up to RED
        v
Verdict merger                                                   (pipeline.py)
  FLAGGED / UNREADABLE / NOTHING FLAGGED  (never a compliance verdict)
        v
Overlay + side panel (PySide6)                                   (overlay.py)
  boxes 4 px, letters R / A / ? on every box (colour-blind safe),
  side panel: reason, fix, Annex point, quote, source URL (copied, not opened)
        v
Tilt hint bar when any phrase < 0.60                            (app.py)
        v
Comparison (C): two ScanResults -> counts per pack, never a rank (compare.py)
        v
HTML report on Save (S): one self-contained file, image as base64 (report.py)
  image SHA-256, rules.yaml / quotes.json SHA-256, rulebook version, time;
  no scripts, fonts or links; opened as a local file

Network guard (network_guard.py), installed before anything else:
every non-loopback socket connect / sendto / DNS lookup raises and is logged
to logs/net.log.
```

## Verdict states

| State | When | What the screen says |
|---|---|---|
| FLAGGED | at least one rule matched a phrase read with confidence >= 0.55 | boxes + side panel with the cited rule |
| UNREADABLE | no text, or every phrase below 0.55, or no phrase at 0.75+ and nothing matched | "Unreadable..." plus the raw text that was read |
| NOTHING FLAGGED | no rule matched and at least one phrase at 0.75+ | "Nothing flagged by our 31 rules. This is not a compliance certificate..." plus the phrases read |

The third UNREADABLE case (nothing matched, every phrase between 0.55 and
0.75) is deliberately conservative: GreenRay does not say "nothing flagged"
about text it could not read confidently.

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
| `greenray/pipeline.py` | image -> ScanResult (state, flags, phrases, timings) |
| `greenray/overlay.py` | PySide6 result views |
| `greenray/app.py` | entry point, keyboard (SPACE, 1-9, S, C, H, L, F11, ESC), camera loop |
| `greenray/compare.py` | two-pack wording comparison and its wording check |
| `greenray/report.py` | offline HTML report (Jinja2, autoescaped) |
| `greenray/network_guard.py` | blocks and logs non-loopback network use |
| `greenray/setup_models.py` | one-time setup and checks (called by setup.ps1) |
| `greenray/verify_quotes.py` | checks quotes.json against the EUR-Lex HTML |
| `rulebook/rules.yaml` | 31 rules, versioned data |
| `rulebook/quotes.json` | the five Annex I excerpts and their sources |
| `scripts/package.py` | PyInstaller 6.6.0 one-folder build + smoke test |
| `tools/` | mock packs, evaluation, benchmark, tests runner, rehearsal, submission, final check |
