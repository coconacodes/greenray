# GreenRay

**An offline laptop app for Malaysian exporters.** Hold a product pack up to the
webcam: GreenRay reads the printed green claims and marks wording restricted by
Directive (EU) 2024/825, applied from 27 September 2026, citing the Annex I
point and the words of the law.

- 31 rules in English and Malay, each RED (restricted) or AMBER (needs evidence)
- A pre-check, not legal advice. It never gives a compliance verdict; a person decides
- No cloud and no language model at run time. A network guard blocks and logs every outside connection
- Runs on a Windows laptop with 16 GB of RAM and no GPU

> AI reads the pack. Rules judge. You decide.

![Rewrite mode on a team-made mock pack: flagged lines struck through, numbered rewrites with blanks for evidence, the rule in the side panel](docs/screenshots/rewrite_mock_03.png)

## What it does

| Key | What happens |
|---|---|
| **SPACE** | Scan the pack. Flagged wording gets a red or amber box; the side panel shows the rule, the Annex I quote and the EUR-Lex link |
| **R** | Rewrite mode: strikes each flagged line and shows what to print instead, with blanks (`[__]`, `[evidence]`) for proof only you hold. Every rewrite is run through the same 31 rules before it is shown |
| **T** | Type to check: type or paste wording and it is checked by the same rules as you type |
| **P** | Pack the fix: saves a folder with a preview (PNG and PDF), one evidence card per flag, a letter asking your supplier for the evidence, and SHA-256 checksums. Nothing is sent |
| **S** | Save an offline HTML report |
| **C** | Compare the flagged wording on two packs (never ranks them) |

Every flag shows where it comes from: your pixels (crop SHA-256), the rule, the
quote, the EUR-Lex source, whether the quote was checked, and the rulebook hash.
If the camera can't read the pack clearly, GreenRay says UNREADABLE instead of
guessing.

## How it works

```
webcam frame -> RapidOCR (neural OCR, ONNX Runtime, CPU)
             -> rulebook/rules.yaml (31 rules, exact / fuzzy / regex)
             -> context rules (EU Ecolabel, offset wording, quantifiers)
             -> FLAGGED / UNREADABLE / NOTHING FLAGGED, plus rewrites
```

The OCR is the only model. Rules make every judgement, so each flag can be
traced and repeated. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
all 31 rules: [docs/RULES.md](docs/RULES.md).

## Status: prototype v0.3.0

Measured in the cloud development container on 12 December 2026, not on the
demo laptop. Every number is in [docs/RESULTS.md](docs/RESULTS.md).

- Automated tests: 395 passed, 0 failed, 4 skipped (3 need a webcam)
- Team-made mock packs: 13 of 13 labelled claims flagged on 11 packs, 0 false flags. This is a self-check, not an accuracy figure
- Speed: median 0.96 s per three-frame camera scan, 0.33 s per photo
- Windows build: GitHub's Windows machine builds `GreenRay.exe` and it passes its smoke test (a scan of mock pack 01 with a fix pack, no network calls)
- Paraphrases of "eco-friendly"-type claims that the team wrote and kept back from tuning: 14 of 26 caught in English, 1 of 6 in Malay

**Not done yet** (full list in [docs/DISCLOSURES.md](docs/DISCLOSURES.md)):

- Not tested on real retail packs, so there is no accuracy figure on real products
- The Windows packaged build is not yet tested on the demo laptop; the demo uses `run_greenray.bat`
- Speed on the demo laptop is not measured yet

## Run it without installing Python (Windows)

GitHub builds `GreenRay.exe` on a Windows machine, with Python inside it
([.github/workflows/windows-build.yml](.github/workflows/windows-build.yml)):

1. Open the repository's **Actions** tab, then the latest green **Windows build** run
   (to start a new one: **Windows build → Run workflow**).
2. Under **Artifacts**, download **GreenRay-windows** (you need to be signed in to GitHub).
3. Unzip it to a short path such as `C:\GreenRay`, open the `GreenRay` folder and
   double-click `GreenRay.exe`. If Windows says "Windows protected your PC", click
   **More info → Run anyway** (the exe is not signed).

The build is smoke-tested on GitHub's machine, not on the demo laptop, and it
skips the EUR-Lex download, so the quote check stays pending.

## Quick start from source (Windows 11)

Once, with internet, in PowerShell inside the project folder (needs Python 3.11, 64-bit):

```
powershell -ExecutionPolicy Bypass -File setup.ps1
```

Then, offline:

```
run_greenray.bat
run_greenray.bat --image mocks\mock_04_coffee.png
run_greenray.bat --text "Eco-friendly bottle"
```

Setup, every key, the packaged build, tests and the real-pack test:
[docs/README.md](docs/README.md).

## Can it run on Vercel?

No. GreenRay is a desktop app: it needs a Qt window, a webcam and a local OCR
model, and it is built to make no network calls while running. Vercel hosts
websites and server functions, so there is nothing for it to serve, and
`vercel.json` turns Vercel builds off for this repository on purpose. Run it on
the Windows laptop as shown above.

## Documents

| File | What it holds |
|---|---|
| [docs/README.md](docs/README.md) | Full manual: setup, keys, tools, real-pack test |
| [docs/RESULTS.md](docs/RESULTS.md) | Every measured number, with date and machine |
| [docs/DISCLOSURES.md](docs/DISCLOSURES.md) | What is not built, out of scope, and known limits |
| [docs/RULES.md](docs/RULES.md) | The 31 rules, their Annex I points and rewrites |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The 60-second demo and hostile questions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The pipeline, step by step |
| [docs/PRIOR_ART.md](docs/PRIOR_ART.md) | Similar tools and how GreenRay differs |

Credits: [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache-2.0),
wordfreq word list (CC BY-SA 4.0), DejaVu fonts (Bitstream Vera licence).
All mock packs and test labels are made up by the team; no real brand is named.
