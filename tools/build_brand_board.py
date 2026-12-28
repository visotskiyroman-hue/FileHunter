# -*- coding: utf-8 -*-
"""Генерирует единый визуальный бренд-борд «Тихий Material You» (PNG 2000px).

Собирает в один лист: логотип и концепцию, светлую и тёмную палитры с HEX,
типографику Roboto с кириллицей, шкалы радиусов/отступов, векторные иконки
Material Symbols Rounded и живые скриншоты приложения (если уже сняты).
"""
from __future__ import annotations

import json
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "m3skin", "assets")
OUT = os.path.join(ROOT, "design", "brand_board.png")

W, H = 2000, 1940
BG = "#F2F5F8"
CARD = "#FCFDFE"
BORDER = "#D3DCE5"
TEXT = "#1B242E"
MUTED = "#4B5967"
PRIMARY = "#46637D"

FONT_FILES = {
    "reg": "Roboto-Regular.ttf",
    "med": "Roboto-Medium.ttf",
    "semi": "Roboto-SemiBold.ttf",
    "bold": "Roboto-Bold.ttf",
}


def fnt(kind: str, size: int):
    return ImageFont.truetype(os.path.join(ASSETS, "fonts", FONT_FILES[kind]), size)


def rounded(draw: ImageDraw.ImageDraw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def card(draw, x, y, w, h, radius=24):
    rounded(draw, (x, y, x + w, y + h), radius, CARD, BORDER, 2)


def load_tokens():
    return json.load(open(os.path.join(ROOT, "m3skin", "skins", "quiet_m3.json"),
                          encoding="utf-8"))


def draw_palette(draw, x, y, w, h, title, subtitle, colors, dark=False):
    card(draw, x, y, w, h)
    draw.text((x + 32, y + 24), title, font=fnt("semi", 26), fill=TEXT)
    draw.text((x + 32, y + 62), subtitle, font=fnt("reg", 19), fill=MUTED)

    roles = [
        ("primary", "Primary"),
        ("on_primary", "On primary"),
        ("primary_container", "Primary container"),
        ("secondary_container", "Secondary container"),
        ("tertiary_container", "Tertiary container"),
        ("surface_container_low", "Surface low"),
        ("surface_container_high", "Surface high"),
        ("outline_variant", "Outline variant"),
        ("match_bg", "Match highlight"),
        ("warning_container", "Warning container"),
        ("error_container", "Error container"),
        ("success_container", "Success container"),
    ]
    cols = 4
    gx, gy = 16, 16
    cw = (w - 64 - gx * (cols - 1)) // cols
    ch = 96
    sx0, sy0 = x + 32, y + 104
    for i, (role, label) in enumerate(roles):
        r, c = divmod(i, cols)
        sx = sx0 + c * (cw + gx)
        sy = sy0 + r * (ch + gy)
        col = colors[role]
        rounded(draw, (sx, sy, sx + cw, sy + ch), 16, col, BORDER, 1)
        # Контрастный цвет текста на самом свотче (тёмный или светлый по яркости).
        hexv = col.lstrip("#")
        rr, gg, bb = int(hexv[0:2], 16), int(hexv[2:4], 16), int(hexv[4:6], 16)
        lum = 0.299 * rr + 0.587 * gg + 0.114 * bb
        fg = "#1B242E" if lum > 140 else "#F4F7FA"
        draw.text((sx + 14, sy + 12), label, font=fnt("med", 17), fill=fg)
        draw.text((sx + 14, sy + 52), col.upper(), font=fnt("semi", 20), fill=fg)

    # Демонстрация контрастной пары текста
    py = sy0 + 3 * (ch + gy) + 4
    bg = colors["primary"]
    fg = colors["on_primary"]
    rounded(draw, (sx0, py, sx0 + 390, py + 76), 38, bg)
    draw.text((sx0 + 24, py + 20), "Filled · Действие  Aa",
              font=fnt("med", 23), fill=fg)
    cbg = colors["primary_container"]
    cfg = colors["on_primary_container"]
    rounded(draw, (sx0 + 410, py, x + w - 32, py + 76), 38, cbg)
    draw.text((sx0 + 478, py + 20), "Tonal · Пастельный контейнер",
              font=fnt("med", 23), fill=cfg)


def draw_icon_grid(im, draw, x, y, w, h):
    card(draw, x, y, w, h)
    draw.text((x + 32, y + 24), "Векторные иконки Material Symbols Rounded",
              font=fnt("semi", 25), fill=TEXT)
    draw.text((x + 32, y + 62), "Контурные · начертание 400 · сглаживание 4× LANCZOS · цвет primary",
              font=fnt("reg", 19), fill=MUTED)

    meta = json.load(open(os.path.join(ROOT, "m3skin", "data", "icon_names.json"),
                          encoding="utf-8"))
    cps = meta["codepoints"]
    canon = list(meta["canonical"].keys())
    # Уникальные публичные имена в приятном порядке
    preferred = ["search", "folder", "folder_open", "file_copy", "drive_file_move",
                 "sort", "filter_alt", "preview", "delete", "open_in_new",
                 "dark_mode", "light_mode", "settings", "refresh", "star",
                 "image", "music_note", "archive", "code", "check_circle"]
    names = [n for n in preferred if n in meta["canonical"]][:15]

    font_path = os.path.join(ASSETS, "fonts", "MaterialSymbolsRounded-Regular.ttf")
    font = ImageFont.truetype(font_path, 26 * 4)
    cols = 5
    cw = (w - 64) // cols
    gx = x + 32
    for i, pub in enumerate(names):
        glyph_name = meta["canonical"][pub]
        hexcp = cps.get(glyph_name) or cps.get(pub)
        r, c = divmod(i, cols)
        cx = gx + c * cw + 10
        cy = y + 100 + r * 104
        tile = Image.new("RGBA", (52 * 4, 52 * 4), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        ch = chr(int(hexcp, 16))
        bbox = font.getbbox(ch)
        tx = (tile.width - (bbox[2] - bbox[0])) // 2 - bbox[0]
        ty = (tile.height - (bbox[3] - bbox[1])) // 2 - bbox[1]
        td.text((tx, ty), ch, font=font, fill=PRIMARY)
        tile = tile.resize((52, 52), Image.LANCZOS)
        im.paste(tile, (int(cx + 22), int(cy)), tile)
        label = pub if len(pub) <= 13 else pub[:12] + "…"
        draw.text((cx - 12, cy + 60), label, font=fnt("reg", 16), fill=MUTED)


def main() -> None:
    tokens = load_tokens()
    im = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(im)

    # 1. Шапка бренда
    card(draw, 40, 28, W - 80, 164, radius=28)
    import sys
    sys.path.insert(0, ROOT)
    from m3skin.brand import render_logo_pil
    logo = render_logo_pil(112, "light")
    im.paste(logo, (76, 54), logo if logo.mode == "RGBA" else None)
    draw.text((214, 52), "File Hunter · Тихий Material You", font=fnt("semi", 42), fill=TEXT)
    draw.text((214, 112), "Фирменный стиль и переносимая дизайн-система m3skin для проектов на Python",
              font=fnt("reg", 23), fill=MUTED)
    draw.text((214, 146), "Серый · пыльно-голубой · пастельные контейнеры · без резких контрастов и кислотных акцентов",
              font=fnt("med", 20), fill=PRIMARY)
    pills = [("Material 3", 152), ("Light + Dark", 168), ("m3skin v1.0", 150)]
    px = W - 64 - sum(w for _, w in pills) - 16
    for text, pw in pills:
        rounded(draw, (px, 86, px + pw, 134), 24, tokens["light"]["primary_container"])
        draw.text((px + 20, 97), text, font=fnt("med", 21),
                  fill=tokens["light"]["on_primary_container"])
        px += pw + 14

    # 2. Палитры
    pw = (W - 80 - 24) // 2
    draw_palette(draw, 40, 216, pw, 594, "Светлая палитра · Quiet Material You",
                 "Фон surface #F2F5F8 · карточки почти белые · контрасты WCAG AA (не ниже 4.5)",
                 tokens["light"])
    draw_palette(draw, 64 + pw, 216, pw, 594, "Тёмная палитра · Графитово-синяя",
                 "Не чистый чёрный, а глубокий сине-серый с пастельным светлым акцентом",
                 tokens["dark"], dark=True)

    # 3. Типографика и геометрия
    card(draw, 40, 834, 880, 430)
    draw.text((72, 858), "Типографика Roboto и геометрия формы",
              font=fnt("semi", 25), fill=TEXT)
    draw.text((72, 904), "Порядок в файлах", font=fnt("semi", 40), fill=TEXT)
    draw.text((72, 960), "Поиск, дубликаты и перенос · АаЯя 0123", font=fnt("med", 24), fill=MUTED)
    draw.text((72, 1002), "Спокойный фон не спорит с именами файлов и содержимым превью.",
              font=fnt("reg", 21), fill=TEXT)
    # Моноширинный пример шаблона
    mono = ImageFont.truetype("C:\\Windows\\Fonts\\consola.ttf", 21)
    draw.text((72, 1042), "{category}\\{year}\\{month} → Музыка\\2025\\03",
              font=mono, fill=PRIMARY)

    draw.text((72, 1094), "Радиусы:  4 · 8 · 12 · 16 (карточка) · 28 (кнопка-пилюля)",
              font=fnt("med", 20), fill=MUTED)
    rx = 72
    for r, lbl in [(4, "4"), (8, "8"), (12, "12"), (16, "16")]:
        rounded(draw, (rx, 1134, rx + 88, 1198), r, tokens["light"]["primary_container"], None)
        draw.text((rx + 34, 1152), lbl, font=fnt("semi", 22), fill=PRIMARY)
        rx += 108
    rounded(draw, (rx, 1134, rx + 220, 1198), 32, PRIMARY)
    draw.text((rx + 36, 1152), "Pill 28+", font=fnt("semi", 22), fill="#FFFFFF")

    draw.text((72, 1214), "Сетка отступов: 4 · 8 · 12 · 16 · 24 · 32 px   ·   Лицензии: OFL / Apache 2.0",
              font=fnt("reg", 19), fill=MUTED)

    # 4. Иконки
    draw_icon_grid(im, draw, 944, 834, W - 984, 430)

    # 5. Живой экран приложения + принципы
    s1 = os.path.join(ROOT, "design", "previews", "app_search_light.png")
    s2 = os.path.join(ROOT, "design", "previews", "app_search_dark.png")
    card(draw, 40, 1288, W - 80, 616)
    draw.text((72, 1312), "Стиль в реальном приложении File Hunter",
              font=fnt("semi", 26), fill=TEXT)
    draw.text((72, 1350), "Скриншоты работающего окна: одни и те же токены применяются к карточкам, таблицам, полям и панелям превью",
              font=fnt("reg", 20), fill=MUTED)

    if os.path.isfile(s1) and os.path.isfile(s2):
        for idx, path in enumerate((s1, s2)):
            shot = Image.open(path).convert("RGB")
            target_w, target_h = 880, 470
            ratio = min(target_w / shot.width, target_h / shot.height)
            nw, nh = int(shot.width * ratio), int(shot.height * ratio)
            shot = shot.resize((nw, nh), Image.LANCZOS)
            px = 72 + idx * 912 + (880 - nw) // 2
            py = 1392
            rounded(draw, (px - 3, py - 3, px + nw + 3, py + nh + 3), 18, BORDER)
            im.paste(shot, (px, py))
        draw.text((72, 1866), "Светлая тема · «Серо-голубой»",
                  font=fnt("med", 19), fill=MUTED)
        draw.text((72 + 912, 1866), "Тёмная тема · «Серо-голубой»",
                  font=fnt("med", 19), fill=MUTED)
    else:
        draw.text((72, 1440), "Запустите capture_app_screens.py для добавления скриншотов приложения",
                  font=fnt("reg", 24), fill=MUTED)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    im.save(OUT, optimize=True)
    print("Brand board saved:", OUT)


if __name__ == "__main__":
    main()
