#!/usr/bin/env python3
"""Render all fixture variants with img2ascii.py."""
import subprocess, pathlib

HERE = pathlib.Path("/Users/harshit/image-to-ascii/tests/v4_visual")
TOOL = "/Users/harshit/image-to-ascii/img2ascii.py"
FIXTURES = ["portrait", "sphere", "scene", "checker", "color", "photo"]

for name in FIXTURES:
    src = HERE / f"{name}.png"
    if not src.exists():
        print("skip missing", name)
        continue
    for w in (40, 80, 120):
        out = HERE / f"{name}_w{w}.txt"
        subprocess.run(["python3", TOOL, str(src), "-w", str(w), "-o", str(out)], check=True)
    out = HERE / f"{name}_w80_invert.txt"
    subprocess.run(["python3", TOOL, str(src), "-w", "80", "--invert", "-o", str(out)], check=True)
    out = HERE / f"{name}_w80_color.txt"
    subprocess.run(["python3", TOOL, str(src), "-w", "80", "--color", "-o", str(out)], check=True)
    # determinism: render twice
    out2 = HERE / f"{name}_w80_repeat.txt"
    subprocess.run(["python3", TOOL, str(src), "-w", "80", "-o", str(out2)], check=True)
    print("rendered", name)
