# GreenRay disclosures

GreenRay is a prototype pre-check. It flags wording on packaging that Directive
(EU) 2024/825 restricts and cites the Annex I point. It is not legal advice and
never gives a compliance verdict. A person decides.

The app's "See limits" panel reads the bullet lists under the "Not yet built"
and "Out of scope" headings below, so keep them current.

## Not yet built (disclosed)

- Test on real retail packs: not run yet, so there is no accuracy figure on real products (tools/eval_real.py is ready)
- Speed on the competition laptop: not measured yet (tools/bench.py is ready)
- Windows packaged build not yet tested on the demo laptop: scripts/package.py built and smoke-tested a one-folder build on Linux, and the GitHub Actions workflow (.github/workflows/windows-build.yml) builds and smoke-tests GreenRay.exe on GitHub's Windows machine. Neither is the demo laptop. Until it passes there, the demo uses the development build (run_greenray.bat)
- Installer wizard: the packaged build is a folder to copy, not an installer
- Claim classifier: wording outside the 31 rules and their word families is missed. On a team-written held-out list, 14 of 26 English paraphrases of point 4a were caught; every miss is listed in docs/RESULTS.md (paraphrases)
- Malay paraphrases: the Malay patterns were not widened, and 1 of 6 held-out Malay paraphrases was caught
- Malay rewrites: every "print this instead" template is in English only
- Rewrite, typed check and fix pack on real packs: tested on mock packs and typed lines only (0 real packs)
- Small-print tag (marking fine print the reader skipped): cut until real packs exist to tune it
- Future-performance claims such as "net zero by 2040" (Article 6(2)(d)): not checked
- Logo and seal recognition by image: only printed words are read
- Chinese-script claims: not covered
- Annex I quotes not yet machine-checked against the EUR-Lex text on the demo laptop (run setup.ps1 with internet)

## Built since v0.1

These were on the v0.1 not-yet list and now exist (tested on mock packs only):

- Comparison mode (C): counts flagged wording on two packs; it never ranks them
- Offline HTML report (S): frozen frame with the boxes, flags, quotes, the image SHA-256 and the rulebook hashes; no network
- Two-half capture (H) for tall packs, and a glare retry (1.5x re-read) with a tilt hint
- Packaging script (scripts/package.py, PyInstaller 6.6.0) and a 60-second rehearsal tool (tools/rehearse.py)
- Rewrite and Prove (R), Type to Check (T) and Pack the Fix (P): see the next section

## Rewrite and Prove, Type to Check, Pack the Fix

Built for v0.3 and tested on mock packs and typed lines only:

- R shows what to print instead of each flagged line. The rewrite is a template with blanks ([__], [evidence], [test standard] and others) for numbers and documents only the trader holds. GreenRay cannot see that evidence; whether it is enough is for a lawyer to decide.
- Before a rewrite is shown, GreenRay fills its blanks with sample values and runs it through the same 31 rules. That check only means none of our rules fires on the new text. It says nothing about other law, and nothing about whether the claim is true.
- If the rewrite would itself be flagged by another rule, it is withheld and the panel says why. For points 4c, 10a and the invented 2a labels there is no alternative wording: the panel says to remove it.
- The templates are generic. The packaging and point 4b templates say "recycled", which fits only a recycled-content claim; a trader with a different proof changes that word.
- The preview is the webcam photo with the flagged lines struck through and the rewrites drawn below. It is not print artwork, and every preview says so.
- Each flag shows where it comes from: the pixels (crop SHA-256), the rule, the Annex I quote, the EUR-Lex link, the quote check status and the rulebook hash. The quote check line says plainly that the machine check against EUR-Lex has not yet run on the demo laptop.
- T checks typed wording against the same 31 rules, by drawing it as a clean image and reading it. Its evidence chain says "Pixels: none: typed text, not a pack photo". A typed check says nothing about the printed pack.
- P saves a folder on this laptop: the preview (PNG and PDF), one card per flag, a letter asking the supplier for the evidence each blank needs, and SHA-256 checksums. The letter is a template with [supplier name] and [your name] blanks. GreenRay sends nothing; it opens the folder and stops.
- We have not measured how long a lawyer or a supplier takes to read a card or the letter.
- The R, T and P timings in docs/RESULTS.md were measured in the cloud development container, not on the demo laptop.

## Out of scope

- Legal advice or a compliance verdict
- Checking whether a claim is true: that needs evidence a camera cannot see
- Measuring or reducing CO2 emissions: GreenRay claims no emissions impact
- Cloud services, language models or any network call while running
- Face detection or tracking
- Naming or shaming real brands: every mock pack and RED test label is team-made
- Ranking one pack above another: comparison mode only counts flagged wording
- Print artwork: the rewrite preview is a marked-up webcam photo
- Writing the final claim: rewrites are templates; the trader fills the blanks and a lawyer decides
- Sending anything: the supplier letter is saved as a file; GreenRay never emails or uploads it

## Known limitations found while building

- The OCR model often drops spaces ("Carbonneutral"). Rules ignore spaces inside a pattern and accept a claim glued to a neighbour word ("Ourcarbon neutral"), but only when the glued-on part is 4+ letters and the pattern 6+ letters, so a short claim glued to a short word can still be missed.
- Match boxes inside an OCR line are estimated from character positions, so a box can be a few pixels off the printed word.
- Bare "green" and bare "hijau" are never flagged (colours and flavours), so "green" used alone as a claim is missed on purpose.
- Seal-like wording is AMBER: GreenRay cannot tell who stands behind a seal. Only labels the team invented for testing are RED.
- The network guard hooks Python sockets, DNS lookups and HTTP clients, plus a Python audit hook for raw sockets. Native code (ONNX Runtime, Qt) and child processes are not hooked; GreenRay never asks them to use the network, and the full proof is running with Wi-Fi off.
- Mock packs are team-made and printed cleanly. Results on them are a self-check, not an accuracy figure.
- The glare retry helps only a little: in a probe on small printed text it raised OCR confidence slightly, and it does not rescue a blurred pack (the blurred mock stays UNREADABLE, as it should).
- The tilt hint appears when any phrase reads below 0.60, so it can also show on a sharp pack with a small low-confidence fragment.
- Two-half capture joins two frames; a claim split across the join is read as two pieces and can be missed.
- The OCR can miss text completely: fine print too small or too blurred to detect, and a heavily shaken photo, can leave a claim out of what was read, and the screen can then say NOTHING FLAGGED. That screen lists every line read and says that a claim missing from them was too small or blurred to read; move closer and scan again.
- Under heavy blur the OCR can read a claim as confident nonsense. If no clearly read line holds a known English or Malay word, the scan is UNREADABLE, but nonsense next to a readable brand name can still pass.
- The known-word list (rulebook/words.txt) comes from wordfreq (Creative Commons BY-SA licence, credited in sources.md) and holds common English and Malay words only; a pack whose text has no such word (a brand name only, or another language) shows UNREADABLE instead of NOTHING FLAGGED.
- "Lestari" is Malay for sustainable and also a common name. Company names, addresses and some given names ("Dewi Lestari") are skipped, but other names and brands that contain it are still flagged RED.
- Bare "eco" ("Eco mode") is AMBER on purpose: GreenRay cannot tell a function name from a claim.
- "Net zero" on its own is flagged, but "net zero by 2040", "net zero target" and similar future or company targets are not (they fall under Article 6(2)(d), which GreenRay does not check).
- The point 4a word families ("kind to the planet", "planet-safe", "planet-conscious" and similar) were built from 12 team-written dev phrases. They are exact patterns, never fuzzy, and none of the 32 team-written look-alike phrases is flagged, but other phrasings ("protects the planet", "environmentally responsible") are still missed.
- When one claim and its rewrite span two stacked lines, the rewrite is shown once for both lines.
- A pack held upside down or sideways is turned upright and read a second time, which adds one OCR pass; a webcam image that is mirrored and reads weakly is read a second time mirrored. Both happen only when the first reading shows the need.

## Gate status

Gates run in the cloud development container (Linux, no webcam, no Windows):
all automated tests, the mock-pack self-check, the speed benchmark, the Linux
packaged build and the rehearsal. Gates that need the demo laptop are
pending, and nothing here claims they passed:

- Real packs (Module 8 / final check): 0 real packs exist. Photograph and label at least 10, then run tools/eval_real.py. No accuracy figure until then.
- Webcam (Modules 1, 9): autofocus and auto exposure by default (the fixed locks left packs blurry on a laptop camera and are now only used with --lock-camera), unplug/replug, the glossy-bottle tilt hint and the two-half capture on a real webcam.
- Wi-Fi off (Module 6): run the app with Wi-Fi off and confirm logs/net.log stays empty.
- Windows setup (Module 0): setup.ps1 from a clean Windows 11 account.
- Windows packaged build (Module 12): scripts/package.py on the laptop (or the GreenRay-windows download from the Windows build workflow), then dist/GreenRay/GreenRay.exe on a clean account with Wi-Fi off. The workflow's smoke test passes on GitHub's Windows machine; that is not the demo laptop.
- Demo flow (Module 13): under 90 seconds by hand on the laptop, recorded once on a phone.
- Annex I quotes: machine check against the downloaded EUR-Lex text (setup with internet). Point 2a's wording ("that" or "which") must be checked word for word.
- Rewrites, typed check and fix pack on real packs: not run (0 real packs). tools/check_rewrites.py reports the real-pack line as not run until they exist.

Checks for the v0.3 features, run in the cloud container and written to docs/RESULTS.md: tools/check_paraphrases.py (point 4a paraphrases, look-alikes and traps), tools/check_rewrites.py (every rewrite re-checked, evidence chain, cards, R speed), tools/check_typecheck.py (typed text agrees with a scan, keystroke speed) and tools/check_fixpack.py (fix pack files, checksums, letter, P speed).

tools/final_check.py lists every failing check; it prints ALL CHECKS PASSED only when none fail.

## Read aloud before any judge interaction

"We have built a working prototype that reads a package through the webcam, offline, and marks wording restricted by the EU green-claims law with the exact rule. We have not yet tested it on real shop products, and the Windows packaged build is not yet tested on this laptop. Our demo shows the rule engine on our mock packs and on any pack you choose. If you ask us for an accuracy figure on real products, we will tell you it is not ready. The rewrites we show are templates with blanks for evidence only you hold; they are checked against our own rules, and a lawyer decides. We would rather show you what works than pretend."
