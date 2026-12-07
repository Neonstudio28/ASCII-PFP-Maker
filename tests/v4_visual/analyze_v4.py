#!/usr/bin/env python3
"""Visual-quality metrics for img2ascii renders (verifier #4)."""
import math, re, subprocess, sys, importlib.util
from collections import Counter
from pathlib import Path
from PIL import Image

HERE = Path("/Users/harshit/image-to-ascii/tests/v4_visual")
TOOL = Path("/Users/harshit/image-to-ascii/img2ascii.py")

spec = importlib.util.spec_from_file_location("img2ascii", TOOL)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
RAMP = mod.CHARSETS["classic"]
assert len(RAMP) == 70, len(RAMP)

def rows_for(w, iw, ih):
    return max(1, round(ih * (w / iw) * 0.5))

def load_art(p):
    return Path(p).read_text(encoding="utf-8").splitlines()

def gray_grid(img, w, rows):
    return list(img.convert("L").resize((w, rows), Image.Resampling.LANCZOS).tobytes())

def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0

def analyze(name, src_name, w, variant=""):
    src = HERE / src_name
    art_p = HERE / f"{name}.txt"
    if not art_p.exists():
        return None
    lines = load_art(art_p)
    img = Image.open(src)
    iw, ih = img.size
    want = rows_for(w, iw, ih)
    widths = Counter(len(l) for l in lines)
    chars = [c for l in lines for c in l]
    hist = Counter(chars)
    n = len(chars)
    top_char, top_n = hist.most_common(1)[0]
    g = gray_grid(img, w, want)
    # map chars back to gray (only full-width cells; trailing trim complicates)
    idx = {c: i for i, c in enumerate(RAMP)}
    pairs = []
    for y, line in enumerate(lines):
        for x, c in enumerate(line):
            if x < w and y < want:
                pairs.append((idx[c], g[y * w + x]))
    rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
    # mean gray per ramp index used
    byidx = {}
    for ci, gv in pairs:
        byidx.setdefault(ci, []).append(gv)
    means = {ci: sum(v) / len(v) for ci, v in byidx.items()}
    # spaces location
    space_grays = [gv for ci, gv in pairs if RAMP[ci] == " "]
    # distinct chars, punctuation vs alnum
    distinct = len(hist)
    alnum = sum(1 for c in chars if c.isalnum())
    punct = sum(1 for c in chars if not c.isalnum() and c != " ")
    spaces = hist.get(" ", 0)
    return {
        "name": name, "w": w, "rows": len(lines), "want": want,
        "widths": widths, "n": n, "distinct": distinct,
        "top": top_char, "top_pct": 100.0 * top_n / n,
        "spaces_pct": 100.0 * spaces / n,
        "space_min": min(space_grays) if space_grays else None,
        "space_max": max(space_grays) if space_grays else None,
        "rho": rho, "alnum_pct": 100.0 * alnum / n, "punct_pct": 100.0 * punct / n,
        "means": means, "hist": hist,
    }

print("=" * 78)
print("ROWS / WIDTHS / HISTOGRAM")
print("=" * 78)
cases = [
    ("portrait_w40", "portrait2.png", 40), ("portrait_w80", "portrait2.png", 80),
    ("portrait_w120", "portrait2.png", 120), ("portrait_w80_invert", "portrait2.png", 80),
    ("sphere_w40", "sphere.png", 40), ("sphere_w80", "sphere.png", 80),
    ("sphere_w120", "sphere.png", 120), ("sphere_w80_invert", "sphere.png", 80),
    ("scene_w40", "scene.png", 40), ("scene_w80", "scene.png", 80),
    ("scene_w120", "scene.png", 120), ("scene_w80_invert", "scene.png", 80),
    ("checker_w40", "checker.png", 40), ("checker_w80", "checker.png", 80),
    ("checker_w120", "checker.png", 120),
    ("color_w40", "color.png", 40), ("color_w80", "color.png", 80),
    ("color_w120", "color.png", 120), ("color_w80_invert", "color.png", 80),
    ("photo_w40", "photo.png", 40), ("photo_w80", "photo.png", 80),
    ("photo_w120", "photo.png", 120),
]
results = []
for name, src, w in cases:
    r = analyze(name, src, w)
    if r:
        results.append(r)
        print(f"{name:22s} rows={r['rows']:3d}/{r['want']:<3d} {'OK' if r['rows']==r['want'] else 'BAD'}"
              f" len={dict(r['widths'])} distinct={r['distinct']:2d} top={r['top']!r}:{r['top_pct']:4.1f}%"
              f" sp={r['spaces_pct']:4.1f}% rho={r['rho']:+.3f}")
        if r['space_min'] is not None:
            print(f"{'':22s} spaces gray min/max = {r['space_min']}/{r['space_max']}")

print()
print("=" * 78)
print("MAPPING MONOTONICITY (mean gray per ramp index, used indices)")
print("=" * 78)
for name in ("portrait_w80", "sphere_w80", "scene_w80", "photo_w80"):
    r = next(x for x in results if x["name"] == name)
    seq = sorted(r["means"].items())
    inv = [(RAMP[a], round(r["means"][a], 1)) for a, b in zip(seq, seq[1:]) if b[1] < a[1] - 1.0]
    print(f"{name:16s} indices={len(seq):2d} range={seq[0][0]}..{seq[-1][0]}"
          f" mean-gray={seq[0][1]:.0f}..{seq[-1][1]:.0f} inversions={len(inv)}")
    if inv:
        print("   inversions:", inv[:8])

print()
print("=" * 78)
print("SPHERE ROUNDNESS (bbox of non-background cells)")
print("=" * 78)
for name, bgchar in (("sphere_w80", "M"), ("sphere_w120", "M"), ("sphere_w40", "M")):
    lines = load_art(HERE / f"{name}.txt")
    pts = [(x, y) for y, l in enumerate(lines) for x, c in enumerate(l) if c != bgchar]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    bw = max(xs) - min(xs) + 1; bh = max(ys) - min(ys) + 1
    print(f"{name:12s} bbox {bw}x{bh} rows  physical ratio (bh*2)/bw = {(bh*2)/bw:.3f}")

print()
print("=" * 78)
print("CHECKER BLOCK QUALITY (row 0 runs; ideal block = 10/5 chars at w80)")
print("=" * 78)
for name, w in (("checker_w40", 40), ("checker_w80", 80), ("checker_w120", 120)):
    lines = load_art(HERE / f"{name}.txt")
    row = lines[0]
    runs = []
    for c in row:
        if runs and runs[-1][0] == c:
            runs[-1][1] += 1
        else:
            runs.append([c, 1])
    print(f"{name:13s} runs={[(c, n) for c, n in runs][:8]} ...")
    print(f"{'':13s} longest={max(n for _, n in runs)}  solid fraction in first block={runs[0][1]}/{w//8}")
    # vertical run at x=0
    col = [l[0] for l in lines if len(l) > 0]
    vruns = []
    for c in col:
        if vruns and vruns[-1][0] == c:
            vruns[-1][1] += 1
        else:
            vruns.append([c, 1])
    print(f"{'':13s} vertical runs={[(c, n) for c, n in vruns][:8]}")

print()
print("=" * 78)
print("COLOR ANSI CHECK")
print("=" * 78)
color_txt = (HERE / "color_w80_color.txt").read_text()
pat = re.compile(r"\x1b\[38;2;(\d+);(\d+);(\d+)m(.)\x1b\[0m")
parsed = [(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)) for m in pat.finditer(color_txt)]
stripped = pat.sub(lambda m: m.group(4), color_txt)
plain = (HERE / "color_w80.txt").read_text()
print(f"escaped cells={len(parsed)}  escapes_wellformed={color_txt.count(chr(27)) == 2*len(parsed)}")
print(f"stripped == plain: {stripped == plain}")
if stripped != plain:
    import difflib
    a, b = stripped.splitlines(), plain.splitlines()
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            print("first diff line", i, repr(x[:60]), repr(y[:60])); break
# quadrant mean colors: art 80x20, quadrants 40x10
W, H = 80, 20
quads = {"red": [], "green": [], "blue": [], "yellow": []}
for y, line in enumerate(stripped.splitlines()):
    for x, ch in enumerate(line):
        pass
# rebuild per-cell color from parsed stream preserving spaces (spaces have no escape)
# easier: iterate original text line by line with regex tokenization
for y, line in enumerate(color_txt.splitlines()):
    x = 0
    for m in pat.finditer(line):
        # count plain chars before match
        pass
# Use a direct cell map: non-space chars have escapes, spaces are single spaces.
cellmap = {}
for y, line in enumerate(color_txt.splitlines()):
    x = 0
    i = 0
    while i < len(line):
        if line.startswith("\x1b[38;2;", i):
            m = pat.match(line, i)
            cellmap[(x, y)] = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            x += 1
            i = m.end()
        elif line[i] == "\x1b":
            # reset sequence
            i = line.index("m", i) + 1
        else:
            x += 1
            i += 1
for y in range(H):
    for x in range(W):
        if (x, y) not in cellmap:
            continue
        key = ("red" if x < 40 else "green") if y < 10 else ("blue" if x < 40 else "yellow")
        quads[key].append(cellmap[(x, y)])
expect = {"red": (220, 30, 30), "green": (30, 200, 40), "blue": (40, 60, 220), "yellow": (240, 220, 30)}
for k, v in quads.items():
    mean = tuple(sum(c[i] for c in v) / len(v) for i in range(3))
    e = expect[k]
    err = max(abs(mean[i] - e[i]) for i in range(3))
    print(f"{k:7s} mean=({mean[0]:.0f},{mean[1]:.0f},{mean[2]:.0f}) expect={e} maxerr={err:.0f} n={len(v)}")

print()
print("=" * 78)
print("DETERMINISM")
print("=" * 78)
for stem in ("portrait", "sphere", "scene", "checker", "color", "photo"):
    a = HERE / f"{stem}_w80.txt"; b = HERE / f"{stem}_w80_repeat.txt"
    if a.exists() and b.exists():
        print(f"{stem:10s} identical={a.read_bytes() == b.read_bytes()}")

print()
print("=" * 78)
print("RAMP COVERAGE ACROSS ALL RENDERS")
print("=" * 78)
allh = Counter()
for r in results:
    allh.update(r["hist"])
used = [c for c in RAMP if allh[c] > 0]
print(f"ramp levels used: {len(used)}/70")
print("missing:", repr("".join(c for c in RAMP if allh[c] == 0)))
print("classic portrait chars present:",
      {c: allh[c] for c in "#&W@%$0123456789" if allh[c]})
