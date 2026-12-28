"""Font loading and family resolution for Quiet Material You.

Bundles static Roboto instances (Regular 400, Medium 500, SemiBold 600, Bold 700)
subsetted for Latin + Cyrillic. On Windows fonts are registered privately for the
current process via ``AddFontResourceExW(..., FR_PRIVATE, 0)`` — no admin rights,
no permanent installation, and Tk picks them up by family name.
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Optional

FR_PRIVATE = 0x10
WM_FONTCHANGE = 0x001D
HWND_BROADCAST = 0xFFFF
SMTO_ABORTIFHUNG = 0x0002

_FONT_FILES: tuple[str, ...] = (
    "Roboto-Regular.ttf",
    "Roboto-Medium.ttf",
    "Roboto-SemiBold.ttf",
    "Roboto-Bold.ttf",
)

_registered_paths: set[str] = set()
_last_result: Optional[dict[str, str]] = None


def _asset_dir() -> str:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return os.path.join(meipass, "m3skin", "assets")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _font_dir() -> str:
    return os.path.join(_asset_dir(), "fonts")


def _broadcast_font_change() -> None:
    try:
        user32 = ctypes.windll.user32
        result = ctypes.c_ulong(0)
        user32.SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_FONTCHANGE,
            0,
            0,
            SMTO_ABORTIFHUNG,
            1000,
            ctypes.byref(result),
        )
    except Exception:
        pass


def _register_private_fonts() -> bool:
    """Register bundled TTFs once per process. Returns True if any newly registered."""
    newly_registered = False
    if sys.platform != "win32":
        return False
    fdir = _font_dir()
    try:
        gdi32 = ctypes.windll.gdi32
    except Exception:
        return False
    for fname in _FONT_FILES:
        path = os.path.abspath(os.path.join(fdir, fname))
        key = os.path.normcase(path)
        if key in _registered_paths:
            continue
        if not os.path.isfile(path):
            continue
        try:
            count = gdi32.AddFontResourceExW(path, FR_PRIVATE, 0)
            if count:
                _registered_paths.add(key)
                newly_registered = True
        except Exception:
            continue
    if newly_registered:
        _broadcast_font_change()
    return newly_registered


def _available_families() -> Optional[set[str]]:
    """Return Tk font families if a Tk root already exists; never create Tk()."""
    try:
        import tkinter as tk
        import tkinter.font as tkfont
    except Exception:
        return None
    root = getattr(tk, "_default_root", None)
    if root is None:
        return None
    try:
        return set(tkfont.families(root))
    except Exception:
        return None


def _resolve_families() -> dict[str, str]:
    fams = _available_families()

    def has(name: str) -> bool:
        if fams is None:
            return True  # cannot probe without a Tk root; trust GDI registration
        if name in fams:
            return True
        # Tk families are case-insensitive in selection; compare case-insensitively too
        low = name.lower()
        return any(f.lower() == low for f in fams)

    desired = {
        "regular": "Roboto",
        "medium": "Roboto Medium",
        "semibold": "Roboto SemiBold",
        "bold": "Roboto",
        "mono": "Consolas",
    }
    fallbacks = {
        "regular": ["Segoe UI", "Arial"],
        "medium": ["Roboto Medium", "Segoe UI", "Arial"],
        "semibold": ["Roboto SemiBold", "Segoe UI Semibold", "Roboto Medium", "Segoe UI"],
        "bold": ["Roboto", "Segoe UI"],
        "mono": ["Consolas", "Courier New"],
    }
    out: dict[str, str] = {}
    for role, pref in desired.items():
        if has(pref):
            out[role] = pref
        else:
            chosen = pref
            for alt in fallbacks[role]:
                if has(alt):
                    chosen = alt
                    break
            out[role] = chosen
    return out


def ensure_fonts() -> dict:
    """Idempotently register bundled Roboto TTFs and return role -> family mapping.

    Never creates a Tk root. If called before ``tk.Tk()`` exists, it still registers
    GDI fonts; ``font_family()`` re-checks family availability once a root exists.
    """
    global _last_result
    _register_private_fonts()
    _last_result = _resolve_families()
    return dict(_last_result)


def _normalise_weight(weight) -> str:
    if isinstance(weight, (int, float)):
        w = int(weight)
        if w < 450:
            return "regular"
        if w < 550:
            return "medium"
        if w < 680:
            return "semibold"
        return "bold"
    w = str(weight or "regular").strip().lower()
    aliases = {
        "normal": "regular",
        "roman": "regular",
        "med": "medium",
        "semi-bold": "semibold",
        "semibold": "semibold",
        "demi": "semibold",
        "demibold": "semibold",
        "mono": "mono",
        "monospace": "mono",
    }
    return aliases.get(w, w)


def font_family(weight: str = "regular") -> str:
    """Return a Tk-selectable font family name for a weight role."""
    role = _normalise_weight(weight)
    mapping = _resolve_families()
    return mapping.get(role, mapping["regular"])


def font_spec(tokens, role: str = "body_medium") -> tuple:
    """Return a Tk font tuple ``(family, size[, 'bold'])`` for a type-scale role.

    Medium and SemiBold use their dedicated family names without appending
    ``'bold'``; only weight ``'bold'`` produces a third tuple element.
    """
    scale = getattr(tokens, "type_scale", None) or {}
    spec = scale.get(role) or scale.get("body_medium") or (10, "regular")
    size = int(round(spec[0]))
    weight = _normalise_weight(spec[1] if len(spec) > 1 else "regular")
    if role == "mono" or weight == "mono":
        return (font_family("mono"), size)
    if weight in ("medium", "semibold"):
        return (font_family(weight), size)
    if weight == "bold":
        return (font_family("bold"), size, "bold")
    return (font_family("regular"), size)
