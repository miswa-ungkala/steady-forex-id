"""Draw the Steady Forex ID avatar: navy disc, gold ring, four currency
bars climbing gently -- four majors, steady steps, no moonshot.

Stdlib + Pillow only, used once by hand; the trading bot never imports
this. Output is a 512x512 PNG well under the 512 KiB avatar cap.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 512
BG = (10, 26, 54)            # deep navy
RING = (240, 185, 64)        # gold
BARS = [(64, 160, 220), (46, 204, 150), (240, 185, 64), (238, 140, 92)]
LINE = (245, 240, 220)       # warm white


def main() -> int:
    img = Image.new("RGB", (SIZE, SIZE), BG)
    draw = ImageDraw.Draw(img, "RGBA")
    for radius, alpha in [(300, 24), (240, 28), (180, 32)]:
        draw.ellipse([256 - radius, 226 - radius, 256 + radius, 226 + radius],
                     fill=(30, 70, 140, alpha))
    draw.ellipse([18, 18, SIZE - 18, SIZE - 18], outline=RING, width=14)
    # Four bars, each a step higher: EUR, GBP, AUD, CAD taking turns.
    tops = [300, 262, 224, 182]
    for i, (top, colour) in enumerate(zip(tops, BARS)):
        x = 108 + i * 86
        draw.rounded_rectangle([x, top, x + 56, 392], radius=10, fill=colour)
    # A calm rising line over the bars.
    points = [(x, 330 - 0.34 * (x - 90) + 16 * math.sin((x - 90) / 64.0))
              for x in range(90, 430, 4)]
    draw.line(points, fill=LINE, width=11, joint="curve")
    for x, y in (points[0], points[-1]):
        draw.ellipse([x - 13, y - 13, x + 13, y + 13], fill=RING)
    out = Path(__file__).with_name("avatar.png")
    img.save(out, format="PNG", optimize=True)
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
