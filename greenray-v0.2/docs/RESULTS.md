# GreenRay results

This file is written by tools/eval_real.py and tools/bench.py. Numbers here are
measured, never typed by hand. It is the only source for any accuracy or speed
claim in the demo, the deck and the submission.

<!-- BEGIN mock -->
## Mock-pack self-check (team-made images, NOT an accuracy figure)

These images and their labels were made by the GreenRay team, so this checks that the pipeline works end to end. It says nothing about real packs.

- Date: 2026-12-10
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux, 6.18.44-fc-v1478
- Packs (N): 11
- Recall: 100.0% (13 of 13 labelled claims flagged)
- Severity matches label: 100.0% of flagged claims
- False flags: 0 in total, 0.0 per 10 packs
- Unreadable packs: 1 of 11
- Median time per pack: 0.37 s (OCR + rules, photo mode, one frame per side)
- Expected-state checks (e.g. blurred pack shows UNREADABLE): 1 of 1

| Pack | State | Labelled claims | Flagged | Missed | False flags | Seconds |
|---|---|---|---|---|---|---|
| clean_01_greentea.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.52 |
| clean_02_rice.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.39 |
| clean_03_milk.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.30 |
| clean_04_bread.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.34 |
| clean_05_salt.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.35 |
| mock_01_water.png | FLAGGED | 1 | 1 | - | - | 0.37 |
| mock_02_snack.png | FLAGGED | 1 | 1 | - | - | 0.37 |
| mock_03_soap.png | FLAGGED | 4 | 4 | - | - | 0.37 |
| mock_04_coffee.png | FLAGGED | 3 | 3 | - | - | 0.42 |
| mock_05_shirt.png | FLAGGED | 4 | 4 | - | - | 0.43 |
| unreadable_blur.png | UNREADABLE | 0 | 0 | - | - | 0.22 |

Acceptance (mock): PASS recall 1.00 > 0.85; PASS false flags 0.0 per 10 packs <= 1.0; PASS median 0.37 s <= 5.0 s
<!-- END mock -->

<!-- BEGIN speed -->
## Speed

- Date: 2026-12-10
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Model load (once, at start-up): 0.32 s
- Images: the 5 flagged mock packs, 1280x720, OCR resize to 960 px wide

| Path | Runs | Median s | p90 s | Max s |
|---|---|---|---|---|
| Photo mode (1 frame) | 30 | 0.36 | 0.43 | 0.44 |
| Camera mode (3 frames + vote) | 30 | 1.10 | 1.25 | 1.44 |

Camera mode excludes the ~0.2 s of capture gaps between the three webcam frames.
<!-- END speed -->

<!-- BEGIN package -->
## Packaged build (linux)

- Date: 2026-12-10
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- PyInstaller 6.6.0, one-folder, windowed; build attempts: 1
- Output: dist/GreenRay/GreenRay (457 MB folder)
- Smoke test (mock_01, --headless, cold start incl. model load): PASS, 1.2 s
- This is NOT the Windows build. Build GreenRay.exe on the Windows laptop with the same command.
<!-- END package -->

<!-- BEGIN tests -->
## Automated tests

- Date: 2026-12-10
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Result: 174 passed, 0 failed, 0 errors, 4 skipped, of 178 tests (86 s)
- pytest exit code: 0
- GreenRay version: 0.2.0
- Rulebook: version 1.0, 31 rules loaded, 0 refused (missing or unverified excerpt)
- Skipped, and why:
  - 3 x no webcam attached to this machine
  - 1 x requests is not part of the pinned stack
<!-- END tests -->
