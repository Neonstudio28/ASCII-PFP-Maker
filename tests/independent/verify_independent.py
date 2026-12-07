#!/usr/bin/env python3
"""Independent verification suite for ../../img2ascii.py.

This file deliberately does NOT import img2ascii.  It drives the CLI as a
subprocess and compares its output with an oracle implemented here from the
stated contract, using Pillow only for image decoding/resizing.

Run:
    python3 tests/independent/verify_independent.py

Outputs:
    artifacts/verify_results.tsv   every check, expected vs actual
    artifacts/verify_summary.txt   category table + failures + notes
    assets/verify/                 deterministic test images
    artifacts/verify/              outputs produced during the run

Exit status: 0 if every contract check passes (notes are allowed), 1 otherwise.
"""

from __future__ import annotations

import ast
import hashlib
import math
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SCRIPT = ROOT / "img2ascii.py"
README = ROOT / "README.md"
ASSETS = HERE / "assets" / "verify"
ART = HERE / "artifacts" / "verify"
PY = sys.executable
ESC = "\x1b"
LANCZOS = Image.Resampling.LANCZOS

# ---------------------------------------------------------------------------
# Contract constants, written independently from the source.
# ---------------------------------------------------------------------------
CLASSIC = (
    "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
)
SIMPLE = "@%#*+=-:. "
BLOCKS = "\u2588\u2593\u2592\u2591 "
RAMPS = {
    "classic": CLASSIC,
    "simple": SIMPLE,
    "blocks": BLOCKS,
    "custom4": "@#. ",
    "custom2": "@.",
    "space01": " 01",
    "long300": "".join(chr(33 + (i % 90)) for i in range(300)),
}
BACKGROUNDS = {"black": (0, 0, 0), "white": (255, 255, 255)}

CHECKS: list[dict] = []


# ---------------------------------------------------------------------------
# Check recording / reporting
# ---------------------------------------------------------------------------
def add(
    category: str,
    name: str,
    cmd: str,
    expected,
    actual,
    ok: bool,
    severity: str = "contract",
    detail: str = "",
) -> None:
    CHECKS.append(
        {
            "id": f"C{len(CHECKS) + 1:04d}",
            "category": category,
            "name": name,
            "cmd": cmd,
            "expected": expected,
            "actual": actual,
            "ok": bool(ok),
            "severity": severity,
            "detail": detail,
        }
    )


def snippet(text: str, limit: int = 240) -> str:
    text = text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    if len(text) > limit:
        return text[:limit] + f"...[{len(text)} chars]"
    return text


def diff_snippet(expected: str, actual: str, window: int = 80) -> str:
    if expected == actual:
        return "identical"
    for i, (a, b) in enumerate(zip(expected, actual)):
        if a != b:
            lo = max(0, i - window // 2)
            hi = i + window // 2
            return (
                f"first diff at char {i}: expected {expected[lo:hi]!r}, "
                f"actual {actual[lo:hi]!r}"
            )
    return f"length mismatch: expected {len(expected)}, actual {len(actual)}"


def cmdline(args) -> str:
    # The suite runs with cwd=tests/independent, so ../img2ascii.py is the
    # exact relative path to the script under test.
    return shlex.join(["python3", "../img2ascii.py", *[str(a) for a in args]])


# ---------------------------------------------------------------------------
# Subprocess driver
# ---------------------------------------------------------------------------
def run(args, *, env_extra=None, timeout=120, text=True):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("PYTHONPATH", None)
    if env_extra:
        for key, value in env_extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
    return subprocess.run(
        [PY, str(SCRIPT), *[str(a) for a in args]],
        capture_output=True,
        text=text,
        encoding="utf-8" if text else None,
        env=env,
        cwd=str(HERE),
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# Oracle
# ---------------------------------------------------------------------------
def oracle_rows(image_width: int, image_height: int, width: int, aspect: float) -> int:
    if image_width < 1 or image_height < 1:
        raise ValueError("zero dimension")
    rows_float = image_height * (width / image_width) * aspect
    if not math.isfinite(rows_float):
        return 10000
    return max(1, min(round(rows_float), 10000))


def oracle_mapping(ramp: str, gamma: float, invert: bool) -> list[str]:
    last = len(ramp) - 1
    mapping: list[str] = []
    for value in range(256):
        level = (value / 255.0) ** gamma
        if invert:
            level = 1.0 - level
        index = int(round(level * last))
        index = max(0, min(index, last))
        mapping.append(ramp[index])
    return mapping


def oracle_rgb(path: Path, bg: str) -> Image.Image:
    """Unconditional RGBA flattening: Pillow applies tRNS/palette transparency."""
    with Image.open(path) as image:
        image.load()
        upright = ImageOps.exif_transpose(image)
        rgba = upright.convert("RGBA")
    canvas = Image.new("RGBA", rgba.size, (*BACKGROUNDS[bg], 255))
    return Image.alpha_composite(canvas, rgba).convert("RGB")


def oracle_render(
    path: Path,
    *,
    width: int = 80,
    aspect: float = 0.5,
    ramp: str = CLASSIC,
    gamma: float = 1.0,
    invert: bool = False,
    bg: str = "white",
    color: bool = False,
) -> tuple[str, int]:
    rgb = oracle_rgb(path, bg)
    rows = oracle_rows(rgb.width, rgb.height, width, aspect)
    gray = rgb.convert("L").resize((width, rows), LANCZOS)
    color_image = rgb.resize((width, rows), LANCZOS) if color else None
    mapping = oracle_mapping(ramp, gamma, invert)
    gray_data = gray.tobytes()
    rgb_data = color_image.tobytes() if color_image is not None else None
    lines: list[str] = []
    for y in range(rows):
        start = y * width
        parts: list[str] = []
        for x in range(width):
            char = mapping[gray_data[start + x]]
            if color and char != " ":
                offset = (start + x) * 3
                parts.append(
                    f"{ESC}[38;2;{rgb_data[offset]};{rgb_data[offset + 1]};"
                    f"{rgb_data[offset + 2]}m{char}{ESC}[0m"
                )
            else:
                parts.append(char)
        lines.append("".join(parts).rstrip(" "))
    return "\n".join(lines) + "\n", rows


# ---------------------------------------------------------------------------
# Asset generation (deterministic)
# ---------------------------------------------------------------------------
def _png_header_only(width: int, height: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


def build_assets() -> None:
    shutil.rmtree(ASSETS, ignore_errors=True)
    shutil.rmtree(ART, ignore_errors=True)
    ASSETS.mkdir(parents=True)
    ART.mkdir(parents=True)

    # 1x1 grayscale values, including the five hand-computed probes.
    for value in (0, 64, 128, 192, 255):
        Image.new("L", (1, 1), value).save(ASSETS / f"gray_{value}_1x1.png")
    Image.new("L", (1, 1), 0).save(ASSETS / "black_1x1.png")
    Image.new("L", (1, 1), 255).save(ASSETS / "white_1x1.png")
    Image.new("RGB", (1, 1), (255, 0, 0)).save(ASSETS / "red_1x1.png")
    Image.new("RGB", (1, 1), (0, 0, 255)).save(ASSETS / "blue_1x1.png")

    # Full 256-level gradient for exact LUT checks.
    gradient = Image.new("L", (256, 1))
    gradient.putdata(list(range(256)))
    gradient.save(ASSETS / "grad_256x1.png")

    # 100x33 gradient with slight vertical variation.
    grad = Image.new("L", (100, 33))
    grad.putdata(
        [
            max(0, min(255, (x * 255) // 99 + ((y % 3) - 1)))
            for y in range(33)
            for x in range(100)
        ]
    )
    grad.save(ASSETS / "grad_100x33.png")

    # Deterministic RGB pattern.
    base = Image.new("RGB", (40, 30))
    base.putdata(
        [
            ((x * 7 + y * 3) % 256, (x * 11) % 256, (y * 13) % 256)
            for y in range(30)
            for x in range(40)
        ]
    )
    for ext, kwargs in [
        ("png", {}),
        ("jpg", {"quality": 92, "subsampling": 0}),
        ("bmp", {}),
        ("tiff", {}),
        ("webp", {"lossless": True}),
        ("gif", {}),
    ]:
        base.save(ASSETS / f"base_40x30.{ext}", **kwargs)

    # Synthetic portrait: light banded background, dark hair, mid face,
    # dark shoulders.  400x500 gives exactly 38 rows at width 60, aspect 0.5.
    portrait = Image.new("RGB", (400, 500))
    draw = ImageDraw.Draw(portrait)
    for x in range(400):
        value = 200 + int(40 * math.sin(x / 40.0))
        draw.line([(x, 0), (x, 499)], fill=(value, value, value))
    draw.ellipse([20, 380, 380, 640], fill=(40, 40, 45))       # shoulders
    draw.rectangle([170, 300, 230, 420], fill=(150, 110, 90))   # neck
    draw.ellipse([120, 80, 280, 340], fill=(180, 140, 120))     # head
    draw.ellipse([110, 60, 290, 240], fill=(25, 20, 20))        # hair
    draw.ellipse([150, 180, 250, 340], fill=(180, 140, 120))    # face
    draw.ellipse([175, 220, 195, 235], fill=(30, 30, 30))       # eye
    draw.ellipse([215, 220, 235, 235], fill=(30, 30, 30))       # eye
    draw.arc([180, 260, 230, 300], 200, 340, fill=(80, 30, 30), width=4)
    portrait.save(ASSETS / "portrait_400x500.png")

    # Alpha / transparency cases.
    rgba = Image.new("RGBA", (2, 1))
    rgba.putdata([(0, 0, 0, 128), (10, 20, 30, 0)])
    rgba.save(ASSETS / "rgba_2x1.png")
    rgba.save(ASSETS / "rgba_2x1.tiff")
    rgba.save(ASSETS / "rgba_2x1.webp", lossless=True)
    rgba.save(ASSETS / "rgba_2x1.bmp")  # BMP drops alpha; still a valid input

    Image.new("RGBA", (1, 1), (0, 0, 0, 128)).save(ASSETS / "semi_black_1x1.png")
    Image.new("RGBA", (1, 1), (255, 255, 255, 128)).save(
        ASSETS / "semi_white_1x1.png"
    )
    Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(ASSETS / "clear_black_1x1.png")

    la = Image.new("LA", (2, 1))
    la.putdata([(0, 128), (255, 0)])
    la.save(ASSETS / "la_2x1.png")

    palette = Image.new("P", (3, 1))
    palette.putpalette(
        [0, 255, 0, 0, 0, 0, 255, 255, 255] + [0, 0, 0] * 253
    )
    palette.putdata([0, 1, 2])
    palette.save(ASSETS / "palette_trans_3x1.png", transparency=0)

    palette2 = Image.new("P", (2, 1))
    palette2.putpalette([0, 255, 0, 0, 0, 0] + [0, 0, 0] * 254)
    palette2.putdata([0, 1])
    palette2.save(ASSETS / "palette_trans_2x1.png", transparency=0)

    rgb_trns = Image.new("RGB", (2, 1))
    rgb_trns.putdata([(255, 0, 0), (0, 0, 255)])
    rgb_trns.save(ASSETS / "rgb_trns_2x1.png", transparency=(255, 0, 0))

    l_trns = Image.new("L", (2, 1))
    l_trns.putdata([0, 255])
    l_trns.save(ASSETS / "l_trns_2x1.png", transparency=0)

    # GIF with a transparent palette index.
    gif_trans = Image.new("P", (2, 1))
    gif_trans.putpalette([0, 0, 0, 255, 255, 255] + [0, 0, 0] * 254)
    gif_trans.putdata([0, 1])
    gif_trans.save(ASSETS / "gif_trans_2x1.gif", transparency=0)

    # Animated GIF: first frame red, second blue.  First frame is the contract.
    frame1 = Image.new("RGB", (20, 10), (255, 0, 0))
    frame2 = Image.new("RGB", (20, 10), (0, 0, 255))
    frame1.save(
        ASSETS / "anim_20x10.gif",
        save_all=True,
        append_images=[frame2],
        duration=100,
        loop=0,
    )

    # CMYK JPEG.
    cmyk = Image.new("CMYK", (40, 30))
    cmyk.putdata(
        [
            ((x * 6) % 256, (y * 8) % 256, ((x + y) * 4) % 256, 0)
            for y in range(30)
            for x in range(40)
        ]
    )
    cmyk.save(ASSETS / "cmyk_40x30.jpg", quality=90)

    # EXIF orientation 6 (stored landscape, displayed portrait).
    rb = Image.new("RGB", (20, 10))
    rb.putdata(
        [
            (255, 0, 0) if x < 10 else (0, 0, 255)
            for y in range(10)
            for x in range(20)
        ]
    )
    exif6 = Image.Exif()
    exif6[274] = 6
    rb.save(ASSETS / "exif6_redblue_20x10.png", exif=exif6)
    rb.save(ASSETS / "exif6_redblue_20x10.jpg", exif=exif6, quality=95)
    rb.save(ASSETS / "exif6_redblue_20x10.webp", exif=exif6, lossless=True)

    exif6_alpha = Image.new("RGBA", (2, 1))
    exif6_alpha.putdata([(0, 0, 0, 128), (10, 20, 30, 0)])
    exif6_alpha.save(ASSETS / "exif6_rgba_2x1.png", exif=exif6)

    # All eight EXIF orientations on a 4x2 image with distinct colors.
    orient = Image.new("RGB", (4, 2))
    orient.putdata(
        [
            (255, 0, 0),
            (0, 255, 0),
            (0, 0, 255),
            (255, 255, 0),
            (0, 0, 0),
            (255, 255, 255),
            (128, 128, 128),
            (0, 255, 255),
        ]
    )
    for value in range(1, 9):
        exif = Image.Exif()
        exif[274] = value
        orient.save(ASSETS / f"orient_{value}_4x2.png", exif=exif)

    # Black/white/black and a 10-color strip for color exactness.
    bwb = Image.new("L", (3, 1))
    bwb.putdata([0, 255, 0])
    bwb.save(ASSETS / "bwb_3x1.png")

    colors = Image.new("RGB", (10, 1))
    colors.putdata(
        [
            (255, 0, 0),
            (0, 255, 0),
            (0, 0, 255),
            (255, 255, 0),
            (0, 255, 255),
            (255, 0, 255),
            (0, 0, 0),
            (255, 255, 255),
            (128, 128, 128),
            (10, 20, 30),
        ]
    )
    colors.save(ASSETS / "colors_10x1.png")

    # Geometry probes.
    for width, height in [
        (1, 1), (2, 1), (1, 2), (3, 2), (2, 3), (5, 1), (1, 5),
        (5, 2), (2, 5), (7, 3), (3, 7), (100, 33), (33, 100),
        (100, 50), (50, 100), (256, 256), (400, 500), (10, 1000),
        (1000, 10),
    ]:
        Image.new("L", (width, height), 128).save(
            ASSETS / f"dim_{width}x{height}.png"
        )

    wide = Image.new("L", (5000, 1))
    wide.putdata([(x * 255) // 4999 for x in range(5000)])
    wide.save(ASSETS / "wide_5000x1.png")

    tall = Image.new("L", (1, 5000))
    tall.putdata([(y * 255) // 4999 for y in range(5000)])
    tall.save(ASSETS / "tall_1x5000.png")

    # 3000x2000 JPEG for timing / README claim.
    band = Image.linear_gradient("L").resize((3000, 2000))
    large = Image.merge(
        "RGB",
        (
            band,
            band.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
            Image.new("L", (3000, 2000), 120),
        ),
    )
    large.save(ASSETS / "large_3000x2000.jpg", quality=85)

    # Non-8-bit / unusual modes.
    high16 = Image.new("I;16", (2, 1))
    high16.putdata([30000, 65535])
    high16.save(ASSETS / "png16_high_2x1.png")
    low16 = Image.new("I;16", (2, 1))
    low16.putdata([0, 255])
    low16.save(ASSETS / "png16_low_2x1.png")

    Image.new("F", (10, 10), 128.5).save(ASSETS / "float_10x10.tiff")
    Image.new("I", (10, 10), 1000).save(ASSETS / "int32_10x10.tiff")

    # Invalid inputs.
    (ASSETS / "corrupt.png").write_bytes(b"not an image\n")
    (ASSETS / "empty.png").write_bytes(b"")
    valid = (ASSETS / "base_40x30.png").read_bytes()
    (ASSETS / "truncated.png").write_bytes(valid[: len(valid) // 2])
    (ASSETS / "bomb_100000.png").write_bytes(_png_header_only(100000, 100000))
    (ASSETS / "zero_0.png").write_bytes(_png_header_only(0, 0))


# ---------------------------------------------------------------------------
# Check groups
# ---------------------------------------------------------------------------
def static_checks() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")

    tree = ast.parse(source)
    found = None
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "CHARSETS":
                found = ast.literal_eval(node.value)
    ok = found == {"classic": CLASSIC, "simple": SIMPLE, "blocks": BLOCKS}
    add(
        "static",
        "source CHARSETS equals contract ramps",
        "ast.literal_eval(img2ascii.py:CHARSETS)",
        "classic=70 chars, simple=10, blocks=5, exact bytes",
        f"match={ok}, lengths={[len(v) for v in (found or {}).values()]}",
        ok,
    )
    add(
        "static",
        "classic ramp is exactly 70 characters",
        "len(CLASSIC)",
        70,
        len(CLASSIC),
        len(CLASSIC) == 70,
    )
    add(
        "static",
        "classic ramp final character is a space",
        "CLASSIC[-1]",
        "' '",
        repr(CLASSIC[-1]),
        CLASSIC[-1] == " ",
    )
    add(
        "static",
        "README ramp code block equals contract classic ramp",
        "README.md first ``` block",
        "exactly the 70-char classic ramp including trailing space",
        f"len={len(_readme_ramp(readme))}, equal={_readme_ramp(readme) == CLASSIC}",
        _readme_ramp(readme) == CLASSIC,
    )

    try:
        ast.parse(source, feature_version=(3, 10))
        ok310 = True
        detail = "parses with Python 3.10 grammar"
    except SyntaxError as exc:
        ok310 = False
        detail = f"{type(exc).__name__}: {exc}"
    add(
        "static",
        "README claim: Python 3.10+",
        "ast.parse(source, feature_version=(3, 10))",
        "no SyntaxError",
        detail,
        ok310,
    )

    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    add(
        "static",
        "README claim: only Pillow beyond stdlib (no NumPy)",
        "AST import scan",
        "PIL present; numpy/cv2/requests absent",
        f"imports={sorted(imports)}",
        "PIL" in imports
        and not ({"numpy", "cv2", "requests", "scipy"} & imports),
    )


def _readme_ramp(readme: str) -> str:
    match = re.search(r"```\n(.*?)\n```", readme, re.DOTALL)
    return match.group(1) if match else ""


def help_checks() -> None:
    for flag in ("-h", "--help"):
        result = run([flag])
        stdout = result.stdout
        ok = (
            result.returncode == 0
            and result.stderr == ""
            and stdout.startswith("usage: img2ascii.py")
        )
        add(
            "help",
            f"{flag} exits 0 with usage on stdout",
            cmdline([flag]),
            "rc=0, stderr empty, starts 'usage: img2ascii.py'",
            f"rc={result.returncode}, stderr={snippet(result.stderr)!r}, "
            f"first={snippet(stdout.splitlines()[0] if stdout else '')!r}",
            ok,
        )

    result = run(["--help"])
    usage_line = result.stdout.splitlines()[0] if result.stdout else ""
    expected_usage = (
        "usage: img2ascii.py [-h] [-o OUT] [-w WIDTH] [--aspect ASPECT] "
        "[--invert]"
    )
    add(
        "help",
        "usage line matches contract prefix",
        cmdline(["--help"]),
        expected_usage,
        usage_line,
        usage_line.startswith(expected_usage),
    )
    for option in (
        "-o, --output OUT",
        "-w, --width WIDTH",
        "--aspect ASPECT",
        "--invert",
        "--charset {classic,simple,blocks}",
        "--ramp RAMP",
        "--gamma GAMMA",
        "--bg {black,white}",
        "--color",
        "-h, --help",
    ):
        add(
            "help",
            f"help lists {option}",
            cmdline(["--help"]),
            "option present",
            "present" if option in result.stdout else "MISSING",
            option in result.stdout,
        )


def mapping_checks() -> None:
    # Harness sanity: the 256x1 asset must survive the pipeline unchanged.
    with Image.open(ASSETS / "grad_256x1.png") as image:
        resized = image.convert("L").resize((256, 1), LANCZOS)
    add(
        "mapping",
        "harness: 256x1 gradient resizes to identity",
        "Pillow: grad_256x1.convert('L').resize((256,1),LANCZOS)",
        "bytes 0..255",
        f"identity={resized.tobytes() == bytes(range(256))}",
        resized.tobytes() == bytes(range(256)),
        severity="harness",
    )

    for ramp_name, ramp in RAMPS.items():
        for gamma in (1.0, 2.2, 0.5):
            args = [
                "assets/verify/grad_256x1.png",
                "-w", "256",
                "--aspect", "1",
                "--ramp", ramp,
                "--gamma", str(gamma),
            ]
            result = run(args)
            line = result.stdout[:-1] if result.stdout.endswith("\n") else result.stdout
            actual = line.ljust(256)
            expected = "".join(oracle_mapping(ramp, gamma, False))
            ok = (
                result.returncode == 0
                and result.stderr == ""
                and len(line) <= 256
                and actual == expected
            )
            add(
                "mapping",
                f"exact 256-level LUT: {ramp_name}, gamma={gamma}",
                cmdline(args),
                snippet(expected),
                f"rc={result.returncode}, {diff_snippet(expected, actual)}, "
                f"stderr={snippet(result.stderr)!r}",
                ok,
            )

            # Invert must be the exact character-order reversal.
            args_inv = args + ["--invert"]
            result_inv = run(args_inv)
            line_inv = (
                result_inv.stdout[:-1]
                if result_inv.stdout.endswith("\n")
                else result_inv.stdout
            )
            actual_inv = line_inv.ljust(256)
            last = len(ramp) - 1
            expected_inv = "".join(
                ramp[last - int(round(((v / 255.0) ** gamma) * last))]
                for v in range(256)
            )
            ok_inv = (
                result_inv.returncode == 0
                and result_inv.stderr == ""
                and len(line_inv) <= 256
                and actual_inv == expected_inv
            )
            add(
                "mapping",
                f"invert is exact char reversal: {ramp_name}, gamma={gamma}",
                cmdline(args_inv),
                snippet(expected_inv),
                f"rc={result_inv.returncode}, "
                f"{diff_snippet(expected_inv, actual_inv)}, "
                f"stderr={snippet(result_inv.stderr)!r}",
                ok_inv,
            )


def one_pixel_checks() -> None:
    result = run(["assets/verify/black_1x1.png"])
    lines = result.stdout.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and len(lines) == 40
        and all(line == "$" * 80 for line in lines)
    )
    add(
        "one-pixel",
        "black 1x1 default -> 40 lines x 80 '$'",
        cmdline(["assets/verify/black_1x1.png"]),
        "40 lines, each 80 '$'",
        f"rc={result.returncode}, lines={len(lines)}, "
        f"widths={sorted({len(line) for line in lines})}, "
        f"chars={sorted({c for line in lines for c in line})}",
        ok,
    )

    result = run(["assets/verify/white_1x1.png"])
    add(
        "one-pixel",
        "white 1x1 default -> exactly 40 blank lines",
        cmdline(["assets/verify/white_1x1.png"]),
        repr("\n" * 40),
        f"exact={result.stdout == chr(10) * 40}, len={len(result.stdout)}, "
        f"rc={result.returncode}",
        result.returncode == 0
        and result.stderr == ""
        and result.stdout == "\n" * 40,
    )

    hand = {0: "$", 64: "q", 128: "x", 192: "_", 255: " "}
    for value, char in hand.items():
        args = [
            f"assets/verify/gray_{value}_1x1.png",
            "-w", "1",
            "--aspect", "1",
        ]
        result = run(args)
        # A line consisting only of spaces is trimmed to an empty line.
        expected = (char if char != " " else "") + "\n"
        label = f"hand-computed gray {value} -> {char!r}"
        if char == " ":
            label += " (trimmed to empty line)"
        add(
            "one-pixel",
            label,
            cmdline(args),
            repr(expected),
            repr(result.stdout),
            result.returncode == 0
            and result.stderr == ""
            and result.stdout == expected,
        )

    # Color exactness on single pixels.
    for name, rgb, char in [
        ("red_1x1.png", (255, 0, 0), "O"),
        ("blue_1x1.png", (0, 0, 255), "#"),
    ]:
        args = [f"assets/verify/{name}", "-w", "1", "--aspect", "1", "--color"]
        result = run(args)
        expected = f"{ESC}[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m{char}{ESC}[0m\n"
        add(
            "one-pixel",
            f"color exact escape for {name}",
            cmdline(args),
            repr(expected),
            repr(result.stdout),
            result.returncode == 0
            and result.stderr == ""
            and result.stdout == expected,
        )

    # Interior space must be plain (no escape sequence).
    args = [
        "assets/verify/bwb_3x1.png",
        "-w", "3",
        "--aspect", "1",
        "--color",
    ]
    result = run(args)
    expected = (
        f"{ESC}[38;2;0;0;0m${ESC}[0m "
        f"{ESC}[38;2;0;0;0m${ESC}[0m\n"
    )
    add(
        "one-pixel",
        "color: interior space emitted without escape",
        cmdline(args),
        repr(expected),
        repr(result.stdout),
        result.returncode == 0 and result.stdout == expected,
    )

    # All-space output emits no escapes at all.
    args = [
        "assets/verify/black_1x1.png",
        "--ramp", "  @",
        "-w", "1",
        "--aspect", "1",
        "--color",
    ]
    result = run(args)
    add(
        "one-pixel",
        "color: all-space image emits zero escapes",
        cmdline(args),
        "output '\\n', no ESC",
        f"out={result.stdout!r}, escapes={result.stdout.count(ESC)}",
        result.returncode == 0
        and result.stdout == "\n"
        and ESC not in result.stdout,
    )


def geometry_checks() -> None:
    dims = [
        (1, 1), (2, 1), (1, 2), (3, 2), (2, 3), (5, 1), (1, 5),
        (5, 2), (2, 5), (7, 3), (3, 7), (100, 33), (33, 100),
        (100, 50), (50, 100), (256, 256), (400, 500), (10, 1000),
        (1000, 10),
    ]
    cases: list[tuple[str, int, int, int, float]] = []
    for width, height in dims:
        path = f"assets/verify/dim_{width}x{height}.png"
        for out_width, aspect in [
            (80, 0.5), (1, 0.5), (1, 1.0), (40, 0.25), (120, 1.0)
        ]:
            cases.append((path, width, height, out_width, aspect))
    for width, height in [(100, 33), (100, 50), (50, 100), (400, 500)]:
        cases.append(
            (f"assets/verify/dim_{width}x{height}.png", width, height, 2000, 0.5)
        )
    cases += [
        ("assets/verify/wide_5000x1.png", 5000, 1, 80, 0.5),
        ("assets/verify/wide_5000x1.png", 5000, 1, 2000, 0.5),
        ("assets/verify/tall_1x5000.png", 1, 5000, 80, 0.5),
        ("assets/verify/tall_1x5000.png", 1, 5000, 80, 1e9),
        ("assets/verify/dim_100x33.png", 100, 33, 80, 1e-9),
        ("assets/verify/dim_100x33.png", 100, 33, 80, float("inf")),
        ("assets/verify/large_3000x2000.jpg", 3000, 2000, 80, 0.5),
    ]

    for path, width, height, out_width, aspect in cases:
        args = [
            path,
            "-w", str(out_width),
            "--aspect", repr(aspect),
        ]
        result = run(args)
        expected_rows = oracle_rows(width, height, out_width, aspect)
        text = result.stdout
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines = lines[:-1]
        too_long = [len(line) for line in lines if len(line) > out_width]
        trailing = [line for line in lines if line != line.rstrip(" ")]
        bad_chars = sorted(
            {
                char
                for line in lines
                for char in line
                if char not in CLASSIC
            }
        )
        ok = (
            result.returncode == 0
            and result.stderr == ""
            and len(lines) == expected_rows
            and not too_long
            and not trailing
            and not bad_chars
            and text.endswith("\n")
        )
        add(
            "geometry",
            f"{Path(path).name} w={out_width} aspect={aspect!r} -> "
            f"{expected_rows} rows",
            cmdline(args),
            f"{expected_rows} rows, width<={out_width}, no trailing spaces, "
            f"final newline",
            f"rc={result.returncode}, rows={len(lines)}, "
            f"too_long={too_long[:3]}, trailing={len(trailing)}, "
            f"bad_chars={bad_chars[:5]}, final_nl={text.endswith(chr(10))}, "
            f"stderr={snippet(result.stderr)!r}",
            ok,
        )

    # Exact width-2000 black block.
    args = ["assets/verify/black_1x1.png", "-w", "2000"]
    result = run(args)
    lines = result.stdout.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    ok = (
        result.returncode == 0
        and len(lines) == 1000
        and all(len(line) == 2000 and set(line) == {"$"} for line in lines)
    )
    add(
        "geometry",
        "width 2000 black -> 1000 exact 2000-char lines",
        cmdline(args),
        "1000 lines, every line exactly 2000 '$'",
        f"rc={result.returncode}, lines={len(lines)}, "
        f"widths={sorted({len(line) for line in lines})[:5]}, "
        f"chars={sorted({c for line in lines for c in line})}",
        ok,
    )

    # Extreme widths must fail cleanly, not traceback.
    for width, label in [
        ("1000000000", "10^9 (MemoryError)"),
        ("999999999999999999999999", "10^24 (OverflowError)"),
    ]:
        args = ["assets/verify/black_1x1.png", "-w", width]
        result = run(args, timeout=60)
        ok = (
            result.returncode == 1
            and result.stdout == ""
            and result.stderr.startswith("img2ascii.py: error: ")
            and "Traceback" not in result.stderr
        )
        add(
            "geometry",
            f"extreme width {label} fails cleanly",
            cmdline(args),
            "rc=1, one-line error, no traceback",
            f"rc={result.returncode}, stderr={snippet(result.stderr)!r}, "
            f"traceback={'Traceback' in result.stderr}",
            ok,
        )


def pipeline_checks() -> None:
    images = [
        "black_1x1.png",
        "white_1x1.png",
        "gray_64_1x1.png",
        "grad_256x1.png",
        "grad_100x33.png",
        "base_40x30.png",
        "portrait_400x500.png",
        "rgba_2x1.png",
        "semi_black_1x1.png",
        "palette_trans_3x1.png",
        "la_2x1.png",
        "rgb_trns_2x1.png",
        "l_trns_2x1.png",
        "bwb_3x1.png",
        "colors_10x1.png",
        "exif6_redblue_20x10.jpg",
        "exif6_redblue_20x10.png",
        "exif6_redblue_20x10.webp",
        "anim_20x10.gif",
        "cmyk_40x30.jpg",
        "base_40x30.bmp",
        "base_40x30.tiff",
        "base_40x30.webp",
        "base_40x30.gif",
        "base_40x30.jpg",
        "float_10x10.tiff",
        "int32_10x10.tiff",
    ]
    options = [
        ([], {}),
        (["--invert"], {"invert": True}),
        (["--gamma", "2.2"], {"gamma": 2.2}),
        (["--gamma", "0.5"], {"gamma": 0.5}),
        (["--charset", "simple"], {"ramp": SIMPLE}),
        (["--charset", "blocks"], {"ramp": BLOCKS}),
        (["--ramp", "@#. "], {"ramp": "@#. "}),
        (["--bg", "black"], {"bg": "black"}),
        (["--color"], {"color": True}),
        (["--color", "--invert"], {"color": True, "invert": True}),
        (["--color", "--gamma", "0.5"], {"color": True, "gamma": 0.5}),
        (
            ["--color", "--charset", "blocks", "--bg", "black"],
            {"color": True, "ramp": BLOCKS, "bg": "black"},
        ),
    ]

    for image_name in images:
        path = ASSETS / image_name
        for extra, kwargs in options:
            for width in (80, 7):
                args = [
                    f"assets/verify/{image_name}",
                    "-w", str(width),
                    *extra,
                ]
                result = run(args)
                expected, rows = oracle_render(path, width=width, **kwargs)
                ok = (
                    result.returncode == 0
                    and result.stderr == ""
                    and result.stdout == expected
                )
                add(
                    "pipeline",
                    f"{image_name} w={width} {' '.join(extra) or 'default'}",
                    cmdline(args),
                    f"rc=0, {rows} rows, oracle match ({len(expected)} chars)",
                    f"rc={result.returncode}, "
                    f"{diff_snippet(expected, result.stdout)}, "
                    f"stderr={snippet(result.stderr)!r}",
                    ok,
                )


def format_checks() -> None:
    formats = [
        "base_40x30.png",
        "base_40x30.jpg",
        "base_40x30.bmp",
        "base_40x30.tiff",
        "base_40x30.webp",
        "base_40x30.gif",
        "cmyk_40x30.jpg",
        "anim_20x10.gif",
        "rgba_2x1.png",
        "rgba_2x1.tiff",
        "rgba_2x1.webp",
        "rgba_2x1.bmp",
        "la_2x1.png",
        "palette_trans_3x1.png",
        "rgb_trns_2x1.png",
        "l_trns_2x1.png",
        "gif_trans_2x1.gif",
        "exif6_redblue_20x10.jpg",
        "exif6_redblue_20x10.png",
        "exif6_redblue_20x10.webp",
        "float_10x10.tiff",
        "int32_10x10.tiff",
        "png16_low_2x1.png",
    ]
    for image_name in formats:
        path = ASSETS / image_name
        for color in (False, True):
            args = [
                f"assets/verify/{image_name}",
                "-w", "40",
                *(["--color"] if color else []),
            ]
            result = run(args)
            expected, rows = oracle_render(path, width=40, color=color)
            ok = (
                result.returncode == 0
                and result.stderr == ""
                and result.stdout == expected
            )
            add(
                "formats",
                f"{image_name} {'color' if color else 'plain'}",
                cmdline(args),
                f"rc=0, {rows} rows, oracle match",
                f"rc={result.returncode}, "
                f"{diff_snippet(expected, result.stdout)}, "
                f"stderr={snippet(result.stderr)!r}",
                ok,
            )

    # Animated GIF must use the first (red) frame, not the second (blue).
    args = [
        "assets/verify/anim_20x10.gif",
        "-w", "2",
        "--aspect", "1",
        "--color",
    ]
    result = run(args)
    first = result.stdout.split("\n")[0]
    ok = (
        result.returncode == 0
        and "38;2;255;0;0m" in first
        and "38;2;0;0;255m" not in result.stdout
    )
    add(
        "formats",
        "animated GIF uses first frame (red, not blue)",
        cmdline(args),
        "first-frame red escapes, no blue",
        f"first={snippet(first)!r}, has_blue={'38;2;0;0;255m' in result.stdout}",
        ok,
    )


def alpha_checks() -> None:
    cases = [
        ("rgba_2x1.png", "white", "n\n"),
        ("rgba_2x1.png", "black", "$$\n"),
        ("semi_black_1x1.png", "white", "n\n"),
        ("semi_black_1x1.png", "black", "$\n"),
        ("semi_white_1x1.png", "black", "x\n"),
        ("semi_white_1x1.png", "white", "\n"),
        ("clear_black_1x1.png", "white", "\n"),
        ("clear_black_1x1.png", "black", "$\n"),
        ("palette_trans_2x1.png", "white", " $\n"),
        ("palette_trans_2x1.png", "black", "$$\n"),
    ]
    for image_name, bg, expected in cases:
        width = "2" if image_name in ("rgba_2x1.png", "palette_trans_2x1.png") else "1"
        args = [
            f"assets/verify/{image_name}",
            "-w", width,
            "--aspect", "1",
            "--bg", bg,
        ]
        result = run(args)
        add(
            "alpha",
            f"{image_name} over {bg}",
            cmdline(args),
            repr(expected),
            repr(result.stdout),
            result.returncode == 0 and result.stdout == expected,
        )

    # Color + alpha over black: exact zero-valued RGB escapes.
    args = [
        "assets/verify/rgba_2x1.png",
        "-w", "2",
        "--aspect", "1",
        "--bg", "black",
        "--color",
    ]
    result = run(args)
    expected = (
        f"{ESC}[38;2;0;0;0m${ESC}[0m"
        f"{ESC}[38;2;0;0;0m${ESC}[0m\n"
    )
    add(
        "alpha",
        "color + alpha over black exact escapes",
        cmdline(args),
        repr(expected),
        repr(result.stdout),
        result.returncode == 0 and result.stdout == expected,
    )

    # EXIF orientation combined with alpha.
    for bg in ("white", "black"):
        args = [
            "assets/verify/exif6_rgba_2x1.png",
            "-w", "1",
            "--aspect", "1",
            "--bg", bg,
        ]
        result = run(args)
        expected, _ = oracle_render(
            ASSETS / "exif6_rgba_2x1.png",
            width=1,
            aspect=1.0,
            bg=bg,
        )
        add(
            "alpha",
            f"EXIF orientation 6 + alpha over {bg}",
            cmdline(args),
            repr(expected),
            repr(result.stdout),
            result.returncode == 0 and result.stdout == expected,
        )


def exif_checks() -> None:
    for value in range(1, 9):
        args = [
            f"assets/verify/orient_{value}_4x2.png",
            "-w", "4",
            "--aspect", "1",
            "--color",
        ]
        result = run(args)
        expected, rows = oracle_render(
            ASSETS / f"orient_{value}_4x2.png",
            width=4,
            aspect=1.0,
            color=True,
        )
        add(
            "exif",
            f"orientation {value} matches Pillow exif_transpose",
            cmdline(args),
            f"rc=0, {rows} rows, oracle match",
            f"rc={result.returncode}, "
            f"{diff_snippet(expected, result.stdout)}, "
            f"stderr={snippet(result.stderr)!r}",
            result.returncode == 0 and result.stdout == expected,
        )

    # Orientation 6 turns stored landscape into portrait: red top, blue bottom.
    for ext in ("jpg", "png", "webp"):
        args = [
            f"assets/verify/exif6_redblue_20x10.{ext}",
            "-w", "10",
            "--aspect", "1",
            "--color",
        ]
        result = run(args)
        lines = result.stdout.split("\n")
        if lines and lines[-1] == "":
            lines = lines[:-1]
        top_colors = (
            [tuple(map(int, m)) for m in re.findall(r"38;2;(\d+);(\d+);(\d+)m", lines[0])]
            if lines
            else []
        )
        bottom_colors = (
            [tuple(map(int, m)) for m in re.findall(r"38;2;(\d+);(\d+);(\d+)m", lines[-1])]
            if lines
            else []
        )
        # JPEG is lossy, so accept dominant red/blue rather than exact values.
        top_red = bool(top_colors) and all(
            r > 200 and g < 50 and b < 50 for r, g, b in top_colors
        )
        bottom_blue = bool(bottom_colors) and all(
            b > 200 and r < 50 and g < 50 for r, g, b in bottom_colors
        )
        ok = (
            result.returncode == 0
            and len(lines) == 20
            and top_red
            and bottom_blue
        )
        add(
            "exif",
            f"orientation 6 {ext}: 20 rows, red top, blue bottom",
            cmdline(args),
            "20 rows; first row dominant red, last row dominant blue",
            f"rc={result.returncode}, rows={len(lines)}, "
            f"top_colors={top_colors[:2]}, bottom_colors={bottom_colors[:2]}",
            ok,
        )


def error_checks() -> None:
    def expect_error(
        name: str,
        args,
        expected_code: int = 1,
        needle: str | None = None,
        timeout: int = 60,
    ) -> None:
        result = run(args, timeout=timeout)
        stderr = result.stderr
        ok = (
            result.returncode == expected_code
            and result.stdout == ""
            and "Traceback" not in stderr
            and stderr.startswith(
                "usage:" if expected_code == 2 else "img2ascii.py: error:"
            )
            and (needle is None or needle in stderr)
        )
        add(
            "errors",
            name,
            cmdline(args),
            f"rc={expected_code}, stdout empty, no traceback"
            + (f", stderr contains {needle!r}" if needle else ""),
            f"rc={result.returncode}, stdout={snippet(result.stdout)!r}, "
            f"stderr={snippet(stderr)!r}, "
            f"traceback={'Traceback' in stderr}",
            ok,
        )

    expect_error(
        "missing input path",
        ["assets/verify/does_not_exist.png"],
        needle="file not found",
    )
    expect_error("directory as input", ["assets/verify"], needle="cannot read")
    expect_error("empty file", ["assets/verify/empty.png"], needle="cannot identify")
    expect_error("corrupt bytes", ["assets/verify/corrupt.png"], needle="cannot identify")
    expect_error("truncated PNG", ["assets/verify/truncated.png"], needle="cannot read")
    expect_error(
        "decompression bomb",
        ["assets/verify/bomb_100000.png"],
        needle="too large to decode safely",
    )
    expect_error(
        "zero-size PNG",
        ["assets/verify/zero_0.png"],
        needle="cannot identify",
    )

    # Unreadable input (skip when running as root).
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        unreadable = ASSETS / "unreadable_1x1.png"
        shutil.copyfile(ASSETS / "black_1x1.png", unreadable)
        os.chmod(unreadable, 0o000)
        try:
            expect_error(
                "unreadable input file",
                ["assets/verify/unreadable_1x1.png"],
                needle="permission denied",
            )
        finally:
            os.chmod(unreadable, 0o644)

    # Symlink loop.
    loop = ART / "loop.png"
    try:
        loop.unlink()
    except FileNotFoundError:
        pass
    loop.symlink_to(loop)
    expect_error("symlink loop", ["artifacts/verify/loop.png"])

    # Bad arguments: argparse exit code 2, usage on stderr, stdout empty.
    bad_args = [
        ("width 0", ["assets/verify/black_1x1.png", "-w", "0"]),
        ("width -5", ["assets/verify/black_1x1.png", "-w", "-5"]),
        ("width not an int", ["assets/verify/black_1x1.png", "-w", "abc"]),
        ("aspect 0", ["assets/verify/black_1x1.png", "--aspect", "0"]),
        ("aspect -1", ["assets/verify/black_1x1.png", "--aspect", "-1"]),
        ("aspect nan", ["assets/verify/black_1x1.png", "--aspect", "nan"]),
        ("gamma 0", ["assets/verify/black_1x1.png", "--gamma", "0"]),
        ("gamma nan", ["assets/verify/black_1x1.png", "--gamma", "nan"]),
        ("ramp 1 char", ["assets/verify/black_1x1.png", "--ramp", "x"]),
        ("ramp empty", ["assets/verify/black_1x1.png", "--ramp", ""]),
        ("bad charset", ["assets/verify/black_1x1.png", "--charset", "nope"]),
        ("bad bg", ["assets/verify/black_1x1.png", "--bg", "gray"]),
        ("no arguments", []),
        (
            "extra positional",
            ["assets/verify/black_1x1.png", "assets/verify/white_1x1.png"],
        ),
    ]
    for name, args in bad_args:
        expect_error(name, args, expected_code=2)

    # Output-path errors.
    expect_error(
        "output path is a directory",
        ["assets/verify/black_1x1.png", "-o", "artifacts/verify"],
        needle="cannot write",
    )
    expect_error(
        "empty output path",
        ["assets/verify/black_1x1.png", "-o", ""],
        needle="cannot write",
    )
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        locked = ART / "locked"
        locked.mkdir(exist_ok=True)
        os.chmod(locked, 0o500)
        try:
            expect_error(
                "unwritable output directory",
                ["assets/verify/black_1x1.png", "-o", "artifacts/verify/locked/x.txt"],
                needle="cannot write",
            )
        finally:
            os.chmod(locked, 0o700)
    if Path("/dev/full").exists():
        expect_error(
            "write to /dev/full",
            ["assets/verify/black_1x1.png", "-o", "/dev/full"],
            needle="cannot write",
        )


def output_checks() -> None:
    out_dir = ART / "split"
    out_dir.mkdir(parents=True, exist_ok=True)

    # -o: stdout empty, exact one-line summary on stderr, file == stdout render.
    out = out_dir / "plain.txt"
    args = ["assets/verify/grad_100x33.png", "-o", "artifacts/verify/split/plain.txt"]
    result = run(args)
    plain = run(["assets/verify/grad_100x33.png"])
    file_text = out.read_text(encoding="utf-8")
    expected_summary = (
        "Wrote 80x13 ASCII art to artifacts/verify/split/plain.txt\n"
    )
    ok = (
        result.returncode == 0
        and result.stdout == ""
        and result.stderr == expected_summary
        and file_text == plain.stdout
        and file_text.endswith("\n")
        and "\r" not in file_text
    )
    add(
        "output",
        "-o: stdout empty, exact summary, file matches stdout",
        cmdline(args),
        f"stdout '', stderr {expected_summary!r}, file==stdout render",
        f"rc={result.returncode}, stdout={result.stdout!r}, "
        f"stderr={result.stderr!r}, file_match={file_text == plain.stdout}, "
        f"final_nl={file_text.endswith(chr(10))}, cr={chr(13) in file_text}",
        ok,
    )

    # --output long form with color and blocks.
    for extra, name in [
        (["--color"], "long_color.txt"),
        (["--charset", "blocks"], "long_blocks.txt"),
    ]:
        rel = f"artifacts/verify/split/{name}"
        out = HERE / rel
        args = ["assets/verify/grad_100x33.png", "--output", rel, *extra]
        result = run(args)
        direct = run(["assets/verify/grad_100x33.png", *extra])
        ok = (
            result.returncode == 0
            and result.stdout == ""
            and result.stderr
            == f"Wrote 80x13 ASCII art to {rel}\n"
            and out.read_text(encoding="utf-8") == direct.stdout
        )
        add(
            "output",
            f"--output long form {extra}",
            cmdline(args),
            "stdout '', exact summary, file==stdout render",
            f"rc={result.returncode}, stdout={result.stdout!r}, "
            f"stderr={result.stderr!r}, "
            f"file_match={out.exists() and out.read_text(encoding='utf-8') == direct.stdout}",
            ok,
        )

    # Summary geometry across clamps and aspect extremes.
    summary_cases = [
        ("black_1x1.png", [], (80, 40)),
        ("black_1x1.png", ["-w", "1", "--aspect", "1"], (1, 1)),
        ("wide_5000x1.png", [], (80, 1)),
        ("tall_1x5000.png", [], (80, 10000)),
        ("large_3000x2000.jpg", [], (80, 27)),
        ("grad_100x33.png", ["-w", "2000"], (2000, 330)),
        ("portrait_400x500.png", ["-w", "120"], (120, 75)),
        ("grad_100x33.png", ["--aspect", "inf"], (80, 10000)),
        ("grad_100x33.png", ["--aspect", "1e-9"], (80, 1)),
    ]
    for index, (image_name, extra, (expected_width, expected_rows)) in enumerate(
        summary_cases
    ):
        rel = f"artifacts/verify/split/summary_{index}.txt"
        args = [f"assets/verify/{image_name}", "-o", rel, *extra]
        result = run(args, timeout=120)
        expected_summary = (
            f"Wrote {expected_width}x{expected_rows} ASCII art to {rel}\n"
        )
        ok = (
            result.returncode == 0
            and result.stdout == ""
            and result.stderr == expected_summary
        )
        add(
            "output",
            f"summary geometry {image_name} {' '.join(extra) or 'default'}",
            cmdline(args),
            repr(expected_summary),
            f"rc={result.returncode}, stderr={result.stderr!r}",
            ok,
        )

    # Paths with spaces and non-ASCII characters.
    for name in ("out with spaces.txt", "out_\u00fcn\u00efcode.txt"):
        rel = f"artifacts/verify/split/{name}"
        args = ["assets/verify/grad_100x33.png", "-o", rel]
        result = run(args)
        expected_summary = f"Wrote 80x13 ASCII art to {rel}\n"
        ok = (
            result.returncode == 0
            and result.stdout == ""
            and result.stderr == expected_summary
            and (HERE / rel).exists()
        )
        add(
            "output",
            f"output path with {name!r}",
            cmdline(args),
            repr(expected_summary),
            f"rc={result.returncode}, stderr={result.stderr!r}, "
            f"exists={(HERE / rel).exists()}",
            ok,
        )


def piping_checks() -> None:
    cases = [
        (
            "plain, small output",
            ["assets/verify/grad_100x33.png", "-w", "500"],
            3,
        ),
        (
            "blocks, small output",
            ["assets/verify/grad_100x33.png", "-w", "500", "--charset", "blocks"],
            3,
        ),
        (
            "color, small output",
            ["assets/verify/grad_100x33.png", "-w", "500", "--color"],
            3,
        ),
        (
            "simple + invert, small output",
            [
                "assets/verify/grad_100x33.png",
                "-w", "500",
                "--charset", "simple",
                "--invert",
            ],
            3,
        ),
        (
            "huge output, early close",
            ["assets/verify/tall_1x5000.png", "-w", "500"],
            3,
        ),
    ]
    for label, args, lines_wanted in cases:
        bash_cmd = 'set -o pipefail; "$@" | head -n 3'
        argv = [
            "/bin/bash",
            "-c",
            bash_cmd,
            "bash",
            PY,
            str(SCRIPT),
            *[str(a) for a in args],
        ]
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            cwd=str(HERE),
            timeout=120,
        )
        line_count = result.stdout.count("\n")
        ok = (
            result.returncode == 0
            and result.stderr == ""
            and line_count == lines_wanted
            and "Traceback" not in result.stderr
        )
        add(
            "piping",
            f"pipe to head -n 3: {label}",
            "set -o pipefail; python3 ../img2ascii.py "
            + shlex.join([str(a) for a in args])
            + " | head -n 3",
            "pipeline rc=0, stderr empty, 3 lines",
            f"rc={result.returncode}, lines={line_count}, "
            f"stderr={snippet(result.stderr)!r}",
            ok,
        )


def readme_checks() -> None:
    readme = README.read_text(encoding="utf-8")

    # Example 1: default 80-column stdout.
    args = ["assets/verify/portrait_400x500.png"]
    result = run(args)
    lines = result.stdout.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and len(lines) == 50
        and max(len(line) for line in lines) == 80
        and result.stdout.endswith("\n")
    )
    add(
        "readme",
        "example: default portrait -> 80-column stdout",
        cmdline(args),
        "rc=0, 50 rows, max width 80",
        f"rc={result.returncode}, rows={len(lines)}, "
        f"max_width={max(len(line) for line in lines)}, "
        f"stderr={snippet(result.stderr)!r}",
        ok,
    )

    # Example 2: -w 120 -o art.txt.
    rel = "artifacts/verify/readme_art.txt"
    args = [
        "assets/verify/portrait_400x500.png",
        "-w", "120",
        "-o", rel,
    ]
    result = run(args)
    out = HERE / rel
    out_lines = out.read_text(encoding="utf-8").splitlines()
    expected_summary = f"Wrote 120x75 ASCII art to {rel}\n"
    ok = (
        result.returncode == 0
        and result.stdout == ""
        and result.stderr == expected_summary
        and len(out_lines) == 75
        and max(len(line) for line in out_lines) == 120
    )
    add(
        "readme",
        "example: -w 120 -o art.txt",
        cmdline(args),
        "stdout empty, summary, 75 rows, max width 120",
        f"rc={result.returncode}, stdout={result.stdout!r}, "
        f"stderr={result.stderr!r}, rows={len(out_lines)}, "
        f"max_width={max(len(line) for line in out_lines)}",
        ok,
    )

    # Example 3: --invert.
    args = ["assets/verify/portrait_400x500.png", "--invert"]
    result = run(args)
    default = run(["assets/verify/portrait_400x500.png"])
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and result.stdout != default.stdout
        and result.stdout.endswith("\n")
    )
    add(
        "readme",
        "example: --invert changes mapping",
        cmdline(args),
        "rc=0, output differs from default",
        f"rc={result.returncode}, differs={result.stdout != default.stdout}, "
        f"stderr={snippet(result.stderr)!r}",
        ok,
    )

    # Example 4: custom ramp.
    ramp = "@#%*+=-:. "
    args = ["assets/verify/portrait_400x500.png", "--ramp", ramp]
    result = run(args)
    chars = {char for char in result.stdout if char != "\n"}
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and chars <= set(ramp)
        and chars
    )
    add(
        "readme",
        "example: --ramp '@#%*+=-:. '",
        cmdline(args),
        f"only ramp characters {sorted(set(ramp))}",
        f"rc={result.returncode}, chars={sorted(chars)}",
        ok,
    )

    # Example 5: --color.
    args = ["assets/verify/portrait_400x500.png", "--color"]
    result = run(args)
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and f"{ESC}[38;2;" in result.stdout
    )
    add(
        "readme",
        "example: --color emits ANSI truecolor",
        cmdline(args),
        "rc=0, contains ESC[38;2;",
        f"rc={result.returncode}, has_ansi={f'{ESC}[38;2;' in result.stdout}",
        ok,
    )

    # Example 6: --bg black with a transparent image.
    args = [
        "assets/verify/rgba_2x1.png",
        "--bg", "black",
        "-w", "2",
        "--aspect", "1",
    ]
    result = run(args)
    white = run(
        [
            "assets/verify/rgba_2x1.png",
            "--bg", "white",
            "-w", "2",
            "--aspect", "1",
        ]
    )
    add(
        "readme",
        "example: --bg black changes transparent result",
        cmdline(args),
        "rc=0, output differs from --bg white",
        f"rc={result.returncode}, black={result.stdout!r}, "
        f"white={white.stdout!r}",
        result.returncode == 0
        and result.stderr == ""
        and result.stdout != white.stdout,
    )

    # README options table entries appear in --help.
    help_result = run(["--help"])
    for option in (
        "--output", "--width", "--aspect", "--invert", "--charset",
        "--ramp", "--gamma", "--bg", "--color",
    ):
        add(
            "readme",
            f"options table entry {option} documented in help",
            cmdline(["--help"]),
            "present",
            "present" if option in help_result.stdout else "MISSING",
            option in help_result.stdout,
        )


def portrait_checks() -> None:
    args = ["assets/verify/portrait_400x500.png", "-w", "60"]
    result = run(args)
    lines = result.stdout.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    lengths = sorted({len(line) for line in lines})
    chars = {char for line in lines for char in line}
    expected, rows = oracle_render(ASSETS / "portrait_400x500.png", width=60)
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and len(lines) == 38
        and lengths == [60]
        and chars <= set(CLASSIC)
        and result.stdout == expected
    )
    add(
        "portrait",
        "synthetic portrait at width 60: 38 exact 60-char rows",
        cmdline(args),
        "38 rows, every line 60 chars, classic ramp only, oracle match",
        f"rc={result.returncode}, rows={len(lines)}, lengths={lengths}, "
        f"bad_chars={sorted(chars - set(CLASSIC))[:5]}, "
        f"oracle_match={result.stdout == expected}",
        ok,
    )

    # Structural sanity: hair (row 10, center) is darker than background
    # (row 0, left edge), and the art is not a single flat character.
    mapping_index = {char: index for index, char in enumerate(CLASSIC)}
    hair = lines[10][30] if len(lines) > 10 else ""
    corner = lines[0][0] if lines and lines[0] else ""
    hair_index = mapping_index.get(hair, -1)
    corner_index = mapping_index.get(corner, -1)
    ok_struct = (
        len(chars) >= 4
        and hair_index >= 0
        and corner_index >= 0
        and hair_index < corner_index
    )
    add(
        "portrait",
        "portrait structure: hair darker than background, varied ramp",
        cmdline(args),
        "hair ramp index < background ramp index; >=4 distinct chars",
        f"hair={hair!r} idx={hair_index}, corner={corner!r} "
        f"idx={corner_index}, distinct={len(chars)}",
        ok_struct,
    )


def performance_checks() -> None:
    def timed(args, repeats=3):
        times = []
        for _ in range(repeats):
            start = time.perf_counter()
            result = run(args, timeout=30)
            times.append(time.perf_counter() - start)
        return result, times

    result, times = timed(["assets/verify/large_3000x2000.jpg"])
    median = sorted(times)[len(times) // 2]
    ok = (
        result.returncode == 0
        and result.stderr == ""
        and median < 10.0
    )
    add(
        "performance",
        "3000x2000 default render under 10 s (contract)",
        cmdline(["assets/verify/large_3000x2000.jpg"]),
        "rc=0, median < 10.0 s",
        f"rc={result.returncode}, median={median:.3f}s, all={[round(t,3) for t in times]}",
        ok,
    )
    add(
        "performance",
        "README claim: 3000x2000 well under a second",
        cmdline(["assets/verify/large_3000x2000.jpg"]),
        "median < 1.0 s",
        f"median={median:.3f}s",
        median < 1.0,
    )

    result, times = timed(
        ["assets/verify/large_3000x2000.jpg", "--color"], repeats=2
    )
    median_color = sorted(times)[len(times) // 2]
    add(
        "performance",
        "3000x2000 color render under 10 s",
        cmdline(["assets/verify/large_3000x2000.jpg", "--color"]),
        "rc=0, median < 10.0 s",
        f"rc={result.returncode}, median={median_color:.3f}s, "
        f"bytes={len(result.stdout)}",
        result.returncode == 0 and median_color < 10.0,
    )

    for label, args in [
        (
            "width 2000 tall 1x5000",
            ["assets/verify/tall_1x5000.png", "-w", "2000"],
        ),
        (
            "width 2000 wide 5000x1",
            ["assets/verify/wide_5000x1.png", "-w", "2000"],
        ),
    ]:
        start = time.perf_counter()
        result = run(args, timeout=30)
        elapsed = time.perf_counter() - start
        add(
            "performance",
            f"{label} completes cleanly",
            cmdline(args),
            "rc=0, no stderr, < 10 s",
            f"rc={result.returncode}, {elapsed:.3f}s, "
            f"bytes={len(result.stdout)}, stderr={snippet(result.stderr)!r}",
            result.returncode == 0
            and result.stderr == ""
            and elapsed < 10.0,
        )


def option_edge_checks() -> None:
    # gamma / aspect extremes must not crash and must match the oracle.
    cases = [
        (
            "aspect inf clamps to 10000",
            ["assets/verify/dim_100x33.png", "--aspect", "inf"],
            {"aspect": float("inf")},
        ),
        (
            "aspect 1e308 clamps to 10000",
            ["assets/verify/dim_100x33.png", "--aspect", "1e308"],
            {"aspect": 1e308},
        ),
        (
            "aspect 1e-300 clamps to 1",
            ["assets/verify/dim_100x33.png", "--aspect", "1e-300"],
            {"aspect": 1e-300},
        ),
        (
            "gamma 1e-300",
            ["assets/verify/grad_100x33.png", "--gamma", "1e-300"],
            {"gamma": 1e-300},
        ),
        (
            "gamma 1e308",
            ["assets/verify/grad_100x33.png", "--gamma", "1e308"],
            {"gamma": 1e308},
        ),
        (
            "gamma inf",
            ["assets/verify/grad_100x33.png", "--gamma", "inf"],
            {"gamma": float("inf")},
        ),
        (
            "gamma inf + invert",
            ["assets/verify/grad_100x33.png", "--gamma", "inf", "--invert"],
            {"gamma": float("inf"), "invert": True},
        ),
    ]
    for name, args, kwargs in cases:
        result = run(args)
        expected, rows = oracle_render(
            ASSETS / Path(args[0]).name, **kwargs
        )
        add(
            "edge-options",
            name,
            cmdline(args),
            f"rc=0, {rows} rows, oracle match",
            f"rc={result.returncode}, "
            f"{diff_snippet(expected, result.stdout)}, "
            f"stderr={snippet(result.stderr)!r}",
            result.returncode == 0 and result.stdout == expected,
        )

    # Attached negative-looking ramp works; separate form is an argparse
    # limitation recorded as a note later.
    args = [
        "assets/verify/grad_256x1.png",
        "-w", "8",
        "--aspect", "1",
        "--ramp=-+",
    ]
    result = run(args)
    add(
        "edge-options",
        "attached --ramp=-+ works",
        cmdline(args),
        "rc=0, only '-' and '+'",
        f"rc={result.returncode}, out={result.stdout!r}, "
        f"stderr={snippet(result.stderr)!r}",
        result.returncode == 0
        and set(result.stdout.strip("\n")) <= {"-", "+"},
    )

    # Custom ramp overrides --charset.
    args = [
        "assets/verify/grad_100x33.png",
        "--charset", "blocks",
        "--ramp", "@#. ",
    ]
    result = run(args)
    chars = {char for char in result.stdout if char != "\n"}
    add(
        "edge-options",
        "--ramp overrides --charset",
        cmdline(args),
        "only '@#. ' characters",
        f"rc={result.returncode}, chars={sorted(chars)}",
        result.returncode == 0 and chars <= set("@#. "),
    )

    # 2-character and space-containing ramps.
    for ramp in ("@.", " 01", "@  ", "  @"):
        args = [
            "assets/verify/grad_256x1.png",
            "-w", "32",
            "--aspect", "1",
            "--ramp", ramp,
        ]
        result = run(args)
        chars = {char for char in result.stdout if char != "\n"}
        add(
            "edge-options",
            f"custom ramp {ramp!r} accepted",
            cmdline(args),
            "rc=0, output subset of ramp",
            f"rc={result.returncode}, chars={sorted(chars)}, "
            f"stderr={snippet(result.stderr)!r}",
            result.returncode == 0
            and result.stderr == ""
            and chars <= set(ramp),
        )


def note_checks() -> None:
    # N1: non-UTF-8 stdout + blocks charset -> traceback (environment issue).
    result = run(
        ["assets/verify/grad_100x33.png", "--charset", "blocks"],
        env_extra={"PYTHONIOENCODING": "ascii"},
        text=False,
    )
    stderr = result.stderr.decode("utf-8", "replace")
    add(
        "notes",
        "N1 non-UTF-8 stdout (PYTHONIOENCODING=ascii) + blocks",
        "PYTHONIOENCODING=ascii python3 ../img2ascii.py "
        "assets/verify/grad_100x33.png --charset blocks",
        "graceful ASCII-only error or fallback",
        f"rc={result.returncode}, traceback={'Traceback' in stderr}, "
        f"last={snippet(stderr.splitlines()[-1] if stderr else '')!r}",
        False,
        severity="note",
        detail=(
            "UnicodeEncodeError escapes at img2ascii.py:288 "
            "(sys.stdout.write only catches BrokenPipeError). Normal macOS "
            "UTF-8 stdout is unaffected; README calls output UTF-8."
        ),
    )

    # N2: 16-bit PNG values > 255 clip to white.
    args = ["assets/verify/png16_high_2x1.png", "-w", "2", "--aspect", "1"]
    result = run(args)
    add(
        "notes",
        "N2 16-bit PNG values above 255 clip to white",
        cmdline(args),
        "some non-blank mapping for 30000/65535",
        f"out={result.stdout!r}",
        result.stdout != "\n",
        severity="note",
        detail=(
            "Pillow convert('RGB') on I;16 clips >255 (img2ascii.py:158-159); "
            "contract lists PNG but does not specify bit depth. 8-bit inputs "
            "are exact."
        ),
    )

    # N3: separate --ramp -+ is parsed as an option.
    result = run(
        ["assets/verify/grad_256x1.png", "-w", "8", "--ramp", "-+"]
    )
    add(
        "notes",
        "N3 separate --ramp -+ rejected by argparse",
        cmdline(["assets/verify/grad_256x1.png", "-w", "8", "--ramp", "-+"]),
        "ramp accepted (or documented --ramp=-+ form)",
        f"rc={result.returncode}, "
        f"last={snippet(result.stderr.splitlines()[-1] if result.stderr else '')!r}",
        False,
        severity="note",
        detail=(
            "Standard argparse behavior: a value starting with '-' needs the "
            "attached form --ramp=-+ (which works). Parser definition is at "
            "img2ascii.py:119-124; not a logic defect."
        ),
    )

    # N4: gamma then invert vs literal 255-lum wording.
    args = [
        "assets/verify/grad_256x1.png",
        "-w", "256",
        "--aspect", "1",
        "--gamma", "2.2",
        "--invert",
    ]
    result = run(args)
    line = result.stdout[:-1] if result.stdout.endswith("\n") else result.stdout
    actual = line.ljust(256)
    literal = "".join(
        oracle_mapping(CLASSIC, 1.0, False)[
            int(round((((255 - v) / 255.0) ** 2.2) * 69))
        ]
        for v in range(256)
    )
    reversal = "".join(
        CLASSIC[69 - int(round(((v / 255.0) ** 2.2) * 69))]
        for v in range(256)
    )
    add(
        "notes",
        "N4 gamma+invert ordering: reversal vs literal 255-lum",
        cmdline(args),
        "exact char reversal (implementation) or literal (255-lum)^gamma",
        f"reversal_match={actual == reversal}, "
        f"literal_255_minus_lum_match={actual == literal}, "
        f"differ_from_literal={sum(a != b for a, b in zip(actual, literal))}/256",
        actual == reversal,
        severity="note",
        detail=(
            "Implementation applies gamma then inverts (img2ascii.py:192-194), "
            "giving exact character reversal at every gamma; a literal "
            "((255-lum)/255)**gamma reading differs. Contract wording is "
            "ambiguous; exact reversal is the stronger, documented behavior."
        ),
    )


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def report(elapsed: float) -> int:
    categories: list[str] = []
    for check in CHECKS:
        if check["category"] not in categories:
            categories.append(check["category"])

    lines: list[str] = []
    lines.append("img2ascii.py independent verification")
    lines.append(
        f"python={sys.version.split()[0]}  pillow={Image.__version__}  "
        f"platform={sys.platform}"
    )
    digest = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    lines.append(f"source={SCRIPT}  sha256={digest}")
    lines.append(f"elapsed={elapsed:.1f}s  checks={len(CHECKS)}")
    lines.append("")

    header = f"{'CATEGORY':<16} {'CHECKS':>7} {'PASS':>6} {'FAIL':>6} {'NOTE':>5}"
    lines.append(header)
    lines.append("-" * len(header))
    for category in categories:
        group = [c for c in CHECKS if c["category"] == category]
        passes = sum(1 for c in group if c["ok"] and c["severity"] != "note")
        fails = sum(
            1 for c in group if not c["ok"] and c["severity"] != "note"
        )
        notes = sum(1 for c in group if c["severity"] == "note")
        lines.append(
            f"{category:<16} {len(group):>7} {passes:>6} {fails:>6} {notes:>5}"
        )
    total_pass = sum(
        1 for c in CHECKS if c["ok"] and c["severity"] != "note"
    )
    total_fail = sum(
        1 for c in CHECKS if not c["ok"] and c["severity"] != "note"
    )
    total_note = sum(1 for c in CHECKS if c["severity"] == "note")
    lines.append("-" * len(header))
    lines.append(
        f"{'TOTAL':<16} {len(CHECKS):>7} {total_pass:>6} {total_fail:>6} "
        f"{total_note:>5}"
    )
    lines.append("")

    failures = [
        c for c in CHECKS if not c["ok"] and c["severity"] != "note"
    ]
    lines.append(f"CONTRACT FAILURES: {len(failures)}")
    for check in failures:
        lines.append("")
        lines.append(f"[{check['id']}] {check['name']}")
        lines.append(f"  command : {check['cmd']}")
        lines.append(f"  expected: {snippet(str(check['expected']), 600)}")
        lines.append(f"  actual  : {snippet(str(check['actual']), 600)}")
        if check["detail"]:
            lines.append(f"  detail  : {check['detail']}")

    notes = [c for c in CHECKS if c["severity"] == "note"]
    lines.append("")
    lines.append(f"NOTES: {len(notes)}")
    for check in notes:
        lines.append("")
        lines.append(f"[{check['id']}] {check['name']}")
        lines.append(f"  command : {check['cmd']}")
        lines.append(f"  expected: {snippet(str(check['expected']), 400)}")
        lines.append(f"  actual  : {snippet(str(check['actual']), 400)}")
        if check["detail"]:
            lines.append(f"  detail  : {check['detail']}")

    lines.append("")
    lines.append(
        "RESULT: "
        + ("PASS" if not failures else "FAIL")
        + f"  ({total_pass} contract checks passed, {total_fail} failed, "
        f"{total_note} notes)"
    )
    text = "\n".join(lines) + "\n"
    (ART / "verify_summary.txt").write_text(text, encoding="utf-8")

    tsv = [
        "id\tcategory\tname\tseverity\tstatus\tcommand\texpected\tactual"
    ]
    for check in CHECKS:
        status = (
            "NOTE"
            if check["severity"] == "note"
            else ("PASS" if check["ok"] else "FAIL")
        )
        values = [
            check["id"],
            check["category"],
            check["name"],
            check["severity"],
            status,
            check["cmd"],
            str(check["expected"]),
            str(check["actual"]),
        ]
        escaped = [
            value.replace("\t", "\\t").replace("\n", "\\n")
            for value in values
        ]
        tsv.append("\t".join(escaped))
    (ART / "verify_results.tsv").write_text(
        "\n".join(tsv) + "\n", encoding="utf-8"
    )

    print(text)
    return 0 if not failures else 1


# ---------------------------------------------------------------------------
def main() -> int:
    start = time.perf_counter()
    if not SCRIPT.is_file():
        print(f"cannot find {SCRIPT}", file=sys.stderr)
        return 2
    build_assets()
    static_checks()
    help_checks()
    mapping_checks()
    one_pixel_checks()
    geometry_checks()
    pipeline_checks()
    format_checks()
    alpha_checks()
    exif_checks()
    error_checks()
    output_checks()
    piping_checks()
    readme_checks()
    portrait_checks()
    performance_checks()
    option_edge_checks()
    note_checks()
    return report(time.perf_counter() - start)


if __name__ == "__main__":
    sys.exit(main())
