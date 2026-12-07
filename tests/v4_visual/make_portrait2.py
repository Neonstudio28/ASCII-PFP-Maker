#!/usr/bin/env python3
"""Improved synthetic portrait: bright forehead, hair as top/side mass."""
import math
from PIL import Image, ImageDraw, ImageFilter

OUT = "/Users/harshit/image-to-ascii/tests/v4_visual"
W, H = 400, 500
img = Image.new("RGB", (W, H), (5, 5, 8))
px = img.load()

# shoulders / torso
for y in range(300, H):
    for x in range(W):
        d = ((x - 200) / 270.0) ** 2 + ((y - 565) / 245.0) ** 2
        if d <= 1.0:
            v = 65 + int(50 * (1 - (y - 300) / 200.0))
            px[x, y] = (v, v, v)

# neck
for y in range(275, 365):
    half = 44 - int(6 * (y - 275) / 90.0)
    for x in range(200 - half, 200 + half):
        shade = 115 + int(70 * (1 - abs(x - 200) / half))
        px[x, y] = (shade, shade, shade)

# hair mass first (top cap + side locks); face drawn over it
for y in range(40, 300):
    for x in range(60, 340):
        d = ((x - 200) / 128.0) ** 2 + ((y - 175) / 155.0) ** 2
        if d <= 1.0:
            v = 14 + int(38 * max(0.0, 1 - d))
            if (x * 7 + y * 3) % 29 < 2:
                v += 25
            px[x, y] = (v, v, v)

# face ellipse
cx, cy, rx, ry = 200, 215, 96, 120
for y in range(cy - ry, cy + ry + 1):
    for x in range(cx - rx, cx + rx + 1):
        d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
        if d <= 1.0:
            nx, ny = (x - (cx - 26)) / rx, (y - (cy - 30)) / ry
            r = math.sqrt(nx * nx + ny * ny)
            lum = 262 - 175 * min(1.0, r)
            lum += 20 * (1 - (y - (cy - ry)) / (2 * ry))
            lum = max(40, min(255, int(lum)))
            px[x, y] = (lum, lum, lum)

# side hair locks over the face edge
for y in range(150, 290):
    for x in range(70, 330):
        d = ((x - 200) / 104.0) ** 2 + ((y - 215) / 128.0) ** 2
        if 0.90 <= d <= 1.0 and (x < 150 or x > 250):
            v = 16 + int(22 * (1 - d))
            px[x, y] = (v, v, v)

dr = ImageDraw.Draw(img)
# eyes
for ex in (163, 237):
    dr.ellipse([ex - 16, 192, ex + 16, 210], fill=(22, 22, 25))
# brows
dr.rectangle([143, 176, 184, 182], fill=(28, 28, 31))
dr.rectangle([216, 176, 257, 182], fill=(28, 28, 31))
# nose shadow
dr.polygon([(200, 208), (189, 245), (211, 245)], fill=(155, 155, 155))
# mouth
dr.ellipse([179, 266, 221, 278], fill=(65, 65, 68))

img = img.filter(ImageFilter.GaussianBlur(1.0))
img.save(f"{OUT}/portrait2.png")
print("portrait2 written")
