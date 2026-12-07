#!/usr/bin/env python3
"""Generate small fixtures for CLI verification (no network)."""
from pathlib import Path

from PIL import Image, ImageDraw

FIX = Path(__file__).resolve().parent / "fixtures"
FIX.mkdir(parents=True, exist_ok=True)


def gradient_rgb(w: int, h: int) -> Image.Image:
    base = Image.new("RGB", (512, 512))
    px = base.load()
    for y in range(512):
        for x in range(512):
            px[x, y] = ((x * 255) // 511, (y * 255) // 511, ((x + y) * 255) // 1022)
    d = ImageDraw.Draw(base)
    d.ellipse((60, 80, 260, 300), fill=(230, 40, 60))
    d.rectangle((300, 200, 470, 420), fill=(20, 200, 120))
    d.line((0, 511, 511, 0), fill=(255, 255, 255), width=6)
    return base.resize((w, h), Image.Resampling.BICUBIC)


def main() -> None:
    gradient_rgb(640, 480).save(FIX / "photo.jpg", quality=90)
    gradient_rgb(3000, 2000).save(FIX / "big.jpg", quality=90)
    gradient_rgb(1000, 1000).save(FIX / "square.jpg", quality=90)
    gradient_rgb(1, 1).save(FIX / "tiny1x1.png")
    gradient_rgb(3, 2).save(FIX / "wide3x2.png")
    gradient_rgb(5000, 1).save(FIX / "row5000x1.png")
    gradient_rgb(1, 5000).save(FIX / "col1x5000.png")

    logo = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(logo)
    d.ellipse((10, 10, 110, 110), fill=(220, 30, 30, 200))
    d.rectangle((40, 40, 80, 80), fill=(30, 30, 220, 255))
    logo.save(FIX / "logo.png")

    bw = Image.new("RGB", (100, 100), (255, 255, 255))
    bw.paste((0, 0, 0), (0, 0, 50, 100))
    bw.paste((128, 128, 128), (50, 0, 75, 100))
    bw.save(FIX / "bw.png")

    (FIX / "empty.bin").write_bytes(b"")
    (FIX / "corrupt.bin").write_bytes(bytes(range(256)) * 8)

    print("fixtures written to", FIX)


if __name__ == "__main__":
    main()
