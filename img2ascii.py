#!/usr/bin/env python3
"""Convert images into dense ASCII art.

The input image is auto-oriented, flattened over a solid background, converted
to grayscale, resized to the character grid with Lanczos filtering, and mapped
through a ramp of characters ordered darkest to lightest.  A single file, no
dependencies beyond Pillow.

Usage:
    python3 img2ascii.py photo.jpg
    python3 img2ascii.py photo.jpg -w 120 --invert -o photo.txt
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import warnings
from typing import Sequence

from PIL import Image, ImageOps, UnidentifiedImageError

# The canonical 70-character ramp, darkest (index 0) to lightest (index 69).
CHARSETS: dict[str, str] = {
    "classic": "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
    "simple": "@%#*+=-:. ",
    "blocks": "\u2588\u2593\u2592\u2591 ",
}

BACKGROUNDS: dict[str, tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
}

MAX_ROWS = 10_000
DEFAULT_WIDTH = 80
DEFAULT_ASPECT = 0.5

# Decompression-bomb warnings would pollute stderr for very large (but valid)
# images; the hard error is still handled cleanly below.
warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning)


class ImageLoadError(Exception):
    """Raised when the input cannot be opened or decoded as an image."""


def _one_line(exc: BaseException) -> str:
    """Collapse an exception message to a single line for clean CLI output."""
    text = " ".join(str(exc).split())
    return text or exc.__class__.__name__


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer value: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def _positive_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid float value: {text!r}") from None
    if math.isnan(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be > 0")
    return value


def _ramp_value(text: str) -> str:
    if len(text) < 2:
        raise argparse.ArgumentTypeError("ramp must contain at least 2 characters")
    return text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="img2ascii.py",
        description="Convert an image to dense ASCII art.",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="OUT",
        help="write the art to OUT (UTF-8) instead of stdout",
    )
    parser.add_argument(
        "-w",
        "--width",
        type=_positive_int,
        default=DEFAULT_WIDTH,
        metavar="WIDTH",
        help="output width in characters (default: 80)",
    )
    parser.add_argument(
        "--aspect",
        type=_positive_float,
        default=DEFAULT_ASPECT,
        metavar="ASPECT",
        help="character height/width ratio (default: 0.5)",
    )
    parser.add_argument(
        "--invert",
        action="store_true",
        help="invert brightness mapping (swap dark and light)",
    )
    parser.add_argument(
        "--charset",
        choices=list(CHARSETS),
        default="classic",
        help="preset character ramp (default: classic)",
    )
    parser.add_argument(
        "--ramp",
        type=_ramp_value,
        metavar="RAMP",
        help="custom ramp, darkest to lightest (overrides --charset)",
    )
    parser.add_argument(
        "--gamma",
        type=_positive_float,
        default=1.0,
        metavar="GAMMA",
        help="gamma applied to luminance before mapping (default: 1.0)",
    )
    parser.add_argument(
        "--bg",
        choices=list(BACKGROUNDS),
        default="white",
        help="background used to flatten transparency (default: white)",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="emit 24-bit ANSI colors per character",
    )
    parser.add_argument("input", help="input image path")
    return parser


def _heic_to_image(path: str) -> Image.Image:
    """Decode HEIC/HEIF with pillow-heif when present, else macOS sips."""
    try:
        import pillow_heif  # type: ignore[import-not-found]
    except ImportError:
        pass
    else:
        try:
            pillow_heif.register_heif_opener()
        except Exception:
            pass
        else:
            try:
                return Image.open(path)
            except Exception:
                pass

    sips = shutil.which("sips")
    if not sips:
        raise ImageLoadError(
            f"cannot read HEIC image {path!r}: install pillow-heif "
            "or run on macOS with the sips tool"
        )
    fd, temp_path = tempfile.mkstemp(prefix="img2ascii-", suffix=".png")
    os.close(fd)
    try:
        result = subprocess.run(
            [sips, "-s", "format", "png", path, "--out", temp_path],
            capture_output=True,
            timeout=120,
        )
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", "replace").strip()
            raise ImageLoadError(
                f"cannot read HEIC image {path!r}: "
                f"{detail or 'sips could not convert it'}"
            )
        with Image.open(temp_path) as image:
            image.load()
            return image.copy()
    except subprocess.TimeoutExpired:
        raise ImageLoadError(
            f"cannot read HEIC image {path!r}: conversion timed out"
        ) from None
    except OSError as exc:
        raise ImageLoadError(
            f"cannot read HEIC image {path!r}: {_one_line(exc)}"
        ) from None
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass


def _open_image_source(path: str) -> Image.Image:
    """Open any Pillow format, falling back to a HEIC decoder when needed."""
    try:
        return Image.open(path)
    except UnidentifiedImageError:
        if os.path.splitext(path)[1].lower() not in (".heic", ".heif"):
            raise
    return _heic_to_image(path)


def load_rgb(path: str, background: str) -> Image.Image:
    """Open an image, orient it, and flatten transparency onto the background."""
    bg = BACKGROUNDS[background]
    try:
        with _open_image_source(path) as image:
            image.load()
            upright = ImageOps.exif_transpose(image)
            has_alpha = (
                upright.mode in ("RGBA", "LA", "PA", "RGBa", "La")
                or "transparency" in upright.info
            )
            if not has_alpha:
                return upright.convert("RGB")
            rgba = upright.convert("RGBA")
    except FileNotFoundError:
        raise ImageLoadError(f"cannot open {path!r}: file not found") from None
    except PermissionError:
        raise ImageLoadError(f"cannot open {path!r}: permission denied") from None
    except UnidentifiedImageError:
        raise ImageLoadError(f"cannot identify image file {path!r}") from None
    except Image.DecompressionBombError:
        raise ImageLoadError(f"image {path!r} is too large to decode safely") from None
    except (OSError, ValueError) as exc:
        raise ImageLoadError(f"cannot read image {path!r}: {_one_line(exc)}") from None

    canvas = Image.new("RGBA", rgba.size, (*bg, 255))
    return Image.alpha_composite(canvas, rgba).convert("RGB")


def compute_rows(image_width: int, image_height: int, width: int, aspect: float) -> int:
    """Rows for the character grid, clamped to [1, MAX_ROWS]."""
    if image_width < 1 or image_height < 1:
        raise ValueError("image has zero width or height")
    rows_float = image_height * (width / image_width) * aspect
    if not math.isfinite(rows_float):
        return MAX_ROWS
    rows = round(rows_float)
    return max(1, min(rows, MAX_ROWS))


def build_mapping(ramp: str, gamma: float, invert: bool) -> list[str]:
    """Map every possible 8-bit luminance value to one ramp character."""
    last = len(ramp) - 1
    mapping: list[str] = []
    for value in range(256):
        level = (value / 255.0) ** gamma
        if invert:
            level = 1.0 - level
        index = int(round(level * last))
        if index < 0:
            index = 0
        elif index > last:
            index = last
        mapping.append(ramp[index])
    return mapping


def render_ascii(
    gray: Image.Image,
    color_image: Image.Image | None,
    width: int,
    rows: int,
    ramp: str,
    gamma: float,
    invert: bool,
) -> str:
    """Render the resized grayscale image as newline-terminated ASCII art."""
    mapping = build_mapping(ramp, gamma, invert)
    gray_data = gray.tobytes()
    lines: list[str] = []

    if color_image is None:
        # Fast path: one-byte ramp characters can be translated in C.
        if all(ord(char) < 256 for char in ramp):
            table = bytes(ord(char) for char in mapping)
            for y in range(rows):
                start = y * width
                row = gray_data[start:start + width]
                lines.append(row.translate(table).decode("latin-1").rstrip(" "))
        else:
            for y in range(rows):
                start = y * width
                row = gray_data[start:start + width]
                lines.append("".join(mapping[value] for value in row).rstrip(" "))
    else:
        rgb_data = color_image.tobytes()
        for y in range(rows):
            start = y * width
            parts: list[str] = []
            for x in range(width):
                char = mapping[gray_data[start + x]]
                if char == " ":
                    parts.append(" ")
                else:
                    offset = (start + x) * 3
                    parts.append(
                        f"\x1b[38;2;{rgb_data[offset]};{rgb_data[offset + 1]};"
                        f"{rgb_data[offset + 2]}m{char}\x1b[0m"
                    )
            lines.append("".join(parts).rstrip(" "))

    return "\n".join(lines) + "\n"


def _error(message: str) -> int:
    print(f"img2ascii.py: error: {message}", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ramp = args.ramp if args.ramp is not None else CHARSETS[args.charset]

    try:
        rgb = load_rgb(args.input, args.bg)
        rows = compute_rows(rgb.width, rgb.height, args.width, args.aspect)
        gray = rgb.convert("L").resize((args.width, rows), Image.Resampling.LANCZOS)
        color_image = (
            rgb.resize((args.width, rows), Image.Resampling.LANCZOS)
            if args.color
            else None
        )
        art = render_ascii(
            gray, color_image, args.width, rows, ramp, args.gamma, args.invert
        )
    except ImageLoadError as exc:
        return _error(str(exc))
    except MemoryError:
        return _error("not enough memory to render this image")
    except (OSError, ValueError, OverflowError) as exc:
        return _error(_one_line(exc))

    if args.output is not None:
        try:
            with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(art)
        except (OSError, ValueError) as exc:
            return _error(f"cannot write {args.output!r}: {_one_line(exc)}")
        print(f"Wrote {args.width}x{rows} ASCII art to {args.output}", file=sys.stderr)
    else:
        try:
            sys.stdout.write(art)
            sys.stdout.flush()
        except BrokenPipeError:
            # The reader closed the pipe (e.g. `img2ascii.py ... | head`).
            # Point stdout at devnull so the interpreter's final flush is quiet.
            try:
                devnull = os.open(os.devnull, os.O_WRONLY)
                os.dup2(devnull, sys.stdout.fileno())
                os.close(devnull)
            except (OSError, AttributeError, ValueError):
                pass
            return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
