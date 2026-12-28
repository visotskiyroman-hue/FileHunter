#!/usr/bin/env python3
"""Reproducible builder for the m3skin font subsets and brand assets.

Downloads variable TTFs from Google Fonts / Material Design Icons GitHub repos
into the system temp cache (never leaves multi-MB source fonts inside the repo),
instantiates static weights with fontTools.varLib.instancer, subsets with
fontTools.subset, renames Roboto families for unambiguous Tk/GDI selection and
generates brand PNG / ICO / SVG assets.

Usage (from FileHunter root):
    python tools/build_m3_assets.py
    python tools/build_m3_assets.py --refresh   # re-download sources
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

PROJECT_ROOT = Path(__file__).resolve().parents[1]
M3SKIN_DIR = PROJECT_ROOT / "m3skin"
FONTS_DIR = M3SKIN_DIR / "assets" / "fonts"
DATA_DIR = M3SKIN_DIR / "data"

ROBOTO_TTF_URL = (
    "https://raw.githubusercontent.com/google/fonts/main/ofl/roboto/"
    "Roboto%5Bwdth%2Cwght%5D.ttf"
)
ROBOTO_OFL_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/roboto/OFL.txt"
MS_DIR_LISTING = (
    "https://api.github.com/repos/google/material-design-icons/contents/variablefont"
)
MS_LICENSE_URL = "https://raw.githubusercontent.com/google/material-design-icons/master/LICENSE"

# Subset character set for UI text: Latin, Cyrillic, punctuation, arrows, signs.
ROBOTO_UNICODE_RANGES = [
    (0x0020, 0x007E),  # Basic Latin
    (0x00A0, 0x00FF),  # Latin-1 Supplement (incl. « » ·)
    (0x0400, 0x04FF),  # Cyrillic
    (0x2000, 0x206F),  # General Punctuation (— … “ ” etc.)
    (0x20AC, 0x20AC),  # Euro
    (0x20BD, 0x20BD),  # Ruble
    (0x2116, 0x2116),  # Numero №
    (0x2190, 0x2199),  # Arrows ← ↑ → ↓
    (0x2212, 0x2212),  # Minus
    (0x2713, 0x2713),  # Check mark ✓
]


# Canonical icon name -> Material Symbols Rounded glyph name.
# Every glyph name is verified against Google's .codepoints listing at build time.
CANONICAL_ICONS: dict[str, str] = {
    "search": "search",
    "folder": "folder",
    "folder_open": "folder_open",
    "file_copy": "content_copy",
    "content_copy": "content_copy",
    "drive_file_move": "drive_file_move",
    "sort": "sort",
    "sort_by_alpha": "sort_by_alpha",
    "filter_alt": "filter_alt",
    "tune": "tune",
    "close": "close",
    "cancel": "cancel",
    "check": "check",
    "dark_mode": "dark_mode",
    "light_mode": "light_mode",
    "settings": "settings",
    "image": "image",
    "description": "description",
    "music_note": "music_note",
    "movie": "movie",
    "archive": "archive",
    "code": "code",
    "more_vert": "more_vert",
    "expand_more": "expand_more",
    "chevron_right": "chevron_right",
    "delete": "delete",
    "trash": "delete",
    "open_in_new": "open_in_new",
    "refresh": "refresh",
    "star": "star",
    "star_border": "star_border",
    "info": "info",
    "preview": "preview",
    "visibility": "visibility",
    "list": "list",
    "view_list": "view_list",
    "select_all": "select_all",
    "home": "home",
    "arrow_back": "arrow_back",
    "arrow_forward": "arrow_forward",
    "add": "add",
    "check_circle": "check_circle",
    "warning": "warning",
    "history": "history",
    # Extra practical icons for file tools / apps built on this skin
    "text_snippet": "text_snippet",
    "find_in_page": "find_in_page",
    "manage_search": "manage_search",
    "folder_copy": "folder_copy",
    "folder_zip": "folder_zip",
    "filter_list": "filter_list",
    "desktop_windows": "desktop_windows",
    "hard_drive": "hard_drive",
}

# Alternate names -> canonical names above.
ICON_ALIASES: dict[str, str] = {
    "copy": "file_copy",
    "content_copy": "file_copy",
    "move": "drive_file_move",
    "filter": "filter_alt",
    "moon": "dark_mode",
    "sun": "light_mode",
    "text": "description",
    "file": "description",
    "audio": "music_note",
    "video": "movie",
    "visibility": "preview",
    "view_list": "list",
}

# Icons intended for the exported icon sheet.
SHEET_ICONS = list(dict.fromkeys(list(CANONICAL_ICONS.keys())[:48]))


def download(url: str, dest: Path, refresh: bool = False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not refresh:
        return dest
    print(f"Downloading {url} -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "m3skin-asset-builder"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    dest.write_bytes(data)
    return dest


def find_material_symbols_urls() -> tuple[str, str]:
    """Ask GitHub API for exact variablefont asset URLs (never guess names)."""
    import json as _json

    req = urllib.request.Request(MS_DIR_LISTING, headers={"User-Agent": "m3skin-asset-builder"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        items = _json.loads(resp.read().decode("utf-8"))
    ttf_url = cp_url = None
    for it in items:
        name = it["name"]
        if name.startswith("MaterialSymbolsRounded[") and name.endswith(".ttf"):
            ttf_url = it["download_url"]
        elif name.startswith("MaterialSymbolsRounded[") and name.endswith(".codepoints"):
            cp_url = it["download_url"]
    if not ttf_url or not cp_url:
        raise RuntimeError("MaterialSymbolsRounded TTF/codepoints not found in variablefont listing")
    return ttf_url, cp_url


def collect_unicodes(ranges) -> list[int]:
    out: set[int] = set()
    for a, b in ranges:
        out.update(range(a, b + 1))
    return sorted(out)


def set_roboto_names(font: TTFont, family: str, subfamily: str, typo_sub: str, ps_name: str, weight: int) -> None:
    name = font["name"]
    # (nameID, value)
    records = [
        (1, family),
        (2, subfamily),
        (3, f"{ps_name};m3skin"),
        (4, f"{family} {subfamily}".strip() if subfamily != "Regular" else family),
        (6, ps_name),
        (16, "Roboto"),
        (17, typo_sub),
    ]
    for nid, val in records:
        name.setName(val, nid, 3, 1, 0x409)  # Windows Unicode BMP English (US)
        name.setName(val, nid, 1, 0, 0)      # Macintosh Roman
    # Ensure legacy subfamily is Regular for non-RIBBI weights so GDI/Tk
    # exposes 'Roboto Medium' and 'Roboto SemiBold' as standalone families.
    os2 = font["OS/2"]
    os2.usWeightClass = weight
    fs_sel = os2.fsSelection
    fs_sel &= ~0b1100001  # clear ITALIC (bit0), BOLD (bit5), REGULAR (bit6)
    head = font["head"]
    head.macStyle &= ~0b11
    if subfamily == "Bold":
        os2.fsSelection = (fs_sel & ~0b1000000) | 0x20
        head.macStyle |= 0x01
    else:
        os2.fsSelection = fs_sel | 0x40  # REGULAR


def build_roboto(cache: Path, refresh: bool) -> list[Path]:
    ttf_path = download(ROBOTO_TTF_URL, cache / "Roboto-VF.ttf", refresh)
    download(ROBOTO_OFL_URL, FONTS_DIR / "OFL.txt", refresh)

    unicodes = collect_unicodes(ROBOTO_UNICODE_RANGES)
    outputs: list[tuple[str, str, str, str, int]] = [
        ("Roboto", "Regular", "Regular", "Roboto-Regular", 400),
        ("Roboto Medium", "Regular", "Medium", "Roboto-Medium", 500),
        ("Roboto SemiBold", "Regular", "SemiBold", "Roboto-SemiBold", 600),
        ("Roboto", "Bold", "Bold", "Roboto-Bold", 700),
    ]
    written: list[Path] = []
    for wght in (400, 500, 600, 700):
        fam, sub, typo_sub, ps, weight = outputs[[400, 500, 600, 700].index(wght)]
        font = TTFont(str(ttf_path))
        font = instantiateVariableFont(font, {"wdth": 100.0, "wght": float(wght)}, inplace=True)
        opts = subset.Options()
        opts.layout_features = ["*"]
        opts.name_IDs = ["*"]
        opts.name_languages = ["*"]
        opts.glyph_names = False
        opts.notdef_outline = True
        opts.recommended_glyphs = True
        opts.drop_tables += ["DSIG"]
        subsetter = subset.Subsetter(options=opts)
        subsetter.populate(unicodes=unicodes)
        subsetter.subset(font)
        set_roboto_names(font, fam, sub, typo_sub, ps, weight)
        out = FONTS_DIR / f"{ps}.ttf"
        font.save(str(out))
        font.close()
        written.append(out)
        print(f"Saved {out.name}: {out.stat().st_size / 1024:.1f} KiB")
    return written


def build_material_symbols(cache: Path, refresh: bool) -> tuple[dict[str, int], list[Path]]:
    listing_url_ttf, listing_url_cp = find_material_symbols_urls()
    cache_ttf = cache / "MaterialSymbolsRounded-VF.ttf"
    cache_cp = cache / "MaterialSymbolsRounded.codepoints"
    download(listing_url_ttf, cache_ttf, refresh)
    download(listing_url_cp, cache_cp, refresh)
    download(MS_LICENSE_URL, FONTS_DIR / "MaterialSymbols-LICENSE.txt", refresh)

    codepoints: dict[str, int] = {}
    for line in cache_cp.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            codepoints[parts[0]] = int(parts[1], 16)

    glyph_names = sorted(set(CANONICAL_ICONS.values()))
    missing = [g for g in glyph_names if g not in codepoints]
    if missing:
        raise RuntimeError(f"Glyphs missing from Material Symbols codepoints: {missing}")

    # Subset variable font ONCE (much smaller & faster), then instantiate 3 variants.
    vf = TTFont(str(cache_ttf))
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.glyph_names = True  # useful for debugging cmap->glyph mapping
    opts.notdef_outline = True
    opts.recommended_glyphs = True
    opts.drop_tables += ["DSIG"]
    subsetter = subset.Subsetter(options=opts)
    subsetter.populate(unicodes=sorted({codepoints[g] for g in glyph_names}))
    subsetter.subset(vf)
    buf = io.BytesIO()
    vf.save(buf)
    vf.close()
    subset_bytes = buf.getvalue()

    variants = [
        ("MaterialSymbolsRounded-Regular.ttf", {"FILL": 0.0, "GRAD": 0.0, "opsz": 24.0, "wght": 400.0}),
        ("MaterialSymbolsRounded-Medium.ttf", {"FILL": 0.0, "GRAD": 0.0, "opsz": 24.0, "wght": 500.0}),
        ("MaterialSymbolsRounded-Filled.ttf", {"FILL": 1.0, "GRAD": 0.0, "opsz": 24.0, "wght": 400.0}),
    ]
    written: list[Path] = []
    for fname, axes in variants:
        vf_part = TTFont(io.BytesIO(subset_bytes))
        static_font = instantiateVariableFont(vf_part, axes, inplace=True)
        # Verify no variation axes remain (pure static instance)
        assert "fvar" not in static_font, f"fvar not removed for {fname}"
        out = FONTS_DIR / fname
        static_font.save(str(out))
        static_font.close()
        written.append(out)
        print(f"Saved {out.name}: {out.stat().st_size / 1024:.1f} KiB")
    return {g: codepoints[g] for g in glyph_names}, written


def write_icon_mapping(glyph_codepoints: dict[str, int]) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "font": "MaterialSymbolsRounded",
        "style": "Rounded",
        "axes": {"FILL": 0, "GRAD": 0, "opsz": 24, "wght": 400},
        "canonical": CANONICAL_ICONS,
        "aliases": dict(ICON_ALIASES),
        "codepoints": {k: f"{v:04x}" for k, v in sorted(glyph_codepoints.items())},
    }
    path = DATA_DIR / "icon_names.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {path} ({len(CANONICAL_ICONS)} canonical, {len(payload['aliases'])} aliases)")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Re-download upstream font files")
    args = parser.parse_args()

    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    cache = Path(tempfile.gettempdir()) / "m3skin_build_cache"
    cache.mkdir(parents=True, exist_ok=True)

    # Ensure PROJECT_ROOT on sys.path so m3skin.brand imports cleanly
    sys.path.insert(0, str(PROJECT_ROOT))
    from m3skin.brand import build_brand_assets

    build_roboto(cache, args.refresh)
    glyph_codepoints, _ = build_material_symbols(cache, args.refresh)
    write_icon_mapping(glyph_codepoints)
    for p in build_brand_assets():
        print(f"Saved brand asset: {Path(p).name}")

    # Guard against accidentally leaving huge source TTFs inside the project tree.
    for ttf in M3SKIN_DIR.rglob("*.ttf"):
        size_kb = ttf.stat().st_size / 1024
        if size_kb > 600:
            raise RuntimeError(f"Unexpectedly large TTF left in m3skin: {ttf} ({size_kb:.0f} KiB)")
    print("Asset build completed cleanly (source fonts kept only in system temp cache).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
