"""60-second demo rehearsal: speaks the script and drives the app in sync.

    python tools/rehearse.py                 real time, opens the window, speaks the lines
    python tools/rehearse.py --silent        print the lines instead of speaking them
    python tools/rehearse.py --speed 10      ten times faster (tests, quick checks)
    python tools/rehearse.py --camera-file mocks/mock_01_water.png   go through the webcam path

Speech is offline: Windows SAPI through PowerShell on the laptop, espeak on
Linux if installed, otherwise the lines are printed. The app runs the demo
flow from docs/DEMO_SCRIPT.md on the mock packs: a flagged pack (SPACE), print
this instead (R), pack the fix (P), the struck line, the report cards (S),
typed wording (T), the blurred pack. Each step checks the screen the audience
would see. A line that is too long for its slot at 150 words a
minute is reported before the run starts.

Exit code 0 when every step showed the expected screen, 1 otherwise.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field

from _common import ROOT  # noqa: F401  (puts the project on sys.path)

TOTAL_S = 60.0
WORDS_PER_S = 2.5          # 150 words a minute: a calm presenting pace


@dataclass
class Step:
    start: float                 # seconds into the demo
    end: float
    say: str
    action: str | None = None    # scan / rewrite / fixpack / select / report / type
    arg: object = None
    do_at: float | None = None   # when the action happens (default: start)
    expect: str | None = None    # screen the audience should see after the action
    result: dict = field(default_factory=dict)


def script() -> list[Step]:
    """The 60 seconds, in the same words as docs/DEMO_SCRIPT.md."""
    return [
        Step(0, 3, "Green claims the EU now restricts. Watch.", "scan", "mock_01_water.png", do_at=1,
             expect="FLAGGED"),
        Step(3, 8, "Red is restricted. R shows what to print instead.", "rewrite", None, do_at=4,
             expect="REWRITE"),
        Step(8, 15, "P packs the fix: a preview, a letter asking the supplier for the evidence, "
                    "and checksums.", "fixpack", None, do_at=9, expect="FIXPACK"),
        Step(15, 20, "Eco-friendly is struck. The blanks need numbers only you can prove.", "select", 0,
             do_at=16, expect="REWRITE"),
        Step(20, 30, "AI reads the pack. Rules judge. You decide. Every flag traces to your pixels, a "
                     "rule, the Annex I words and the EUR-Lex link.", "report", None, do_at=21,
             expect="REPORT"),
        Step(30, 40, "No pack in hand? Press T and type the wording. Same 31 rules, checked as you "
                     "type.", "type", "Carbon neutral", do_at=32, expect="TYPED"),
        Step(40, 48, "And if it can't read clearly, it refuses to guess.", "scan", "unreadable_blur.png",
             do_at=42, expect="UNREADABLE"),
        Step(48, 60, "A prototype, fully offline: 31 cited rules, tested on our own mock packs, not yet "
                     "on real shop products. A person decides."),
    ]


def check_timing(steps: list[Step]) -> list[str]:
    """Lines that will not fit their slot at WORDS_PER_S, and gaps or overlaps between slots."""
    warnings = []
    for i, s in enumerate(steps):
        need = len(s.say.split()) / WORDS_PER_S
        if need > s.end - s.start:
            warnings.append(f"step {i + 1}: {need:.1f} s of speech in a {s.end - s.start:.0f} s slot")
        if s.do_at is not None and not s.start <= s.do_at < s.end:
            warnings.append(f"step {i + 1}: action at {s.do_at} s is outside its slot")
        if i and steps[i - 1].end != s.start:
            warnings.append(f"step {i + 1}: starts at {s.start} s, previous ends at {steps[i - 1].end} s")
    if steps and steps[-1].end != TOTAL_S:
        warnings.append(f"script ends at {steps[-1].end} s, not {TOTAL_S:.0f} s")
    return warnings


# ---------------------------------------------------------------------------
class Speaker:
    """Offline text-to-speech: SAPI (Windows), espeak (Linux) or print only."""

    def __init__(self, silent: bool = False, rate_factor: float = 1.0):
        self.rate_factor = rate_factor
        self.procs: list[subprocess.Popen] = []
        if silent or rate_factor > 1.5:      # sped-up runs are never spoken
            self.mode = "print"
        elif sys.platform.startswith("win") and shutil.which("powershell"):
            self.mode = "sapi"
        elif shutil.which("espeak-ng") or shutil.which("espeak"):
            self.mode = "espeak"
        else:
            self.mode = "print"

    def say(self, text: str) -> None:
        if self.mode == "sapi":
            quoted = "'" + text.replace("'", "''") + "'"
            cmd = ("Add-Type -AssemblyName System.Speech; "
                   "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                   f"$s.Speak({quoted})")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.procs.append(subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd],
                                               creationflags=flags))
        elif self.mode == "espeak":
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            self.procs.append(subprocess.Popen([exe, "-s", "160", text], stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL))

    def stop(self) -> None:
        for p in self.procs:
            if p.poll() is None:
                p.terminate()


# ---------------------------------------------------------------------------
def run(steps: list[Step], speed: float = 1.0, silent: bool = False, open_report: bool = True,
        camera_file: str | None = None, pipeline=None, show: bool = True) -> tuple[bool, float]:
    """Drive the app through the steps. Returns (all steps ok, wall seconds)."""
    from PySide6.QtCore import QEventLoop, Qt, QTimer
    from PySide6.QtWidgets import QApplication

    from greenray import config, network_guard
    from greenray.app import build_pipeline, load_image, make_main_window
    from greenray.camera import Camera, FileCapture

    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    guard_was_on = network_guard.verify()
    network_guard.install(config.NET_LOG)
    pipeline = pipeline or build_pipeline()
    camera = None
    if camera_file:
        img = load_image(camera_file)
        camera = Camera(capture_factory=lambda _i: FileCapture(img))
        camera.open(0)
    window = make_main_window(pipeline, camera)
    from PySide6.QtGui import QDesktopServices
    real_open = QDesktopServices.openUrl
    if not open_report:
        QDesktopServices.openUrl = staticmethod(lambda _url: True)
    if show:
        window.show()
    speaker = Speaker(silent=silent, rate_factor=speed)
    loop = QEventLoop()
    t0 = time.perf_counter()

    def now() -> float:
        return (time.perf_counter() - t0) * speed

    def log(msg: str) -> None:
        print(f"[{now():5.1f} s] {msg}", flush=True)

    def speak(step: Step) -> None:
        log(f"SAY  {step.say}")
        speaker.say(step.say)

    def act(step: Step) -> None:
        if step.action == "scan":
            log(f"DO   SPACE on {step.arg}")
            if window.type_bar.isVisible():
                window.close_type_bar()
            if camera is not None:
                camera.cap.image = load_image(config.MOCKS_DIR / step.arg)   # swap the pack in front of the lens
                window.new_scan()
                window.scan_camera()
            else:
                window.scan_image(load_image(config.MOCKS_DIR / step.arg))
            state = window.result.state if window.result else "none"
            step.result = {"state": state, "ok": state == step.expect}
        elif step.action == "rewrite":
            log("DO   press R")
            window.toggle_rewrite()
            ok = window.rewrite_mode and window.last_preview is not None
            step.result = {"state": "REWRITE (print this instead)" if ok else "no rewrite shown", "ok": ok}
        elif step.action == "fixpack":
            log("DO   press P")
            from greenray.fixpack import verify
            path = window.pack_fix()
            ok = bool(path and path.is_dir() and not verify(path))
            step.result = {"state": f"FIXPACK {path.name}" if path else "no fix pack", "ok": ok}
        elif step.action == "select":
            log(f"DO   press {step.arg + 1}")
            window.select_flag(step.arg)
            ok = window.overlay.selected == step.arg and window.stack.currentWidget() is window.result_page
            if step.expect == "REWRITE":
                ok = ok and window.rewrite_mode
            step.result = {"state": step.expect if ok else "no flag shown", "ok": ok}
        elif step.action == "report":
            log("DO   press S")
            path = window.save_report()
            cards = path.read_text(encoding="utf-8").count('<section class="card">') if path else 0
            step.result = {"state": f"report {path.name}, {cards} card(s)" if path else "no report",
                           "ok": bool(path and path.is_file() and cards)}
        elif step.action == "type":
            log(f"DO   press T, type '{step.arg}'")
            window.open_type_bar()
            window.type_bar.edit.setText(step.arg)
            result = window.check_typed()
            ok = bool(result and result.source == "typed" and result.state == "FLAGGED")
            step.result = {"state": "TYPED " + (result.state if result else "none"), "ok": ok}
        log(f"SEE  {step.result.get('state')}  ({'ok' if step.result.get('ok') else 'NOT AS SCRIPTED'})")

    def tick() -> None:
        window.setWindowTitle(f"GreenRay rehearsal  {now():4.0f} s / {TOTAL_S:.0f} s")

    timers: list[QTimer] = []

    def later(seconds: float, fn) -> None:
        # Precise timers: Qt's default coarse timers may fire up to 5% early.
        t = QTimer()
        t.setSingleShot(True)
        t.setTimerType(Qt.PreciseTimer)
        t.timeout.connect(fn)
        t.start(int(seconds * 1000 / speed))
        timers.append(t)

    for step in steps:
        later(step.start, lambda s=step: speak(s))
        if step.action:
            later(step.do_at if step.do_at is not None else step.start, lambda s=step: act(s))
    clock = QTimer()
    clock.timeout.connect(tick)
    clock.start(max(50, int(1000 / speed)))
    later(TOTAL_S, loop.quit)
    try:
        loop.exec()
    finally:
        clock.stop()
        wall = time.perf_counter() - t0
        log("STOP")
        speaker.stop()
        window.close()
        QDesktopServices.openUrl = real_open
        print(network_guard.summary_line())
        if not guard_was_on:
            network_guard.uninstall()
    ok = all(s.result.get("ok") for s in steps if s.action)
    return ok, wall


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speed", type=float, default=1.0, help="run N times faster (default 1 = real time)")
    ap.add_argument("--silent", action="store_true", help="print the lines, do not speak them")
    ap.add_argument("--no-open", action="store_true", help="save the report but do not open the browser")
    ap.add_argument("--camera-file", help="serve the packs through the webcam path (FileCapture)")
    ap.add_argument("--hidden", action="store_true", help="do not show the window")
    args = ap.parse_args(argv)

    steps = script()
    warnings = check_timing(steps)
    for w in warnings:
        print("TIMING:", w)
    speaker_mode = Speaker(args.silent, args.speed).mode
    print(f"Rehearsal: {TOTAL_S:.0f} s script, speed x{args.speed:g}, speech: {speaker_mode}")
    ok, wall = run(steps, speed=args.speed, silent=args.silent, open_report=not args.no_open,
                   camera_file=args.camera_file, pipeline=pipeline, show=not args.hidden)
    print("")
    print(f"{'Step':<5}{'Slot':<10}{'Action':<32}{'Screen':<46}OK")
    for i, s in enumerate(steps, 1):
        act = f"{s.action} {s.arg if s.arg is not None else ''}".strip() if s.action else "-"
        print(f"{i:<5}{f'{s.start:.0f}-{s.end:.0f} s':<10}{act:<32}{str(s.result.get('state', '-')):<46}"
              f"{'yes' if s.result.get('ok') or not s.action else 'NO'}")
    target = TOTAL_S / args.speed
    print(f"\nWall time {wall:.1f} s (target {target:.1f} s at x{args.speed:g}).")
    passed = ok and not warnings
    print(f"Rehearsal {'PASS' if passed else 'FAIL'}: "
          + ("every step showed the scripted screen." if ok else "a step did not show the scripted screen.")
          + (f" {len(warnings)} timing warning(s)." if warnings else ""))
    return 0 if passed else 1


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen") if "--hidden" in sys.argv else None
    sys.exit(main())
