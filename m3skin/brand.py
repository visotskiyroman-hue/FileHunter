"""Brand mark and window icons for the Quiet Material You design system.

Metaphor: a calm, rounded folder silhouette in muted Material blue with a
negative-space magnifier cut out of it, set on a pastel blue squircle tile.
All geometry is vector-clean, flat (no gradients), and legible at 16x16.
"""

from __future__ import annotations

import io
import math
import os
import sys
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:  # pragma: no cover - Pillow is an optional runtime dep
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore


def _asset_dir() -> str:
    """Locate m3skin/assets both in source checkouts and PyInstaller bundles."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = os.path.join(meipass, "m3skin", "assets")
        if os.path.isdir(cand):
            return cand
        return cand
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


# Palette slices used by the mark itself (kept in sync with skins/quiet_m3.json).
_BRAND = {
    "light": {
        "tile": "#D8E5F2",
        "mark": "#46637D",
        "cutout": "#D8E5F2",
        "text": "#1B242E",
        "subtext": "#4B5967",
    },
    "dark": {
        "tile": "#2E4B63",
        "mark": "#ABC8E3",
        "cutout": "#2E4B63",
        "text": "#E1E8EF",
        "subtext": "#B4C2CF",
    },
}


def _mode_key(mode: str) -> str:
    return "dark" if str(mode).lower() == "dark" else "light"


def logo_svg(mode: str = "light") -> str:
    """Return clean hand-written 48x48 viewBox SVG of the app mark."""
    c = _BRAND[_mode_key(mode)]
    # Folder body (9,16)-(39,36), r=5; tab (9,12)-(21,21), r=3 merged into body.
    # Magnifier ring cut out at center (26.5, 24.5), outer r 7.8, inner r 4.1.
    # Handle from (32.0, 30.0) to (37.8, 35.8), stroke width 3.7, round cap.
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48">
  <rect x="2" y="2" width="44" height="44" rx="13" fill="{c['tile']}"/>
  <g fill="{c['mark']}">
    <rect x="9" y="12" width="12" height="10" rx="3"/>
    <rect x="9" y="15" width="30" height="21" rx="3.8"/>
    <rect x="9.5" y="15" width="11" height="5"/>
  </g>
  <circle cx="26.5" cy="24.5" r="7.8" fill="{c['cutout']}"/>
  <circle cx="26.5" cy="24.5" r="4.1" fill="{c['mark']}"/>
  <line x1="32.0" y1="30.0" x2="37.8" y2="35.8" stroke="{c['cutout']}" stroke-width="3.7" stroke-linecap="round"/>
</svg>
'''


def render_logo_pil(size: int, mode: str = "light"):
    """Render the logo to an RGBA PIL Image at arbitrary pixel size (supersampled)."""
    if Image is None or ImageDraw is None:
        return None
    size = max(1, int(size))
    ss = max(4, min(64, 1024 // size))
    S = size * ss
    k = S / 48.0
    c = _BRAND[_mode_key(mode)]

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Squircle tile
    d.rounded_rectangle([2 * k, 2 * k, 46 * k, 46 * k], radius=13 * k, fill=c["tile"])

    # Folder silhouette via union mask for crisp rounded joins
    folder = Image.new("L", (S, S), 0)
    fd = ImageDraw.Draw(folder)
    fd.rounded_rectangle([9 * k, 12 * k, 21 * k, 22 * k], radius=3 * k, fill=255)
    fd.rounded_rectangle([9 * k, 15 * k, 39 * k, 36 * k], radius=3.8 * k, fill=255)
    # Fill tiny seam between tab and body
    fd.rectangle([9.5 * k, 15 * k, 20.5 * k, 20 * k], fill=255)
    mark_img = Image.new("RGBA", (S, S), c["mark"])
    img.paste(mark_img, (0, 0), folder)

    # Magnifier ring (cutout disc + inner mark disc)
    cx, cy = 26.5 * k, 24.5 * k
    r_out, r_in = 7.8 * k, 4.1 * k
    d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=c["cutout"])
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=c["mark"])

    # Handle with round caps
    x1, y1, x2, y2 = 32.0 * k, 30.0 * k, 37.8 * k, 35.8 * k
    w = 3.7 * k
    d.line([x1, y1, x2, y2], fill=c["cutout"], width=max(1, int(round(w))))
    hr = w / 2.0
    for ex, ey in ((x1, y1), (x2, y2)):
        d.ellipse([ex - hr, ey - hr, ex + hr, ey + hr], fill=c["cutout"])

    if ss != 1:
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return img


def _font_path(name: str) -> str:
    return os.path.join(_asset_dir(), "fonts", name)


def _load_brand_font(size: int, weight: str = "semibold"):
    if ImageFont is None:
        return None
    fname = {
        "regular": "Roboto-Regular.ttf",
        "medium": "Roboto-Medium.ttf",
        "semibold": "Roboto-SemiBold.ttf",
    }.get(weight, "Roboto-Medium.ttf")
    path = _font_path(fname)
    if os.path.isfile(path):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    # Fallback to Windows system fonts if subset TTFs are not next to us yet
    sys_font = {
        "regular": "segoeui.ttf",
        "medium": "segoeui.ttf",
        "semibold": "seguisb.ttf",
    }.get(weight, "segoeui.ttf")
    for cand in (os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", sys_font), "arial.ttf"):
        try:
            return ImageFont.truetype(cand, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _draw_tracked_text(draw, xy, text: str, font, fill: str, tracking: float = 2.0) -> None:
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        bbox = font.getbbox(ch) if hasattr(font, "getbbox") else (0, 0, 8, 0)
        x += (bbox[2] - bbox[0]) + tracking


def build_brand_assets() -> list[str]:
    """Generate logo.svg, logo PNGs, app.ico and lockups into m3skin/assets."""
    out_dir = _asset_dir()
    os.makedirs(out_dir, exist_ok=True)
    written: list[str] = []

    svg_path = os.path.join(out_dir, "logo.svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(logo_svg("light"))
    written.append(svg_path)

    for mode in ("light", "dark"):
        p = os.path.join(out_dir, f"logo_{mode}.png")
        render_logo_pil(256, mode).save(p, "PNG")
        written.append(p)
        # Also store 64px masters for quick window iconphoto without resampling
        p64 = os.path.join(out_dir, f"logo_{mode}_64.png")
        render_logo_pil(64, mode).save(p64, "PNG")

    # Multi-size Windows ICO: render each frame at native supersampled geometry
    ico_path = os.path.join(out_dir, "app.ico")
    # ICO format is simple enough to pack exact per-size PNG frames ourselves
    # (Windows Vista+ natively supports PNG-compressed entries of every size).
    import struct

    sizes_ico = (16, 24, 32, 48, 64, 128, 256)
    png_blobs = []
    for s in sizes_ico:
        buf = io.BytesIO()
        render_logo_pil(s, "light").save(buf, format="PNG")
        png_blobs.append((s, buf.getvalue()))
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = b""
    body = b""
    for s, blob in png_blobs:
        w_byte = 0 if s == 256 else s
        entries += struct.pack("<BBBBHHII", w_byte, w_byte, 0, 0, 1, 32, len(blob), offset)
        body += blob
        offset += len(blob)
    with open(ico_path, "wb") as f:
        f.write(header + entries + body)
    written.append(ico_path)

    # Horizontal lockups for docs / brand book (transparent background)
    for mode in ("light", "dark"):
        pal = _BRAND[mode]
        W, H = 1040, 280
        lock = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        mark = render_logo_pil(196, mode)
        lock.alpha_composite(mark, (28, 42))
        ld = ImageDraw.Draw(lock)
        f_title = _load_brand_font(92, "semibold")
        f_sub = _load_brand_font(31, "medium")
        ld.text((252, 68), "File Hunter", font=f_title, fill=pal["text"])
        _draw_tracked_text(ld, (258, 186), "ТИХИЙ ПОРЯДОК В ФАЙЛАХ", f_sub, pal["subtext"], tracking=3.2)
        lp = os.path.join(out_dir, f"brand_lockup_{mode}.png")
        lock.save(lp, "PNG")
        written.append(lp)

    return written


# In-memory cache of PhotoImage instances so Tcl images are never GC'd early.
_LOGO_CACHE: dict = {}


def logo_image(size: int = 32, mode: str = "light"):
    """Return a tk.PhotoImage of the app logo (or None if Tk/Pillow unavailable)."""
    size = max(1, int(size))
    m = _mode_key(mode)
    key = (size, m)
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    try:
        from PIL import ImageTk
    except Exception:
        ImageTk = None

    if ImageTk is not None:
        img = render_logo_pil(size, m)
        if img is not None:
            try:
                photo = ImageTk.PhotoImage(img)
                _LOGO_CACHE[key] = photo
                return photo
            except Exception:
                pass

    # Fallback: load pre-rendered PNG via Tk's native PNG reader
    import tkinter as tk

    png = os.path.join(_asset_dir(), f"logo_{m}.png")
    if os.path.isfile(png):
        try:
            photo = tk.PhotoImage(file=png)
            _LOGO_CACHE[("png", m)] = photo  # keep master alive
            return photo
        except Exception:
            pass
    return None


def apply_window_icon(window, mode: str = "light") -> None:
    """Set both .ico (taskbar/exe icon) and .iconphoto on a Tk window."""
    ico_path = os.path.join(_asset_dir(), "app.ico")
    if os.path.isfile(ico_path):
        try:
            window.iconbitmap(default=ico_path)
        except Exception:
            pass
    photo = logo_image(64, mode) or logo_image(32, mode)
    if photo is not None:
        try:
            window.iconphoto(True, photo)
        except Exception:
            pass
        try:
            window._m3_icon_photo = photo  # prevent garbage collection
        except Exception:
            pass


def set_window_icon_mode(window, mode: str = "light") -> None:
    """Refresh window icon when switching between light and dark themes."""
    apply_window_icon(window, mode)
