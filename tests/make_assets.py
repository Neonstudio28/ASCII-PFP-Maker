#!/usr/bin/env python3
"""Generate deterministic test images for img2ascii.py."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent / "assets"


def horizontal_gradient(width: int, height: int) -> Image.Image:
    row = Image.frombytes("L", (width, 1), bytes(range(256))[:width] if width <= 256 else bytes(
        round(x * 255 / (width - 1)) for x in range(width)
    ))
    return row.resize((width, height), Image.Resampling.NEAREST).convert("RGB")


def vertical_gradient(width: int, height: int) -> Image.Image:
    column = Image.frombytes("L", (1, height), bytes(
        round(y * 255 / (height - 1)) for y in range(height)
    ))
    return column.resize((width, height), Image.Resampling.NEAREST).convert("RGB")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)

    horizontal_gradient(256, 256).save(ASSETS / "gradient_h_256x256.png")
    vertical_gradient(256, 256).save(ASSETS / "gradient_v_256x256.png")
    horizontal_gradient(256, 1).save(ASSETS / "gradient_h_256x1.png")

    Image.new("RGB", (1, 1), (0, 0, 0)).save(ASSETS / "black_1x1.png")
    Image.new("RGB", (1, 1), (255, 255, 255)).save(ASSETS / "white_1x1.png")
    Image.new("RGB", (1, 1), (128, 128, 128)).save(ASSETS / "gray_128_1x1.png")

    small = Image.new("RGB", (3, 2))
    small.putdata([(0, 0, 0), (128, 128, 128), (255, 255, 255),
                   (255, 255, 255), (128, 128, 128), (0, 0, 0)])
    small.save(ASSETS / "small_3x2.png")

    horizontal_gradient(1000, 10).save(ASSETS / "wide_1000x10.png")
    vertical_gradient(10, 1000).save(ASSETS / "tall_10x1000.png")
    horizontal_gradient(5000, 1).save(ASSETS / "wide_5000x1.png")
    vertical_gradient(1, 5000).save(ASSETS / "tall_1x5000.png")

    Image.new("RGB", (1, 1), (255, 0, 0)).save(ASSETS / "red_1x1.png")

    # Transparency: fully transparent corners, an opaque dark disc, and a
    # semi-transparent red band.
    alpha = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(alpha)
    draw.ellipse((40, 40, 160, 160), fill=(20, 20, 20, 255))
    draw.rectangle((0, 170, 200, 200), fill=(220, 30, 30, 128))
    draw.ellipse((85, 80, 105, 100), fill=(255, 255, 255, 255))
    alpha.save(ASSETS / "alpha_200x200.png")

    # Portrait-like synthetic scene: light background, head, hair, eyes, mouth.
    portrait = Image.new("RGB", (400, 500), (235, 235, 230))
    draw = ImageDraw.Draw(portrait)
    draw.rectangle((0, 380, 400, 500), fill=(60, 70, 90))
    draw.ellipse((90, 80, 310, 400), fill=(180, 150, 130))
    draw.chord((85, 60, 315, 250), 180, 360, fill=(40, 30, 25))
    draw.ellipse((140, 190, 180, 225), fill=(20, 20, 20))
    draw.ellipse((220, 190, 260, 225), fill=(20, 20, 20))
    draw.ellipse((188, 225, 212, 270), fill=(150, 115, 95))
    draw.arc((160, 280, 240, 340), 10, 170, fill=(90, 30, 30), width=8)
    draw.ellipse((165, 350, 235, 385), fill=(120, 80, 70))
    portrait.save(ASSETS / "portrait_400x500.png")
    for suffix, fmt in (("bmp", "BMP"), ("tiff", "TIFF"), ("webp", "WEBP"), ("gif", "GIF")):
        portrait.save(ASSETS / f"portrait_400x500.{suffix}", format=fmt)

    # EXIF orientation 6: pixels are stored landscape but displayed portrait.
    exif_scene = Image.new("RGB", (300, 100), (255, 255, 255))
    ImageDraw.Draw(exif_scene).rectangle((0, 0, 149, 100), fill=(0, 0, 0))
    exif = Image.Exif()
    exif[274] = 6
    exif_scene.save(ASSETS / "exif_rotated_300x100.jpg", exif=exif)

    # Large mixed image: gradient sky plus dark shapes and a bright moon.
    large = horizontal_gradient(3000, 2000)
    draw = ImageDraw.Draw(large)
    draw.rectangle((0, 1300, 3000, 2000), fill=(25, 30, 45))
    draw.ellipse((1050, 700, 1950, 1600), fill=(55, 55, 70))
    draw.ellipse((1400, 950, 1600, 1150), fill=(235, 235, 220))
    draw.polygon([(0, 1300), (700, 500), (1400, 1300)], fill=(35, 40, 55))
    draw.polygon([(1000, 1300), (2000, 600), (3000, 1300)], fill=(45, 45, 60))
    large.save(ASSETS / "large_3000x2000.jpg", quality=88)

    for path in sorted(ASSETS.iterdir()):
        with Image.open(path) as img:
            print(f"{path.name}: {img.width}x{img.height} {img.mode}")


if __name__ == "__main__":
    main()
