---
name: ascii-pfp
description: Turn a photo into dense ASCII art, especially a profile picture. Use when the person asks for ASCII art, an ASCII avatar or PFP, a text-art portrait, or wants an existing ASCII render tuned (width, contrast, invert, background, colour).
metadata:
  version: "1.0.0"
---

# ASCII PFP Maker

Dense, full-frame ASCII portraits from photos, using the classic
70-character ramp. Every cell carries a glyph.

## Commands

```sh
ascii-pfp PHOTO                       # 50 cols, black bg, reference look
ascii-pfp PHOTO -w 60 --png pfp.png    # also export a ~1500px PNG
ascii-pfp PHOTO --invert --bg white    # light subject on a dark background
ascii-pfp PHOTO -o art.txt             # save the text art
```

If `ascii-pfp` is not on PATH, run `python3 <repo>/ascii_pfp.py` instead, or
run the repo's `install_agent.sh` once.

## Choosing options

- `-w/--width` - characters across. 50 is the reference portrait width; use
  40-70 for a face. Higher is not automatically better.
- `--aspect` - cell height/width ratio. 0.6 matches the reference look.
- `--bg black|white` - background for transparency and the PNG export.
- `--invert` - swap dark and light.
- `--gamma` - below 1 brightens midtones, above 1 darkens them.
- `--boost PCT` - lift glyphs toward the background (default 10).
- `--no-fill` - allow blank cells. Keep fill on for PFPs.
- `--glyph gray|white|color` - gray draws each glyph at the photo's own
  brightness (the reference look), color uses full RGB.
- `--png OUT` - shareable image, `--html OUT` - web page, `-o OUT` - text.

## Quality bar

- Read the art back before returning it: the face must be recognisable and
  the frame filled.
- If the face disappears, try `--invert`, then `--gamma 0.8`, then
  `--boost 20`.
- If it looks like noise, lower the width (40-60) or raise `--gamma 1.2`.
- Report the exact command you ran and the paths you wrote.
