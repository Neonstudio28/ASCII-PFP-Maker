#!/usr/bin/env python3
"""Quantitative visual-quality checks for img2ascii renders (v4)."""
from __future__ import annotations

import math
import re
import statistics
import sys
from collections import Counter

from PIL import Image

D = "/Users/harshit/image-to-ascii/tests/v4_visual"
RAMP = "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
IDX = {c: i for i, c in enumerate(RAMP)}
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def load(path: str) -> str:
    return open(path, encoding="utf-8").read()


def lines_of(art: str) -> list[str]:
    return art.splitlines()


def rows_formula(fixture: str, width: int) -> int:
    with Image.open(f"{D}/{fixture}.png") as im:
        w, h = im.size
    return max(1, round(h * (width / w) * 0.5))


def grid_luma(fixture: str, width: int, rows: int) -> bytes:
    with Image.open(f"{D}/{fixture}.png") as im:
        rgb = im.convert("RGB")
        gray = rgb.convert("L").resize((width, rows), Image.Resampling.LANCZOS)
    return gray.tobytes()


def pad(lines: list[str], width: int) -> list[str]:
    return [line.ljust(width) for line in lines]


def histogram(art: str, width: int = 80) -> Counter:
    c: Counter = Counter()
    for line in pad(lines_of(art), width):
        c.update(line)
    return c


def density_stats(art: str, width: int = 80) -> dict:
    c = histogram(art, width)
    total = sum(c.values())
    # exclude newline (not counted by splitlines)
    top_char, top_n = c.most_common(1)[0]
    used = sorted(c)
    return {
        "chars": total,
        "distinct": len(used),
        "top": (top_char, top_n, top_n / total),
        "space": c.get(" ", 0) / total,
        "blankish": sum(c.get(ch, 0) for ch in " .`'") / total,
    }


def mean_luma_by_index(fixture: str, width: int, rows: int, art: str) -> dict[int, float]:
    data = grid_luma(fixture, width, rows)
    lines = pad(lines_of(art), width)
    acc: dict[int, list[int]] = {}
    for y, line in enumerate(lines):
        for x, ch in enumerate(line):
            if ch == " ":
                idx = 69
            else:
                idx = IDX.get(ch)
            if idx is None:
                continue
            acc.setdefault(idx, []).append(data[y * width + x])
    return {k: statistics.fmean(v) for k, v in acc.items()}


def pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    vy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return cov / (vx * vy) if vx and vy else 0.0


def check_rows() -> None:
    print("\n== ROWS vs FORMULA ==")
    for fixture in ("portrait", "sphere", "scene", "checker", "color_quads", "real_photo"):
        for width in (40, 80, 120):
            art = load(f"{D}/out_{fixture}_w{width}.txt")
            got = len(lines_of(art))
            want = rows_formula(fixture, width)
            widths = {len(l) for l in lines_of(art)}
            print(f"{fixture:12s} w{width:<3d} rows got={got:<3d} want={want:<3d} "
                  f"{'OK' if got == want else 'MISMATCH'} line-len set={sorted(widths)[:4]}"
                  f"{'...' if len(widths) > 4 else ''} maxlen={max(widths)}")


def check_histograms() -> None:
    print("\n== HISTOGRAMS (default renders) ==")
    for fixture in ("portrait", "sphere", "scene", "checker"):
        for width in (40, 80, 120):
            art = load(f"{D}/out_{fixture}_w{width}.txt")
            st = density_stats(art, width)
            top_char, top_n, top_frac = st["top"]
            print(f"{fixture:9s} w{width:<3d} distinct={st['distinct']:2d}/70 "
                  f"top='{top_char}' {top_frac*100:5.1f}%  space={st['space']*100:5.1f}% "
                  f"blankish={st['blankish']*100:5.1f}%  chars={st['chars']}")


def check_monotonic() -> None:
    print("\n== LUMINANCE -> DENSITY CORRELATION (default, w80) ==")
    for fixture in ("portrait", "sphere", "scene", "checker"):
        width = 80
        rows = rows_formula(fixture, width)
        art = load(f"{D}/out_{fixture}_w80.txt")
        ml = mean_luma_by_index(fixture, width, rows, art)
        idxs = sorted(ml)
        # correlation between char index and mean source luma: should be strongly negative
        # (low index = dark char = dark source)
        data = grid_luma(fixture, width, rows)
        char_idx: list[float] = []
        lumas: list[float] = []
        for y, line in enumerate(pad(lines_of(art), width)):
            for x, ch in enumerate(line):
                char_idx.append(69.0 if ch == " " else IDX[ch])
                lumas.append(data[y * width + x])
        r = pearson(char_idx, lumas)
        # monotonicity of mean luma across used indices
        means = [ml[i] for i in idxs]
        inversions = sum(1 for a, b in zip(means, means[1:]) if b < a - 1e-6)
        print(f"{fixture:9s} r(index,luma)={r:+.3f} usedIdx={len(idxs):2d} "
              f"meanLuma[{idxs[0]}]={means[0]:.0f} meanLuma[{idxs[-1]}]={means[-1]:.0f} "
              f"non-monotonic steps={inversions}")


def sphere_roundness() -> None:
    print("\n== SPHERE ROUNDNESS (default) ==")
    for width in (40, 80, 120):
        rows = rows_formula("sphere", width)
        art = load(f"{D}/out_sphere_w{width}.txt")
        lines = lines_of(art)
        pts = []
        for y, line in enumerate(lines):
            xs = [x for x, ch in enumerate(line) if (69 if ch == " " else IDX[ch]) <= 55]
            if xs:
                pts.append((y, min(xs), max(xs)))
        if not pts:
            print(f"w{width}: no disc detected")
            continue
        y0, y1 = pts[0][0], pts[-1][0]
        x0 = min(p[1] for p in pts)
        x1 = max(p[2] for p in pts)
        wchars = x1 - x0 + 1
        hrows = y1 - y0 + 1
        # visual aspect: char cells assumed 2x taller than wide
        vis = wchars / (hrows * 2)
        # ideal disc half-width profile, centered on bbox
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2
        rx = wchars / 2
        ry = hrows / 2
        err = []
        for y, lo, hi in pts:
            if abs(y - cy) > ry * 0.9:
                continue
            ideal_half = rx * math.sqrt(max(0.0, 1 - ((y - cy) / ry) ** 2))
            meas_half = (hi - lo) / 2
            err.append(abs(meas_half - ideal_half))
        # exclude bottom rows where dark crescent merges with shadow? none
        mae = statistics.fmean(err) if err else float("nan")
        print(f"w{width:<3d} bbox chars {wchars}x{hrows} rows  visual w/h={vis:.2f} "
              f"row-span={y0}-{y1}  profile MAE={mae:.2f} chars")


def checker_quality() -> None:
    print("\n== CHECKER (8x8) BLOCK QUALITY ==")
    for width in (40, 80, 120):
        rows = rows_formula("checker", width)
        art = load(f"{D}/out_checker_w{width}.txt")
        lines = pad(lines_of(art), width)
        cell_w = width / 8.0
        cell_h = rows / 8.0
        cells_ok = 0
        cells = []
        intra_std = []
        gray = 0
        total = 0
        for gy in range(8):
            for gx in range(8):
                xs = range(int(round(gx * cell_w)), int(round((gx + 1) * cell_w)))
                ys = range(int(round(gy * cell_h)), int(round((gy + 1) * cell_h)))
                vals = []
                for y in ys:
                    for x in xs:
                        ch = lines[y][x]
                        vals.append(69 if ch == " " else IDX[ch])
                if not vals:
                    continue
                mean = statistics.fmean(vals)
                is_black = (gx + gy) % 2 == 0
                correct = sum(1 for v in vals if (v <= 10 if is_black else v >= 64))
                frac = correct / len(vals)
                if frac >= 0.75:
                    cells_ok += 1
                cells.append((gx, gy, is_black, mean, frac))
                intra_std.append(statistics.pstdev(vals))
                gray += sum(1 for v in vals if 15 <= v <= 55)
                total += len(vals)
        print(f"w{width:<3d} cells_ok(>=75% correct)={cells_ok}/64 "
              f"mean intra-cell std={statistics.fmean(intra_std):.1f} "
              f"gray(15..55)={gray/total*100:.1f}%")
        # 8x8 map of cell means (0=black, 9=white)
        print("   cell mean map (0=dark .. 9=light):")
        for gy in range(8):
            row = ""
            for gx in range(8):
                m = [c for c in cells if c[0] == gx and c[1] == gy][0][3]
                row += str(min(9, max(0, int(round(m / 69 * 9)))))
            print("   " + row)
        # worst cells
        worst = sorted(cells, key=lambda c: c[4])[:3]
        for gx, gy, is_black, mean, frac in worst:
            print(f"   worst cell gx={gx} gy={gy} want={'black' if is_black else 'white'} "
                  f"mean_idx={mean:.1f} correct_frac={frac:.2f}")


def invert_check() -> None:
    print("\n== INVERT vs DEFAULT on DARK TERMINAL model ==")
    # Dark terminal: ink is light, so displayed luminance = 1 - coverage.
    # coverage = ramp index/69 (dense chars bright); space = 0.
    # Correct output should have r(displayed_luma, source_luma) > 0.
    for fixture in ("portrait", "scene"):
        width = 80
        rows = rows_formula(fixture, width)
        data = grid_luma(fixture, width, rows)
        for variant in ("w80", "w80_invert"):
            art = load(f"{D}/out_{fixture}_{variant}.txt")
            disp, lumas = [], []
            for y, line in enumerate(pad(lines_of(art), width)):
                for x, ch in enumerate(line):
                    idx = 69 if ch == " " else IDX[ch]
                    disp.append(1 - idx / 69)
                    lumas.append(data[y * width + x] / 255)
            r = pearson(disp, lumas)
            print(f"{fixture:9s} {variant:10s} r(displayed_luma_dark_term, source_luma)={r:+.3f}")
    # space location check for invert
    art = load(f"{D}/out_portrait_w80_invert.txt")
    rows = rows_formula("portrait", 80)
    data = grid_luma("portrait", 80, rows)
    spaces = [data[y * 80 + x] for y, line in enumerate(pad(lines_of(art), 80))
              for x, ch in enumerate(line) if ch == " "]
    nonspaces = [data[y * 80 + x] for y, line in enumerate(pad(lines_of(art), 80))
                 for x, ch in enumerate(line) if ch != " "]
    print(f"invert portrait: spaces={len(spaces)} "
          f"space mean luma={statistics.fmean(spaces) if spaces else float('nan'):.0f}, "
          f"non-space mean={statistics.fmean(nonspaces):.0f}")


def color_check() -> None:
    print("\n== COLOR (color_quads, w80) ==")
    raw = load(f"{D}/out_color_quads_w80_color.txt")
    plain = load(f"{D}/out_color_quads_w80.txt")
    stripped = ANSI.sub("", raw)
    print(f"stripped == plain: {stripped == plain}")
    if stripped != plain:
        a, b = stripped.splitlines(), plain.splitlines()
        for i, (la, lb) in enumerate(zip(a, b)):
            if la != lb:
                print(f"  first diff row {i}: stripped={la[:60]!r} plain={lb[:60]!r}")
                break
    rows = rows_formula("color_quads", 80)
    lines = raw.splitlines()
    # tokenize escapes + visible chars
    quad_rgb: dict[str, list[tuple[int, int, int]]] = {
        "TL red": [], "TR green": [], "BL blue": [], "BR yellow": []}
    escape_count = 0
    colored_spaces = 0
    for y, line in enumerate(lines):
        cur = None
        x = 0
        for tok in re.findall(r"\x1b\[[0-9;]*m|.", line):
            if tok.startswith("\x1b"):
                escape_count += 1
                m = re.match(r"\x1b\[38;2;(\d+);(\d+);(\d+)m", tok)
                cur = tuple(int(g) for g in m.groups()) if m else None
                continue
            if tok == " ":
                if cur is not None:
                    colored_spaces += 1
                cur = None
                x += 1
                continue
            if cur is not None and y < rows and x < 80:
                key = ("TL red" if y < rows // 2 else "BL blue") if x < 40 else (
                    "TR green" if y < rows // 2 else "BR yellow")
                quad_rgb[key].append(cur)
            x += 1
    src = {"TL red": (220, 30, 30), "TR green": (30, 200, 40),
           "BL blue": (30, 60, 220), "BR yellow": (240, 220, 20)}
    for key, vals in quad_rgb.items():
        if not vals:
            print(f"{key:10s} no colored cells")
            continue
        mean = tuple(round(statistics.fmean(v[i] for v in vals)) for i in range(3))
        print(f"{key:10s} n={len(vals):4d} mean_ansi={mean} source={src[key]} "
              f"dist={math.dist(mean, src[key]):.1f}")
    print(f"escapes={escape_count} colored_spaces={colored_spaces} "
          f"nonspace_plain={sum(len(l.replace(' ', '')) for l in plain.splitlines())}")


def banding() -> None:
    print("\n== SMOOTHNESS / BANDING (sphere w80, center row) ==")
    art = load(f"{D}/out_sphere_w80.txt")
    lines = lines_of(art)
    for y in (10, 20, 30):
        line = lines[y]
        runs = []
        prev = None
        n = 0
        for ch in line:
            if ch == prev:
                n += 1
            else:
                if prev is not None:
                    runs.append((prev, n))
                prev, n = ch, 1
        runs.append((prev, n))
        print(f"row {y}: runs={len(runs)} maxrun={max(r for _, r in runs)} "
              f"distinct={len(set(line))}")
    # whole-sphere distinct count
    allc = Counter("".join(lines))
    print(f"sphere w80 distinct chars={len(allc)} top5={allc.most_common(5)}")


def main() -> None:
    check_rows()
    check_histograms()
    check_monotonic()
    sphere_roundness()
    checker_quality()
    invert_check()
    color_check()
    banding()


if __name__ == "__main__":
    main()
