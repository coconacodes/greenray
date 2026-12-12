# GreenRay 60-second demo script

Setup on the table: laptop with Wi-Fi OFF (icon visible), USB webcam on a stand
under a lamp, a basket of real shop products that carry green claims, one
clean pack (e.g. green tea), the printed hostile questions. App started with
`run_greenray.bat --fullscreen`.

Before any number is spoken, check it against [RESULTS.md](RESULTS.md).

Rehearse with `venv\Scripts\python tools\rehearse.py`: it speaks the eight
lines below (offline Windows voice) and drives the app through the same flow
on the mock packs, with a 60-second clock in the window title. Use `--silent`
to print the lines instead. The spoken lines live in `tools/rehearse.py`; a
test checks they match this file word for word.

## Read aloud before any judge interaction

"We have built a working prototype that reads a package through the webcam,
offline, and marks wording restricted by the EU green-claims law with the exact
rule. We have not yet tested it on real shop products, and the Windows
packaged build is not yet tested on this laptop. Our demo shows the rule engine on our mock packs and on any pack you
choose. If you ask us for an accuracy figure on real products, we will tell you
it is not ready. The rewrites we show are templates with blanks for evidence
only you hold; they are checked against our own rules, and a lawyer decides.
We would rather show you what works than pretend."

(Once tools/eval_real.py has run on real packs, replace the second sentence
with the measured result from RESULTS.md. Once scripts\package.py has passed on
this laptop, drop the packaged-build clause.)

## The 60 seconds

The one sentence to remember: **"AI reads the pack. Rules judge. You decide.
Every flag traces to your pixels, a rule, the Annex I words and the EUR-Lex
link, and nothing leaves the laptop."**

| Time | Say | Do |
|---|---|---|
| 0-3 s | "Green claims the EU now restricts. Watch." | Pack in the dashed box under the lamp (the water bottle, or the judge's pick). Press SPACE (at about 1 s). |
| 3-8 s | "Red is restricted. R shows what to print instead." | Press R. The claim is struck through on the photo; the band underneath shows the numbered rewrite with its blanks in amber. |
| 8-15 s | "P packs the fix: a preview, a letter asking the supplier for the evidence, and checksums." | Press P. The fix folder opens: rewrite_preview.png and .pdf, supplier_request.txt, cards.html, SHA256SUMS.txt. |
| 15-20 s | "Eco-friendly is struck. The blanks need numbers only you can prove." | Press 1. Point at the side panel: PRINT THIS INSTEAD, the struck wording, the rewrite and its re-check line. |
| 20-30 s | "AI reads the pack. Rules judge. You decide. Every flag traces to your pixels, a rule, the Annex I words and the EUR-Lex link." | Press S. Scroll the report to the card: the crop with its SHA-256, then the six lines (Pixels, Rule, Quote, Source, Checked, Rulebook). |
| 30-40 s | "No pack in hand? Press T and type the wording. Same 31 rules, checked as you type." | Press T, type "Carbon neutral". The flag appears as you type. ESC closes the bar. |
| 40-48 s | "And if it can't read clearly, it refuses to guess." | Tilt a glossy pack into the glare, or press L and load `mocks\unreadable_blur.png`. It shows UNREADABLE with the raw text it read, and the tilt hint. |
| 48-60 s | "A prototype, fully offline: 31 cited rules, tested on our own mock packs, not yet on real shop products. A person decides." | Point to the Wi-Fi-off icon and the footer. Stop. |

Keys: SPACE scan · R print this instead · P pack the fix · T type to check ·
1-9 flag · S save report (with cards) · C compare two packs · H tall pack (two
halves) · L load photo · F11 full screen · ESC close the type bar / leave the
rewrites / cancel / exit comparison.

What the rewrite is, in one breath if asked: "It's the rule's own template,
not generated text. Before it is shown, GreenRay fills the blanks with sample
numbers and checks it against the same 31 rules; if any rule still flags it, no
rewrite is shown. The blanks need evidence a camera can't see, and whether that
evidence is enough is for your lawyer."

If a judge hands you a clean pack: press SPACE. "Nothing flagged by our 31
rules. That's not a certificate, just nothing for a reviewer to check."

If a judge asks to compare two packs, press C: the current result becomes Pack
A, scan Pack B, and the screen counts the flagged wording on each. Say: "This
is not a green ranking. It counts wording to check." ESC goes back.

## Exact lines for the hard moments

- **Item has no claims:** "Good news for that brand: no restricted wording among our 31 rules. That's not a certificate, just nothing for a reviewer to check."
- **Tool missed a word:** "It missed that one. Here's the text it actually read. That gap is exactly why we test on real packs."
- **Tool flagged wrongly:** "That's a false flag, and that's why it says 'check this' and never gives a verdict. A person decides."
- **Cannot read:** "Confidence is below our threshold, so it says unreadable instead of guessing. Let me tilt it away from the light."

## Recovery

| Failure | Say | Do |
|---|---|---|
| Webcam fails | "Switching to the backup camera." | Plug in the USB webcam; `run_greenray.bat --camera 1`. Or press L and load a photo. |
| OCR miss | (line above) | Tilt, rescan. |
| Wrong flag | (line above) | Press the next number to move on. |
| App crash | "Restarting, ten seconds." | Double-click `run_greenray.bat`. Show printed screenshots meanwhile (`docs\screenshots\`). |
| Laptop fails | "Same app on our second laptop." | Second laptop, or the recorded one-take video on a phone. |
| "Compare two" | "Press C: it counts the flagged wording on two packs. It is not a green ranking." | Press C, scan the second pack, ESC to go back. |
| "Is it true?" | "Out of scope: truth needs evidence a camera can't see." | Open "See limits" from a NOTHING FLAGGED screen, or show the Limits slide. |
| Tall pack, text cut off | "It reads tall packs in two halves." | Press H, SPACE for the top half, SPACE for the bottom half. |

## 17 hostile questions

1. **"Is this legal advice?"** "No. It's a pre-check. A person decides."
2. **"Where is the AI?"** "The OCR is a neural model that reads printed text from the camera. The legal verdict is rules, on purpose, because a legal verdict must be explainable."
3. **"Where is the climate?"** "Rule 4c restricts 'carbon neutral' claims based on offsetting. That's a climate claim. It tells buyers a product has no emissions impact when it relies on offsets."
4. **"EcoClaim does this."** "In the cloud, on websites and uploads. Ours is offline, live on physical packs, with a rule citation on every flag."
5. **"How accurate?"** "We haven't measured it on real shop products yet. It passes all 11 of our mock packs, but we made those, so that's not an accuracy figure." (After eval_real.py: read the real-pack line from RESULTS.md.)
6. **"Is it packaged?"** Read the "Packaged build" section of RESULTS.md. If it shows a Windows PASS on this laptop: "Yes, a one-folder Windows build: no Python, no internet." If not: "We run the development build with a one-click launcher; the packaged Windows build is not yet tested on this laptop."
7. **"How many rules?"** "31, each tied to a verified excerpt of the Directive." (Open docs\RULES.md.)
8. **"Does it work on Malay?"** "Five Malay rules, covering phrases such as 'mesra alam', 'lestari' and 'neutral karbon'. Bare 'hijau' isn't flagged because it's usually a colour."
9. **"How fast?"** Read the camera-mode median for THIS laptop from RESULTS.md. If bench.py has not run here: "We haven't timed it on this laptop yet."
10. **"Why not ChatGPT?"** "It needs internet, it can invent a rule, and it can answer differently twice. A legal check must be repeatable."
11. **"How much CO2 does it save?"** "We claim none. It catches misleading climate wording, not emissions."
12. **"It's EU law. Why Malaysia?"** "It applies to anything sold in the EU. The EU bought 30.3 billion euros of Malaysian goods in 2025, and Malaysian factories print the packs."
13. **"What if they have the EU Ecolabel?"** "Then 'eco-friendly' can be lawful. If it reads 'EU Ecolabel' and a licence code, the flag drops to amber: verify the licence."
14. **"Can it tell if a claim is true?"** "No. It checks wording against the law. Truth needs evidence a camera can't see."
15. **"Is the rewrite guaranteed to pass?"** "No. It passes our own 31 rules with sample numbers in the blanks, and nothing more. The blanks need your evidence; your lawyer decides if it is enough."
16. **"Can I print the preview?"** "No: it is stamped 'Rewrite preview on a webcam photo. Not print artwork.' Your designer makes the artwork."
17. **"Did you build this in one day?"** "The prototype, yes, and we label it as one. That's why we show you what's not built."
