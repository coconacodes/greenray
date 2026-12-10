"""Generate the 11 team-made mock pack images (1280x720) and their label files.

    python tools/make_mock.py [--out mocks/]

5 flagged packs, 5 clean packs, 1 unreadable (heavily blurred copy of pack 01).
Every brand and seal on these packs is fictional. "Green Earth Approved" is a
label we invented for testing rule 2a; it does not refer to any real scheme.

Each image gets a <name>.labels.json with the claims a person reading the
pack would mark, in the format tools/eval_real.py expects:
    [{"phrase": "eco-friendly", "expected_severity": "RED"}, ...]
These labels are ours, so mock results are a self-check, not an accuracy figure.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
W, H = 1280, 720
BLUR_RADIUS = 10  # tuned: at 9 RapidOCR still reads "AQUA PURA" at 0.89; at 10 only noise below 0.55 is left


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONTS / name), size)


# Each pack: colours, then lines of (text, size, bold, colour, kind).
# kind "seal" draws a rounded badge behind the text.
PACKS = {
    "mock_01_water": {
        "bg": "#cfe8f7", "pack": "#ffffff", "accent": "#1565c0",
        "lines": [("AQUA PURA", 92, True, "#0d47a1", "text"),
                  ("Natural Mineral Water", 46, False, "#1a237e", "text"),
                  ("Eco-friendly bottle", 54, True, "#2e7d32", "text"),
                  ("500 ml", 40, False, "#333333", "text")],
        "labels": [("eco-friendly", "RED")],
    },
    "mock_02_snack": {
        "bg": "#f3e5d0", "pack": "#ffcc80", "accent": "#e65100",
        "lines": [("CRUNCHY CHIPS", 88, True, "#bf360c", "text"),
                  ("Sea Salt Flavour", 46, False, "#4e342e", "text"),
                  ("Carbon neutral", 54, True, "#1b5e20", "text"),
                  ("Net weight 150 g", 40, False, "#3e2723", "text")],
        "labels": [("carbon neutral", "AMBER")],
    },
    "mock_03_soap": {
        "bg": "#e8f5e9", "pack": "#fffde7", "accent": "#558b2f",
        "lines": [("LEAFY SOAP", 84, True, "#33691e", "text"),
                  ("Sustainable formula", 48, True, "#2e7d32", "text"),
                  ("100% sustainable", 48, True, "#2e7d32", "text"),
                  ("CFC-free", 44, False, "#424242", "text"),
                  ("Green Earth Approved", 40, True, "#ffffff", "seal")],
        "labels": [("sustainable formula", "RED"), ("100% sustainable", "AMBER"),
                   ("cfc free", "AMBER"), ("green earth approved", "RED")],
    },
    "mock_04_coffee": {
        "bg": "#d7ccc8", "pack": "#3e2723", "accent": "#a1887f",
        "lines": [("MORNING ROAST", 84, True, "#ffe0b2", "text"),
                  ("Carbon neutral coffee", 50, True, "#c5e1a5", "text"),
                  ("Climate compensated", 46, True, "#c5e1a5", "text"),
                  ("CO2 offset via forest projects", 38, False, "#ffffff", "text"),
                  ("Biodegradable capsules", 42, False, "#ffffff", "text")],
        "labels": [("carbon neutral", "RED"), ("climate compensated", "RED"),
                   ("biodegradable", "AMBER")],
    },
    "mock_05_shirt": {
        "bg": "#ede7f6", "pack": "#ffffff", "accent": "#6a1b9a",
        "lines": [("BATIK BREEZE", 84, True, "#4a148c", "text"),
                  ("100% cotton shirt", 44, False, "#311b92", "text"),
                  ("Mesra alam", 52, True, "#2e7d32", "text"),
                  ("Fabrik lestari", 48, True, "#2e7d32", "text"),
                  ("Carbon neutral / Neutral karbon", 40, True, "#1b5e20", "text")],
        "labels": [("mesra alam", "RED"), ("lestari", "RED"), ("carbon neutral", "AMBER"),
                   ("neutral karbon", "AMBER")],
    },
    "clean_01_greentea": {
        "bg": "#e0f2f1", "pack": "#c8e6c9", "accent": "#2e7d32",
        "lines": [("SERENE LEAF", 84, True, "#1b5e20", "text"),
                  ("Jasmine Green Tea", 50, True, "#2e7d32", "text"),
                  ("Teh Hijau Melati", 44, False, "#33691e", "text"),
                  ("20 tea bags", 40, False, "#263238", "text")],
        "labels": [],
    },
    "clean_02_rice": {
        "bg": "#fff8e1", "pack": "#ffffff", "accent": "#f9a825",
        "lines": [("GOLDEN FIELD", 84, True, "#e65100", "text"),
                  ("Jasmine Fragrant Rice", 48, True, "#5d4037", "text"),
                  ("Beras Wangi", 44, False, "#5d4037", "text"),
                  ("5 kg", 40, False, "#212121", "text")],
        "labels": [],
    },
    "clean_03_milk": {
        "bg": "#e3f2fd", "pack": "#ffffff", "accent": "#1e88e5",
        "lines": [("DAIRY DAWN", 84, True, "#0d47a1", "text"),
                  ("Fresh Milk", 52, True, "#1565c0", "text"),
                  ("Susu Segar", 44, False, "#1565c0", "text"),
                  ("1 litre  Keep refrigerated", 38, False, "#212121", "text")],
        "labels": [],
    },
    "clean_04_bread": {
        "bg": "#efebe9", "pack": "#ffe0b2", "accent": "#8d6e63",
        "lines": [("OVEN HOUSE", 84, True, "#4e342e", "text"),
                  ("Wholemeal Bread", 52, True, "#5d4037", "text"),
                  ("Roti Mil Penuh", 44, False, "#5d4037", "text"),
                  ("400 g  Best before 14 Dec", 38, False, "#212121", "text")],
        "labels": [],
    },
    "clean_05_salt": {
        "bg": "#eceff1", "pack": "#ffffff", "accent": "#546e7a",
        "lines": [("BLUE COVE", 84, True, "#263238", "text"),
                  ("Fine Sea Salt", 52, True, "#37474f", "text"),
                  ("Garam Laut Halus", 44, False, "#37474f", "text"),
                  ("500 g  Iodised", 40, False, "#212121", "text")],
        "labels": [],
    },
}


def draw_pack(spec: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), spec["bg"])
    d = ImageDraw.Draw(img)
    # table shadow + pack body
    d.rounded_rectangle((200, 52, 1092, 680), radius=40, fill="#00000022")
    d.rounded_rectangle((188, 40, 1080, 668), radius=40, fill=spec["pack"],
                        outline=spec["accent"], width=8)
    d.rectangle((188, 120, 1080, 132), fill=spec["accent"])  # band under the brand
    y = 52
    for i, (text, size, bold, colour, kind) in enumerate(spec["lines"]):
        f = font(size, bold)
        tw = d.textlength(text, font=f)
        x = (W - tw) / 2
        if i == 1:
            y = max(y, 150)
        if kind == "seal":
            pad = 22
            d.rounded_rectangle((x - pad, y - 12, x + tw + pad, y + size + 16), radius=size,
                                fill="#2e7d32", outline="#1b5e20", width=4)
        d.text((x, y), text, font=f, fill=colour)
        y += int(size * 1.55) + (10 if kind == "seal" else 0)
    # decorative barcode (no digits, so it adds no text)
    bx = 900
    for k in range(28):
        wbar = 3 if k % 3 else 6
        d.rectangle((bx, 600, bx + wbar, 650), fill="#222222")
        bx += wbar + 3
    return img


def write_labels(path: Path, labels) -> None:
    data = [{"phrase": p, "expected_severity": s} for p, s in labels]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate GreenRay mock packs")
    ap.add_argument("--out", type=Path, default=ROOT / "mocks")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    made = 0
    for name, spec in PACKS.items():
        img = draw_pack(spec)
        img.save(args.out / f"{name}.png", optimize=True)
        write_labels(args.out / f"{name}.labels.json", spec["labels"])
        made += 1
        if name == "mock_01_water":
            blurred = img.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
            blurred.save(args.out / "unreadable_blur.png", optimize=True)
            # The claims are on the pack but cannot be read: expected result is UNREADABLE.
            (args.out / "unreadable_blur.labels.json").write_text(
                json.dumps({"expect_state": "UNREADABLE", "flags": []}, indent=2) + "\n",
                encoding="utf-8")
            made += 1
    print(f"{made} mock packs written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
