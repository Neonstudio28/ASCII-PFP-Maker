# img2ascii — Visual Quality / Style Fidelity Verification (verifier #4)

**Scope:** visual output quality and style fidelity only. I did not re-verify CLI
exit codes, error handling, or pixel math beyond what is needed to judge the art.
**Tool:** `/Users/harshit/image-to-ascii/img2ascii.py` (read-only).
**Environment:** macOS, Python 3.14.7, Pillow 13.0.0.
**Work dir:** `/Users/harshit/image-to-ascii/tests/v4_visual/`.
**Verdict: SHIP.** No visual-quality blocker. Three low-severity cosmetic notes.

---

## 1. PASS/FAIL summary

| Check | Result | Evidence |
|---|---|---|
| Rows vs `max(1, round(h*(w/iw)*0.5))` | **PASS** | 22/22 renders exact (portrait 25/50/75, sphere 20/40/60, scene 13/27/40, checker 20/40/60, color 10/20/30, photo 11/22/34) |
| No vertical squash/stretch | **PASS** | Sphere bbox ratio `(rows*2)/cols` = **1.000** at w40/80/120 after excluding edge ringing (30x15, 60x30, 90x45) |
| Portrait reads as head/shoulders | **PASS** | 4/5 at w80, 4.5/5 at w120; silhouette, hair, eyes, nose, mouth, neck, shoulders all present |
| Sphere smooth shading | **PASS** | 5/5; 38 distinct chars and 50 transitions across the middle row; no banding |
| Scene reads as landscape | **PASS** | 4/5; sky gradient, round sun, two mountain ranges, ground all legible; better at 120 |
| Checkerboard clean alternating blocks | **PASS with caveat** | 4/5 at w80/w120; soft/rippled edges from Lanczos; w40 is below Nyquist and aliases |
| Ramp spread (no char >80%) | **PASS** | Highest single-char share 52.4% (sphere background), all others 7–36% |
| Spaces only in bright areas | **PASS** | Default spaces occur at gray **254–255**; invert spaces at **0–1**; all exact |
| Densest chars in darkest areas | **PASS** | Spearman ρ = **+0.981…+1.000** default, **−0.983…−1.000** invert; **0** mean-gray inversions |
| Contrast / README guidance | **PASS** | Default for light terminal, `--invert` for dark terminal; README lines 75–89 match reality |
| Color ANSI hues | **PASS** | Red/green/blue/yellow quadrant means within **1** RGB unit; truecolor `38;2;r;g;b` |
| Stripped color == plain | **PASS** | Exact byte/char match for color fixture (1600 cells) and portrait (3994 escaped + 6 spaces) |
| Determinism | **PASS** | 6/6 fixtures byte-identical across separate runs; no-flag default == `-w 80` |
| Style fidelity (classic 70-char) | **PASS** | All **70/70** ramp levels used; portrait w120 uses all 70; dense letters/digits/#&W@%$; no banding |

---

## 2. Recognizability scores (candid, 1–5)

| Fixture | w40 | w80 | w120 | Why |
|---|---:|---:|---:|---|
| `portrait.png` | 3.0 | **4.0** | **4.5** | Clear head/shoulders and facial features; 80-col eyes are impressionistic, 120-col is crisp. Background `@` wall and hair are both dense, so the outline is carried by tone rather than a hard contour. |
| `sphere.png` | 4.0 | **5.0** | **5.0** | Unmistakable shaded ball; smooth radial ramp from spaces/highlights to `@`/`B`/`%`; circular. |
| `scene.png` | 3.0 | **4.0** | **4.5** | Sky bands, circular sun, jagged mountain silhouettes, flat ground. Mountains are a little blobby at 80; 120 is clearly a landscape. |
| `checker.png` | 2.0 | **4.0** | **4.0** | Alternating blocks are obvious at 80/120, but edges are soft/rippled. At 40 the 8×8 pattern is below Nyquist: some rows average to a uniform `x` band. Not noise, but not a clean checker. |
| `photo.png` (Sonoma Horizon) | — | **3.5** | — | Real HEIC wallpaper (converted, 1000×562). Renders as a plausible horizon/landscape with smooth tonal structure, but the source is abstract so there is no specific subject to recognize. |

**Synthetic-portrait caveat:** the fixture is deliberately smooth and high-contrast
so structure is obvious; scores measure whether the pipeline preserves that
structure, not whether it can flatter a real photograph. An initial portrait draft
(`portrait_draft.png`) had a hair cap that swallowed the forehead; the scored
fixture is the refined `portrait.png` (identical to `portrait2.png`).

---

## 3. Key measurements

### Proportions
- Rows formula matched exactly on every fixture/width (22/22).
- Sphere, thresholded to exclude 1–2 cells of Lanczos edge ringing:
  - w40: 30×15 chars → physical `(15*2)/30 = 1.000`
  - w80: 60×30 → `1.000`
  - w120: 90×45 → `1.000`
- Sun disc in `scene.png`: 17×8 cells at threshold 55 → ratio 0.94; 9×5 at
  threshold 60 → 1.11. Roughly circular, no egg distortion.
- Character aspect is honored: `--aspect 0.5` plus a monospace cell ratio ≈2.0
  gives a round sphere in the font-rendered preview.

### Ramp / histogram
- Across all renders: **70/70** classic-ramp levels used; `# & W @ % $ 8 0 1`
  all present in quantity.
- `portrait_w120`: 70 distinct chars, top char `@` 35.9%, spaces 0.2%.
- `sphere_w120`: 67 distinct, top char `<` 52.4% (uniform background), no banding.
- `scene_w120`: 61 distinct, top char `*` 10.1%.
- `photo_w120`: 63 distinct, top char `&` 7.7%.
- `checker_w80`: 14 distinct, top char `#` 14.0%.
- Mean-gray per ramp index is strictly increasing (0 inversions) in every sampled
  render; ρ ≈ 1. This is a direct check that denser chars occupy darker cells.
- Portrait w120 punctuation share is 50.6%, but that is expected for this canonical
  ramp (it is half symbols by design); the face itself is a dense mix of letters,
  digits, and symbols, not punctuation-only.

### Spaces
- Default: portrait 6 spaces, all at gray 255; portrait w120 spaces at 254–255.
- Invert: portrait spaces at gray 0–1.
- No spaces in midtone or dark regions in any default render.

### Color
- `color.png` 80×20: 1600 escaped cells, all well-formed
  `ESC[38;2;R;G;Bm<char>ESC[0m`; stripped output equals plain output exactly.
- Quadrant means: red (219,30,31) vs (220,30,30); green (31,200,40) vs
  (30,200,40); blue (41,60,219) vs (40,60,220); yellow (239,220,30) vs
  (240,220,30). Max error 1.
- Portrait color: 3994 escapes + 6 plain spaces = 4000 cells; stripped == plain.
  Spaces are correctly emitted without escapes (README line 94–95).

### Determinism
- `portrait`, `sphere`, `scene`, `checker`, `color`, `photo`: all w80 repeat
  renders byte-identical.
- Default invocation (no `-w`) produced exactly the same 80×50 portrait as
  `-w 80`.

---

## 4. Sample art — portrait at 80 (80×50)

Source: refined `portrait.png` (400×500). `@` is the darkest background;
spaces/`'`/`` ` `` are the brightest face highlight.

````````
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@BBBBBBBBBBBBBBBBBBBBBBBB@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@B%8&&&&WWWWWWWWWWWWWWWWW&&&8%B@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@B8&&WWWMMM##############MMMWWW&&8B@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@B%&&WWWMM#####***********####MMWWW&&8B@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@B8&WWWM####****oooooooooo****####MWWW&&%@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@%&&WWMM##***ooao**********oooo***###MWW&&8B@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@8&&WWM##***oo*#*hdm0QQQ0Owdho**oo***##MMW&&8B@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@%&&WMM##**o*#owUx/)111)(|\trvY0pa**o**##MMWW&8@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@%&&WWM##*o*#bUt}??][}}{1)(|\tfjxuYOk**o*##MMW&&%@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@B8&WWM##*o#hY)--??-----?][}1)|/frnucYOh*o*##MMW&&B@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@%&&WM##**#m|---_~~<<<<~~_-?[{)|/frnvzXUq***##MWW&8@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B8&WWM#**#C}??_~>i!llll!i<~_?[})|/frncYYXO*#*#MMW&&B@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B&&WMM##8J]]?+<>!l;;::;;I!i<_?[1(\tjnvzYUXOWW*#MW&&%@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B&&WM##%m}[?_~!,^'     ^,;l>~<+?[1(/fnzYUUXw8M#MWW&%@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B&&WM#&*/}[-+i]xjf/\\/("^:I!<jzXYUCL0JcYUUUUa8#MWW&%@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B&&WMM%L11[-+i?|}}}[??]``,I!</rrucXXJUcYUUUYO&WMWW&%@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B&&WMWWn)1[-+<I~nCQCc- '":Ii<<|LwpqZXnzYUUUUC*&MW&&%@@@@@@@@@@@@@@
@@@@@@@@@@@@@@B8&WM&*j()}]_~!\a&88MX,":Ii>+_Y#&&&MOvXUJJJJUa8MW&&B@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@%&&W&*r\(1[?_~!l~+<;^:II-}~-]]1txxrxcYUJJJJUa8WW&8@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@B8&W8*n/\(1}]-_~i!l!iii~(|]]}1(|/jncXUJJJJJJa8W&&B@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@%&W&WXft\(){[]--_+++++{\|({)|/frnvzYJJJJJJC#8W&8@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@8&&%Zrrf/\(){}[[]]]][)((||\/frnvzYJCCCCCUZ8&&8B@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@B8&8#Xnxjf/\|())111{{{1)|\tjxucXUCCCCCCCCa8&8B@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@8&%bcvuxrjft/\\\\jnczXXzcvvzYJCCCCCCCUq8&8B@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@%&8wzzcvnnxrrjjxCOmwwmZ0YYUCCCCCCCLJZ&8%@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@B88pUYYXccvvvvunuvczXXYJCCCCCCCLCJwW8B@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@B%aQUJJUYYYYYYYYUJCCLLLLLLLLLJLb8BB@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@B@8dLJCLCCCCCLLLLLLLLLLLLCJCqW@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@BBBBB@@$$%hmQQQLLLLLLLLLLLLLQQZb&$$@@BBBBB@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@BBBB@@$$$@B8MoakwCYJLQQ0000000QLCUJmbhoM&B@$$$$@BBBB@@@@@@@@@@@@@@
@@@@@@@@@@@BB@@$$$B&*bw0CUXzcczzvxrxxxxrrxxxxxxuzzcczXYC0wboWB$$$@@BB@@@@@@@@@@@
@@@@@@@@BB@$$@8*bZLUXzzXXYYYYYYYcnj/|1}??[1(/jxvYYYYYYYXXzzXYCOdo&@$$@BBB@@@@@@@
@@@@@BB@$$B#dOJYXXYYUUUUUUUUUUUUcxj/|)}??[1|/jxcUUUUUUUUUUUUUYXXXU0p*%$$@BB@@@@@
@@@B@$$%*qLUYYUUJJUUUUUUUUUUUUUUYzcvnxrffjxnuvcXUUUUUUUUUUUUUUJJJUYYYCma8$$@BB@@
BB@$B#qLUYUJCJJJJJJJJJJJJJJJJJJJJCCCCCCLLCCCCCCJJJJJJJJJJJJJJJJJJJJCJUUYCwo%$@BB
@$8hOJUJCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCJJJJJCCCCCCCCCCCCCCCCCCCCCCCCCCCCCJUUQb&$$
&dQJCLLCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCLLCJLqM
QCLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLCL
QQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQ
0QQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQ0
00000000000000000000000000000000000000000000000000000000000000000000000000000000
OOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO
OOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO
ZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZ
mmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmm
wwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwww
wwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwww
````````

## 5. Sample art — scene at 80 (80×27)

````````
qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqwqpddddddddqwqqqqqqqqqqq
mmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmZmqmLzxt//juUOwwZmmmmmmmmm
000000000000000000000000000000000000000000000000000000O0x}+>iiiiii<?\YZ000000000
LLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLQX[>>>>i!!!ii>>>+tLLLLLLLLL
UUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUJz-<<i!I"^^^":li<~</CUUUUUUU
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXU|<~i!;```````,li<~_cYXXXXXX
ccccccccccccccccccccccccccccccccccccccccccccccccccccz)~~i!;```````"l!>~_nccccccc
nnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnuunnnnnnnnnnnnnnnnnnuf+~<il:^```^,I!>~<{unnnnnnn
rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrxjfrxrrrrrrrrrrrrrrrrrx|_<<>i!IIIl!i><~[jrrrrrrrr
fffffffffffffffffffffffffffffft/nYj/ffffffffffffffffffj/}_~<>>>>><<+?)ffffffffff
\\\\\\\\\//||\//\\\\\\\\\\//||rLpbwz/|\/\\\\\\\\\\\\\\\/t\)}]?--?[{(//\\\\\\\\\\
(((((((||)1xv|1)(|((((((||))jLpbppdbmu)1||(((((((((((||(11(|||((||||(((((((((((|
1111111}}fLdbmX/}}{11111}}fLdbppppppdbOr}}1111111111}[})jv/{[}1111111111111111{}
[[[}}]?\CdbppdbdLr{?][?]fQhoabdpppppppbbL/?]}}}}[??[(xJwdbdOz/}??[}}}[}}}}]??[)j
???__(Jkadppppppbbmc)?fZ*#*****akdppppppbdU)__+_[/zOpbbpppbkdZXt[__-?-++-{tz0pb
_~<1Jh#***oahbdpqqdhkd#M*o********ahbpppqqbdz)xQb*M#ahbddppqqpdbbmYt]_}tXmhohbpq
i{C*W#***#####**aho*#M****####***####*akbhhoMMWW#***####*oahbddddko*hboW&W##**ak
Xkokbkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkbbkkkkkkkkkkkkkbbbkkkkhhkbbbkkkkkk
pmZmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmm
wqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
pppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppppp
dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
hhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhh
aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
oooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooo
********************************************************************************
````````

## 6. Defects / notes (none blocking)

1. **Lanczos ringing on hard-edged inputs — severity: LOW.**
   `img2ascii.py:263` uses `Image.Resampling.LANCZOS`. On `checker.png` this
   softens/ripples block edges and can overshoot 245 → 255, creating occasional
   spaces inside near-white blocks at w40/w120. At w80 the first block is 8/10
   solid horizontally and 3/5 solid vertically; at w120 it is 13/15 solid. At w40
   the 8×8 pattern is below Nyquist (2.5 rows per cell), so some rows average to a
   uniform `x` band. This is expected resampling behavior for a photo-oriented
   tool, not smeared random noise. A box/area filter would clean up synthetic
   checkerboards but soften real photos; I would not change it for this tool.

2. **Near-black is not literally a space under `--invert` — severity: COSMETIC.**
   `build_mapping` (`img2ascii.py:187–201`) has exactly one space level at the end
   of the 70-char ramp, so only gray 0–1 becomes a space. A near-black background
   of 5 (common in JPEGs) becomes `.` (index 68) under invert. On a dark terminal
   this is a faint dot texture rather than pure black. README lines 82–86 say
   “dark image areas become spaces”; strictly, only pure black does. The effect is
   subtle and the invert direction is correct.

3. **Trailing spaces trimmed — severity: COSMETIC.**
   `render_ascii` calls `.rstrip(" ")` (`img2ascii.py:225`, `:230`, `:246`). Rows
   whose rightmost cells are bright are shorter: e.g. one 78-char row in
   `portrait_w80_invert`, four 106-char rows in `checker_w120`. In a terminal the
   missing cells are background-colored spaces, so this is invisible; it only
   means the art is not a strict rectangle if written to a file. Standard behavior
   for ASCII art, not a defect.

No issue found with the ramp order, level count, proportions, color mapping, or
determinism.

---

## 7. Reproduction

Fixtures and renders are in `tests/v4_visual/`:

- `make_fixtures.py` / `make_portrait2.py` — synthetic portrait, sphere, scene,
  checker, color quadrants; `photo.png` converted from
  `/System/Library/Desktop Pictures/.wallpapers/Sonoma Horizon/Sonoma Horizon.heic`
  with `sips -s format png --resampleWidth 1000` (originals untouched).
- `render_all.py` — renders `-w 40/80/120`, `--invert -w 80`, `--color -w 80`,
  and a repeat render for determinism.
- `analyze_v4.py` — rows formula, histograms, ramp monotonicity, sphere roundness,
  checker runs, ANSI parsing, determinism.
- `preview_v4.py` — font-rendered PNG previews (Menlo 14, cell ratio ≈2.0) for
  screenshot-like inspection of portrait/scene/sphere/checker/color.

**Bottom line:** the tool produces recognizable, well-proportioned, dense classic
70-char ASCII art. The sphere is a model of smooth ramp use (67 of 70 levels
exercised, 1.000 roundness, zero banding), the portrait reads as a head and shoulders at 80/120,
and the scene reads as sky + sun + mountains + ground. Color, invert, and
determinism are correct. Ship it; the three notes above are polish, not blockers.
