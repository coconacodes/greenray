# GreenRay final checklist

Print this and tape it to the desk. Tick a box only when the evidence named
next to it exists. `tools\final_check.py` checks the first seven automatically.

- [ ] All pytest tests pass — `tools\run_tests.py`, "0 failed" in RESULTS.md
- [ ] Real-pack test run on at least 10 packs, numbers in RESULTS.md — `tools\eval_real.py --dir real_packs`
- [ ] Speed benchmark median ≤ 5 s — `tools\bench.py` on the demo laptop
- [ ] Demo flow rehearsed 20 times, recorded once — `tools\rehearse.py`, then by hand under 90 s, phone recording watched back
- [ ] Network guard verified with Wi-Fi off — scan with Wi-Fi off, `logs\net.log` empty
- [ ] Submission package generated with real numbers only — `tools\make_submission.py`
- [ ] No forbidden phrases in any file — `tools\final_check.py` check 6
- [ ] R, T and P timed on the demo laptop — `tools\check_rewrites.py`, `tools\check_typecheck.py`, `tools\check_fixpack.py`, each with `--machine "<laptop model>, 16 GB"`
- [ ] Backup laptop with the same build, tested
- [ ] Backup camera (USB) tested — `run_greenray.bat --camera 1`
- [ ] Demo basket with 8 real packs, each labelled on the back
- [ ] Printed hostile questions + answers — docs\DEMO_SCRIPT.md
- [ ] Theme change email sent and replied (or fallback prepared)
- [ ] Wi-Fi physically off during demo rehearsal

Forbidden in anything a judge reads: "compliant", "illegal", "world's first",
"99%", "reduces CO₂", "fully packaged", "validated", "certified", "greener".
