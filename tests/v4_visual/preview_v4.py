#!/usr/bin/env python3
"""Screenshot-like previews: draw ASCII with a monospace font; check sun roundness."""
import importlib.util, re, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path("/Users/harshit/image-to-ascii/tests/v4_visual")
TOOL = Path("/Users/harshit/image-to-ascii/img2ascii.py")
spec = importlib.util.spec_from_file_location("img2ascii", TOOL)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
RAMP = mod.CHARSETS["classic"]; IDX = {c: i for i, c in enumerate(RAMP)}

FONT = "/System/Library/Fonts/Menlo.ttc"
font = ImageFont.truetype(FONT, 14)
cw, ch = font.getlength("M"), 17  # ~8.4 x 17 => aspect ~2.0

def draw_plain(txt_path, out_path, bg, fg, scale=1):
    lines = Path(txt_path).read_text().splitlines()
    W = int(max(len(l) for l in lines) * cw) + 8
    H = len(lines) * ch + 8
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    for y, line in enumerate(lines):
        d.text((4, 4 + y * ch), line, font=font, fill=fg)
    im.save(out_path)
    return im.size

def draw_ansi(txt_path, out_path, bg=(0, 0, 0)):
    raw = Path(txt_path).read_text()
    pat = re.compile(r"\x1b\[38;2;(\d+);(\d+);(\d+)m(.)\x1b\[0m")
    lines = raw.splitlines()
    W = int(max(len(pat.sub(lambda m: m.group(4), l)) for l in lines) * cw) + 8
    H = len(lines) * ch + 8
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    for y, line in enumerate(lines):
        x = 0
        for m in pat.finditer(line):
            # advance for plain chars (spaces) before this match
            pre = line[x:m.start()]
            plain_pre = re.sub(r"\x1b\[[0-9;]*m", "", pre)
            for _ in plain_pre:
                x += 1
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            d.text((4 + x * cw, 4 + y * ch), m.group(4), font=font, fill=(r, g, b))
            x += 1
    im.save(out_path)
    return im.size

print("default width check:")
r = subprocess.run(["python3", str(TOOL), str(HERE / "portrait2.png")], capture_output=True, text=True)
default_art = r.stdout
explicit = (HERE / "portrait_w80.txt").read_text()
print("  default == -w 80:", default_art == explicit, "| rows:", default_art.count("\n"))

# sun roundness: bright cells (index >= 55) in top 16 rows
lines = (HERE / "scene_w80.txt").read_text().splitlines()
pts = [(x, y) for y, l in enumerate(lines[:16]) for x, c in enumerate(l) if IDX[c] >= 55]
xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
print(f"sun bbox {bw}x{bh} physical ratio {(bh*2)/bw:.2f} (ideal ~1)")

sizes = {}
sizes["portrait_white"] = draw_plain(HERE / "portrait_w80.txt", HERE / "preview_portrait_white.png", (255, 255, 255), (0, 0, 0))
sizes["portrait_invert_black"] = draw_plain(HERE / "portrait_w80_invert.txt", HERE / "preview_portrait_invert_black.png", (0, 0, 0), (220, 220, 220))
sizes["scene_white"] = draw_plain(HERE / "scene_w80.txt", HERE / "preview_scene_white.png", (255, 255, 255), (0, 0, 0))
sizes["scene_black"] = draw_plain(HERE / "scene_w80.txt", HERE / "preview_scene_black.png", (0, 0, 0), (220, 220, 220))
sizes["sphere_white"] = draw_plain(HERE / "sphere_w80.txt", HERE / "preview_sphere_white.png", (255, 255, 255), (0, 0, 0))
sizes["checker_white"] = draw_plain(HERE / "checker_w120.txt", HERE / "preview_checker_white.png", (255, 255, 255), (0, 0, 0))
sizes["color_ansi"] = draw_ansi(HERE / "color_w80_color.txt", HERE / "preview_color.png")
for k, v in sizes.items():
    print(k, v)
