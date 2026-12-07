#!/usr/bin/env python3
"""ASCII PFP Maker - headless CLI for dense ASCII portraits.

Renders the same art as ASCII Studio without needing Tkinter: text to stdout
or a file, plus shareable PNG/HTML exports. Made for humans and AI agents.

Examples:
    python3 ascii_pfp.py photo.jpg
    python3 ascii_pfp.py photo.jpg -w 60 --png pfp.png
    python3 ascii_pfp.py photo.jpg --bg white --invert -o art.txt
"""

from __future__ import annotations

import argparse
import sys

import ascii_render as render
import img2ascii as core

DEFAULT_WIDTH = 50
DEFAULT_ASPECT = 0.6


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, got {text!r}")
    if value <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def _positive_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number, got {text!r}")
    if value <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return value


def _ramp_value(text: str) -> str:
    if len(text) < 2:
        raise argparse.ArgumentTypeError("ramp must contain at least 2 characters")
    return text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ascii-pfp",
        description=(
            "Turn a photo into dense ASCII art - the same look as ASCII Studio. "
            "Defaults to the reference portrait recipe: 50 columns, black "
            "background, a glyph in every cell, 10% glyph lift."
        ),
    )
    parser.add_argument("input", help="input image path")
    parser.add_argument(
        "-w", "--width", type=_positive_int, default=DEFAULT_WIDTH,
        metavar="WIDTH", help="output width in characters (default: 50)",
    )
    parser.add_argument(
        "--aspect", type=_positive_float, default=DEFAULT_ASPECT,
        metavar="ASPECT", help="character height/width ratio (default: 0.6)",
    )
    parser.add_argument(
        "--charset", choices=list(core.CHARSETS), default="classic",
        help="preset character ramp (default: classic)",
    )
    parser.add_argument(
        "--ramp", type=_ramp_value, metavar="RAMP",
        help="custom ramp, darkest to lightest (overrides --charset)",
    )
    parser.add_argument(
        "--gamma", type=_positive_float, default=1.0, metavar="GAMMA",
        help="gamma applied to luminance before mapping (default: 1.0)",
    )
    parser.add_argument(
        "--invert", action="store_true",
        help="swap dark and light (use when the face disappears)",
    )
    parser.add_argument(
        "--bg", choices=list(core.BACKGROUNDS), default="black",
        help="background for transparency and PNG export (default: black)",
    )
    parser.add_argument(
        "--glyph", choices=("gray", "white", "color"), default="gray",
        help=(
            "glyph color: gray = the photo's own brightness, "
            "white = flat, color = full RGB (default: gray)"
        ),
    )
    parser.add_argument(
        "--boost", type=float, default=10.0, metavar="PCT",
        help="lift glyphs toward the background color, 0-100 (default: 10)",
    )
    parser.add_argument(
        "--no-fill", action="store_true",
        help="allow blank cells (default: every cell gets a glyph)",
    )
    parser.add_argument(
        "-o", "--output", metavar="ART",
        help="write the text art to ART instead of stdout",
    )
    parser.add_argument(
        "--png", metavar="PNG", help="also export a shareable ~1500px PNG",
    )
    parser.add_argument(
        "--html", metavar="HTML", help="also export an HTML page",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    boost = max(0.0, min(100.0, args.boost))
    try:
        grid, _thumb, meta = render.render_grid(
            args.input,
            width=args.width,
            aspect=args.aspect,
            charset=args.charset,
            gamma=args.gamma,
            invert=args.invert,
            bg=args.bg,
            glyph=args.glyph,
            boost=boost,
            fill=not args.no_fill,
            ramp=args.ramp,
        )
    except core.ImageLoadError as exc:
        print(f"ascii-pfp: error: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, MemoryError) as exc:
        print(f"ascii-pfp: error: {exc}", file=sys.stderr)
        return 1

    text = render.grid_to_text(grid)
    written = []
    try:
        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            written.append(args.output)
        if args.png:
            size = render.render_png(grid, args.png, args.bg, args.glyph == "color")
            written.append(f"{args.png} ({size[0]}x{size[1]}px)")
        if args.html:
            with open(args.html, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(render.grid_to_html(grid, args.bg, args.glyph == "color"))
            written.append(args.html)
    except (OSError, ValueError) as exc:
        print(f"ascii-pfp: error: {exc}", file=sys.stderr)
        return 1

    if written:
        print(
            f"ascii-pfp: {meta['width']}x{meta['rows']} chars -> "
            + ", ".join(written),
            file=sys.stderr,
        )
    if not args.output and not written:
        sys.stdout.write(text)
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
