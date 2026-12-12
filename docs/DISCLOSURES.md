# GreenRay disclosures

GreenRay is a prototype pre-check. It flags wording on packaging that Directive
(EU) 2024/825 restricts and cites the Annex I point. It is not legal advice and
never gives a compliance verdict. A person decides.

The app's "See limits" panel reads the bullet lists under the "Not yet built"
and "Out of scope" headings below, so keep them current.

## Not yet built (disclosed)

- Test on real retail packs: not run yet, so there is no accuracy figure on real products (tools/eval_real.py is ready)
- Speed on the competition laptop: not measured yet (tools/bench.py is ready)
- Windows packaged build not yet tested: scripts/package.py built and smoke-tested a one-folder build on Linux only. Until it passes on the Windows demo laptop, the demo uses the development build (run_greenray.bat)
- Installer wizard: the packaged build is a folder to copy, not an installer
- Claim classifier for phrasings outside the 31 rules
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

## Out of scope

- Legal advice or a compliance verdict
- Checking whether a claim is true: that needs evidence a camera cannot see
- Measuring or reducing CO2 emissions: GreenRay claims no emissions impact
- Cloud services, language models or any network call while running
- Face detection or tracking
- Naming or shaming real brands: every mock pack and RED test label is team-made
- Ranking one pack above another: comparison mode only counts flagged wording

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
- A pack held upside down or sideways is turned upright and read a second time, which adds one OCR pass; a webcam image that is mirrored and reads weakly is read a second time mirrored. Both happen only when the first reading shows the need.

## Gate status

Gates run in the cloud development container (Linux, no webcam, no Windows):
all automated tests, the mock-pack self-check, the speed benchmark, the Linux
packaged build and the rehearsal. Gates that need the demo laptop are
pending, and nothing here claims they passed:

- Real packs (Module 8 / final check): 0 real packs exist. Photograph and label at least 10, then run tools/eval_real.py. No accuracy figure until then.
- Webcam (Modules 1, 9): manual exposure locks, unplug/replug, the glossy-bottle tilt hint and the two-half capture on a real webcam.
- Wi-Fi off (Module 6): run the app with Wi-Fi off and confirm logs/net.log stays empty.
- Windows setup (Module 0): setup.ps1 from a clean Windows 11 account.
- Windows packaged build (Module 12): scripts/package.py on the laptop, then dist/GreenRay/GreenRay.exe on a clean account with Wi-Fi off.
- Demo flow (Module 13): under 90 seconds by hand on the laptop, recorded once on a phone.
- Annex I quotes: machine check against the downloaded EUR-Lex text (setup with internet). Point 2a's wording ("that" or "which") must be checked word for word.

tools/final_check.py lists every failing check; it prints ALL CHECKS PASSED only when none fail.

## Read aloud before any judge interaction

"We have built a working prototype that reads a package through the webcam, offline, and marks wording restricted by the EU green-claims law with the exact rule. We have not yet tested it on real shop products, and the Windows packaged build is not yet tested on this laptop. Our demo shows the rule engine on our mock packs and on any pack you choose. If you ask us for an accuracy figure on real products, we will tell you it is not ready. We would rather show you what works than pretend."
