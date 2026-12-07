#!/usr/bin/env python3
"""Verifier #2: pixel math, geometry, ramps, gamma/invert, alpha, ANSI color, formats.

Black-box tests against /Users/harshit/image-to-ascii/img2ascii.py.
Expectations are derived from the stated contract, independently of the tool source
(except the one explicit constant check, which imports the module to compare CHARSETS).
"""

from __future__ import annotations

import importlib.util
import math
import re
import struct
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

BASE = Path("/Users/harshit/image-to-ascii")
TOOL = BASE / "img2ascii.py"
WORK = Path(__file__).resolve().parent
ASSETS = WORK / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

# Contract ramp, transcribed from the task statement.
RAMP = "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
SIMPLE = "@%#*+=-:. "
BLOCKS = "\u2588\u2593\u2592\u2591 "

ESC_CELL = re.compile(r"\x1b\[38;2;(\d{1,3});(\d{1,3});(\d{1,3})m(.)\x1b\[0m", re.DOTALL)
ESC_ANY = re.compile(r"\x1b\[38;2;\d{1,3};\d{1,3};\d{1,3}m|\x1b\[0m")

GROUP = ""
RESULTS: list[dict] = []


def check(name, ok, expected=None, actual=None, note="", cmd=None):
    RESULTS.append(
        dict(group=GROUP, name=name, ok=bool(ok), expected=expected,
             actual=actual, note=note, cmd=cmd)
    )


def run(*args, timeout=180):
    cmd = [sys.executable, str(TOOL)] + [str(a) for a in args]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, cmd
    return p, cmd


def render(*args, timeout=180):
    """Return (art_or_None, cmd, error_or_None)."""
    p, cmd = run(*args, timeout=timeout)
    if p is None:
        return None, cmd, "TIMEOUT"
    if p.returncode != 0:
        return None, cmd, f"rc={p.returncode} stderr={p.stderr.decode('utf-8', 'replace')[:400]!r}"
    try:
        return p.stdout.decode("utf-8"), cmd, None
    except UnicodeDecodeError as exc:
        return None, cmd, f"stdout is not valid UTF-8: {exc}"


def idx_for(value, ramp=RAMP, gamma=1.0, invert=False):
    level = (value / 255.0) ** gamma
    if invert:
        level = 1.0 - level
    i = int(round(level * (len(ramp) - 1)))
    return max(0, min(len(ramp) - 1, i))


def char_for(value, ramp=RAMP, gamma=1.0, invert=False):
    return ramp[idx_for(value, ramp, gamma, invert)]


def expected_line(value, ramp=RAMP, gamma=1.0, invert=False):
    c = char_for(value, ramp, gamma, invert)
    return ("" if c == " " else c) + "\n"


def lines_of(art):
    assert art.endswith("\n")
    return art[:-1].split("\n")


def geometry_problem(art, rows, width, require_full_width=True):
    if art is None:
        return "render failed"
    if not art.endswith("\n"):
        return "missing final newline"
    if art.count("\n") != rows:
        return f"newline count {art.count(chr(10))} != rows {rows}"
    lines = art[:-1].split("\n")
    if len(lines) != rows:
        return f"line count {len(lines)} != {rows}"
    if any(line != line.rstrip() for line in lines):
        return "line with trailing whitespace"
    if any(len(line) > width for line in lines):
        return f"line wider than {width}: {max(len(l) for l in lines)}"
    if require_full_width:
        bad = sorted({len(line) for line in lines if len(line) != width})
        if bad:
            return f"line widths {bad} != {width}"
    return ""


def save_l(path, w, h, values):
    im = Image.new("L", (w, h))
    im.putdata(list(values))
    im.save(path)
    return path


def save_rgb(path, w, h, pixels):
    im = Image.new("RGB", (w, h))
    im.putdata(list(pixels))
    im.save(path)
    return path


# ---------------------------------------------------------------- section 1
def section_ramp_constant():
    global GROUP
    GROUP = "1 ramp"

    spec = importlib.util.spec_from_file_location("i2a_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    check("contract ramp transcription has len 70", len(RAMP) == 70, 70, len(RAMP),
          note=repr(RAMP))
    check("module CHARSETS['classic'] == contract ramp",
          mod.CHARSETS["classic"] == RAMP, repr(RAMP), repr(mod.CHARSETS["classic"]))
    check("classic len == 70", len(mod.CHARSETS["classic"]) == 70,
          70, len(mod.CHARSETS["classic"]))
    check("classic positions: $ @0, / @40, \\ @41, ` @66, ' @67, space @69",
          mod.CHARSETS["classic"][0] == "$"
          and mod.CHARSETS["classic"][40] == "/"
          and mod.CHARSETS["classic"][41] == "\\"
          and mod.CHARSETS["classic"][66] == "`"
          and mod.CHARSETS["classic"][67] == "'"
          and mod.CHARSETS["classic"][69] == " ",
          "$ / \\ ` ' space at 0/40/41/66/67/69",
          repr(mod.CHARSETS["classic"][40:42]) + " " + repr(mod.CHARSETS["classic"][66:70]))
    check("classic chars are all distinct", len(set(mod.CHARSETS["classic"])) == 70,
          70, len(set(mod.CHARSETS["classic"])))
    check("simple == '@%#*+=-:. ' len 10",
          mod.CHARSETS["simple"] == SIMPLE and len(SIMPLE) == 10,
          repr(SIMPLE), repr(mod.CHARSETS["simple"]))
    check("blocks == '█▓▒░ ' len 5",
          mod.CHARSETS["blocks"] == BLOCKS and len(BLOCKS) == 5,
          repr(BLOCKS), repr(mod.CHARSETS["blocks"]))

    black = save_l(ASSETS / "black1.png", 1, 1, [0])
    white = save_l(ASSETS / "white1.png", 1, 1, [255])

    art, cmd, err = render(black)  # default width 80
    exp = ("$" * 80 + "\n") * 40
    check("black 1x1 default -> 40 rows x 80 '$'", art == exp,
          "('$'*80 + newline) * 40", err or repr(art[:60]) if art is not None else err, cmd=cmd)

    art, cmd, err = render(white)
    exp = "\n" * 40
    check("white 1x1 default -> 40 blank lines", art == exp,
          "40 newlines", err or repr(art[:60]) if art is not None else err, cmd=cmd)

    # Full 256-level ramp reconstruction (256x1 -> 1 row at aspect 1.0).
    img = save_l(ASSETS / "levels256.png", 256, 1, range(256))
    art, cmd, err = render(img, "-w", 256, "--aspect", "1.0")
    exp = "".join(RAMP[idx_for(v)] for v in range(256)).rstrip(" ") + "\n"
    check("256-level render reproduces full classic ramp", art == exp,
          repr(exp), err or repr(art) if art is not None else err, cmd=cmd)


# ---------------------------------------------------------------- section 2
def section_mapping():
    global GROUP
    GROUP = "2 mapping"
    for v in (0, 64, 128, 192, 255):
        save_l(ASSETS / f"gray{v}.png", 1, 1, [v])

    for gamma in (1.0, 2.0, 0.5):
        for v in (0, 64, 128, 192, 255):
            art, cmd, err = render(ASSETS / f"gray{v}.png", "-w", 1, "--gamma", str(gamma))
            exp = expected_line(v, RAMP, gamma)
            check(f"gray {v:3d} gamma {gamma} -> {char_for(v, RAMP, gamma)!r}",
                  art == exp, repr(exp), err or repr(art), cmd=cmd)

    # invert: exact complement over all 256 levels at gamma 1.0
    art, cmd, err = render(ASSETS / "levels256.png", "-w", 256, "--aspect", "1.0", "--invert")
    exp = "".join(RAMP[69 - idx_for(v)] for v in range(256)).rstrip(" ") + "\n"
    exp2 = "".join(char_for(v, RAMP, 1.0, True) for v in range(256)).rstrip(" ") + "\n"
    check("invert complement identity holds in expectations", exp == exp2,
          repr(exp2), repr(exp))
    check("invert == exact complement, all 256 levels", art == exp,
          repr(exp), err or repr(art), cmd=cmd)

    for v in (0, 64, 128, 192, 255):
        art, cmd, err = render(ASSETS / f"gray{v}.png", "-w", 1, "--gamma", "2.0", "--invert")
        exp = expected_line(v, RAMP, 2.0, True)
        check(f"gray {v:3d} gamma 2.0 invert -> {char_for(v, RAMP, 2.0, True)!r}",
              art == exp, repr(exp), err or repr(art), cmd=cmd)


# ---------------------------------------------------------------- section 3
def section_geometry():
    global GROUP
    GROUP = "3 geometry"
    solid = save_l(ASSETS / "solid200.png", 200, 200, [128] * (200 * 200))

    for width, rows in ((1, 1), (40, 20), (80, 40), (200, 100)):
        art, cmd, err = render(solid, "-w", width)
        problem = err or geometry_problem(art, rows, width)
        check(f"200x200 -w {width} -> {rows} rows x {width} cols", not problem,
              f"{rows} rows x {width} cols, no trailing ws, {rows} newlines",
              problem or "ok", cmd=cmd)

    art, cmd, err = render(solid)
    problem = err or geometry_problem(art, 40, 80)
    check("200x200 default -> 40 rows x 80 cols", not problem,
          "40 rows x 80 cols", problem or "ok", cmd=cmd)

    for (iw, ih, width, rows, label) in (
        (3, 2, 80, 27, "3x2 -w 80"),
        (1000, 10, 80, 1, "1000x10 -w 80"),
        (10, 1000, 80, 4000, "10x1000 -w 80"),
    ):
        p = save_l(ASSETS / f"size{iw}x{ih}.png", iw, ih, [128] * (iw * ih))
        art, cmd, err = render(p, "-w", width)
        problem = err or geometry_problem(art, rows, width)
        check(f"{label} -> {rows} rows", not problem, f"{rows} rows", problem or "ok", cmd=cmd)

    for aspect, rows in (("0.25", 20), ("0.5", 40), ("1.0", 80)):
        art, cmd, err = render(solid, "-w", 80, "--aspect", aspect)
        problem = err or geometry_problem(art, rows, 80)
        check(f"200x200 -w 80 --aspect {aspect} -> {rows} rows", not problem,
              f"{rows} rows", problem or "ok", cmd=cmd)

    tall = save_l(ASSETS / "tall1x5000.png", 1, 5000, [128] * 5000)
    art, cmd, err = render(tall, "-w", 80, timeout=300)
    problem = err or geometry_problem(art, 10000, 80)
    check("1x5000 -w 80 -> rows capped at 10000", not problem,
          "10000 rows x 80 cols", problem or "ok", cmd=cmd)


# ---------------------------------------------------------------- section 4
def section_custom_ramps():
    global GROUP
    GROUP = "4 ramps"
    for v in (0, 85, 127, 128, 170, 255):
        save_l(ASSETS / f"gray{v}.png", 1, 1, [v])

    cases = [
        ("@#. ", 0, "@"), ("@#. ", 85, "#"), ("@#. ", 170, "."), ("@#. ", 255, " "),
        (" .#@", 0, " "), (" .#@", 128, "#"), (" .#@", 255, "@"),
        ("@ #.", 0, "@"), ("@ #.", 85, " "), ("@ #.", 170, "#"), ("@ #.", 255, "."),
        ("@.", 0, "@"), ("@.", 127, "@"), ("@.", 128, "."), ("@.", 255, "."),
    ]
    for ramp, v, ch in cases:
        art, cmd, err = render(ASSETS / f"gray{v}.png", "-w", 1, "--ramp", ramp)
        exp = ("" if ch == " " else ch) + "\n"
        check(f"ramp {ramp!r} gray {v:3d} -> {ch!r}", art == exp,
              repr(exp), err or repr(art), cmd=cmd)

    # --ramp overrides --charset
    a, c1, e1 = render(ASSETS / "gray128.png", "-w", 1, "--ramp", "@#. ")
    b, c2, e2 = render(ASSETS / "gray128.png", "-w", 1, "--charset", "simple", "--ramp", "@#. ")
    c, c3, e3 = render(ASSETS / "gray128.png", "-w", 1, "--charset", "simple")
    check("--ramp overrides --charset", a == b and b != c and a == ".\n" and c == "=\n",
          "ramp-only '.' == charset+ramp '.', != simple '='",
          f"ramp={a!r} both={b!r} simple={c!r}", cmd=c2)


# ---------------------------------------------------------------- section 5
def section_charsets():
    global GROUP
    GROUP = "5 charsets"
    grad = save_l(ASSETS / "grad16.png", 16, 16,
                  [x * 16 + y for y in range(16) for x in range(16)])

    art, cmd, err = render(ASSETS / "black1.png", "-w", 1, "--charset", "simple")
    check("simple black -> '@'", art == "@\n", repr("@\n"), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "white1.png", "-w", 1, "--charset", "simple")
    check("simple white -> blank", art == "\n", repr("\n"), err or repr(art), cmd=cmd)

    art, cmd, err = render(grad, "-w", 16, "--aspect", "1.0", "--charset", "simple")
    allowed = set(SIMPLE) | {"\n"}
    check("simple charset output only simple chars",
          art is not None and set(art) <= allowed and len(lines_of(art)) == 16,
          f"subset of {SIMPLE!r}, 16 rows",
          err or repr(sorted(set(art) - allowed)), cmd=cmd)

    art, cmd, err = render(ASSETS / "black1.png", "-w", 1, "--charset", "blocks")
    check("blocks black -> '█'", art == "\u2588\n", repr("\u2588\n"), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "white1.png", "-w", 1, "--charset", "blocks")
    check("blocks white -> blank", art == "\n", repr("\n"), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "gray128.png", "-w", 1, "--charset", "blocks")
    check("blocks gray 128 -> '▒' (idx 2)", art == "\u2592\n", repr("\u2592\n"),
          err or repr(art), cmd=cmd)

    art, cmd, err = render(grad, "-w", 16, "--aspect", "1.0", "--charset", "blocks")
    allowed = set(BLOCKS) | {"\n"}
    utf8_ok = art is not None and art.encode("utf-8").decode("utf-8") == art
    multibyte = art is not None and len(art.encode("utf-8")) > len(art)
    check("blocks output valid UTF-8, only block chars, 16 rows",
          art is not None and set(art) <= allowed and utf8_ok and multibyte
          and len(lines_of(art)) == 16,
          "subset of '█▓▒░ ' + newline, valid UTF-8 with multibyte chars",
          err or f"set={sorted(set(art))!r} utf8={utf8_ok} multibyte={multibyte}", cmd=cmd)

    art, cmd, err = render(grad, "-w", 16, "--aspect", "1.0", "--charset", "classic")
    check("classic output only classic ramp chars",
          art is not None and set(art) <= (set(RAMP) | {"\n"}) and len(lines_of(art)) == 16,
          "subset of classic ramp, 16 rows",
          err or repr(sorted(set(art) - (set(RAMP) | {"\n"}))), cmd=cmd)


# ---------------------------------------------------------------- section 6
def section_alpha():
    global GROUP
    GROUP = "6 alpha"

    transp = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    transp.save(ASSETS / "transp4.png")
    art, cmd, err = render(ASSETS / "transp4.png", "-w", 4)
    check("fully transparent over white -> 2 blank lines", art == "\n\n",
          repr("\n\n"), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "transp4.png", "-w", 4, "--bg", "black")
    check("fully transparent over black -> 2 rows '$$$$'", art == "$$$$\n$$$$\n",
          repr("$$$$\n$$$$\n"), err or repr(art), cmd=cmd)

    half = Image.new("RGBA", (1, 1), (128, 128, 128, 128))
    half.save(ASSETS / "half128.png")
    art, cmd, err = render(ASSETS / "half128.png", "-w", 1)
    check("50% alpha gray128 over white -> composite 191 -> '_'", art == expected_line(191),
          repr(expected_line(191)) + " (composite 0.5*128+0.5*255=191)",
          err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "half128.png", "-w", 1, "--bg", "black")
    check("50% alpha gray128 over black -> composite 64 -> 'q'", art == expected_line(64),
          repr(expected_line(64)) + " (composite 0.5*128=64)",
          err or repr(art), cmd=cmd)

    # Palette PNG with transparency index 0 (red), index 1 opaque black.
    pal = Image.new("P", (2, 1))
    pal.putpalette([255, 0, 0, 0, 0, 0] + [0] * 762)
    pal.putdata([0, 1])
    pal.info["transparency"] = 0
    pal.save(ASSETS / "pal_trans.png", transparency=0)
    art, cmd, err = render(ASSETS / "pal_trans.png", "-w", 2)
    check("palette PNG transparency over white: ' $'", art == " $\n",
          repr(" $\n"), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "pal_trans.png", "-w", 2, "--bg", "black")
    check("palette PNG transparency over black: '$$'", art == "$$\n",
          repr("$$\n"), err or repr(art), cmd=cmd)

    la = Image.new("LA", (1, 1), (128, 128))
    la.save(ASSETS / "la128.png")
    art, cmd, err = render(ASSETS / "la128.png", "-w", 1)
    check("LA 50% gray128 over white -> '_'", art == expected_line(191),
          repr(expected_line(191)), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "la128.png", "-w", 1, "--bg", "black")
    check("LA 50% gray128 over black -> 'q'", art == expected_line(64),
          repr(expected_line(64)), err or repr(art), cmd=cmd)

    # opaque images must ignore --bg
    a, _, _ = render(ASSETS / "gray128.png", "-w", 1)
    b, cmd, err = render(ASSETS / "gray128.png", "-w", 1, "--bg", "black")
    check("--bg does not affect opaque image", a == b, repr(a), err or repr(b), cmd=cmd)


# ---------------------------------------------------------------- section 7
def section_color():
    global GROUP
    GROUP = "7 color"

    for name, rgb, lum, ch in (
        ("red", (255, 0, 0), 76, "O"),
        ("green", (0, 255, 0), 150, "\\"),
        ("blue", (0, 0, 255), 29, "#"),
    ):
        p = save_rgb(ASSETS / f"{name}1.png", 1, 1, [rgb])
        exp = f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m{ch}\x1b[0m\n"
        art, cmd, err = render(p, "-w", 1, "--color")
        check(f"solid {name} 1x1 color escape + char {ch!r}", art == exp,
              repr(exp), err or repr(art), cmd=cmd)

    # ANSI-stripped color output byte-identical to plain output.
    grad4 = save_l(ASSETS / "grad4.png", 4, 4,
                   [x * 64 + y * 16 for y in range(4) for x in range(4)])
    plain, c1, e1 = render(grad4, "-w", 8)
    color, c2, e2 = render(grad4, "-w", 8, "--color")
    stripped = ESC_ANY.sub("", color) if color is not None else None
    check("ANSI-stripped --color output == plain output", stripped == plain,
          repr(plain), e2 or repr(stripped), cmd=c2)
    check("no stray ESC after stripping color output",
          stripped is not None and "\x1b" not in stripped,
          "no ESC", repr(stripped), cmd=c2)

    # Escapes are well formed; spaces never wrapped.
    ok = color is not None
    cells = 0
    bad = ""
    if color is not None:
        for m in ESC_CELL.finditer(color):
            cells += 1
            r, g, b, c = m.groups()
            if not all(0 <= int(x) <= 255 for x in (r, g, b)):
                ok, bad = False, f"out-of-range rgb {m.group(0)!r}"
            if c == " ":
                ok, bad = False, "space wrapped in escape"
        masked = re.sub(r"\x1b\[38;2;\d{1,3};\d{1,3};\d{1,3}m.\x1b\[0m", "",
                        color, flags=re.DOTALL)
        if "\x1b" in masked:
            ok, bad = False, "escape not part of a valid cell"
        n_nonspace = sum(1 for c in (plain or "") if c not in " \n")
        if cells != n_nonspace:
            ok, bad = False, f"{cells} escaped cells != {n_nonspace} non-space chars"
    check("color escapes regex-valid, RGB in range, one per non-space cell", ok,
          "every escape matches \\x1b[38;2;R;G;Bm<char>\\x1b[0m, no escaped spaces",
          bad, cmd=c2)

    # Space is plain, no escape.
    wb = save_l(ASSETS / "whiteblack2.png", 2, 1, [255, 0])
    art, cmd, err = render(wb, "-w", 2, "--color")
    exp = " \x1b[38;2;0;0;0m$\x1b[0m\n"
    check("leading space carries no escape; black cell escapes 0;0;0", art == exp,
          repr(exp), err or repr(art), cmd=cmd)
    art, cmd, err = render(ASSETS / "white1.png", "-w", 1, "--color")
    check("all-white color output has no escapes", art == "\n" and "\x1b" not in art,
          repr("\n"), err or repr(art), cmd=cmd)

    # Two-color half/half exact RGB per cell.
    rb = save_rgb(ASSETS / "redblue2.png", 2, 1, [(255, 0, 0), (0, 0, 255)])
    exp = "\x1b[38;2;255;0;0mO\x1b[0m\x1b[38;2;0;0;255m#\x1b[0m\n"
    art, cmd, err = render(rb, "-w", 2, "--color")
    check("two-color red|blue: exact RGB per cell", art == exp,
          repr(exp), err or repr(art), cmd=cmd)


# ---------------------------------------------------------------- section 8
def section_formats():
    global GROUP
    GROUP = "8 formats"
    w = h = 32
    px = []
    for y in range(h):
        for x in range(w):
            px.append((x * 8, y * 8, (x * 3 + y * 5) % 256))
    img = Image.new("RGB", (w, h))
    img.putdata(px)

    for ext, kwargs in (
        ("png", {}),
        ("jpg", {"quality": 95}),
        ("bmp", {}),
        ("tiff", {}),
        ("webp", {}),
        ("gif", {}),
    ):
        p = ASSETS / f"fmt.{ext}"
        try:
            img.save(p, **kwargs)
        except Exception as exc:  # noqa: BLE001
            check(f"{ext.upper()} save available", False, "Pillow can save", repr(exc))
            continue
        art, cmd, err = render(p, "-w", 8)
        problem = err or geometry_problem(art, 4, 8, require_full_width=False)
        nonblank = art is not None and any(c not in " \n" for c in art)
        check(f"{ext.upper()} renders: rc 0, 4 rows, sane width, non-blank",
              not problem and nonblank, "4 rows, widths <= 8, >=1 non-space char",
              problem or ("blank" if not nonblank else "ok"), cmd=cmd)


def section_16bit():
    global GROUP
    GROUP = "8b 16-bit"

    vals8 = [round(x * 255 / 63) for x in range(64)]
    p8 = save_l(ASSETS / "grad8.png", 64, 8, vals8 * 8)
    data16 = struct.pack("<512H", *[v * 257 for v in vals8 * 8])
    im16 = Image.frombytes("I;16", (64, 8), data16)
    p16 = ASSETS / "grad16bit.png"
    im16.save(p16)
    reopened = Image.open(p16)
    check("16-bit PNG reopens as 16-bit mode", reopened.mode in ("I;16", "I"),
          "I;16 or I", reopened.mode)

    art8, c8, e8 = render(p8, "-w", 64, "--aspect", "1.0")
    art16, c16, e16 = render(p16, "-w", 64, "--aspect", "1.0")
    same = art16 == art8
    check("16-bit gradient matches 8-bit equivalent (scaled, not clipped)", same,
          "byte-identical to 8-bit gradient", e16 or "outputs differ; 16-bit likely clipped",
          note="" if same else "16-bit output: " + repr((art16 or "")[:200]), cmd=c16)

    # Focused single-pixel: 0x8080 should behave like 128 -> '#' in ramp '@# '.
    one16 = Image.frombytes("I;16", (1, 1), struct.pack("<H", 0x8080))
    one16.save(ASSETS / "mid16.png")
    art, cmd, err = render(ASSETS / "mid16.png", "-w", 1, "--ramp", "@# ")
    check("16-bit 0x8080 (mid-gray) maps like 8-bit 128 -> '#'", art == "#\n",
          repr("#\n") + " (scale 32896/257=128)", err or repr(art), cmd=cmd)
    for val, ch in ((0x0000, "@"), (0xFFFF, " ")):
        im = Image.frombytes("I;16", (1, 1), struct.pack("<H", val))
        p = ASSETS / f"v16_{val:04x}.png"
        im.save(p)
        art, cmd, err = render(p, "-w", 1, "--ramp", "@# ")
        exp = ("" if ch == " " else ch) + "\n"
        check(f"16-bit {val:#06x} -> {ch!r}", art == exp, repr(exp), err or repr(art), cmd=cmd)


# ---------------------------------------------------------------- section 9
def section_exif():
    global GROUP
    GROUP = "9 exif"

    img = Image.new("RGB", (300, 100))
    px = img.load()
    for y in range(100):
        for x in range(300):
            px[x, y] = (0, 0, 0) if x < 150 else (255, 255, 255)
    p = ASSETS / "exif6.jpg"
    exif = Image.Exif()
    exif[274] = 6  # Orientation: rotate 90 CW for display
    img.save(p, quality=95, exif=exif)
    check("JPEG saved with EXIF orientation 6",
          Image.open(p).getexif().get(274) == 6, 6, Image.open(p).getexif().get(274))

    art, cmd, err = render(p, "-w", 80)
    problem = err or geometry_problem(art, 120, 80, require_full_width=False)
    check("orientation 6: 300x100 renders portrait 120 rows", not problem,
          "120 rows (100x300 upright)", problem or "ok", cmd=cmd)

    if art is not None and not problem:
        lines = lines_of(art)
        top_dense = lines[0].count("$") >= 60 and " " not in lines[0]
        bottom_blank = lines[-1].strip() == ""
        mid_top_dense = lines[30].strip() != "" and lines[30].count("$") >= 60
        mid_bottom_blank = lines[90].strip() == ""
        check("orientation 6: black half on top, white half on bottom",
              top_dense and bottom_blank and mid_top_dense and mid_bottom_blank,
              "row0 all '$', row30 dense, row90 blank, row119 blank",
              f"row0={lines[0][:20]!r} row30={lines[30][:20]!r} "
              f"row90={lines[90][:20]!r} row119={lines[-1][:20]!r}", cmd=cmd)

    # Landscape reference (same stored pixels, no EXIF) must be 13 rows.
    plain = ASSETS / "landscape300x100.png"
    img.save(plain)
    art_land, cmd2, err2 = render(plain, "-w", 80)
    check("same 300x100 without EXIF -> 13 rows (orientation actually applied)",
          art_land is not None and len(lines_of(art_land)) == 13,
          "13 rows", err2 or (len(lines_of(art_land)) if art_land else "render failed"),
          cmd=cmd2)
    check("portrait row count > landscape row count",
          art is not None and art_land is not None
          and len(lines_of(art)) > len(lines_of(art_land)),
          "120 > 13",
          f"{len(lines_of(art)) if art else '?'} vs {len(lines_of(art_land)) if art_land else '?'}")

    # Compare to an explicit 90-degree-CW rotation of the same decoded pixels.
    src = Image.open(p)
    manual = src.transpose(Image.Transpose.ROTATE_270)
    mp = ASSETS / "exif6_manual_rot270.png"
    manual.save(mp)
    art_manual, cmd3, err3 = render(mp, "-w", 80)
    check("orientation 6 matches explicit ROTATE_270 (90 CW)", art == art_manual,
          "identical art", err3 or "differs", cmd=cmd3)


# ---------------------------------------------------------------- section 10
def section_resize_quality():
    global GROUP
    GROUP = "10 resize"

    # Horizontal gradient, dark left -> light right: indices non-increasing.
    hg = save_l(ASSETS / "hgrad256x64.png", 256, 64,
                [x for _y in range(64) for x in range(256)])
    art, cmd, err = render(hg, "-w", 80)
    problem = err or geometry_problem(art, 10, 80, require_full_width=False)
    if problem:
        check("horizontal gradient: 10 rows", False, "10 rows, <=80 cols", problem, cmd=cmd)
    else:
        lines = lines_of(art)
        idx_lines = []
        mono = True
        bad = ""
        for li, line in enumerate(lines):
            idxs = [RAMP.index(c) for c in line]
            idx_lines.append(idxs)
            # Dark (idx 0) on the left -> light (idx 69) on the right, so the
            # correct expectation for THIS gradient direction is non-decreasing.
            if any(b < a for a, b in zip(idxs, idxs[1:])):
                mono, bad = False, f"row {li} indices not non-decreasing: {idxs}"
        check("horizontal gradient: ramp indices non-decreasing dark->light L->R", mono,
              "all rows non-decreasing", bad, cmd=cmd)
        check("horizontal gradient: all rows identical (no stride bug)",
              all(line == lines[0] for line in lines),
              "10 identical rows", "rows differ")
        check("horizontal gradient: dark start / light end, >20 distinct chars",
              bool(idx_lines) and idx_lines[0][0] <= 2
              and idx_lines[0][-1] >= 65
              and len({c for line in lines for c in line}) > 20,
              "first idx <=2, last idx >=65, >20 distinct chars",
              f"first={idx_lines[0][0] if idx_lines else '?'} "
              f"last={idx_lines[0][-1] if idx_lines else '?'} "
              f"distinct={len({c for line in lines for c in line})}", cmd=cmd)

        # Independent reference pipeline using the same Pillow primitives.
        ref = Image.open(hg).convert("L").resize((80, 10), Image.Resampling.LANCZOS)
        ref_art = "\n".join(
            "".join(RAMP[idx_for(v)] for v in ref.tobytes()[y * 80:(y + 1) * 80]).rstrip(" ")
            for y in range(10)
        ) + "\n"
        check("horizontal gradient matches independent reference pipeline", art == ref_art,
              "reference art", "differs", cmd=cmd)

    # Vertical gradient, dark top -> light bottom: each row uniform, indices non-increasing.
    vg = save_l(ASSETS / "vgrad64x256.png", 64, 256,
                [y for y in range(256) for _x in range(64)])
    art, cmd, err = render(vg, "-w", 80)
    problem = err or geometry_problem(art, 160, 80, require_full_width=False)
    if problem:
        check("vertical gradient: 160 rows", False, "160 rows, <=80 cols", problem, cmd=cmd)
    else:
        lines = lines_of(art)
        uniform = True
        bad = ""
        for li, line in enumerate(lines):
            if len(set(line.replace(" ", ""))) > 1:
                uniform, bad = False, f"row {li} not uniform: {line[:40]!r}"
                break
        check("vertical gradient: every row uniform (no stride bug)", uniform,
              "each row one repeated char", bad, cmd=cmd)

        firsts = []
        for line in lines:
            if line:
                firsts.append(RAMP.index(line[0]))
        mono = all(b <= a for a, b in zip(firsts, firsts[1:]))
        check("vertical gradient: indices non-increasing top->bottom", mono,
              "non-increasing", f"violation in {firsts[:20]}..." if not mono else "ok", cmd=cmd)
        check("vertical gradient: dense top, blank bottom, >20 distinct chars",
              lines[0].strip() != "" and lines[-1] == ""
              and len({c for line in lines for c in line}) > 20,
              "row0 non-blank, row159 blank, >20 distinct",
              f"row0={lines[0][:10]!r} row159={lines[-1][:10]!r} "
              f"distinct={len({c for line in lines for c in line})}", cmd=cmd)

        ref = Image.open(vg).convert("L").resize((80, 160), Image.Resampling.LANCZOS)
        ref_art = "\n".join(
            "".join(RAMP[idx_for(v)] for v in ref.tobytes()[y * 80:(y + 1) * 80]).rstrip(" ")
            for y in range(160)
        ) + "\n"
        check("vertical gradient matches independent reference pipeline", art == ref_art,
              "reference art", "differs", cmd=cmd)


SECTIONS = [
    section_ramp_constant,
    section_mapping,
    section_geometry,
    section_custom_ramps,
    section_charsets,
    section_alpha,
    section_color,
    section_formats,
    section_16bit,
    section_exif,
    section_resize_quality,
]


def main():
    for fn in SECTIONS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(f"{fn.__name__} crashed", False, "no crash", repr(exc))

    failures = [r for r in RESULTS if not r["ok"]]
    print("=" * 100)
    for r in RESULTS:
        status = "PASS" if r["ok"] else "FAIL"
        print(f"{status}  [{r['group']:<11}] {r['name']}")
    print("=" * 100)
    if failures:
        print("\nFAILURE DETAIL")
        for r in failures:
            print(f"\n- [{r['group']}] {r['name']}")
            if r["expected"] is not None:
                print(f"  expected: {r['expected']}")
            if r["actual"] is not None:
                print(f"  actual:   {r['actual']}")
            if r["note"]:
                print(f"  note:     {r['note']}")
            if r["cmd"]:
                print(f"  cmd:      {' '.join(r['cmd'])}")
    print(f"\nSUMMARY: {len(RESULTS) - len(failures)}/{len(RESULTS)} passed, "
          f"{len(failures)} failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
