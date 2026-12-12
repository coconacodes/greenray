# GreenRay: an offline greenwash X-ray for product packaging

Hold a pack to the webcam and press SPACE. GreenRay reads the printed claims
offline and marks wording restricted by Directive (EU) 2024/825 (applied from
27 September 2026), citing the Annex I point and a verified excerpt of the law.
It never gives a compliance verdict. Prototype; not legal advice.

## What this is / what this is not

| This is | This is not |
|---|---|
| A pre-check of packaging wording against 31 cited rules (Annex I points 2a, 4a, 4b, 4c, 10a; English and Malay) | Legal advice or a compliance verdict |
| Neural OCR (RapidOCR, PP-OCRv4, ONNX Runtime, CPU) + a deterministic rulebook | A language model or a classifier: rules make every judgement |
| Offline: a network guard blocks and logs every non-loopback call | A check of whether a claim is true |
| Honest states: RED, AMBER, UNREADABLE, NOTHING FLAGGED | A CO2 measurement or reduction tool |
| A wording comparison of two packs (C) | A ranking of which pack is better for the planet |
| An offline HTML report (S) with the image SHA-256 and rulebook hashes | Anything sent to a cloud or a server |
| A prototype tested on 11 team-made mock packs | Tested on real retail packs (not yet: see below) |

Full list: [DISCLOSURES.md](DISCLOSURES.md). Measured numbers: [RESULTS.md](RESULTS.md).

## Setup (Windows 11, once, with internet)

1. Install **Python 3.11 (64-bit)** from python.org. Tick "py launcher".
2. Unzip GreenRay to a folder without special characters, e.g. `C:\GreenRay`.
3. In PowerShell, in that folder:
   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
   It creates `venv`, installs the pinned packages, copies the OCR models to
   `greenray\models_cache\`, downloads the Directive from EUR-Lex into
   `rulebook\sources\`, checks the five quotes against it, writes
   `requirements.lock.txt` and runs an OCR smoke test. It must end with
   `Environment ready. Python 3.11.x, all pinned versions match.`
4. If it prints `quote 2a: MISMATCH ...` (or any quote), the excerpt in
   `rulebook\quotes.json` differs from the EUR-Lex text. Correct the quote
   from the text it shows, or run `venv\Scripts\python -m greenray.verify_quotes --write`
   to mark it MISMATCH so its rules stop loading. Never ship a mismatched quote as verified.
5. If EUR-Lex blocks the download, open the link it prints in a browser,
   save the page as `rulebook\sources\directive_2024_825.html`, and run
   `venv\Scripts\python -m greenray.verify_quotes`.

## Run

```
run_greenray.bat                    webcam 0 (falls back to 1, 2)
run_greenray.bat --camera 1         USB webcam
run_greenray.bat --image mocks\mock_04_coffee.png
run_greenray.bat --compare mocks\mock_01_water.png mocks\mock_02_snack.png
run_greenray.bat --fullscreen
run_greenray.bat --camera-file mocks\mock_01_water.png    rehearse the webcam path without a webcam
```

Keys: **SPACE** scan / new scan, **1-9** jump to flag N, **S** save an offline
report (opens in the browser as a local file), **C** compare two packs, **H**
tall pack in two halves, **L** load a photo, **F11** full screen, **ESC**
cancel / exit comparison / close. Click a box to see its rule.

Reports go to `reports\YYYY-MM-DD_HH-MM-SS.html`, logs to `logs\`.
`logs\net.log` stays empty unless something tried to use the network.

## Packaged build (optional)

```
venv\Scripts\python scripts\package.py
```

Builds `dist\GreenRay\GreenRay.exe` (one folder, no console, PyInstaller 6.6.0)
and smoke-tests it on mock 01; the result goes to `docs\RESULTS.md`. Copy the
whole `dist\GreenRay` folder; logs and reports are written next to the exe.
If it fails twice, demo with `run_greenray.bat` and keep the disclosure in
DISCLOSURES.md.

## Tests and tools

```
venv\Scripts\python -m pytest -q                      all tests (webcam tests skip without a webcam)
venv\Scripts\python tools\run_tests.py                all tests -> docs\RESULTS.md (counts used by the submission)
venv\Scripts\python tools\make_mock.py                regenerate the 11 mock packs
venv\Scripts\python tools\eval_real.py --dir mocks    mock self-check (not an accuracy figure)
venv\Scripts\python tools\bench.py                    speed on THIS laptop -> docs\RESULTS.md
venv\Scripts\python tools\make_rules_md.py            regenerate docs\RULES.md after editing rules.yaml
venv\Scripts\python tools\rehearse.py                 the 60-second demo, spoken, with the app in sync
venv\Scripts\python tools\make_submission.py          submission\ (6 files) from docs\RESULTS.md only
venv\Scripts\python tools\final_check.py              every gate; ALL CHECKS PASSED or the list of failures
```

## The real-pack test (Module 8, the gate that matters)

1. Collect at least 10 real retail packs (aim for 20): water, snacks, soap,
   coffee, clothing tags, cleaning products. Include packs WITH green claims
   and some without.
2. `venv\Scripts\python tools\collect_real.py` - name each pack, SPACE to
   capture, then label every claim by reading the pack (see [RULES.md](RULES.md)).
   Type in the claims the camera missed: that is what keeps recall honest.
3. `venv\Scripts\python tools\eval_real.py --dir real_packs`
4. The numbers go into `docs\RESULTS.md` whether they are good or bad. Do not
   relabel packs to improve the score. Do not lower a threshold.

## Demo

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Rehearse with Wi-Fi off
(`tools\rehearse.py`), then tick [FINAL_CHECKLIST.md](FINAL_CHECKLIST.md).

## Before submitting

1. Real-pack test (above), on at least 10 packs.
2. `venv\Scripts\python tools\final_check.py --machine "<laptop model>, 16 GB"` on the demo laptop.
   It prints ALL CHECKS PASSED only when every gate passes; otherwise it lists
   what failed. Do not submit a claim a failing check does not support.
3. Paste the files in `submission\`: they are generated from RESULTS.md, not typed.

## Folder layout

```
greenray/     app code (app, camera, ocr, rule_engine, context, pipeline, words, overlay, compare, report, network_guard)
rulebook/     rules.yaml (31 rules), quotes.json (5 Annex I excerpts),
              words.txt (English and Malay word list from wordfreq, CC BY-SA 4.0)
mocks/        11 team-made pack images + labels
tools/        make_mock, eval_real, collect_real, bench, make_rules_md, make_wordlist, run_tests,
              rehearse, make_submission, final_check
scripts/      package.py (PyInstaller) and greenray_main.py (packaged entry point)
submission/   generated by tools/make_submission.py
tests/        pytest suite
docs/         this file, ARCHITECTURE, RULES, RESULTS, DISCLOSURES, DEMO_SCRIPT, PRIOR_ART
assets/fonts/ DejaVu fonts (Bitstream Vera licence) used to draw the mock packs
vercel.json   turns off Vercel builds: GreenRay is an offline desktop app, not a website
```
