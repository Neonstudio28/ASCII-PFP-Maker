#!/usr/bin/env python3
"""Synthetic visual fixtures for img2ascii quality verification."""
import math
from PIL import Image, ImageDraw, ImageFilter

OUT = "/Users/harshit/image-to-ascii/tests/v4_visual"

# ---------------- portrait.png 400x500 ----------------
W, H = 400, 500
img = Image.new("RGB", (W, H), (8, 8, 10))
px = img.load()

# shoulders / torso: broad ellipse low in frame, mid-dark
for y in range(300, H):
    for x in range(W):
        # ellipse centered 200, 560 radius 260x240
        d = ((x - 200) / 260.0) ** 2 + ((y - 560) / 240.0) ** 2
        if d <= 1.0:
            # vertical shading on torso
            v = 70 + int(45 * (1 - (y - 300) / 200.0))
            px[x, y] = (v, v, v)

# neck: rectangle-ish with slight taper
for y in range(280, 360):
    half = 42 - int(6 * (y - 280) / 80.0)
    for x in range(200 - half, 200 + half):
        shade = 120 + int(55 * (1 - abs(x - 200) / half))
        px[x, y] = (shade, shade, shade)

# head: ellipse center (200, 190) radii (105, 135)
cx, cy, rx, ry = 200, 190, 105, 135
for y in range(cy - ry, cy + ry + 1):
    for x in range(cx - rx, cx + rx + 1):
        d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
        if d <= 1.0:
            # radial falloff from a light source up-left of center
            nx, ny = (x - (cx - 30)) / rx, (y - (cy - 35)) / ry
            r = math.sqrt(nx * nx + ny * ny)
            lum = 235 - 150 * min(1.0, r)
            # vertical gradient (forehead brighter than chin)
            lum += 25 * (1 - (y - (cy - ry)) / (2 * ry))
            lum = max(45, min(250, int(lum)))
            px[x, y] = (lum, lum, lum)

# hair mass: dark cap over top/back of head
for y in range(cy - ry - 10, cy + 5):
    for x in range(cx - rx - 12, cx + rx + 12):
        d = ((x - cx) / (rx + 8)) ** 2 + ((y - cy) / (ry + 8)) ** 2
        # only upper region / sides
        if d <= 1.0 and (y < cy - 25 or abs(x - cx) > rx - 22):
            v = 18 + int(30 * max(0.0, 1 - d))
            # a few lighter strands
            if (x * 7 + y * 3) % 23 < 3:
                v += 28
            px[x, y] = (v, v, v)

# eyes: dark ovals
dr = ImageDraw.Draw(img)
for ex in (162, 238):
    dr.ellipse([ex - 17, 168, ex + 17, 188], fill=(25, 25, 28))
# brows
dr.rectangle([142, 152, 185, 158], fill=(30, 30, 33))
dr.rectangle([215, 152, 258, 158], fill=(30, 30, 33))
# nose shadow
dr.polygon([(200, 185), (190, 225), (210, 225)], fill=(150, 150, 150))
# mouth: dark line
dr.ellipse([178, 245, 222, 258], fill=(70, 70, 72))

img = img.filter(ImageFilter.GaussianBlur(1.2))
img.save(f"{OUT}/portrait.png")

# ---------------- sphere.png 400x400 ----------------
W = H = 400
img = Image.new("RGB", (W, H), (25, 25, 30))
px = img.load()
cx, cy, R = 200, 200, 150
for y in range(H):
    for x in range(W):
        dx, dy, dz2 = x - cx, y - cy, R * R - (x - cx) ** 2 - (y - cy) ** 2
        if dz2 >= 0:
            dz = math.sqrt(dz2)
            # light from upper-left
            lx, ly, lz = -0.45, -0.55, 0.70
            nlen = math.sqrt(lx * lx + ly * ly + lz * lz)
            ndotl = (dx / R) * lx / nlen + (dy / R) * ly / nlen + (dz / R) * lz / nlen
            lum = 20 + int(230 * max(0.0, ndotl) ** 1.15)
            lum = min(255, lum)
            px[x, y] = (lum, lum, lum)
img.save(f"{OUT}/sphere.png")

# ---------------- scene.png 600x400 ----------------
W, H = 600, 400
img = Image.new("RGB", (W, H))
px = img.load()
for y in range(H):
    if y < 260:
        # sky gradient: deep blue top -> pale horizon
        t = y / 260.0
        r = int(35 + 175 * t)
        g = int(60 + 150 * t)
        b = int(120 + 110 * t)
        for x in range(W):
            px[x, y] = (r, g, b)
    else:
        # ground: dark green gradient
        t = (y - 260) / 140.0
        v = int(95 - 55 * t)
        for x in range(W):
            px[x, y] = (int(v * 0.45), v, int(v * 0.4))

# sun disc with soft halo
dr = ImageDraw.Draw(img)
for rad in range(70, 30, -4):
    a = int(255 * (1 - (rad - 30) / 45.0))
    dr.ellipse([470 - rad, 90 - rad, 470 + rad, 90 + rad],
               fill=(min(255, 210 + (70 - rad)), min(255, 190 + (70 - rad)), 140))
dr.ellipse([470 - 30, 90 - 30, 470 + 30, 90 + 30], fill=(255, 245, 200))

# mountain silhouettes (two ranges)
dr.polygon([(0, 260), (90, 170), (160, 225), (250, 140), (340, 235), (430, 185),
            (520, 240), (600, 200), (600, 260)], fill=(52, 58, 70))
dr.polygon([(0, 260), (60, 215), (130, 245), (210, 195), (300, 250), (380, 220),
            (470, 255), (560, 225), (600, 250), (600, 260)], fill=(30, 34, 42))
img.save(f"{OUT}/scene.png")

# ---------------- checker.png 200x200 ----------------
W = H = 200
cell = 25
img = Image.new("RGB", (W, H), (245, 245, 245))
dr = ImageDraw.Draw(img)
for gy in range(8):
    for gx in range(8):
        if (gx + gy) % 2 == 0:
            dr.rectangle([gx * cell, gy * cell, (gx + 1) * cell - 1, (gy + 1) * cell - 1],
                         fill=(15, 15, 15))
img.save(f"{OUT}/checker.png")

# ---------------- color.png 400x200 ----------------
W, H = 400, 200
img = Image.new("RGB", (W, H))
dr = ImageDraw.Draw(img)
dr.rectangle([0, 0, 199, 99], fill=(220, 30, 30))      # red
dr.rectangle([200, 0, 399, 99], fill=(30, 200, 40))    # green
dr.rectangle([0, 100, 199, 199], fill=(40, 60, 220))   # blue
dr.rectangle([200, 100, 399, 199], fill=(240, 220, 30))  # yellow
img.save(f"{OUT}/color.png")

print("fixtures written")
