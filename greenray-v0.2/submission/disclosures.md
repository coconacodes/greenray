# Disclosures

## Disclosure paragraph

GreenRay v0.2.0 is a prototype. Its 31 rules quote excerpts of Directive (EU) 2024/825, checked by the team against the EUR-Lex Official Journal PDF on 10 December 2026. It has been tested only on 11 team-made mock pack images, not on real retail products, so we report no accuracy figure. It does not check whether a claim is true, does not give legal advice, and does not measure or lower emissions. A vagueness score, a claim classifier and an installer wizard are not built. The Windows packaged build is not yet tested on the demo laptop; the demo runs the development build (run_greenray.bat).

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

## Out of scope

- Legal advice or a compliance verdict
- Checking whether a claim is true: that needs evidence a camera cannot see
- Measuring or reducing CO2 emissions: GreenRay claims no emissions impact
- Cloud services, language models or any network call while running
- Face detection or tracking
- Naming or shaming real brands: every mock pack and RED test label is team-made
- Ranking one pack above another: comparison mode only counts flagged wording

## Known limitations found while building

- The OCR model often drops spaces ("Carbonneutral"). Rules ignore spaces inside a pattern, but a claim glued to the word before it ("Ourcarbon neutral") is missed.
- Match boxes inside an OCR line are estimated from character positions, so a box can be a few pixels off the printed word.
- Bare "green" and bare "hijau" are never flagged (colours and flavours), so "green" used alone as a claim is missed on purpose.
- Seal-like wording is AMBER: GreenRay cannot tell who stands behind a seal. Only labels the team invented for testing are RED.
- The network guard hooks Python sockets, DNS lookups and HTTP clients. Native code (ONNX Runtime, Qt) is not hooked; it makes no network calls in GreenRay, and the full proof is running with Wi-Fi off.
- Mock packs are team-made and printed cleanly. Results on them are a self-check, not an accuracy figure.
- The glare retry helps only a little: in a probe on small printed text it raised OCR confidence slightly, and it does not rescue a blurred pack (the blurred mock stays UNREADABLE, as it should).
- The tilt hint appears when any phrase reads below 0.60, so it can also show on a sharp pack with a small low-confidence fragment.
- Two-half capture joins two frames; a claim split across the join is read as two pieces and can be missed.

## Read aloud before any judge interaction

"We have built a working prototype that reads a package through the webcam, offline, and marks wording restricted by the EU green-claims law with the exact rule. We have not yet tested it on real shop products, and the Windows packaged build is not yet tested on this laptop. Our demo shows the rule engine on our mock packs and on any pack you choose. If you ask us for an accuracy figure on real products, we will tell you it is not ready. We would rather show you what works than pretend."

Full list, kept current: docs/DISCLOSURES.md.
