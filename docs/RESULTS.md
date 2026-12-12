# GreenRay results

This file is written by tools/eval_real.py and tools/bench.py. Numbers here are
measured, never typed by hand. It is the only source for any accuracy or speed
claim in the demo, the deck and the submission.

<!-- BEGIN mock -->
## Mock-pack self-check (team-made images, NOT an accuracy figure)

These images and their labels were made by the GreenRay team, so this checks that the pipeline works end to end. It says nothing about real packs.

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Packs (N): 11
- Recall: 100.0% (13 of 13 labelled claims flagged)
- Severity matches label: 100.0% of flagged claims
- False flags: 0 in total, 0.0 per 10 packs
- Unreadable packs: 1 of 11
- Median time per pack: 0.29 s (OCR + rules, photo mode, one frame per side)
- Expected-state checks (e.g. blurred pack shows UNREADABLE): 1 of 1

| Pack | State | Labelled claims | Flagged | Missed | False flags | Seconds |
|---|---|---|---|---|---|---|
| clean_01_greentea.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.51 |
| clean_02_rice.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.29 |
| clean_03_milk.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.34 |
| clean_04_bread.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.29 |
| clean_05_salt.png | NOTHING_FLAGGED | 0 | 0 | - | - | 0.28 |
| mock_01_water.png | FLAGGED | 1 | 1 | - | - | 0.29 |
| mock_02_snack.png | FLAGGED | 1 | 1 | - | - | 0.26 |
| mock_03_soap.png | FLAGGED | 4 | 4 | - | - | 0.28 |
| mock_04_coffee.png | FLAGGED | 3 | 3 | - | - | 0.35 |
| mock_05_shirt.png | FLAGGED | 4 | 4 | - | - | 0.36 |
| unreadable_blur.png | UNREADABLE | 0 | 0 | - | - | 1.24 |

Acceptance (mock): PASS recall 1.00 > 0.85; PASS false flags 0.0 per 10 packs <= 1.0; PASS median 0.29 s <= 5.0 s
<!-- END mock -->

<!-- BEGIN speed -->
## Speed

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Model load (once, at start-up): 0.25 s
- Images: the 5 flagged mock packs, 1280x720, OCR resize to 960 px wide

| Path | Runs | Median s | p90 s | Max s |
|---|---|---|---|---|
| Photo mode (1 frame) | 30 | 0.33 | 0.38 | 0.43 |
| Camera mode (3 frames + vote) | 30 | 0.96 | 1.11 | 1.15 |

Camera mode excludes the ~0.2 s of capture gaps between the three webcam frames.
<!-- END speed -->

<!-- BEGIN package -->
## Packaged build (linux)

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- PyInstaller 6.6.0, one-folder, windowed; build attempts: 1
- Output: dist/GreenRay/GreenRay (457 MB folder)
- Smoke test (mock_01, --headless --fixpack, cold start incl. model load): PASS, 1.5 s
- This is NOT the Windows build. Build GreenRay.exe on the Windows laptop with the same command.
<!-- END package -->

<!-- BEGIN tests -->
## Automated tests

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Result: 395 passed, 0 failed, 0 errors, 4 skipped, of 399 tests (102 s)
- pytest exit code: 0
- GreenRay version: 0.3.0
- Rulebook: version 1.1, 31 rules loaded, 0 refused (missing or unverified excerpt)
- Skipped, and why:
  - 3 x no webcam attached to this machine
  - 1 x requests is not part of the pinned stack
<!-- END tests -->

<!-- BEGIN paraphrases -->
## Paraphrase check for point 4a (team-written phrases, NOT real packs)

The GreenRay team wrote every list below. The held-out list was committed before the patterns changed and was not used to tune them, so it checks for over-fitting; it is not an independent benchmark. Caught = any point 4a rule flags it (RED or AMBER).

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Dev list (patterns built from these): 10 of 12 (83%)
- Held-out list (English): 14 of 26 (54%)
- Held-out Malay list (Malay patterns not widened): 1 of 6 (17%)
- Look-alike clean list falsely flagged: 0 of 32
- Rule-test trap phrases falsely flagged: 0 of 38
- Rule-test must-flag phrases no longer flagged: 0 of 34
- Mock packs (11): 13 of 13 labelled claims flagged; false flags 0

Missed, and disclosed in docs/DISCLOSURES.md:

- dev: responsibly made
- dev: conscious choice
- held-out: Environmentally conscious
- held-out: Environmentally responsible
- held-out: Protects the planet
- held-out: Helps the planet
- held-out: Earth-kind
- held-out: Climate conscious
- held-out: Planet-loving
- held-out: Respectful of nature
- held-out: Kinder to the planet
- held-out: Ecologically responsible
- held-out: Gentler on the environment
- held-out: Green and clean
- held-out Malay: Baik untuk bumi
- held-out Malay: Mesra planet
- held-out Malay: Selamat untuk alam sekitar
- held-out Malay: Menjaga alam
- held-out Malay: Mesra ekologi

| Held-out phrase | Flagged by |
|---|---|
| Kind to the planet | r4a_006 RED |
| Good for the earth | r4a_006 RED |
| Better for nature | r4a_006 RED |
| Gentle on the planet | r4a_006 RED |
| Kind to the earth | r4a_006 RED |
| Good for nature | r4a_006 RED |
| Better for the Earth | r4a_006 RED |
| Safe for the planet | r4a_008 RED |
| Earth positive | r4a_006 RED |
| Nature positive | r4a_006 RED |
| Planet-conscious | r4a_001 RED |
| Environmentally conscious | missed |
| Environmentally responsible | missed |
| Eco-minded | r4a_012 AMBER |
| Protects the planet | missed |
| Helps the planet | missed |
| Earth-kind | missed |
| Climate conscious | missed |
| Planet-loving | missed |
| Respectful of nature | missed |
| Kinder to the planet | missed |
| Ecologically responsible | missed |
| Good for our planet | r4a_006 RED |
| Gentler on the environment | missed |
| Sustainably sourced | r4a_003 RED |
| Green and clean | missed |

Acceptance: PASS (0 false flags on clean, trap and mock lists; every must-flag phrase still flagged). The held-out rate is reported, not gated.
<!-- END paraphrases -->

<!-- BEGIN rewrite -->
## Rewrite and Prove (R key, report cards)

Re-check: the blanks get sample values (70, PET, EN 13432 ...) and the line is run through the same rules again. rechecked = no rule flags it; needs_proof = only the same rule, AMBER ("Biodegradable in 90 days under EN 13432" still needs the test report); remove = the rewrite is "Remove ..."; withheld = a rule still flags it, so no rewrite is shown. GreenRay cannot see the evidence the blanks need.

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Rewrites that passed the rulebook check: 31 of 31
- Templates alone (47, packaging variants included): clean 34, same-rule AMBER 2, remove 11, withheld 0
- Typed lines from the rule tests and paraphrase lists (57 lines): rechecked 41, needs_proof 1, remove 15, withheld 0, none 0
- Mock packs (5 flagged of 11, team-made images, 12 lines): rechecked 5, needs_proof 1, remove 6, withheld 0, none 0
- Real packs: not run: 0 real packs (needs 10; see docs/DISCLOSURES.md)
- Evidence chain with all six fields filled: 72 of 72 flags
- Network references in reports with cards (src/href/script/url/import): 0
- Cards: 14 for 14 flags on the flagged mock packs
- R to preview: median 120 ms over 25 presses (R key to repainted preview, Qt offscreen window 1600x900)
- S to report with cards: median 0.02 s

| Mock pack | Line | Struck | Print instead | Status |
|---|---|---|---|---|
| mock_01_water.png | 1 | eco friendly | Bottle made with [__]% recycled [material] | rechecked |
| mock_02_snack.png | 1 | carbon neutral | Remove this wording | remove |
| mock_03_soap.png | 1 | sustainable | [What is better] by [__]% ([evidence]) | rechecked |
| mock_03_soap.png | 2 | 100%sustainable | [Part] made from [__]% recycled [material] | rechecked |
| mock_03_soap.png | 3 | cfc free | Remove this wording | remove |
| mock_03_soap.png | 4 | green earth approved | Remove this label | remove |
| mock_04_coffee.png | 1 | carbon neutral | Remove this wording | remove |
| mock_04_coffee.png | 2 | climate compensated | Remove this wording | remove |
| mock_04_coffee.png | 3 | biodegradable | Biodegradable in [__] days under [test standard] | needs_proof |
| mock_05_shirt.png | 1 | mesra alam | [What is better] by [__]% ([evidence]) | rechecked |
| mock_05_shirt.png | 2 | lestari | [What is better] by [__]% ([evidence]) | rechecked |
| mock_05_shirt.png | 3 | carbonneutral / neutralkarbon | Remove this wording | remove |

Acceptance: PASS rewrites loaded 31/31; PASS evidence chain six fields filled 72/72; PASS network references in reports 0; PASS one card per flag 14/14; PASS R to preview median 120 ms <= 200 ms; PASS S to cards median 0.02 s <= 2.0 s
<!-- END rewrite -->

<!-- BEGIN typecheck -->
## Type to Check (T key)

Typed wording goes through the same path as a scanned pack (phrases -> rules -> context -> verdict) with confidence 1.0. Agreement compares the flags; the mock packs are team-made images, typed line by line from what the OCR read.

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- Phrases from the rule tests and paraphrase lists: 147 of 147 get the same (rule, severity) flags typed as read from a pack line
- Mock packs: 10 of 10 get the same (rule, severity, wording) flags typed as scanned (skipped as unreadable: unreadable_blur.png)
- Keystroke to result: median 19.9 ms, max 29.9 ms over 53 keystrokes (typed text to result on screen, Qt offscreen window 1600x900); the 50 ms debounce comes on top, by design

Acceptance: PASS phrases agree 147/147; PASS mock packs agree 10/10; PASS keystroke median 19.9 ms <= 50 ms
<!-- END typecheck -->

<!-- BEGIN fixpack -->
## Pack the Fix (P key)

Each fix folder holds rewrite_preview.png and .pdf (stamped "Rewrite preview on a webcam photo. Not print artwork."), supplier_request.txt, cards.html and SHA256SUMS.txt. Mock packs are team-made images; typed lines are team-written. Not run on real packs: 0 real packs.

- Date: 2026-12-12
- Machine: Cloud dev container (NOT the demo laptop): 4 vCPU Linux
- P to folder written: median 0.11 s, max 0.20 s over 30 builds

| Source | Lines | Letter words (max 150) | Blank lines | Problems |
|---|---|---|---|---|
| mock_01_water.png | 1 | 80 | 2 | none |
| mock_02_snack.png | 1 | 63 | 0 | none |
| mock_03_soap.png | 4 | 102 | 6 | none |
| mock_04_coffee.png | 3 | 93 | 2 | none |
| mock_05_shirt.png | 3 | 103 | 6 | none |
| typed: Eco-friendly pouch | 2 | 90 | 2 | none |
| typed: 100% sustainable cotton | 1 | 77 | 3 | none |
| typed: Biodegradable capsules | 2 | 91 | 5 | none |
| typed: Kind to the planet | 2 | 92 | 3 | none |
| typed: Green Earth Approved | 3 | 89 | 2 | none |

Acceptance: PASS fix folders with every check passed 10/10; PASS P to folder median 0.11 s <= 2.0 s
<!-- END fixpack -->
