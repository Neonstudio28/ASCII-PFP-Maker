#!/usr/bin/env python3
"""Render ASCII output to PNG using a real monospace font (screenshot-like)."""
from __future__ import annotations

import re
import sys

from PIL import Image, ImageDraw, ImageFont

D = "/Users/harshit/image-to-ascii/tests/v4_visual"
FONT = "/System/Library/Fonts/Menlo.ttc"
ANSI = re.compile(r"\x1b\[38;2;(\d+);(\d+);(\d+)m|\x1b\[0m|.")


def parse(line: str):
    """Yield (char, rgb|None) for visible chars."""
    cur = None
    for m in ANSI.finditer(line):
        tok = m.group(0)
        if tok.startswith("\x1b[38;2;"):
            cur = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        elif tok == "\x1b[0m":
            cur = None
        else:
            yield tok, cur


def render(src: str, dst: str, dark: bool, fg=(235, 235, 235), bg=(16, 16, 16),
           size: int = 13) -> None:
    lines = open(src, encoding="utf-8").read().splitlines()
    font = ImageFont.truetype(FONT, size)
    cw = font.getlength("M")
    ch = size + 3
    img = Image.new("RGB", (int(cw * 130) + 8, ch * len(lines) + 8), bg)
    dr = ImageDraw.Draw(img)
    for y, line in enumerate(lines):
        if "\x1b" in line:
            x = 4
            for tok, rgb in parse(line):
                if tok != " ":
                    dr.text((x, 4 + y * ch), tok, font=font, fill=rgb or fg)
                x += cw
        else:
            dr.text((4, 4 + y * ch), line, font=font, fill=fg)
    img.save(dst)
    print(f"wrote {dst} {img.size}")


if __name__ == "__main__":
    render(f"{D}/out_portrait_w80.txt", f"{D}/preview_portrait_w80_light.png", dark=False,
           fg=(20, 20, 20), bg=(252, 252, 250))
    render(f"{D}/out_portrait_w80.txt", f"{D}/preview_portrait_w80_dark.png", dark=True)
    render(f"{D}/out_portrait_w80_invert.txt", f"{D}/preview_portrait_invert_dark.png", dark=True)
    render(f"{D}/out_scene_w80.txt", f"{D}/preview_scene_w80_light.png", dark=False,
           fg=(20, 20, 20), bg=(252, 252, 250))
    render(f"{D}/out_scene_w80_invert.txt", f"{D}/preview_scene_invert_dark.png", dark=True)
    render(f"{D}/out_sphere_w80.txt", f"{D}/preview_sphere_w80_light.png", dark=False,
           fg=(20, 20, 20), bg=(252, 252, 250))
    render(f"{D}/out_real_photo_w80.txt", f"{D}/preview_real_w80_light.png", dark=False,
           fg=(20, 20, 20), bg=(252, 252, 250))
    render(f"{D}/out_color_quads_w80_color.txt", f"{D}/preview_color_quads.png", dark=True)
