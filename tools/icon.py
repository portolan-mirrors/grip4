#!/usr/bin/env python3
"""Draw catalog/_assets/icon.png: a road network motif for this mirror.

Not a PBL or GLOBIO logo (the mirror does not use the publisher's branding).

    python3 tools/icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "catalog" / "_assets" / "icon.png"
S = 4  # supersampling


def main() -> int:
    n = 256 * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=48 * S, fill=(246, 241, 230, 255))
    roads = [  # (points, colour, width) in a 256 grid: local, tertiary, secondary, highway
        ([(20, 200), (90, 170), (140, 190), (236, 150)], (135, 135, 135), 6),
        ([(60, 236), (80, 150), (70, 60), (100, 20)], (135, 135, 135), 6),
        ([(30, 110), (120, 120), (236, 80)], (33, 102, 172), 9),
        ([(170, 236), (150, 150), (180, 70), (170, 20)], (77, 146, 33), 11),
        ([(20, 40), (110, 90), (160, 140), (236, 236)], (178, 24, 43), 16),
    ]
    for pts, colour, w in roads:
        d.line([(x * S, y * S) for x, y in pts], fill=colour + (255,), width=w * S, joint="curve")
    img.resize((256, 256), Image.LANCZOS).save(OUT, optimize=True)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
