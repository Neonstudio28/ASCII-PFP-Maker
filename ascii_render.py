"""Pure-Pillow rendering for ASCII art: character grid to bitmap.

No tkinter here, so the same renderer serves the desktop GUI and the
headless CLI used by AI agents.

Run headless:
    python3 ascii_pfp.py IMAGE --png pfp.png
"""

from __future__ import annotations

import html
import os
import time

from PIL import Image, ImageDraw, ImageFont

import img2ascii as core


FONT_CANDIDATES = (
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
    "/Library/Fonts/Courier New.ttf",
    "/System/Library/Fonts/Supplemental/Andale Mono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)

# The reference art uses a bold, chunky monospace face. Fallbacks for systems
# whose main family has no bold face in the same file.
FONT_BOLD_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    "/Library/Fonts/Courier New Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)


def render_grid(
    path,
    *,
    width,
    aspect,
    charset,
    gamma,
    invert,
    bg,
    glyph,
    boost,
    fill=False,
    ramp=None,
):
    """Return (grid, thumbnail, meta); grid is rows of (char, rgb|None).

    glyph: "gray" draws each character at the pixel's own luminance (the look
    of the reference), "white" draws every character the same near-white, and
    "color" draws it at the pixel's own RGB.
    """
    started = time.perf_counter()
    rgb = core.load_rgb(path, bg)
    rows = core.compute_rows(rgb.width, rgb.height, width, aspect)
    gray = rgb.convert("L").resize((width, rows), Image.Resampling.LANCZOS)
    color_img = (
        rgb.resize((width, rows), Image.Resampling.LANCZOS)
        if glyph != "white"
        else None
    )
    if ramp is None:
        ramp = core.CHARSETS[charset]
    if fill:
        # A glyph in every cell. The photo is carried by glyph density and
        # by its own brightness, not by blank space.
        ramp = ramp.replace(" ", "")
    mapping = core.build_mapping(ramp, gamma, invert)
    gray_data = gray.tobytes()
    rgb_data = color_img.tobytes() if color_img is not None else None
    target = 255 if bg == "black" else 0
    blend = max(0.0, min(1.0, boost / 100.0))
    grid = []
    for y in range(rows):
        row = []
        base = y * width
        for x in range(width):
            idx = base + x
            ch = mapping[gray_data[idx]]
            if rgb_data is None:
                row.append((ch, None))
                continue
            if glyph == "gray":
                value = gray_data[idx]
                if blend:
                    value = int(value + (target - value) * blend)
                row.append((ch, (value, value, value)))
                continue
            off = idx * 3
            r, g, b = rgb_data[off], rgb_data[off + 1], rgb_data[off + 2]
            if blend:
                r = int(r + (target - r) * blend)
                g = int(g + (target - g) * blend)
                b = int(b + (target - b) * blend)
            row.append((ch, (r, g, b)))
        grid.append(row)
    thumb = rgb.copy()
    thumb.thumbnail((230, 150), Image.Resampling.LANCZOS)
    meta = {
        "src_size": rgb.size,
        "width": width,
        "rows": rows,
        "seconds": time.perf_counter() - started,
    }
    return grid, thumb, meta


def grid_to_text(grid):
    lines = ["".join(ch for ch, _ in row).rstrip(" ") for row in grid]
    return "\n".join(lines) + "\n"


def _html_line(row, use_color):
    parts = []
    buf = []
    buf_color = None

    def emit():
        nonlocal buf, buf_color
        if not buf:
            return
        text = html.escape("".join(buf), quote=False)
        if use_color and buf_color is not None:
            parts.append(
                f'<span style="color:#{buf_color[0]:02x}{buf_color[1]:02x}'
                f'{buf_color[2]:02x}">{text}</span>'
            )
        else:
            parts.append(text)
        buf = []
        buf_color = None

    for ch, rgb in row:
        color = rgb if (use_color and ch != " ") else None
        if color != buf_color:
            emit()
            buf_color = color
        buf.append(ch)
    emit()
    return "".join(parts).rstrip()


def grid_to_html(grid, bg_name, use_color):
    body = "\n".join(_html_line(row, use_color) for row in grid)
    bghex = "#000000" if bg_name == "black" else "#ffffff"
    fghex = "#f5f5f5" if bg_name == "black" else "#101010"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>ASCII Studio</title></head>
<body style="margin:0;background:{bghex};">
<pre style="margin:0;padding:24px;background:{bghex};color:{fghex};font-family:Menlo,Consolas,'Courier New',monospace;font-size:14px;line-height:1.0;letter-spacing:0;font-weight:700;white-space:pre;font-variant-ligatures:none;">{body}</pre>
</body></html>
"""


def find_mono_font():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


_FONT_CACHE = {}


def get_mono_font(px, bold=False):
    """Load (and cache) the monospace face at a pixel size.

    Bold is the default for art because its ink coverage matches the reference.
    """
    px = max(4, int(px))
    key = (px, bool(bold))
    font = _FONT_CACHE.get(key)
    if font is not None:
        return font
    font_path = find_mono_font()
    font = None
    try:
        if bold and font_path and font_path.lower().endswith(".ttc"):
            # Menlo.ttc: index 1 is Bold.
            font = ImageFont.truetype(font_path, px, index=1)
        elif bold:
            for bold_path in FONT_BOLD_CANDIDATES:
                if os.path.exists(bold_path):
                    font = ImageFont.truetype(bold_path, px, index=0)
                    break
    except Exception:
        font = None
    if font is None:
        try:
            font = (
                ImageFont.truetype(font_path, px, index=0)
                if font_path
                else ImageFont.load_default(size=px)
            )
        except Exception:
            font = ImageFont.load_default(size=px)
    _FONT_CACHE[key] = font
    return font


def fit_font_px(rows, cols, avail_w, avail_h, max_px=32):
    """Largest pixel size whose exact glyph grid fits the available box."""
    best = 4
    for px in range(4, max_px + 1):
        font = get_mono_font(px, bold=True)
        char_w = max(1, int(round(font.getlength("M"))))
        ascent, descent = font.getmetrics()
        # Tight, 1.0em leading — the reference's rows nearly touch.
        height = (rows - 1) * px + ascent + descent
        if cols * char_w <= avail_w and height <= avail_h:
            best = px
        else:
            break
    return best


def render_art_image(grid, bg_name, use_color, font_px, pad=0):
    """Draw the character grid to a tight bitmap; every glyph carries its color."""
    if not grid:
        raise ValueError("no ASCII art to render")
    font = get_mono_font(font_px, bold=True)
    char_w = max(1, int(round(font.getlength("M"))))
    ascent, descent = font.getmetrics()
    line_h = max(1, int(round(font_px)))
    cols = max(len(row) for row in grid)
    bg_rgb = (0, 0, 0) if bg_name == "black" else (255, 255, 255)
    default_fill = (245, 245, 245) if bg_name == "black" else (16, 16, 16)
    height = (len(grid) - 1) * line_h + ascent + descent + pad * 2
    img = Image.new("RGB", (cols * char_w + pad * 2, height), bg_rgb)
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(grid):
        for x, (ch, rgb) in enumerate(row):
            if ch == " ":
                continue
            fill = rgb if (use_color and rgb is not None) else default_fill
            draw.text((pad + x * char_w, pad + y * line_h), ch, font=font, fill=fill)
    return img


def render_png(grid, path, bg_name, use_color):
    """Export a high-resolution PNG sized for sharing (about 1500 px wide)."""
    if not grid:
        raise ValueError("no ASCII art to export")
    cols = max(len(row) for row in grid)
    font_px = max(10, min(60, int(round(1500 / max(1, cols) / 0.6))))
    img = render_art_image(grid, bg_name, use_color, font_px, pad=0)
    img.save(path)
    return img.size
