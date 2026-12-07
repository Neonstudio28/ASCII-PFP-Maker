#!/usr/bin/env python3
"""Generate the ASCII Studio app icon (.icns) from code.

Draws a Big Sur-style rounded square filled with a field of ASCII glyphs and a
bright, accent-lit "A" in the middle. Renders every iconset size and asks
iconutil for the final .icns.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
ICONSET = os.path.join(ASSETS, "ASCII Studio.iconset")

BG_TOP = (26, 31, 44)
BG_BOTTOM = (9, 10, 14)
DIM = (78, 86, 101)
LIGHT = (226, 231, 242)
ACCENT = (90, 169, 255)
ACCENT_HI = (151, 203, 255)

FONT_CANDIDATES = (
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)

A_GLYPHS = "@#%&HNAWM"
FIELD_GLYPHS = ".:-=+*#%"


def _font(px: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                kwargs = {"index": 1} if path.endswith(".ttc") else {}
                return ImageFont.truetype(path, px, **kwargs)
            except OSError:
                continue
    return ImageFont.load_default()


def _in_a(col: int, row: int, cols: int, rows: int) -> tuple[bool, bool]:
    """Return (inside, edge) for a hollow A on a cols x rows grid."""
    cx = (cols - 1) / 2.0
    top = 2
    bottom = rows - 3
    if row < top or row > bottom:
        return False, False
    half = 0.6 + (row - top) * ((cols * 0.36) / (bottom - top))
    dx = abs(col - cx)
    cross = int(top + (bottom - top) * 0.62)
    in_cross = row in (cross, cross + 1)
    inside = dx <= half or in_cross and dx <= half
    edge = abs(dx - half) < 0.8 or in_cross and dx <= half
    return inside, edge


def render(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = round(size * 0.085)
    box = (margin, margin, size - margin, size - margin)
    radius = round(size * 0.2)

    # Vertical gradient clipped to the rounded square.
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(
            round(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)
        )
        gd.line([(0, y), (size, y)], fill=color + (255,))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    # Soft accent glow behind the A.
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx = size // 2
    cy = size // 2
    for i in range(10, 0, -1):
        r = size * (0.16 + i * 0.02)
        alpha = int(5 + (10 - i) * 1.2)
        gdraw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=ACCENT + (alpha,))
    img.alpha_composite(Image.composite(glow, Image.new("RGBA", (size, size)), mask))

    cols, rows = 15, 15
    inner = size - 2 * margin
    cell = inner / cols
    font_px = max(6, int(cell * 0.86))
    font = _font(font_px)

    for row in range(rows):
        for col in range(cols):
            inside, edge = _in_a(col, row, cols, rows)
            if inside:
                glyph = A_GLYPHS[(col * 7 + row * 3) % len(A_GLYPHS)]
                color = ACCENT_HI if edge else LIGHT
                if edge and (col + row) % 5 == 0:
                    color = ACCENT
            else:
                glyph = FIELD_GLYPHS[(col * 5 + row * 11) % len(FIELD_GLYPHS)]
                fade = 1.0 - (abs(col - (cols - 1) / 2) + abs(row - (rows - 1) / 2)) / cols
                color = tuple(round(c * (0.55 + 0.5 * fade)) for c in DIM)
            x = margin + col * cell
            y = margin + row * cell
            draw.text((x + cell / 2, y + cell / 2), glyph, font=font,
                      fill=color + (255,), anchor="mm")

    # Fine inner border for definition.
    draw.rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 26),
                           width=max(1, size // 512))
    return img


def main() -> int:
    os.makedirs(ICONSET, exist_ok=True)
    master = render(1024)
    master.save(os.path.join(ASSETS, "icon_1024.png"))
    sizes = [
        (16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2),
        (256, 1), (256, 2), (512, 1), (512, 2),
    ]
    for base, scale in sizes:
        px = base * scale
        name = f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png"
        master.resize((px, px), Image.Resampling.LANCZOS).save(
            os.path.join(ICONSET, name)
        )
    out = os.path.join(ASSETS, "ASCII Studio.icns")
    subprocess.run(["iconutil", "-c", "icns", ICONSET, "-o", out], check=True)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
