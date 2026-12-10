"""Guided capture and labelling of real retail packs for tools/eval_real.py.

    python tools/collect_real.py [--dir real_packs] [--camera 0] [--max 50]

For each pack:
  1. Type a short name ("shampoo"). Blank name = finish.
  2. A preview window opens. SPACE captures the front (sharpest of 3 frames).
     B captures the back too (optional). ESC skips the pack.
  3. GreenRay lists the phrases it READ. It does NOT show its own flags, so
     the labels are not anchored on the tool's answer.
  4. For each phrase read, type r (RED), a (AMBER) or Enter (SKIP / no claim),
     judging by docs/RULES.md as a careful reviewer would.
  5. Then type any claim on the pack that the camera did NOT read (this is
     what makes recall honest), with its severity.
Files: real_packs/NN_name.png, NN_name.back.png, NN_name.labels.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT  # noqa: E402

SEVERITY = {"r": "RED", "red": "RED", "a": "AMBER", "amber": "AMBER"}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_") or "pack"


def ask_severity(ask, prompt: str) -> str | None:
    while True:
        ans = ask(prompt).strip().lower()
        if ans in ("", "s", "skip"):
            return None
        if ans in SEVERITY:
            return SEVERITY[ans]
        print("  type r (RED), a (AMBER) or Enter (skip)")


def label_phrases(phrases: list[str], ask=input) -> list[dict]:
    """Ask for a severity per phrase read, then for claims the camera missed."""
    labels = []
    print("\nPhrases the camera read. Label each claim by reading the pack, not the screen:")
    for i, text in enumerate(phrases, 1):
        sev = ask_severity(ask, f"  [{i}] {text!r}  r/a/Enter: ")
        if sev:
            claim = ask(f"      exact claim words in it (Enter = whole phrase): ").strip()
            labels.append({"phrase": claim or text, "expected_severity": sev})
    print("Claims printed on the pack that the camera did NOT read (Enter when done):")
    while True:
        claim = ask("  missed claim: ").strip()
        if not claim:
            break
        sev = ask_severity(ask, "      r/a: ") or "AMBER"
        labels.append({"phrase": claim, "expected_severity": sev})
    return labels


def next_number(out: Path) -> int:
    nums = [int(m.group(1)) for p in out.glob("*.png") if (m := re.match(r"(\d+)_", p.name))]
    return max(nums, default=0) + 1


def capture_with_preview(cam, title: str):
    """Show the camera until SPACE (capture), B (back side too) or ESC (skip)."""
    import cv2
    while True:
        frame = cam.capture_frame()
        if frame is None:
            cam.reconnect()
            continue
        view = frame.copy()
        cv2.putText(view, title, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 3)
        cv2.imshow("GreenRay collect", view)
        key = cv2.waitKey(30) & 0xFF
        if key == 32:
            return cam.capture_three()[0]
        if key == 27:
            return None


def collect_one(cam, pipeline, name: str, out: Path, ask=input, grab=capture_with_preview) -> Path | None:
    import cv2
    stem = f"{next_number(out):02d}_{slug(name)}"
    front = grab(cam, f"{name}: FRONT - SPACE capture, ESC skip")
    if front is None:
        return None
    cv2.imwrite(str(out / f"{stem}.png"), front)
    images = [front]
    if ask("Capture the back too? (y/N): ").strip().lower() == "y":
        back = grab(cam, f"{name}: BACK - SPACE capture, ESC skip")
        if back is not None:
            cv2.imwrite(str(out / f"{stem}.back.png"), back)
            images.append(back)
    phrases = [p["text"] for img in images for p in pipeline.scan(img).phrases]
    labels = label_phrases(phrases, ask)
    path = out / f"{stem}.labels.json"
    path.write_text(json.dumps(labels, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {stem}: {len(labels)} labelled claim(s).")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Photograph and label real packs")
    ap.add_argument("--dir", type=Path, default=ROOT / "real_packs")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--max", type=int, default=50)
    args = ap.parse_args(argv)
    args.dir.mkdir(parents=True, exist_ok=True)

    from greenray import network_guard
    from greenray.app import build_pipeline
    from greenray.camera import Camera
    network_guard.install()
    cam = Camera()
    if not cam.open(args.camera):
        print("No webcam found on indexes 0-2.")
        return 1
    pipeline = build_pipeline()
    done = 0
    try:
        while done < args.max:
            name = input(f"\nPack {done + 1}: name (e.g. 'shampoo'), Enter to finish: ").strip()
            if not name:
                break
            if collect_one(cam, pipeline, name, args.dir):
                done += 1
    finally:
        cam.release()
        try:
            import cv2
            cv2.destroyAllWindows()
        except Exception:
            pass
    print(f"\n{done} pack(s) saved in {args.dir}. Next: python tools/eval_real.py --dir {args.dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
