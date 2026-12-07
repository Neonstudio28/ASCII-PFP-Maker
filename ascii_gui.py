#!/usr/bin/env python3
"""ASCII Studio — desktop GUI for img2ascii.py.

Run:
    python3 ascii_gui.py [image]

Dense, full-frame ASCII preview with width, fill, gamma, aspect and charset
controls. Glyphs are drawn at the photo's own grayscale brightness by
default; optional flat white or full RGB. Export plain text, HTML, or PNG.
"""

from __future__ import annotations

import html
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import img2ascii as core  # noqa: E402

APP_NAME = "ASCII Studio"
APP_VERSION = "1.0"
BG = "#0b0c0f"
PANEL = "#13151a"
PANEL_2 = "#1a1d24"
BORDER = "#262a33"
FG = "#e8eaf0"
MUTED = "#8b92a3"
ACCENT = "#5aa9ff"
ACCENT_HOVER = "#7bbcff"
ACCENT_FG = "#04101f"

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
    path, *, width, aspect, charset, gamma, invert, bg, glyph, boost, fill=False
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


class AsciiStudio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.configure(bg=BG)
        self.geometry("1280x900")
        self.minsize(1020, 680)
        self.option_add("*tearOff", False)

        families = set(tkfont.families(self))
        self.ui_family = next(
            (f for f in ("SF Pro Text", "Helvetica Neue", "Arial") if f in families),
            "Helvetica",
        )
        self.mono_family = next(
            (f for f in ("Menlo", "SF Mono", "Courier New", "Courier") if f in families),
            "Courier",
        )

        self.image_path = None
        self._queue = queue.Queue()
        self._render_id = 0
        self._pending_after = None
        self._last_grid = None
        self._last_plain = ""
        self._thumb_photo = None
        self._art_photo = None
        self._preview_after = None
        self._preview_key = None
        self._grid_serial = 0
        self._scale_widgets = {}

        self._build_vars()
        self._build_ui()
        self._sync_glyph_controls()
        self._bind_keys()
        self._bind_mac_open()
        self.after(50, self._poll_queue)
        self.after(150, self._bring_to_front)
        self._set_placeholder()
        for arg in sys.argv[1:]:
            if not arg.startswith("-") and os.path.isfile(arg):
                path = arg
                self.after(300, lambda p=path: self._open_image(p))
                break

    def _build_vars(self):
        self.width_var = tk.IntVar(value=50)
        self.gamma_var = tk.DoubleVar(value=1.0)
        self.aspect_var = tk.DoubleVar(value=0.6)
        self.boost_var = tk.IntVar(value=10)
        self.charset_var = tk.StringVar(value="classic")
        self.invert_var = tk.BooleanVar(value=False)
        self.glyph_var = tk.StringVar(value="Gray")
        self.fill_var = tk.BooleanVar(value=True)
        self.bg_var = tk.StringVar(value="black")
        self.status_var = tk.StringVar(value="Open an image to begin.")

    def _build_ui(self):
        status = tk.Frame(self, bg=PANEL, height=30)
        status.pack(side="bottom", fill="x")
        status.pack_propagate(False)
        tk.Label(
            status, textvariable=self.status_var, bg=PANEL, fg=MUTED,
            font=(self.ui_family, 9), anchor="w",
        ).pack(side="left", fill="x", expand=True, padx=14)
        tk.Label(
            status, text="img2ascii engine", bg=PANEL, fg="#5a6070",
            font=(self.ui_family, 8),
        ).pack(side="right", padx=14)

        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=18, pady=(14, 6))
        tk.Label(
            header, text="ASCII STUDIO", bg=BG, fg=FG,
            font=(self.ui_family, 20, "bold"),
        ).pack(side="left")
        tk.Label(
            header, text="   dense, full-frame ASCII", bg=BG, fg=MUTED,
            font=(self.ui_family, 11),
        ).pack(side="left", pady=(6, 0))
        self.file_label = tk.Label(
            header, text="No image loaded", bg=BG, fg=MUTED,
            font=(self.ui_family, 10),
        )
        self.file_label.pack(side="right", pady=(6, 0))
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=18)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=10)

        side = tk.Frame(body, bg=PANEL, width=320)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self._build_sidebar(side)

        tk.Frame(body, bg=BORDER, width=1).pack(side="left", fill="y", padx=10)

        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        top = tk.Frame(right, bg=BG)
        top.pack(fill="x", pady=(0, 6))
        tk.Label(
            top, text="ASCII PREVIEW", bg=BG, fg=MUTED,
            font=(self.ui_family, 9, "bold"),
        ).pack(side="left")
        self.dims_label = tk.Label(
            top, text="", bg=BG, fg=MUTED, font=(self.ui_family, 9),
        )
        self.dims_label.pack(side="right")

        self.art_card = tk.Frame(
            right, bg="#000000", highlightbackground=BORDER, highlightthickness=1,
        )
        self.art_card.pack(fill="both", expand=True)
        self.art_label = tk.Label(
            self.art_card, text="", bg="#000000", fg=MUTED,
            font=(self.ui_family, 11), justify="center", anchor="center",
        )
        self.art_label.pack(fill="both", expand=True)
        self.art_label.bind("<Configure>", lambda e: self._schedule_preview())

    def _build_sidebar(self, side):
        # Export stays pinned above the status bar, so it is always reachable.
        export = tk.Frame(side, bg=PANEL)
        export.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        tk.Label(
            export, text="EXPORT", bg=PANEL, fg=MUTED,
            font=(self.ui_family, 9, "bold"),
        ).pack(fill="x", pady=(0, 4), anchor="w")
        row = tk.Frame(export, bg=PANEL)
        row.pack(fill="x")
        self.save_btn = self._button(row, "Save…", self._show_save_menu)
        self.save_btn.pack(side="left", fill="x", expand=True)
        self._button(row, "Copy", self._copy_text).pack(
            side="left", fill="x", expand=True, padx=(8, 0)
        )
        tk.Label(
            export, text="PNG for sharing · HTML for the browser · TXT for terminals",
            bg=PANEL, fg=MUTED, font=(self.ui_family, 8),
            wraplength=270, justify="left",
        ).pack(fill="x", pady=(6, 0))
        tk.Frame(side, bg=BORDER, height=1).pack(side="bottom", fill="x")

        canvas = tk.Canvas(side, bg=PANEL, highlightthickness=0, bd=0)
        vsb = tk.Scrollbar(
            side, orient="vertical", command=canvas.yview, bg=PANEL,
            troughcolor=PANEL, activebackground=BORDER,
            highlightthickness=0, bd=0, width=12,
        )
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=PANEL)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def wheel(event):
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        pad = tk.Frame(inner, bg=PANEL)
        pad.pack(fill="both", expand=True, padx=16, pady=10)

        self._section(pad, "SOURCE")
        preview = tk.Frame(
            pad, bg="#000000", height=150,
            highlightbackground=BORDER, highlightthickness=1,
        )
        preview.pack(fill="x", pady=(4, 6))
        preview.pack_propagate(False)
        self.preview_label = tk.Label(
            preview, text="No image", bg="#000000", fg=MUTED,
            font=(self.ui_family, 10),
        )
        self.preview_label.pack(fill="both", expand=True)
        self.path_label = tk.Label(
            pad, text="JPEG · PNG · HEIC · WebP · GIF · BMP · TIFF", bg=PANEL,
            fg=MUTED, font=(self.ui_family, 9), wraplength=270, justify="left",
        )
        self.path_label.pack(fill="x")
        self._button(pad, "Open Image…", self._open_image, primary=True).pack(
            fill="x", pady=(6, 0)
        )

        self._section(pad, "OUTPUT")
        self._button(pad, "Reference look", self._apply_reference_look).pack(
            fill="x", pady=(4, 0)
        )
        self._slider(pad, "Width", self.width_var, 20, 200, 1,
                     lambda v: str(int(float(v))), self._on_option_change)
        self._option_row(pad, "Charset", self.charset_var,
                         list(core.CHARSETS), self._on_option_change)
        self._option_row(pad, "Glyph color", self.glyph_var,
                         ["Gray", "White", "Color"], self._on_option_change)
        toggles = tk.Frame(pad, bg=PANEL)
        toggles.pack(fill="x", pady=(8, 0))
        self._check(toggles, "Invert", self.invert_var, self._on_option_change).pack(side="left")
        self._check(toggles, "Fill", self.fill_var, self._on_option_change).pack(
            side="left", padx=(14, 0)
        )
        tk.Label(
            pad,
            text="Gray carries the photo's own brightness in the characters; "
                 "White is flat white-on-black; Color adds hue.",
            bg=PANEL, fg=MUTED, font=(self.ui_family, 8),
            wraplength=270, justify="left",
        ).pack(fill="x", pady=(3, 0))
        self._slider(pad, "Glyph lift", self.boost_var, 0, 60, 1,
                     lambda v: f"{int(float(v))}%", self._on_option_change)
        self._slider(pad, "Gamma", self.gamma_var, 0.5, 3.0, 0.1,
                     lambda v: f"{float(v):.1f}", self._on_option_change)
        self._slider(pad, "Aspect", self.aspect_var, 0.3, 0.8, 0.05,
                     lambda v: f"{float(v):.2f}", self._on_option_change)
        self._option_row(pad, "Background", self.bg_var,
                         list(core.BACKGROUNDS), self._on_bg_change)

    # ---------- small widgets ----------

    def _section(self, parent, title):
        tk.Label(
            parent, text=title, bg=PANEL, fg=MUTED,
            font=(self.ui_family, 9, "bold"),
        ).pack(fill="x", pady=(9, 2), anchor="w")

    def _button(self, parent, text, command, primary=False):
        bg = ACCENT if primary else PANEL_2
        fg = ACCENT_FG if primary else FG
        hover = ACCENT_HOVER if primary else BORDER
        label = tk.Label(
            parent, text=text, bg=bg, fg=fg, padx=12, pady=8,
            font=(self.ui_family, 10, "bold" if primary else "normal"),
            cursor="hand2",
        )
        label.bind("<Button-1>", lambda e: command())
        label.bind("<Enter>", lambda e: label.configure(bg=hover))
        label.bind("<Leave>", lambda e: label.configure(bg=bg))
        return label

    def _check(self, parent, text, var, command):
        return tk.Checkbutton(
            parent, text=text, variable=var, command=command,
            bg=PANEL, fg=FG, activebackground=PANEL, activeforeground=FG,
            selectcolor="#2a2f3a", highlightthickness=0, bd=0,
            font=(self.ui_family, 10), anchor="w",
        )

    def _option_row(self, parent, label, var, values, on_change):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(7, 0))
        tk.Label(
            row, text=label, bg=PANEL, fg=FG, font=(self.ui_family, 10),
        ).pack(side="left")
        menu = tk.OptionMenu(row, var, *values, command=lambda _: on_change())
        menu.configure(
            bg=PANEL_2, fg=FG, activebackground=BORDER, activeforeground=FG,
            highlightthickness=0, bd=0, relief="flat",
            font=(self.ui_family, 10), width=9,
        )
        menu["menu"].configure(
            bg=PANEL_2, fg=FG, activebackground=ACCENT,
            activeforeground=ACCENT_FG, font=(self.ui_family, 10),
        )
        menu.pack(side="right")

    def _slider(self, parent, label, var, lo, hi, res, fmt, on_change):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(5, 0))
        top = tk.Frame(row, bg=PANEL)
        top.pack(fill="x")
        tk.Label(
            top, text=label, bg=PANEL, fg=FG, font=(self.ui_family, 10),
        ).pack(side="left")
        value = tk.Label(
            top, text=fmt(var.get()), bg=PANEL, fg=ACCENT,
            font=(self.ui_family, 9, "bold"),
        )
        value.pack(side="right")
        scale = tk.Scale(
            row, from_=lo, to=hi, resolution=res, orient="horizontal",
            variable=var, showvalue=False, bg=PANEL, fg=FG,
            troughcolor="#232733", activebackground=ACCENT,
            highlightthickness=0, bd=0, sliderlength=14, width=8,
            command=lambda v: (value.configure(text=fmt(float(v))), on_change()),
        )
        scale.pack(fill="x", pady=(2, 0))
        self._scale_widgets[label] = (scale, value, fmt)

    # ---------- callbacks ----------

    def _on_option_change(self):
        self._sync_glyph_controls()
        self._request_render(180)

    def _glyph(self):
        return {"Gray": "gray", "White": "white", "Color": "color"}.get(
            self.glyph_var.get(), "gray"
        )

    def _use_color(self):
        return self._glyph() != "white"

    def _sync_glyph_controls(self):
        widgets = self._scale_widgets.get("Glyph lift")
        if not widgets:
            return
        scale, value_label, _ = widgets
        enabled = self._use_color()
        scale.configure(state="normal" if enabled else "disabled")
        value_label.configure(fg=ACCENT if enabled else MUTED)

    def _on_bg_change(self):
        self._apply_bg()
        self._request_render(0)

    def _apply_bg(self):
        color = "#000000" if self.bg_var.get() == "black" else "#ffffff"
        self.art_card.configure(bg=color)
        self.art_label.configure(bg=color)
        self._preview_key = None
        self._schedule_preview()

    def _set_scale(self, label, value):
        widgets = self._scale_widgets.get(label)
        if widgets:
            scale, value_label, fmt = widgets
            scale.set(value)
            value_label.configure(text=fmt(float(value)))

    def _apply_reference_look(self):
        """Settings that reproduce the dense, full-frame reference."""
        self.charset_var.set("classic")
        self.glyph_var.set("Gray")
        self.invert_var.set(False)
        self.fill_var.set(True)
        self.bg_var.set("black")
        # Scale.set triggers the slider callback, which refreshes its value label.
        for label, value in (
            ("Width", 50), ("Aspect", 0.6), ("Gamma", 1.0),
            ("Glyph lift", 10),
        ):
            self._set_scale(label, value)
        self._sync_glyph_controls()
        self._apply_bg()
        self._request_render(0)

    # ---------- rendering ----------

    def _request_render(self, delay=160):
        if not self.image_path:
            return
        if self._pending_after is not None:
            try:
                self.after_cancel(self._pending_after)
            except tk.TclError:
                pass
        self._pending_after = self.after(delay, self._start_render)

    def _start_render(self):
        self._pending_after = None
        if not self.image_path:
            return
        self._render_id += 1
        settings = dict(
            path=self.image_path,
            width=max(1, int(self.width_var.get())),
            aspect=max(0.05, float(self.aspect_var.get())),
            charset=self.charset_var.get(),
            gamma=max(0.05, float(self.gamma_var.get())),
            invert=bool(self.invert_var.get()),
            bg=self.bg_var.get(),
            glyph=self._glyph(),
            boost=int(self.boost_var.get()),
            fill=bool(self.fill_var.get()),
        )
        self.status_var.set("Rendering…")
        threading.Thread(
            target=self._render_worker,
            args=(self._render_id, settings),
            daemon=True,
        ).start()

    def _render_worker(self, rid, settings):
        try:
            grid, thumb, meta = render_grid(**settings)
            self._queue.put(("ok", rid, grid, thumb, meta))
        except Exception as exc:
            self._queue.put(("err", rid, f"{type(exc).__name__}: {exc}"))

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                rid = msg[1]
                if rid != self._render_id:
                    continue
                if msg[0] == "ok":
                    self._apply_grid(msg[2], msg[3], msg[4])
                else:
                    self.status_var.set("Render failed")
                    messagebox.showerror(APP_NAME, msg[2])
        except queue.Empty:
            pass
        self.after(40, self._poll_queue)

    def _apply_grid(self, grid, thumb, meta):
        self._last_grid = grid
        self._last_plain = grid_to_text(grid)
        self._grid_serial += 1
        self._preview_key = None
        self._schedule_preview()
        self._thumb_photo = ImageTk.PhotoImage(thumb)
        self.preview_label.configure(image=self._thumb_photo, text="")
        w, h = meta["src_size"]
        self.dims_label.configure(text=f"{meta['width']} × {meta['rows']} chars")
        self.status_var.set(
            f"Rendered {meta['width']} × {meta['rows']} characters from "
            f"{w} × {h} px in {meta['seconds']:.2f}s"
        )

    def _schedule_preview(self):
        if self._preview_after is not None:
            try:
                self.after_cancel(self._preview_after)
            except tk.TclError:
                pass
        self._preview_after = self.after(80, self._draw_preview)

    def _draw_preview(self):
        self._preview_after = None
        if not self._last_grid:
            return
        avail_w = max(80, self.art_label.winfo_width() - 36)
        avail_h = max(80, self.art_label.winfo_height() - 36)
        rows = len(self._last_grid)
        cols = max(len(row) for row in self._last_grid)
        px = fit_font_px(rows, cols, avail_w, avail_h, max_px=32)
        key = (self._grid_serial, self.bg_var.get(), self.glyph_var.get(), px)
        if key == self._preview_key:
            return
        try:
            img = render_art_image(
                self._last_grid, self.bg_var.get(), self._use_color(), px
            )
        except Exception as exc:
            self.status_var.set(f"Preview failed — {exc}")
            return
        self._preview_key = key
        self._art_photo = ImageTk.PhotoImage(img)
        self.art_label.configure(image=self._art_photo, text="")

    def _set_placeholder(self):
        self._last_grid = None
        self._last_plain = ""
        self.art_label.configure(
            image="",
            text=(
                "ASCII STUDIO\n\n"
                "Open an image to see it rendered as dense ASCII art.\n\n"
                "  1.  Open Image…\n"
                "  2.  Gray = each glyph takes the photo's brightness\n"
                "  3.  Width, Fill and Invert fine-tune the look\n"
                "  4.  Save a PNG to share"
            ),
        )

    # ---------- files ----------

    def _open_image(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(
                title="Open an image",
                filetypes=[
                    ("Images", "*.png *.jpg *.jpeg *.webp *.gif *.bmp *.tif *.tiff *.heic *.heif"),
                    ("All files", "*.*"),
                ],
            )
        if not path:
            return
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(path):
            messagebox.showerror(APP_NAME, f"File not found:\n{path}")
            return
        self.image_path = path
        name = os.path.basename(path)
        self.file_label.configure(text=name)
        self.path_label.configure(text=path)
        self.title(f"{APP_NAME} — {name}")
        self._request_render(0)

    def _suggest_name(self, ext):
        base = (
            os.path.splitext(os.path.basename(self.image_path))[0]
            if self.image_path
            else "ascii_art"
        )
        return f"{base}_ascii{ext}"

    def _save_text(self):
        if not self._last_plain:
            self.status_var.set("Nothing to save yet — open an image first.")
            return
        path = filedialog.asksaveasfilename(
            title="Save ASCII text", defaultextension=".txt",
            initialfile=self._suggest_name(".txt"),
            filetypes=[("Text file", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(self._last_plain)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not save:\n{exc}")
            return
        self.status_var.set(f"Saved {os.path.basename(path)}")

    def _save_html(self):
        if not self._last_grid:
            self.status_var.set("Nothing to save yet — open an image first.")
            return
        path = filedialog.asksaveasfilename(
            title="Save HTML page", defaultextension=".html",
            initialfile=self._suggest_name(".html"),
            filetypes=[("HTML file", "*.html"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            doc = grid_to_html(
                self._last_grid, self.bg_var.get(), self._use_color()
            )
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(doc)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not save:\n{exc}")
            return
        self.status_var.set(f"Saved {os.path.basename(path)}")

    def _save_png(self):
        if not self._last_grid:
            self.status_var.set("Nothing to save yet — open an image first.")
            return
        path = filedialog.asksaveasfilename(
            title="Save PNG image", defaultextension=".png",
            initialfile=self._suggest_name(".png"),
            filetypes=[("PNG image", "*.png"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            render_png(
                self._last_grid, path, self.bg_var.get(), self._use_color(),
            )
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not save:\n{exc}")
            return
        self.status_var.set(f"Saved {os.path.basename(path)}")

    def _copy_text(self):
        if not self._last_plain:
            self.status_var.set("Nothing to copy yet — open an image first.")
            return
        self.clipboard_clear()
        self.clipboard_append(self._last_plain)
        self.update()
        self.status_var.set("Copied plain ASCII text to the clipboard.")

    def _show_save_menu(self):
        if not self._last_grid:
            self.status_var.set("Nothing to save yet — open an image first.")
            return
        menu = tk.Menu(
            self, tearoff=False, bg=PANEL_2, fg=FG,
            activebackground=ACCENT, activeforeground=ACCENT_FG,
        )
        menu.add_command(label="Plain text (.txt)", command=self._save_text)
        menu.add_command(label="HTML page (.html)", command=self._save_html)
        menu.add_command(label="PNG image (.png)", command=self._save_png)
        x = self.save_btn.winfo_rootx()
        y = self.save_btn.winfo_rooty() + self.save_btn.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    # ---------- misc ----------

    def _bind_keys(self):
        for seq in ("<Command-o>", "<Control-o>"):
            self.bind_all(seq, lambda e: self._open_image())
        for seq in ("<Command-s>", "<Control-s>"):
            self.bind_all(seq, lambda e: self._save_text())
        self.bind_all("<Command-q>", lambda e: self.destroy())

        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Open Image…", accelerator="⌘O", command=self._open_image)
        file_menu.add_separator()
        file_menu.add_command(label="Save Text…", accelerator="⌘S", command=self._save_text)
        file_menu.add_command(label="Save HTML…", command=self._save_html)
        file_menu.add_command(label="Save PNG…", command=self._save_png)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", accelerator="⌘Q", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)
        edit_menu = tk.Menu(menubar, tearoff=False)
        edit_menu.add_command(label="Copy All ASCII Text", command=self._copy_text)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="About ASCII Studio", command=self._about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.configure(menu=menubar)

    def _bind_mac_open(self):
        """Handle Finder's "Open With" document events on macOS."""
        if sys.platform != "darwin":
            return
        try:
            self.tk.createcommand("::tk::mac::OpenDocument", self._on_open_document)
        except tk.TclError:
            pass

    def _on_open_document(self, *paths):
        for path in paths:
            if os.path.isfile(path):
                self.after(0, lambda p=path: self._open_image(p))
                break
        return ""

    def _bring_to_front(self):
        try:
            self.update_idletasks()
            w, h = 1280, 900
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 3)
            self.geometry(f"{w}x{h}+{x}+{y}")
            self.lift()
            self.attributes("-topmost", True)
            self.after(1400, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except tk.TclError:
            pass

    def _about(self):
        messagebox.showinfo(
            "About ASCII Studio",
            f"ASCII Studio {APP_VERSION}\n\n"
            "Turns images into dense, full-frame ASCII art using the classic "
            "70-character ramp. Every cell carries a glyph, and by default "
            "each glyph is drawn at the photo's own grayscale brightness.\n\n"
            "Engine: img2ascii.py\nGUI: Tkinter + Pillow",
        )


def main():
    app = AsciiStudio()
    app.mainloop()


if __name__ == "__main__":
    main()
