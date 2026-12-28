"""Vector icons from Google Material Symbols Rounded rendered via Pillow.

The subset TTF is loaded directly by file path (``ImageFont.truetype``), so no
system font registration is needed — including inside PyInstaller executables.
Every returned ``tk.PhotoImage`` is strongly referenced by ``IconProvider._cache``
until ``clear_cache()`` is called, preventing Tcl image garbage collection bugs.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
except Exception:  # pragma: no cover - Pillow optional guard
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore
    ImageTk = None  # type: ignore

# Fallback embedded mapping (mirrors m3skin/data/icon_names.json); used only if
# the JSON mapping file was accidentally omitted from a bundle.
_FALLBACK_CODEPOINTS = {
    "add": 0xE145, "archive": 0xE149, "arrow_back": 0xE5C4, "arrow_forward": 0xE5C8,
    "cancel": 0xE888, "check": 0xE668, "check_circle": 0xF0BE, "chevron_right": 0xE5CC,
    "close": 0xE5CD, "code": 0xE86F, "content_copy": 0xE14D, "dark_mode": 0xE51C,
    "delete": 0xE92E, "description": 0xE873, "desktop_windows": 0xE30C, "drive_file_move": 0xE9A1,
    "expand_more": 0xE5CF, "filter_alt": 0xEF4F, "filter_list": 0xE152, "find_in_page": 0xE880,
    "folder": 0xE2C7, "folder_copy": 0xEBBD, "folder_open": 0xE2C8, "folder_zip": 0xEB2C,
    "hard_drive": 0xF80E, "history": 0xE8B3, "home": 0xE9B2, "image": 0xE3F4,
    "info": 0xE88E, "light_mode": 0xE518, "list": 0xE896, "manage_search": 0xF02F,
    "more_vert": 0xE5D4, "movie": 0xE404, "music_note": 0xE405, "open_in_new": 0xE89E,
    "preview": 0xF1C5, "refresh": 0xE5D5, "search": 0xEF7A, "select_all": 0xE162,
    "settings": 0xE8B8, "sort": 0xE164, "sort_by_alpha": 0xE053, "star": 0xF09A,
    "star_border": 0xF09A, "text_snippet": 0xF1C6, "tune": 0xE429, "view_list": 0xE8EF,
    "visibility": 0xE8F4, "warning": 0xF083,
}


def _asset_dir() -> str:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return os.path.join(meipass, "m3skin", "assets")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _mapping_path() -> str:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = os.path.join(meipass, "m3skin", "data", "icon_names.json")
        if os.path.isfile(cand):
            return cand
        cand2 = os.path.join(meipass, "icon_names.json")
        if os.path.isfile(cand2):
            return cand2
        return cand
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "icon_names.json")


def _load_mapping() -> tuple[dict[str, str], dict[str, str], dict[str, int]]:
    canonical: dict[str, str] = {}
    aliases: dict[str, str] = {}
    cps: dict[str, int] = {}
    path = _mapping_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            canonical = dict(raw.get("canonical") or {})
            aliases = dict(raw.get("aliases") or {})
            cps = {k: int(v, 16) for k, v in (raw.get("codepoints") or {}).items()}
        except Exception:
            pass
    if not canonical:
        for name in ("search", "folder", "folder_open", "settings", "close", "check"):
            canonical[name] = name
        cps.update(_FALLBACK_CODEPOINTS)
    for k in aliases:
        # An alias must not shadow a canonical key when resolving
        if k in canonical and canonical[k] == canonical.get(aliases[k]):
            continue
    return canonical, aliases, cps


class IconProvider:
    """Render and cache Material Symbols Rounded glyphs as Tk PhotoImages."""

    def __init__(self, default_color: str = "#1B242E") -> None:
        self.default_color = default_color
        self.canonical, self.aliases, self._codepoints = _load_mapping()
        self._fonts: dict[tuple[int, str], object] = {}
        self._cache: dict[tuple, object] = {}

    # ---- public API -----------------------------------------------------

    def names(self) -> list[str]:
        """Sorted canonical icon names supported by this provider."""
        return sorted(self.canonical.keys())

    def clear_cache(self) -> None:
        self._cache.clear()

    def resolve_glyph(self, name: str) -> Optional[tuple[str, int]]:
        """Resolve canonical name or alias to (glyph_name, codepoint) or None."""
        if not isinstance(name, str):
            return None
        key = name.strip().lower()
        if key in self.canonical:
            glyph = self.canonical[key]
        elif key in self.aliases:
            target = self.aliases[key]
            # Aliases may point to canonical names or directly to glyph names
            glyph = self.canonical.get(target, target)
        elif key in self._codepoints:
            glyph = key
        else:
            return None
        cp = self._codepoints.get(glyph)
        if cp is None:
            return None
        return glyph, cp

    def image(
        self,
        name: str,
        size: int = 20,
        color: Optional[str] = None,
        weight: int = 400,
        fill: bool = False,
    ):
        """Render icon ``name`` into a tk.PhotoImage, cached strongly by parameters."""
        if Image is None or ImageFont is None or ImageTk is None:
            return None
        size = max(1, int(size))
        col = color or self.default_color
        w = 500 if int(weight or 400) >= 500 else 400
        fl = bool(fill)
        # star_border always renders an outlined star even if fill=True passed accidentally
        if name == "star_border":
            fl = False
        cache_key = (name, size, col, weight, fill)
        if cache_key in self._cache:
            return self._cache[cache_key]

        rgba = self.render_rgba(name, size, col, weight=w, fill=fl)
        if rgba is None:
            return None
        try:
            photo = ImageTk.PhotoImage(rgba)
        except Exception:
            return None
        self._cache[cache_key] = photo
        return photo

    # ---- rendering internals --------------------------------------------

    def _font_path(self, weight: int = 400, fill: bool = False) -> str:
        fdir = os.path.join(_asset_dir(), "fonts")
        if fill:
            fname = "MaterialSymbolsRounded-Filled.ttf"
        elif int(weight) >= 500:
            fname = "MaterialSymbolsRounded-Medium.ttf"
        else:
            fname = "MaterialSymbolsRounded-Regular.ttf"
        path = os.path.join(fdir, fname)
        if not os.path.isfile(path):
            path = os.path.join(fdir, "MaterialSymbolsRounded-Regular.ttf")
        return path

    def _get_font(self, render_px: int, weight: int = 400, fill: bool = False):
        key = (render_px, f"{weight}_{int(bool(fill))}")
        if key not in self._fonts:
            path = self._font_path(weight, fill)
            self._fonts[key] = ImageFont.truetype(path, render_px)
        return self._fonts[key]

    def render_mask(self, name: str, size: int = 20, weight: int = 400, fill: bool = False):
        """Render a supersampled L-mode alpha mask of ``size x size`` pixels."""
        if Image is None or ImageFont is None or ImageDraw is None:
            return None
        size = max(1, int(size))
        S = size * 4
        resolved = self.resolve_glyph(name)
        mask = Image.new("L", (S, S), 0)
        draw = ImageDraw.Draw(mask)
        if resolved is not None:
            glyph, cp = resolved
            font = self._get_font(S, weight=weight, fill=fill)
            ch = chr(cp)
            try:
                bbox = font.getbbox(ch)
            except Exception:
                bbox = None
            if bbox is not None:
                bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
                x = (S - bw) / 2.0 - bbox[0]
                y = (S - bh) / 2.0 - bbox[1]
                draw.text((x, y), ch, font=font, fill=255)
        # Fallback: neat ring/dot if glyph unknown or empty
        if mask.getbbox() is None:
            m = S * 0.22
            draw.ellipse([m, m, S - m, S - m], outline=255, width=max(2, int(S * 0.07)))
            d2 = S * 0.14
            draw.ellipse([S / 2 - d2 / 2, S / 2 - d2 / 2, S / 2 + d2 / 2, S / 2 + d2 / 2], fill=255)
        return mask.resize((size, size), Image.Resampling.LANCZOS)

    def render_rgba(
        self,
        name: str,
        size: int = 20,
        color: Optional[str] = None,
        weight: int = 400,
        fill: bool = False,
    ):
        """Render to a standalone RGBA PIL Image (useful for contact sheets)."""
        if Image is None:
            return None
        # For star_border make sure outline variant is used
        if name == "star_border":
            fill = False
        mask = self.render_mask(name, size=size, weight=weight, fill=fill)
        img = Image.new("RGBA", (size, size), color or self.default_color)
        img.putalpha(mask)
        return img
