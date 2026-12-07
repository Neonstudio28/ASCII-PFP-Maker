# img2ascii

Convert any image Pillow can read (JPEG, PNG, WebP, GIF, BMP, TIFF, ...) into
dense ASCII art. HEIC/HEIF photos are also supported: the GUI and CLI decode
them with `pillow-heif` if installed, otherwise with macOS `sips`. The default
ramp is the canonical 70-character "classic" ramp
used by asciiart.eu, ordered darkest to lightest:

```
$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\|()1{}[]?-_+~<>i!lI;:,"^`'. 
```

(The last character of the classic ramp is a space.)

The image is auto-oriented from EXIF, transparency is flattened over a solid
background, and the result is resized with Lanczos filtering to a character
grid. Output is a single UTF-8 text block, one line per row, with trailing
spaces trimmed.

## Install

Requires Python 3.10+ and Pillow:

```sh
python3 -m pip install pillow
```

No other dependencies (no NumPy). HEIC/HEIF works out of the box on macOS via
`sips`; elsewhere install `pillow-heif`:

```sh
python3 -m pip install pillow-heif
```

## Usage

```sh
# Print 80-column art to stdout
python3 img2ascii.py photo.jpg

# Write a wider version to a file (stdout stays empty)
python3 img2ascii.py photo.jpg -w 120 -o art.txt

# For light-on-dark terminals (dark background)
python3 img2ascii.py photo.jpg --invert

# Custom ramp, darkest to lightest
python3 img2ascii.py photo.jpg --ramp "@#%*+=-:. "

# 24-bit ANSI color (view with `less -R` or in a truecolor terminal)
python3 img2ascii.py photo.jpg --color

# Transparent PNG over black instead of the default white
python3 img2ascii.py logo.png --bg black
```

Rows are calculated from the image aspect ratio:

```
rows = max(1, round(image_height * (width / image_width) * aspect))
```

`--aspect` compensates for character cells being taller than they are wide;
`0.5` is a good default for typical terminal fonts.

## GUI

`ascii_gui.py` wraps the same engine in a desktop app with a live preview and
image export:

```sh
python3 ascii_gui.py
python3 ascii_gui.py photo.jpg
```

On macOS you can also double-click **`ASCII Studio.command`** or drop an image
on it.

### macOS app (standalone)

**`ASCII Studio.app`** is the packaged desktop app: a regular double-clickable
macOS application with its own icon, no terminal window, and Finder "Open With"
support for images. It bundles its own Python and Pillow, so nothing needs to
be installed on the machine that runs it. A copy is installed in
`/Applications`.

Rebuild it from source with:

```sh
./build_app.sh          # builds dist/ASCII Studio.app
./install_app.sh        # copies it to /Applications
```

`build_app.sh` creates a local `.venv-build`, installs PyInstaller, Pillow and
`pillow-heif`, regenerates the icon with `make_icon.py`, and runs
`pyinstaller` with **`ASCII Studio.spec`** (which also sets the bundle
identifier, high-DPI support and the image document types).

The default look is the dense, full-frame reference style:

- **50 columns**, classic 70-character ramp, **black** background
- **Fill** on: every cell gets a glyph, so there are no gaps
- **Glyph color: Gray** — each character is drawn at its cell's own
  brightness, so shadows are dark dense glyphs and highlights are bright thin
  glyphs, exactly like the reference
- **Invert** off: the normal dark-to-dense mapping, with dark glyphs in dark
  areas and bright sparse glyphs in bright areas
- **Aspect 0.6**, which matches tight monospaced cells (about 8x13 px)
- **Bold monospace glyphs**: the reference fills about 12% of each cell with
  ink, and bold Menlo at 13 px matches that weight exactly

Click **Reference look** at any time to restore those settings (50 columns,
Gray, invert off, fill on, lift 10, aspect 0.6). **Glyph color**
also offers **White** (every character the same near-white, so the image is
formed by density alone) and **Color** (each character keeps the pixel's RGB).
The **Glyph lift** slider is active in Gray and Color modes and lifts dark
pixels so they stay visible on black. **Gamma** changes the density curve, and
**Width** trades detail against character size.

The preview is a tight bitmap, not selectable text, so it matches the exported
PNG exactly. Export with **Save…**:

- **PNG image** — high-resolution (about 1500 px wide) gray, white, or color art
- **HTML page** — the art in a browser, with per-character gray/RGB color
- **Plain text** — characters only, for terminals or further editing

**Copy** puts the plain text on the clipboard.

## AI agents (Claude Code, Codex, OpenCode, ...)

The repo ships agent instructions - **`AGENTS.md`** (the cross-agent
convention), **`CLAUDE.md`** for Claude Code, and a Claude Code skill at
**`.claude/skills/ascii-pfp/SKILL.md`**. A headless CLI with the reference PFP
defaults is available too, so agents can render without opening the GUI:

```sh
python3 ascii_pfp.py photo.jpg                  # text art, 50 cols, black bg
python3 ascii_pfp.py photo.jpg -w 60 --png pfp.png
```

Wire it into the AI agents installed on this machine with:

```sh
./install_agent.sh             # installs the `ascii-pfp` command only
./install_agent.sh --claude    # + Claude Code skill
./install_agent.sh --codex     # + Codex global instructions
./install_agent.sh --opencode  # + OpenCode global instructions
./install_agent.sh --all       # everything above
./install_agent.sh --uninstall # remove what it installed
```

`--agents DIR` writes the same instructions block into `DIR/AGENTS.md` for any
other agent. The `ascii-pfp` command is installed to `~/.local/bin`.

## Options

| Option | Default | Description |
| --- | --- | --- |
| `input` | required | Input image path (any format Pillow supports) |
| `-o, --output OUT` | stdout | Write art to `OUT` as UTF-8; prints one summary line to stderr |
| `-w, --width WIDTH` | `80` | Output width in characters (integer >= 1) |
| `--aspect ASPECT` | `0.5` | Character height/width ratio (float > 0) |
| `--invert` | off | Invert brightness mapping |
| `--charset {classic,simple,blocks}` | `classic` | Preset ramp: 70-char classic, 10-char simple, Unicode blocks |
| `--ramp RAMP` | off | Custom ramp, darkest to lightest (>= 2 chars); overrides `--charset` |
| `--gamma GAMMA` | `1.0` | Gamma applied to luminance before mapping (float > 0) |
| `--bg {black,white}` | `white` | Background used to flatten transparency |
| `--color` | off | Emit 24-bit ANSI color per non-space character |
| `-h, --help` | | Show help and exit |

## Dark vs. light backgrounds

The default mapping puts the densest characters in the darkest parts of the
image and spaces in the lightest parts. That is what you want when the art is
displayed as dark text on a **light** terminal background (or written to a file
for a light page).

On a **dark** terminal background the characters are light, so the default
mapping would make dark image areas look bright. Use `--invert` there: dark
image areas become spaces (showing the dark background) and light areas become
dense characters. This also preserves the light background of images such as
scanned documents when they are displayed on a dark terminal.

In short: default for light terminal backgrounds, `--invert` for dark terminal
backgrounds.

## Notes

- Alpha is composited over `--bg` before conversion to grayscale.
- `--color` colors each cell from the separately resized RGB image; spaces are
  emitted without escape sequences.
- Output rows are capped at 10,000 to keep extreme aspect ratios manageable.
- A 3000x2000 image renders at the default width in well under a second.
