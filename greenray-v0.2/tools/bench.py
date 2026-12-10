"""Speed benchmark: time the GreenRay pipeline on the 5 flagged mock packs.

    python tools/bench.py [--runs 30] [--machine "Lenovo IdeaPad 5"] [--no-write]

Two paths are timed, each --runs times (cycling through the 5 packs):
  photo mode    one frame:   OCR + rules           (--image, L key)
  camera mode   three frames: 3 x OCR + vote + rules (SPACE on the webcam);
                the real camera adds about 0.2 s of capture gaps on top.
Writes median / p90 / max to the "Speed" section of docs/RESULTS.md. Refuses
to write if the camera-mode median is above 5 s (fix speed first, do not
raise the limit).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, machine_name, percentile, today, write_section  # noqa: E402

from greenray import config  # noqa: E402

PACKS = ["mock_01_water.png", "mock_02_snack.png", "mock_03_soap.png", "mock_04_coffee.png",
         "mock_05_shirt.png"]


def run(pipeline, images, runs: int, frames: int) -> list[float]:
    times = []
    for i in range(runs):
        img = images[i % len(images)]
        t = time.perf_counter()
        pipeline.scan([img] * frames)
        times.append(time.perf_counter() - t)
    return times


def stats(times) -> dict:
    return {"n": len(times), "median": median(times), "p90": percentile(times, 0.9), "max": max(times)}


def main(argv=None, pipeline=None) -> int:
    ap = argparse.ArgumentParser(description="Time the GreenRay pipeline")
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--results", type=Path, default=config.RESULTS_PATH)
    ap.add_argument("--machine", default=None)
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)

    from greenray import network_guard
    from greenray.app import build_pipeline, load_image
    network_guard.install()
    t0 = time.perf_counter()
    if pipeline is None:
        pipeline = build_pipeline()
    load_s = time.perf_counter() - t0
    images = [load_image(config.MOCKS_DIR / p) for p in PACKS]
    pipeline.scan(images[0])  # warm-up (first ONNX run allocates buffers)
    photo = stats(run(pipeline, images, args.runs, 1))
    camera = stats(run(pipeline, images, args.runs, 3))
    machine = args.machine or machine_name()

    md = "\n".join([
        "## Speed", "",
        f"- Date: {today()}",
        f"- Machine: {machine}",
        f"- Model load (once, at start-up): {load_s:.2f} s",
        f"- Images: the 5 flagged mock packs, 1280x720, OCR resize to {config.OCR_RESIZE_WIDTH} px wide",
        "",
        "| Path | Runs | Median s | p90 s | Max s |", "|---|---|---|---|---|",
        f"| Photo mode (1 frame) | {photo['n']} | {photo['median']:.2f} | {photo['p90']:.2f} | {photo['max']:.2f} |",
        f"| Camera mode (3 frames + vote) | {camera['n']} | {camera['median']:.2f} | {camera['p90']:.2f} | {camera['max']:.2f} |",
        "",
        "Camera mode excludes the ~0.2 s of capture gaps between the three webcam frames.",
    ])
    print(md)
    print(network_guard.summary_line())
    if camera["median"] > config.BENCH_MAX_MEDIAN_S:
        print(f"REFUSED: camera-mode median {camera['median']:.2f} s is above "
              f"{config.BENCH_MAX_MEDIAN_S:.1f} s. Not written. Optimise first.")
        return 1
    if not args.no_write:
        write_section(args.results, "speed", md)
        print(f"Written to {args.results} (section 'speed').")
    return 0


if __name__ == "__main__":
    sys.exit(main())
