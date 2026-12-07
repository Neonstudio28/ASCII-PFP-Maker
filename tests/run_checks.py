#!/usr/bin/env python3
"""End-to-end checks for img2ascii.py.

Run from anywhere: python3 tests/run_checks.py
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "img2ascii.py"
ASSETS = ROOT / "tests" / "assets"
ARTIFACTS = ROOT / "tests" / "artifacts"
PY = sys.executable
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}

FAILURES: list[str] = []
CHECKS = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if condition:
        print(f"PASS  {name}")
    else:
        print(f"FAIL  {name}" + (f"  [{detail}]" if detail else ""))
        FAILURES.append(name)


def run(args: list[str], timeout: float = 120.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PY, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=ENV,
        timeout=timeout,
    )


def load_module():
    spec = importlib.util.spec_from_file_location("img2ascii", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lines_of(text: str) -> list[str]:
    return text.splitlines()


def expected_line(module, ramp: str, gamma: float = 1.0, invert: bool = False) -> str:
    mapping = module.build_mapping(ramp, gamma, invert)
    return "".join(mapping[value] for value in range(256)).rstrip(" ")


def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    module = load_module()

    # ---------------------------------------------------------------- constants
    classic = (
        "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
    )
    check("classic ramp is exactly the canonical 70 chars",
          module.CHARSETS["classic"] == classic and len(classic) == 70,
          f"len={len(module.CHARSETS['classic'])}")
    check("simple ramp is 10 chars", len(module.CHARSETS["simple"]) == 10)
    check("blocks ramp is 5 chars", len(module.CHARSETS["blocks"]) == 5)
    check("classic endpoints", classic[0] == "$" and classic[-1] == " ")

    # --------------------------------------------------------------- help/usage
    help_run = run(["--help"])
    check("--help exits 0", help_run.returncode == 0)
    help_text = help_run.stdout
    for token in (
        "-o OUT", "--output OUT", "-w WIDTH", "--width WIDTH", "--aspect ASPECT",
        "--invert", "--charset {classic,simple,blocks}", "--ramp RAMP",
        "--gamma GAMMA", "--bg {black,white}", "--color", "input",
    ):
        check(f"help lists {token}", token in help_text)
    check("usage line matches contract",
          "usage: img2ascii.py [-h] [-o OUT] [-w WIDTH] [--aspect ASPECT]"
          in help_text)

    # ----------------------------------------------------------- default render
    grad = str(ASSETS / "gradient_h_256x256.png")
    base = run([grad])
    base_lines = lines_of(base.stdout)
    check("default: exit 0", base.returncode == 0, base.stderr)
    check("default: stderr empty", base.stderr == "")
    check("default: ends with one newline",
          base.stdout.endswith("\n") and not base.stdout.endswith("\n\n"))
    check("default: 40 lines (256px, width 80, aspect .5)", len(base_lines) == 40,
          str(len(base_lines)))
    check("default: all lines <= 80", all(len(line) <= 80 for line in base_lines))
    check("default: 79 visible chars after trimming final space",
          max(map(len, base_lines)) == 79,
          str(max(map(len, base_lines))))
    check("default: dark left edge maps to $", base_lines[0].startswith("$"))
    check("default: light right edge ends with .",
          base_lines[0].endswith(".") and len(base_lines[0]) == 79)
    check("default: horizontal gradient rows identical",
          len(set(base_lines)) == 1)

    # ---------------------------------------------------- exact ramp mapping
    one_row = run([str(ASSETS / "gradient_h_256x1.png"), "-w", "256"])
    one_row_lines = lines_of(one_row.stdout)
    check("256x1: single row", len(one_row_lines) == 1, str(len(one_row_lines)))
    check("256x1: exact LUT mapping and rstrip",
          one_row_lines[0] == expected_line(module, classic),
          f"len={len(one_row_lines[0])}")
    check("256x1: 254 visible chars after trimming 2 spaces",
          len(one_row_lines[0]) == 254)

    # ----------------------------------------------------------------- width 40
    narrow = run([grad, "-w", "40"])
    narrow_lines = lines_of(narrow.stdout)
    check("-w 40: exit 0", narrow.returncode == 0, narrow.stderr)
    check("-w 40: 20 rows", len(narrow_lines) == 20, str(len(narrow_lines)))
    check("-w 40: max width 40", max(map(len, narrow_lines)) == 40)
    check("-w 40: all lines <= 40", all(len(line) <= 40 for line in narrow_lines))

    # ------------------------------------------------------------------ invert
    inverted = run([grad, "--invert"])
    inverted_lines = lines_of(inverted.stdout)
    check("--invert: exit 0", inverted.returncode == 0, inverted.stderr)
    check("--invert: 40 rows", len(inverted_lines) == 40)
    check("--invert: leading space (black -> light)", inverted_lines[0].startswith(" "))
    check("--invert: trailing $ (white -> dense)", inverted_lines[0].endswith("$"))
    check("--invert: 80 chars", len(inverted_lines[0]) == 80)
    check("--invert: leading trimmed space then reversed ramp",
          inverted_lines[0] == " " + base_lines[0][::-1])
    inv_one = run([str(ASSETS / "gradient_h_256x1.png"), "-w", "256", "--invert"])
    check("--invert 256x1: exact reversed mapping",
          lines_of(inv_one.stdout)[0] == expected_line(module, classic, invert=True))

    # -------------------------------------------------------------- charsets
    simple = run([grad, "--charset", "simple"])
    simple_lines = lines_of(simple.stdout)
    check("--charset simple: exit 0", simple.returncode == 0, simple.stderr)
    check("--charset simple: only ramp chars",
          set("".join(simple_lines)) <= set(module.CHARSETS["simple"]))
    check("--charset simple: dark starts @", simple_lines[0].startswith("@"))
    simple_one = run([str(ASSETS / "gradient_h_256x1.png"), "-w", "256",
                      "--charset", "simple"])
    check("--charset simple: exact LUT",
          lines_of(simple_one.stdout)[0]
          == expected_line(module, module.CHARSETS["simple"]))

    blocks = run([grad, "--charset", "blocks"])
    blocks_lines = lines_of(blocks.stdout)
    check("--charset blocks: exit 0", blocks.returncode == 0, blocks.stderr)
    check("--charset blocks: only block chars",
          set("".join(blocks_lines)) <= set(module.CHARSETS["blocks"]))
    check("--charset blocks: dark starts with full block",
          blocks_lines[0].startswith("\u2588"))
    check("--charset blocks: UTF-8 output", "\u2588" in blocks.stdout)

    # -------------------------------------------------------------- custom ramp
    custom_ramp = "@#. "
    custom = run([grad, "--ramp", custom_ramp])
    custom_lines = lines_of(custom.stdout)
    check("--ramp: exit 0", custom.returncode == 0, custom.stderr)
    check("--ramp: only custom chars",
          set("".join(custom_lines)) <= set(custom_ramp))
    check("--ramp: dark starts @", custom_lines[0].startswith("@"))
    custom_one = run([str(ASSETS / "gradient_h_256x1.png"), "-w", "256",
                      "--ramp", custom_ramp])
    check("--ramp: exact LUT",
          lines_of(custom_one.stdout)[0] == expected_line(module, custom_ramp))
    override = run([grad, "--charset", "simple", "--ramp", custom_ramp])
    check("--ramp overrides --charset", override.stdout == custom.stdout)

    # ------------------------------------------------------------------- gamma
    gray = str(ASSETS / "gray_128_1x1.png")
    gray_default = run([gray])
    gray_gamma = run([gray, "--gamma", "2.2"])
    default_char = module.build_mapping(classic, 1.0, False)[128]
    gamma_char = module.build_mapping(classic, 2.2, False)[128]
    check("gamma: 128 gray default maps to x", default_char == "x", default_char)
    check("gamma: default output is 40x80 of x",
          lines_of(gray_default.stdout) == ["x" * 80] * 40)
    check("gamma 2.2: exit 0", gray_gamma.returncode == 0, gray_gamma.stderr)
    check("gamma 2.2: darker char", gamma_char == "d", gamma_char)
    check("gamma 2.2: output is 40x80 of d",
          lines_of(gray_gamma.stdout) == ["d" * 80] * 40)
    check("gamma 2.2: denser than default",
          classic.index(gamma_char) < classic.index(default_char))
    gamma_one = run([str(ASSETS / "gradient_h_256x1.png"), "-w", "256",
                     "--gamma", "2.2"])
    check("gamma 2.2: exact LUT",
          lines_of(gamma_one.stdout)[0]
          == expected_line(module, classic, gamma=2.2))
    gamma_inf = run([grad, "--gamma", "inf"], timeout=30)
    check("gamma inf: exit 0", gamma_inf.returncode == 0, gamma_inf.stderr)
    check("gamma inf: still 40 rows", len(lines_of(gamma_inf.stdout)) == 40,
          str(len(lines_of(gamma_inf.stdout))))

    # ------------------------------------------------------------------- color
    color = run([grad, "--color"])
    color_lines = lines_of(color.stdout)
    check("--color: exit 0", color.returncode == 0, color.stderr)
    check("--color: has 24-bit ANSI prefix", "\x1b[38;2;" in color.stdout)
    check("--color: has resets", "\x1b[0m" in color.stdout)
    check("--color: 40 rows", len(color_lines) == 40)
    stripped = re.sub(r"\x1b\[[0-9;]*m", "", color.stdout)
    check("--color: stripped output equals plain output", stripped == base.stdout)
    check("--color: no escaped spaces",
          not re.search(r"\x1b\[38;2;\d+;\d+;\d+m \x1b\[0m", color.stdout))
    plain_chars = sum(1 for char in stripped if char not in " \n")
    check("--color: one escape per visible char",
          color.stdout.count("\x1b[38;2;") == plain_chars,
          f"{color.stdout.count(chr(27) + '[38;2;')} vs {plain_chars}")
    triples = re.findall(r"\x1b\[38;2;(\d+);(\d+);(\d+)m", color.stdout)
    check("--color: all RGB values in range",
          all(0 <= int(value) <= 255 for triple in triples for value in triple))
    check("--color: plain output has no escapes", "\x1b" not in base.stdout)

    red = run([str(ASSETS / "red_1x1.png"), "--color"])
    red_triples = set(re.findall(r"\x1b\[38;2;(\d+);(\d+);(\d+)m", red.stdout))
    check("--color: red 1x1 uses 255;0;0", red_triples == {("255", "0", "0")},
          str(red_triples))
    white_color = run([str(ASSETS / "white_1x1.png"), "--color"])
    check("--color: all-space image emits no escapes",
          "\x1b" not in white_color.stdout)
    check("--color: all-space image still has 40 blank lines",
          white_color.stdout == "\n" * 40)

    # ---------------------------------------------------------------- output file
    out_path = ARTIFACTS / "out_default.txt"
    file_run = run([grad, "-o", str(out_path)])
    check("-o: exit 0", file_run.returncode == 0, file_run.stderr)
    check("-o: stdout empty", file_run.stdout == "")
    check("-o: one summary line on stderr",
          file_run.stderr == f"Wrote 80x40 ASCII art to {out_path}\n",
          repr(file_run.stderr))
    check("-o: file matches stdout render",
          out_path.read_text(encoding="utf-8") == base.stdout)
    check("-o: file ends with newline",
          out_path.read_text(encoding="utf-8").endswith("\n"))

    blocks_out = ARTIFACTS / "out_blocks.txt"
    blocks_file = run([grad, "--charset", "blocks", "-o", str(blocks_out)])
    check("-o blocks: stdout empty", blocks_file.stdout == "")
    check("-o blocks: UTF-8 file matches stdout render",
          blocks_out.read_text(encoding="utf-8") == blocks.stdout)
    check("-o blocks: summary line",
          blocks_file.stderr
          == f"Wrote 80x40 ASCII art to {blocks_out}\n")

    empty_out = run([grad, "-o", ""])
    check("-o empty path: exit 1", empty_out.returncode == 1)
    check("-o empty path: stdout empty", empty_out.stdout == "")
    check("-o empty path: clean one-line stderr",
          len(empty_out.stderr.splitlines()) == 1
          and "Traceback" not in empty_out.stderr,
          repr(empty_out.stderr))

    # -------------------------------------------------------------- alpha / bg
    alpha = str(ASSETS / "alpha_200x200.png")
    alpha_white = run([alpha])
    alpha_black = run([alpha, "--bg", "black"])
    check("alpha white bg: exit 0", alpha_white.returncode == 0, alpha_white.stderr)
    check("alpha white bg: transparent top row blank",
          lines_of(alpha_white.stdout)[0] == "")
    check("alpha black bg: transparent top row all $",
          lines_of(alpha_black.stdout)[0] == "$" * 80)
    check("alpha bg choice changes output", alpha_white.stdout != alpha_black.stdout)
    alpha_color = run([alpha, "--bg", "black", "--color"])
    check("alpha color black bg: first pixel is black $",
          alpha_color.stdout.startswith("\x1b[38;2;0;0;0m$"))

    # -------------------------------------------------------------- exif orient
    exif = run([str(ASSETS / "exif_rotated_300x100.jpg")])
    exif_lines = lines_of(exif.stdout)
    check("exif: exit 0", exif.returncode == 0, exif.stderr)
    check("exif: orientation applied (100x300 -> 120 rows)", len(exif_lines) == 120,
          str(len(exif_lines)))
    check("exif: dark displayed top is all $", exif_lines[0] == "$" * 80)
    check("exif: light displayed bottom is blank", exif_lines[-1] == "")

    # ---------------------------------------------------------------- formats
    for suffix in ("bmp", "tiff", "webp", "gif"):
        fmt_run = run([str(ASSETS / f"portrait_400x500.{suffix}")])
        check(f"format {suffix}: exit 0", fmt_run.returncode == 0, fmt_run.stderr)
        check(f"format {suffix}: 50 rows",
              len(lines_of(fmt_run.stdout)) == 50,
              str(len(lines_of(fmt_run.stdout))))
        check(f"format {suffix}: non-empty art",
              any(line.strip() for line in lines_of(fmt_run.stdout)))

    # -------------------------------------------------------------- extremes
    black = run([str(ASSETS / "black_1x1.png")])
    black_lines = lines_of(black.stdout)
    check("1x1 black: exit 0", black.returncode == 0, black.stderr)
    check("1x1 black: 40 lines of 80 $",
          black_lines == ["$" * 80] * 40)

    white = run([str(ASSETS / "white_1x1.png")])
    check("1x1 white: exit 0", white.returncode == 0, white.stderr)
    check("1x1 white: 40 blank lines", white.stdout == "\n" * 40)
    check("1x1 white: splitlines gives 40", len(lines_of(white.stdout)) == 40)

    small = run([str(ASSETS / "small_3x2.png")])
    small_lines = lines_of(small.stdout)
    check("3x2: exit 0", small.returncode == 0, small.stderr)
    check("3x2: 27 rows", len(small_lines) == 27, str(len(small_lines)))
    check("3x2: widths <= 80", all(len(line) <= 80 for line in small_lines))

    wide = run([str(ASSETS / "wide_1000x10.png")])
    wide_lines = lines_of(wide.stdout)
    check("1000x10: exit 0", wide.returncode == 0, wide.stderr)
    check("1000x10: 1 row", len(wide_lines) == 1, str(len(wide_lines)))
    check("1000x10: width <= 80", len(wide_lines[0]) <= 80)
    check("1000x10: non-empty", wide_lines[0] != "")

    wide5k = run([str(ASSETS / "wide_5000x1.png")])
    wide5k_lines = lines_of(wide5k.stdout)
    check("5000x1: exit 0", wide5k.returncode == 0, wide5k.stderr)
    check("5000x1: 1 row", len(wide5k_lines) == 1, str(len(wide5k_lines)))

    tall = run([str(ASSETS / "tall_10x1000.png")])
    tall_lines = lines_of(tall.stdout)
    check("10x1000: exit 0", tall.returncode == 0, tall.stderr)
    check("10x1000: 4000 rows", len(tall_lines) == 4000, str(len(tall_lines)))
    check("10x1000: all widths <= 80", all(len(line) <= 80 for line in tall_lines))

    tall5k = run([str(ASSETS / "tall_1x5000.png")])
    tall5k_lines = lines_of(tall5k.stdout)
    check("1x5000: exit 0", tall5k.returncode == 0, tall5k.stderr)
    check("1x5000: rows clamped to 10000", len(tall5k_lines) == 10000,
          str(len(tall5k_lines)))
    check("1x5000: all widths <= 80",
          all(len(line) <= 80 for line in tall5k_lines))

    w1 = run([grad, "-w", "1"])
    w1_lines = lines_of(w1.stdout)
    check("-w 1: exit 0", w1.returncode == 0, w1.stderr)
    check("-w 1: rows clamp to 1 (round(0.5) -> 0)", len(w1_lines) == 1,
          str(len(w1_lines)))
    check("-w 1: one character, mid-gray x", w1_lines == ["x"])

    aspect1 = run([grad, "--aspect", "1.0"])
    aspect_quarter = run([grad, "--aspect", "0.25"])
    check("--aspect 1.0: 80 rows", len(lines_of(aspect1.stdout)) == 80,
          str(len(lines_of(aspect1.stdout))))
    check("--aspect 0.25: 20 rows", len(lines_of(aspect_quarter.stdout)) == 20,
          str(len(lines_of(aspect_quarter.stdout))))
    aspect_extreme = run([grad, "--aspect", "1e308"], timeout=30)
    check("--aspect 1e308: exit 0", aspect_extreme.returncode == 0,
          aspect_extreme.stderr)
    check("--aspect 1e308: rows clamp to 10000",
          len(lines_of(aspect_extreme.stdout)) == 10000,
          str(len(lines_of(aspect_extreme.stdout))))
    aspect_inf = run([grad, "--aspect", "inf"], timeout=30)
    check("--aspect inf: exit 0", aspect_inf.returncode == 0, aspect_inf.stderr)
    check("--aspect inf: rows clamp to 10000",
          len(lines_of(aspect_inf.stdout)) == 10000,
          str(len(lines_of(aspect_inf.stdout))))

    # -------------------------------------------------------------- large image
    large_path = str(ASSETS / "large_3000x2000.jpg")
    started = time.perf_counter()
    large = run([large_path], timeout=30)
    elapsed = time.perf_counter() - started
    large_lines = lines_of(large.stdout)
    check("large 3000x2000: exit 0", large.returncode == 0, large.stderr)
    check("large 3000x2000: 27 rows", len(large_lines) == 27,
          str(len(large_lines)))
    check("large 3000x2000: max width 80", max(map(len, large_lines)) == 80)
    check("large 3000x2000: under 10 s", elapsed < 10.0, f"{elapsed:.3f}s")
    print(f"      (large render took {elapsed:.3f}s)")

    # ------------------------------------------------------------------ errors
    missing = run([str(ASSETS / "does_not_exist.png")])
    check("missing path: exit 1", missing.returncode == 1, str(missing.returncode))
    check("missing path: stdout empty", missing.stdout == "")
    check("missing path: one-line clean stderr",
          len(missing.stderr.splitlines()) == 1
          and "Traceback" not in missing.stderr
          and missing.stderr.startswith("img2ascii.py: error:"),
          repr(missing.stderr))

    invalid_file = ARTIFACTS / "not_an_image.txt"
    invalid_file.write_text("this is not an image\n", encoding="utf-8")
    invalid = run([str(invalid_file)])
    check("invalid image: exit 1", invalid.returncode == 1, str(invalid.returncode))
    check("invalid image: no traceback",
          "Traceback" not in invalid.stderr
          and len(invalid.stderr.splitlines()) == 1,
          repr(invalid.stderr))

    directory = run([str(ASSETS)])
    check("directory as input: exit 1", directory.returncode == 1)
    check("directory as input: clean stderr",
          "Traceback" not in directory.stderr
          and len(directory.stderr.splitlines()) == 1)

    bad_out = run([grad, "-o", str(ARTIFACTS / "no_such_dir" / "x.txt")])
    check("-o unwritable: exit 1", bad_out.returncode == 1)
    check("-o unwritable: clean stderr",
          "Traceback" not in bad_out.stderr
          and len(bad_out.stderr.splitlines()) == 1)

    error_cases = [
        (["-w", "0"], "-w 0", "argument -w/--width"),
        (["-w", "-5"], "-w -5", "argument -w/--width"),
        (["--aspect", "0"], "--aspect 0", "argument --aspect"),
        (["--aspect", "-1"], "--aspect -1", "argument --aspect"),
        (["--gamma", "0"], "--gamma 0", "argument --gamma"),
        (["--gamma", "-2"], "--gamma -2", "argument --gamma"),
        (["--gamma", "nan"], "--gamma nan", "argument --gamma"),
        (["--ramp", "x"], "--ramp x", "argument --ramp"),
        (["--ramp", ""], "--ramp empty", "argument --ramp"),
        (["--charset", "nope"], "bad charset", "invalid choice"),
        (["--bg", "purple"], "bad bg", "invalid choice"),
    ]
    for extra, label, needle in error_cases:
        result = run([grad, *extra])
        check(f"arg error {label}: exit 2", result.returncode == 2,
              str(result.returncode))
        check(f"arg error {label}: usage on stderr", "usage:" in result.stderr)
        check(f"arg error {label}: mentions {needle}", needle in result.stderr)
        check(f"arg error {label}: stdout empty", result.stdout == "")
        check(f"arg error {label}: no traceback", "Traceback" not in result.stderr)

    # -------------------------------------------------------------- summary
    print()
    print(f"{CHECKS} checks, {len(FAILURES)} failed")
    if FAILURES:
        for name in FAILURES:
            print(f"  FAILED: {name}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
