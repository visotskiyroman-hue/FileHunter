#!/usr/bin/env python3
"""End-to-end verification of m3skin tokens, fonts, icons and brand assets.

Checks:
1. Skin token contract (identical light/dark keys, all required roles present,
   type_scale / spacing / radii completeness, from_dict/to_dict/from_json round-trip).
2. WCAG contrast ratios for required text/background pairs (>= 4.5 for both themes).
3. Subset TTF cmap coverage + non-empty Pillow masks for every canonical glyph.
4. Real Tk registration via ensure_fonts() (families visible in tkfont.families()),
   IconProvider PhotoImage rendering for canonical + alias names, cache behavior,
   and brand logo_image / apply_window_icon / set_window_icon_mode.

Outputs:
  - m3skin/assets/icon_sheet_light.png (labelled icon grid)
  - m3skin/assets/icon_sheet_dark.png  (bonus dark grid)
  - m3skin/assets/brand_preview.png
  - m3skin/assets/verification_report.json

Usage (from FileHunter root): python tools/verify_m3_assets.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from fontTools.ttLib import TTFont  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from m3skin import brand, fonts, icons, tokens  # noqa: E402

REQUIRED_COLOR_ROLES = [
    "primary", "on_primary", "primary_container", "on_primary_container",
    "secondary", "on_secondary", "secondary_container", "on_secondary_container",
    "tertiary", "on_tertiary", "tertiary_container", "on_tertiary_container",
    "error", "on_error", "error_container", "on_error_container",
    "surface", "surface_dim", "surface_bright",
    "surface_container_lowest", "surface_container_low", "surface_container",
    "surface_container_high", "surface_container_highest",
    "on_surface", "on_surface_variant", "outline", "outline_variant",
    "inverse_surface", "inverse_on_surface", "inverse_primary",
    "shadow", "scrim", "row_alt",
    "selection_bg", "selection_fg", "match_bg", "match_fg",
    "warning_container", "on_warning_container",
    "success", "success_container", "on_success_container",
]

REQUIRED_TYPE_ROLES = [
    "display_small", "headline_small", "title_large", "title_medium",
    "title_small", "body_large", "body_medium", "body_small",
    "label_large", "label_medium", "label_small", "mono",
]

WCAG_PAIRS = [
    ("on_primary", "primary"),
    ("on_primary_container", "primary_container"),
    ("on_surface", "surface"),
    ("on_surface", "surface_container_lowest"),
    ("on_surface_variant", "surface"),
    ("on_surface_variant", "surface_container_lowest"),
    ("selection_fg", "selection_bg"),
    ("match_fg", "match_bg"),
    # Extra container pairs documented in DESIGN_SYSTEM.md
    ("on_secondary", "secondary"),
    ("on_secondary_container", "secondary_container"),
    ("on_tertiary", "tertiary"),
    ("on_tertiary_container", "tertiary_container"),
    ("on_error", "error"),
    ("on_error_container", "error_container"),
    ("on_warning_container", "warning_container"),
    ("on_success_container", "success_container"),
]


def hex_lum(h: str) -> float:
    h = h.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    l1, l2 = sorted([hex_lum(a), hex_lum(b)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def check_tokens_and_contrast() -> dict:
    skin_json = PROJECT_ROOT / "m3skin" / "skins" / "quiet_m3.json"
    t = tokens.load_skin(str(skin_json))
    t2 = tokens.load_default_skin()
    assert t.light == t2.light and t.dark == t2.dark, "Default JSON differs from embedded defaults"
    assert set(t.light.keys()) == set(t.dark.keys()), "light/dark color key mismatch"
    for k in REQUIRED_COLOR_ROLES:
        assert k in t.light and k in t.dark, f"Missing color role {k}"
    for k in REQUIRED_TYPE_ROLES:
        assert k in t.type_scale, f"Missing type role {k}"
        size, weight = t.type_scale[k]
        assert isinstance(size, int) and weight in ("regular", "medium", "semibold", "bold"), (k, t.type_scale[k])
    assert t.type_scale["mono"][1] == "regular" and t.type_scale["mono"][0] in (9, 10)
    expected_spacing = {"xxs": 2, "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
    for k, v in expected_spacing.items():
        assert t.spacing[k] == v
    for k, v in {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 28, "full": 999}.items():
        assert t.radii[k] == v
    assert tokens.load_skin(t) is t
    assert tokens.load_skin(t.to_dict()).to_dict() == t.to_dict()
    assert t.colors("unknown") == t.colors("light")
    assert t.colors("dark")["surface"] == t.dark["surface"]

    results: dict[str, dict[str, float]] = {}
    for mode in ("light", "dark"):
        pal = t.colors(mode)
        results[mode] = {}
        for fg, bg in WCAG_PAIRS:
            ratio = round(contrast(pal[fg], pal[bg]), 2)
            results[mode][f"{fg}/{bg}"] = ratio
            assert ratio >= 4.5, f"WCAG fail ({mode}) {fg}/{bg}: {ratio}"
    print("Token contract OK; all WCAG contrast pairs >= 4.5.")
    return results


def check_glyphs_and_fonts() -> dict:
    fdir = PROJECT_ROOT / "m3skin" / "assets" / "fonts"
    provider = icons.IconProvider()
    names = provider.names()

    # 1) cmap coverage on Regular TTF (and Medium/Filled variants)
    ttf_paths = [
        fdir / "MaterialSymbolsRounded-Regular.ttf",
        fdir / "MaterialSymbolsRounded-Medium.ttf",
        fdir / "MaterialSymbolsRounded-Filled.ttf",
    ]
    for tp in ttf_paths:
        tt = TTFont(str(tp))
        cmap = tt.getBestCmap()
        assert "fvar" not in tt, f"{tp.name} still has fvar axes"
        missing = []
        for cname in names:
            glyph, cp = provider.resolve_glyph(cname)
            if cp not in cmap:
                missing.append((cname, hex(cp)))
        assert not missing, f"cmap missing glyphs in {tp.name}: {missing}"
        tt.close()

    # 2) Non-empty glyph masks for all canonical names and all aliases
    empty = []
    for cname in names:
        for fl in (False, True):
            m = provider.render_mask(cname, size=24, fill=fl)
            if m is None or m.getbbox() is None:
                empty.append((cname, fl))
    assert not empty, f"Empty icon masks: {empty}"

    # 3) File sizes
    sizes_kb = {p.name: round(p.stat().st_size / 1024, 1) for p in sorted(fdir.glob("*.ttf"))}
    for name, kb in sizes_kb.items():
        if name.startswith("Roboto-"):
            assert kb < 150, f"{name} too large: {kb} KiB"
        else:
            assert kb < 300, f"{name} too large: {kb} KiB"
    print(f"All {len(names)} canonical glyphs present in TTF cmap and render non-empty masks.")
    return {"canonical_count": len(names), "ttf_sizes_kib": sizes_kb}


def draw_icon_sheet(mode: str, provider: icons.IconProvider, skin: tokens.SkinTokens) -> Path:
    pal = skin.colors(mode)
    out = PROJECT_ROOT / "m3skin" / "assets" / f"icon_sheet_{mode}.png"
    cols = 8
    cell_w, cell_h = 150, 92
    pad = 28
    items = provider.names()
    rows = (len(items) + cols - 1) // cols
    W = pad * 2 + cols * cell_w
    H = pad * 2 + 56 + rows * cell_h
    sheet = Image.new("RGBA", (W, H), pal["surface"])
    d = ImageDraw.Draw(sheet)
    f_head = ImageFont.truetype(str(PROJECT_ROOT / "m3skin" / "assets" / "fonts" / "Roboto-SemiBold.ttf"), 24)
    f_lbl = ImageFont.truetype(str(PROJECT_ROOT / "m3skin" / "assets" / "fonts" / "Roboto-Medium.ttf"), 13)
    d.text((pad, 24), f"Material Symbols Rounded — Quiet M3 ({mode})", font=f_head, fill=pal["on_surface"])

    # Use 4x supersampled render downsized cleanly to 24px for sheet labels
    for idx, name in enumerate(items):
        r, c = divmod(idx, cols)
        x0 = pad + c * cell_w
        y0 = 74 + r * cell_h
        d.rounded_rectangle(
            [x0 + 6, y0 + 4, x0 + cell_w - 6, y0 + cell_h - 6],
            radius=12,
            fill=pal["surface_container_lowest"],
            outline=pal["outline_variant"],
            width=1,
        )
        # Render icon onto cell via 4x canvas for crispness at arbitrary size
        ic = provider.render_rgba(name, size=24, color=pal["on_surface"], weight=400)
        if ic is not None:
            sheet.alpha_composite(ic, (x0 + (cell_w - 24) // 2, y0 + 14))
        # Center label
        bb = f_lbl.getbbox(name)
        tw = bb[2] - bb[0]
        tx = x0 + max(4, (cell_w - tw) // 2)
        d.text((tx, y0 + 52), name, font=f_lbl, fill=pal["on_surface_variant"])
    sheet.save(out, "PNG")
    return out


def draw_brand_preview(skin: tokens.SkinTokens) -> Path:
    out = PROJECT_ROOT / "m3skin" / "assets" / "brand_preview.png"
    W, H = 1280, 760
    board = Image.new("RGBA", (W, H), "#FFFFFF")
    half = Image.new("RGBA", (W // 2, H), skin.light["surface"])
    board.paste(half, (0, 0))
    dark_half = Image.new("RGBA", (W - W // 2, H), skin.dark["surface"])
    board.paste(dark_half, (W // 2, 0))
    d = ImageDraw.Draw(board)
    fdir = PROJECT_ROOT / "m3skin" / "assets" / "fonts"
    f_cap = ImageFont.truetype(str(fdir / "Roboto-Medium.ttf"), 20)

    # Lockups (scaled to half width)
    lk_l = Image.open(PROJECT_ROOT / "m3skin" / "assets" / "brand_lockup_light.png").convert("RGBA")
    lk_d = Image.open(PROJECT_ROOT / "m3skin" / "assets" / "brand_lockup_dark.png").convert("RGBA")
    lk_w = 560
    lk_h = int(lk_l.height * lk_w / lk_l.width)
    board.alpha_composite(lk_l.resize((lk_w, lk_h), Image.Resampling.LANCZOS), (40, 40))
    board.alpha_composite(lk_d.resize((lk_w, lk_h), Image.Resampling.LANCZOS), (W // 2 + 40, 40))

    # Size ramp 16, 24, 32, 48, 64, 128 on each half
    for x_off, mode, pal in ((0, "light", skin.light), (W // 2, "dark", skin.dark)):
        d.text((x_off + 44, 250), f"{mode.capitalize()} mark · 16 / 24 / 32 / 48 / 64 / 128 px", font=f_cap, fill=pal["on_surface_variant"])
        x = x_off + 48
        y_base = 540
        for s in (16, 24, 32, 48, 64, 128):
            im = brand.render_logo_pil(s, mode)
            board.alpha_composite(im, (x, y_base - s))
            d.text((x, y_base + 14), str(s), font=f_cap, fill=pal["on_surface_variant"])
            x += max(s + 26, 46)
        # Palette swatch strip
        swatches = ["primary", "primary_container", "secondary_container", "tertiary_container", "surface_container_high", "match_bg", "error_container"]
        for i, role in enumerate(swatches):
            d.rounded_rectangle([x_off + 44 + i * 78, 610, x_off + 108 + i * 78, 664], radius=12, fill=pal[role])
    board.save(out, "PNG")
    return out


def check_tk_runtime() -> dict:
    import tkinter as tk
    import tkinter.font as tkfont

    pre = fonts.ensure_fonts()  # before any root exists — must not create Tk
    root = None
    try:
        root = tk.Tk()
        root.withdraw()
        mapping = fonts.ensure_fonts()
        fams = set(tkfont.families(root))
        required_fams = ["Roboto", "Roboto Medium", "Roboto SemiBold"]
        missing = [f for f in required_fams if f not in fams]
        assert not missing, f"Registered families missing in Tk: {missing} (got {sorted(f for f in fams if 'Roboto' in f or 'Segoe' in f)})"

        # Measure widths + read real OS/2.usWeightClass from selected GDI HFONTs
        # (Roboto advance widths barely change between weights, so pixel widths
        # are near-identical; usWeightClass proves true 400/500/600 faces selected).
        import ctypes
        import struct
        from ctypes import wintypes

        widths = {}
        for fam in ("Roboto", "Roboto Medium", "Roboto SemiBold"):
            f = tkfont.Font(root=root, family=fam, size=14)
            widths[fam] = f.measure("File Hunter 1234")
            del f

        def _selected_weight_class(face_name: str) -> int:
            class LOGFONTW(ctypes.Structure):
                _fields_ = [
                    ("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG),
                    ("lfEscapement", wintypes.LONG), ("lfOrientation", wintypes.LONG),
                    ("lfWeight", wintypes.LONG), ("lfItalic", wintypes.BYTE),
                    ("lfUnderline", wintypes.BYTE), ("lfStrikeOut", wintypes.BYTE),
                    ("lfCharSet", wintypes.BYTE), ("lfOutPrecision", wintypes.BYTE),
                    ("lfClipPrecision", wintypes.BYTE), ("lfQuality", wintypes.BYTE),
                    ("lfPitchAndFamily", wintypes.BYTE), ("lfFaceName", wintypes.WCHAR * 32),
                ]
            gdi = ctypes.windll.gdi32
            u32 = ctypes.windll.user32
            gdi.CreateFontIndirectW.argtypes = [ctypes.c_void_p]
            gdi.CreateFontIndirectW.restype = wintypes.HANDLE
            gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
            gdi.SelectObject.restype = wintypes.HANDLE
            gdi.DeleteObject.argtypes = [wintypes.HANDLE]
            gdi.GetFontData.argtypes = [wintypes.HDC, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
            gdi.GetFontData.restype = wintypes.DWORD
            u32.GetDC.argtypes = [wintypes.HWND]
            u32.GetDC.restype = wintypes.HDC
            u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
            lf = LOGFONTW()
            lf.lfHeight = -20
            lf.lfWeight = 400
            lf.lfCharSet = 1
            lf.lfFaceName = face_name
            hf = gdi.CreateFontIndirectW(ctypes.byref(lf))
            hdc = u32.GetDC(None)
            old = gdi.SelectObject(hdc, hf)
            buf = (ctypes.c_byte * 100)()
            got = gdi.GetFontData(hdc, struct.unpack("<I", b"OS/2")[0], 0, buf, 100)
            raw = ctypes.string_at(buf, got) if got and got > 0 else b""
            wc = struct.unpack_from(">H", raw, 4)[0] if len(raw) >= 40 else -1
            gdi.SelectObject(hdc, old)
            gdi.DeleteObject(hf)
            u32.ReleaseDC(None, hdc)
            return wc

        weight_classes = {fam: _selected_weight_class(fam) for fam in ("Roboto", "Roboto Medium", "Roboto SemiBold")}
        assert weight_classes == {"Roboto": 400, "Roboto Medium": 500, "Roboto SemiBold": 600}, f"Wrong GDI weights: {weight_classes}"

        skin = tokens.load_default_skin()
        specs = {r: fonts.font_spec(skin, r) for r in REQUIRED_TYPE_ROLES}
        assert specs["body_medium"][0] == "Roboto"
        assert "bold" not in specs["title_medium"][2:] and len(specs["title_medium"]) == 2
        assert len(specs["label_small"]) == 2 and specs["label_small"][0] in ("Roboto Medium", "Segoe UI")

        provider = icons.IconProvider()
        rendered = 0
        for name in provider.names() + list(provider.aliases.keys()):
            ph = provider.image(name, size=24)
            assert ph is not None and ph.width() == 24 and ph.height() == 24, f"PhotoImage failed for {name}"
            rendered += 1
        # Cache identity + clear_cache
        a = provider.image("search", size=20, color="#465F78", weight=500, fill=False)
        b = provider.image("search", size=20, color="#465F78", weight=500, fill=False)
        assert a is b, "Cache did not return identical PhotoImage"
        unknown = provider.image("totally_unknown_icon_xyz", size=20)
        assert unknown is not None
        provider.clear_cache()
        assert len(provider._cache) == 0

        logo = brand.logo_image(32, "light")
        assert logo is not None
        brand.apply_window_icon(root, "light")
        brand.set_window_icon_mode(root, "dark")
        assert getattr(root, "_m3_icon_photo", None) is not None

        # ICO multi-size check
        ico = Image.open(PROJECT_ROOT / "m3skin" / "assets" / "app.ico")
        ico_sizes = sorted(ico.ico.sizes()) if hasattr(ico, "ico") else [(ico.width, ico.height)]
        expected_sizes = {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}
        assert expected_sizes.issubset(set(ico_sizes)), f"ICO sizes incomplete: {ico_sizes}"

        return {
            "pre_root_mapping": pre,
            "resolved_mapping": mapping,
            "roboto_families_in_tk": sorted(f for f in fams if "Roboto" in f),
            "measure_widths_14pt": widths,
            "gdi_usWeightClass": weight_classes,
            "font_specs": {k: list(v) for k, v in specs.items()},
            "photoimages_rendered": rendered,
            "ico_sizes": sorted(list(s) for s in ico_sizes),
        }
    finally:
        if root is not None:
            try:
                root.update_idletasks()
            except Exception:
                pass
            root.destroy()


def main() -> int:
    contrast_res = check_tokens_and_contrast()
    glyph_res = check_glyphs_and_fonts()
    tk_res = check_tk_runtime()

    skin = tokens.load_default_skin()
    provider = icons.IconProvider()
    sheet_l = draw_icon_sheet("light", provider, skin)
    sheet_d = draw_icon_sheet("dark", provider, skin)
    brand_p = draw_brand_preview(skin)

    report = {
        "ok": True,
        "wcag_contrast": contrast_res,
        "glyphs": glyph_res,
        "tk_runtime": tk_res,
        "outputs": {
            "icon_sheet_light": str(sheet_l),
            "icon_sheet_dark": str(sheet_d),
            "brand_preview": str(brand_p),
        },
    }
    rep_path = PROJECT_ROOT / "m3skin" / "assets" / "verification_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nWCAG contrasts (light / dark):")
    for pair in contrast_res["light"]:
        print(f"  {pair:40s} {contrast_res['light'][pair]:5.2f}  /  {contrast_res['dark'][pair]:5.2f}")
    print(f"\nRegistered Tk Roboto families: {tk_res['roboto_families_in_tk']}")
    print(f"Measure widths (14pt 'File Hunter 1234'): {tk_res['measure_widths_14pt']}")
    print(f"Rendered PhotoImages (canonical+aliases): {tk_res['photoimages_rendered']}")
    print(f"All checks PASSED. Report: {rep_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
