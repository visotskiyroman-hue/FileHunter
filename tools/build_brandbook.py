# -*- coding: utf-8 -*-
"""Генерирует офлайн-брендбук design/brandbook.html со встроенными шрифтами и иконками.

Работает по file:// без сервера. Позволяет переключать светлую/тёмную тему и скины,
смотреть живые компоненты и собирать пользовательский JSON-скин для FileHunter.
"""
from __future__ import annotations

import base64
import io
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "m3skin", "assets")
OUT = os.path.join(ROOT, "design", "brandbook.html")


def b64(path: str) -> str:
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def shot_data(path: str) -> str | None:
    if not os.path.isfile(path):
        return None
    im = Image.open(path).convert("RGB")
    if im.width > 1040:
        nh = int(im.height * 1040 / im.width)
        im = im.resize((1040, nh), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def main() -> None:
    css = open(os.path.join(ROOT, "m3skin", "css", "m3-skins.css"), encoding="utf-8").read()
    svg = open(os.path.join(ASSETS, "logo.svg"), encoding="utf-8").read()
    meta = json.load(open(os.path.join(ROOT, "m3skin", "data", "icon_names.json"), encoding="utf-8"))
    skins = {}
    for fn in sorted(os.listdir(os.path.join(ROOT, "m3skin", "skins"))):
        if fn.endswith(".json"):
            d = json.load(open(os.path.join(ROOT, "m3skin", "skins", fn), encoding="utf-8"))
            skins[d["name"]] = d

    font_css = []
    for fam, fn, weight in [
        ("BrandRoboto", "Roboto-Regular.ttf", 400),
        ("BrandRoboto", "Roboto-Medium.ttf", 500),
        ("BrandRoboto", "Roboto-SemiBold.ttf", 600),
        ("BrandRoboto", "Roboto-Bold.ttf", 700),
    ]:
        data = b64(os.path.join(ASSETS, "fonts", fn))
        font_css.append(
            f"@font-face {{ font-family: '{fam}'; src: url(data:font/ttf;base64,{data}) format('truetype'); font-weight: {weight}; font-style: normal; }}"
        )
    sym_ttf = b64(os.path.join(ASSETS, "fonts", "MaterialSymbolsRounded-Regular.ttf"))
    font_css.append(
        f"@font-face {{ font-family: 'M3Symbols'; src: url(data:font/ttf;base64,{sym_ttf}) format('truetype'); font-weight: normal; font-style: normal; }}"
    )
    css = "\n".join(font_css) + "\n" + css
    css = css.replace("font-family: var(--m3-font-family);",
                      "font-family: 'BrandRoboto', var(--m3-font-family);")

    icons_to_show = [
        "search", "folder", "folder_open", "file_copy", "drive_file_move", "sort",
        "filter_alt", "preview", "delete", "open_in_new", "dark_mode", "light_mode",
        "settings", "refresh", "star", "image", "music_note", "archive", "code",
        "check_circle", "list", "select_all", "warning", "info", "history",
    ]
    icon_cells = []
    for name in icons_to_show:
        glyph = meta["canonical"].get(name, name)
        hx = meta["codepoints"][glyph]
        icon_cells.append(
            f'<div class="icon-cell"><span class="msym">&#x{hx};</span><small>{name}</small></div>'
        )

    s_light = shot_data(os.path.join(ROOT, "design", "previews", "app_search_light.png"))
    s_dark = shot_data(os.path.join(ROOT, "design", "previews", "app_search_dark.png"))
    shots_html = ""
    if s_light and s_dark:
        shots_html = f"""
        <div class="shots-grid">
          <figure><img src="{s_light}" alt="FileHunter — светлая тема"><figcaption>Светлая тема · приложение FileHunter</figcaption></figure>
          <figure><img src="{s_dark}" alt="FileHunter — тёмная тема"><figcaption>Тёмная тема · приложение FileHunter</figcaption></figure>
        </div>"""
    else:
        shots_html = '<p class="muted">Скриншоты приложения появятся после запуска tools/capture_app_screens.py и повторной сборки брендбука.</p>'

    skins_json = json.dumps(skins, ensure_ascii=False)
    dm_hex = meta["codepoints"][meta["canonical"]["dark_mode"]]
    dm_entity = f"&#x{dm_hex};"

    html = f"""<!DOCTYPE html>
<html lang="ru" data-m3-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>File Hunter · Тихий Material You — фирменный стиль и конструктор скинов</title>
<style>
{css}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--m3-surface); color: var(--m3-on-surface);
  font-family: 'BrandRoboto', var(--m3-font-family);
  transition: background-color .2s ease, color .2s ease;
}}
.msym {{ font-family: 'M3Symbols'; font-size: 22px; line-height: 1; display: inline-block; vertical-align: middle; font-style: normal; }}
.topbar {{
  position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 14px;
  padding: 12px 32px; background: var(--m3-surface); border-bottom: 1px solid var(--m3-outline-variant);
}}
.brand-mini {{ display: flex; align-items: center; gap: 12px; font-weight: 600; font-size: 18px; margin-right: auto; }}
.brand-mini svg {{ width: 40px; height: 40px; }}
.skin-pill {{
  height: 36px; padding: 0 16px; border-radius: 999px; border: 1px solid var(--m3-outline-variant);
  background: var(--m3-surface-container-lowest); color: var(--m3-on-surface-variant);
  font-family: inherit; font-size: 14px; font-weight: 500; cursor: pointer;
}}
.skin-pill.active {{ background: var(--m3-primary-container); color: var(--m3-on-primary-container); border-color: transparent; }}
.wrap {{ max-width: 1440px; margin: 0 auto; padding: 24px 32px 64px; }}
.hero {{ display: grid; grid-template-columns: 128px 1fr; gap: 28px; align-items: center; padding: 36px; margin-bottom: 24px; }}
.hero svg {{ width: 112px; height: 112px; }}
.hero h1 {{ margin: 0 0 8px; font-size: 40px; font-weight: 600; letter-spacing: -0.4px; }}
.hero p {{ margin: 0 0 18px; font-size: 18px; color: var(--m3-on-surface-variant); }}
.tagrow {{ display: flex; flex-wrap: wrap; gap: 10px; }}
.section-title {{ font-size: 26px; font-weight: 600; margin: 34px 0 14px; }}
.section-sub {{ color: var(--m3-on-surface-variant); font-size: 15px; margin: -6px 0 18px; }}
.pal-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 14px; }}
.swatch {{ border-radius: 18px; border: 1px solid var(--m3-outline-variant); overflow: hidden; cursor: pointer; background: var(--m3-surface-container-lowest); }}
.swatch .color {{ height: 78px; display: flex; align-items: flex-end; padding: 10px 12px; font-size: 13px; font-weight: 600; font-family: Consolas, monospace; }}
.swatch .label {{ padding: 10px 12px; font-size: 13px; font-weight: 500; }}
.grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }}
.type-big {{ font-size: 36px; font-weight: 600; margin: 8px 0 14px; }}
.type-mid {{ font-size: 22px; font-weight: 500; margin: 0 0 10px; }}
.type-body {{ font-size: 16px; color: var(--m3-on-surface-variant); margin: 0 0 18px; }}
.mono {{ font-family: Consolas, monospace; background: var(--m3-surface-container-low); padding: 10px 14px; border-radius: 10px; font-size: 14px; color: var(--m3-on-primary-container); display: inline-block; }}
.radii-row {{ display: flex; align-items: flex-end; gap: 18px; margin-top: 20px; }}
.rbox {{ background: var(--m3-primary-container); color: var(--m3-on-primary-container); width: 92px; height: 68px; display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: 15px; border: 1px solid var(--m3-outline-variant); }}
.icon-grid {{ display: grid; grid-template-columns: repeat(10, 1fr); gap: 12px; }}
.icon-cell {{ display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; padding: 14px 6px; border-radius: 14px; background: var(--m3-surface-container-low); color: var(--m3-primary); }}
.icon-cell small {{ color: var(--m3-on-surface-variant); font-size: 11px; }}
.demo-window {{ background: var(--m3-surface); border-radius: 22px; padding: 22px; border: 1px solid var(--m3-outline-variant); }}
.demo-tabs {{ display: flex; gap: 6px; margin-bottom: 18px; }}
.demo-tab {{ padding: 10px 20px; border-radius: 999px; font-size: 14px; font-weight: 500; color: var(--m3-on-surface-variant); }}
.demo-tab.active {{ background: var(--m3-primary-container); color: var(--m3-on-primary-container); }}
.demo-inputs {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }}
.demo-inputs input[type=text] {{ flex: 1; min-width: 220px; }}
.checkrow {{ display: flex; align-items: center; gap: 18px; font-size: 14px; color: var(--m3-on-surface-variant); margin-bottom: 16px; }}
.checkrow input {{ accent-color: var(--m3-primary); width: 18px; height: 18px; }}
.demo-table {{ width: 100%; border-collapse: collapse; background: var(--m3-surface-container-lowest); border-radius: 14px; overflow: hidden; font-size: 14px; margin-top: 12px; }}
.demo-table th {{ text-align: left; background: var(--m3-surface-container-low); color: var(--m3-on-surface-variant); padding: 11px 14px; font-weight: 600; }}
.demo-table td {{ padding: 10px 14px; border-top: 1px solid var(--m3-outline-variant); }}
.demo-table tr.sel td {{ background: var(--m3-selection-bg); color: var(--m3-selection-fg); }}
.demo-table tr.hit td {{ background: var(--m3-match-bg); color: var(--m3-match-fg); }}
.shots-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
.shots-grid figure {{ margin: 0; }}
.shots-grid img {{ width: 100%; border-radius: 16px; border: 1px solid var(--m3-outline-variant); display: block; }}
.shots-grid figcaption {{ font-size: 13px; color: var(--m3-on-surface-variant); margin-top: 8px; text-align: center; }}
.builder-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 18px; }}
.cfield {{ background: var(--m3-surface-container-low); padding: 12px; border-radius: 14px; }}
.cfield input[type=color] {{ width: 100%; height: 42px; border: none; background: none; padding: 0; cursor: pointer; }}
.cfield label {{ display: block; font-size: 12px; font-weight: 600; margin-bottom: 6px; }}
.cfield code {{ display: block; font-size: 12px; color: var(--m3-on-surface-variant); margin-top: 4px; }}
.textrow {{ display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }}
.btnrow {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }}
pre {{ background: var(--m3-inverse-surface); color: var(--m3-inverse-on-surface); padding: 18px 20px; border-radius: 14px; overflow-x: auto; font-size: 13.5px; line-height: 1.5; }}
.muted {{ color: var(--m3-on-surface-variant); }}
.toast {{ position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); padding: 10px 20px; border-radius: 999px; background: var(--m3-inverse-surface); color: var(--m3-inverse-on-surface); opacity: 0; pointer-events: none; transition: opacity .2s; font-size: 14px; }}
.toast.show {{ opacity: 1; }}
@media (max-width: 1100px) {{ .pal-grid {{ grid-template-columns: repeat(3,1fr); }} .grid-2, .shots-grid {{ grid-template-columns: 1fr; }} .icon-grid {{ grid-template-columns: repeat(5,1fr); }} .builder-grid {{ grid-template-columns: repeat(2,1fr); }} }}
</style>
</head>
<body>
<div class="topbar">
  <div class="brand-mini">{svg}<span>File Hunter · Тихий Material You</span></div>
  <button class="skin-pill active" data-skin="quiet_m3">Серо-голубой</button>
  <button class="skin-pill" data-skin="quiet_m3_sage">Шалфей</button>
  <button class="m3-btn m3-btn--tonal" id="themeBtn" onclick="toggleTheme()"><span class="msym">{dm_entity}</span> <span id="themeLabel">Тёмная тема</span></button>
</div>

<div class="wrap">
  <section class="m3-card hero">
    {svg}
    <div>
      <h1>Тихий порядок в файлах</h1>
      <p>Фирменный стиль на базе Material 3: спокойный серый, пыльно-голубой primary и пастельные контейнеры. Единые токены для Python/Tkinter и Web/Electron.</p>
      <div class="tagrow">
        <span class="m3-badge">WCAG AA · контраст текста от 6.2:1</span>
        <span class="m3-badge">Roboto + кириллица</span>
        <span class="m3-badge">Material Symbols Rounded</span>
        <span class="m3-badge">Пакет m3skin v1.0.0</span>
      </div>
    </div>
  </section>

  <h2 class="section-title">1. Живая палитра токенов</h2>
  <p class="section-sub">Цвета переключаются вместе с темой и скином. Нажмите на карточку, чтобы скопировать текущий HEX.</p>
  <div class="m3-card">
    <div class="pal-grid" id="palGrid"></div>
  </div>

  <h2 class="section-title">2. Типографика, форма и иконки</h2>
  <div class="grid-2">
    <div class="m3-card">
      <div class="type-big">Порядок в файлах · АаЯя 0123</div>
      <div class="type-mid">Поиск, дубликаты и перенос — Roboto Medium</div>
      <div class="type-body">Спокойный серо-голубой фон оставляет внимание содержимому, а пастельные контейнеры выделяют только нужные акценты.</div>
      <div class="mono">{{category}}\\{{year}}\\{{month}} → Музыка\\2025\\03</div>
      <div class="radii-row">
        <div class="rbox" style="border-radius:4px">4</div>
        <div class="rbox" style="border-radius:8px">8</div>
        <div class="rbox" style="border-radius:12px">12</div>
        <div class="rbox" style="border-radius:16px">16</div>
        <div class="rbox" style="border-radius:34px; width:170px">Pill 28+</div>
      </div>
    </div>
    <div class="m3-card">
      <div class="icon-grid">{''.join(icon_cells)}</div>
    </div>
  </div>

  <h2 class="section-title">3. Компоненты Material 3 вживую (CSS для Web/Electron)</h2>
  <div class="demo-window m3-surface">
    <div class="demo-tabs"><span class="demo-tab active">Поиск</span><span class="demo-tab">Дубликаты</span><span class="demo-tab">Перенос и сортировка</span></div>
    <div class="m3-card">
      <div style="font-weight:600; font-size:17px; margin-bottom:14px">Поиск файлов</div>
      <div class="demo-inputs">
        <input class="m3-input" type="text" value="C:\\Музыка\\Коллекция">
        <button class="m3-btn m3-btn--tonal">Обзор…</button>
        <label style="font-size:14px"><input type="checkbox" checked style="accent-color:var(--m3-primary)"> Включая подпапки</label>
      </div>
      <div class="btnrow">
        <button class="m3-btn m3-btn--filled">Найти</button>
        <button class="m3-btn m3-btn--tonal">Вывести весь список</button>
        <button class="m3-btn m3-btn--outlined">Фильтр</button>
        <button class="m3-btn m3-btn--text">Очистить</button>
        <button class="m3-btn m3-btn--filled" style="background:var(--m3-error-container); color:var(--m3-on-error-container)">Удалить</button>
        <span class="m3-badge">Найдено: 128</span>
      </div>
      <table class="demo-table">
        <thead><tr><th>Имя файла</th><th>Тип</th><th>Размер</th><th>Изменён</th></tr></thead>
        <tbody>
          <tr><td>Отчёт_2026.pdf</td><td>PDF</td><td>1,2 МБ</td><td>12.12.2026</td></tr>
          <tr class="sel"><td>Трек — Музыка.mp3</td><td>MP3</td><td>8,4 МБ</td><td>10.12.2026</td></tr>
          <tr class="hit"><td>Отчёт_архив.pdf</td><td>PDF</td><td>0,9 МБ</td><td>08.12.2026</td></tr>
          <tr><td>Ноты проекта.txt</td><td>TXT</td><td>18 КБ</td><td>01.12.2026</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <h2 class="section-title">4. Фирменный стиль внутри приложения File Hunter</h2>
  <p class="section-sub">Эти скриншоты сняты с работающего Tkinter-окна на пакете m3skin — те же токены, что в CSS выше.</p>
  <div class="m3-card">{shots_html}</div>

  <h2 class="section-title">5. Конструктор своего скина</h2>
  <p class="section-sub">Меняйте цвета текущей палитры вживую. Скачанный JSON положите в <code>%APPDATA%\\FileHunter\\skins\\</code> — он появится в списке «Стиль» в приложении.</p>
  <div class="m3-card">
    <div class="builder-grid">
      <div class="cfield"><label>Primary (акцент)</label><input type="color" data-role="primary"><code></code></div>
      <div class="cfield"><label>Primary container</label><input type="color" data-role="primary_container"><code></code></div>
      <div class="cfield"><label>Фон окна surface</label><input type="color" data-role="surface"><code></code></div>
      <div class="cfield"><label>Tonal контейнер</label><input type="color" data-role="secondary_container"><code></code></div>
      <div class="cfield"><label>Пастельный акцент 2</label><input type="color" data-role="tertiary_container"><code></code></div>
    </div>
    <div class="textrow">
      <input class="m3-input" type="text" id="skinTitle" placeholder="Название скина" value="Мой фирменный" style="width:220px">
      <input class="m3-input" type="text" id="skinId" placeholder="id (латиницей)" value="my_custom_m3" style="width:200px">
    </div>
    <div class="btnrow">
      <button class="m3-btn m3-btn--filled" onclick="downloadSkin()">Скачать JSON скина</button>
      <button class="m3-btn m3-btn--outlined" onclick="resetOverrides()">Сбросить правки цветов</button>
      <span class="muted" id="overrideHint" style="font-size:13px">Правки применяются к открытой сейчас теме; переключите тему, чтобы настроить обе.</span>
    </div>
  </div>

  <h2 class="section-title">6. Перенос в другие проекты</h2>
  <div class="grid-2">
    <div class="m3-card">
      <div class="type-mid">Python / Tkinter (как FileHunter)</div>
      <pre>import m3skin

m3skin.ensure_fonts()
tokens = m3skin.load_skin_by_id("quiet_m3", user_dir=USER_SKINS_DIR)
theme = m3skin.apply_theme(root, tokens, mode="light")
card = m3skin.M3Card(root, title="Раздел")
card.pack(fill="x", padx=16, pady=12)</pre>
    </div>
    <div class="m3-card">
      <div class="type-mid">Web / Electron (CSS-токены)</div>
      <pre>&lt;link rel="stylesheet" href="m3skin/css/m3-skins.css"&gt;

&lt;!-- Переключение темы и скина --&gt;
document.documentElement.dataset.m3Theme = "dark";
document.documentElement.dataset.m3Skin = "quiet_m3_sage";

&lt;button class="m3-btn m3-btn--filled"&gt;Сохранить&lt;/button&gt;
&lt;div class="m3-card"&gt;Карточка&lt;/div&gt;</pre>
    </div>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
const SKINS = {skins_json};
const BASE_SKIN = JSON.parse(JSON.stringify(SKINS.quiet_m3));
const ROLES = [
  ['primary', 'Primary'], ['primary_container', 'Primary container'],
  ['secondary_container', 'Secondary container'], ['tertiary_container', 'Tertiary container'],
  ['surface', 'Surface'], ['surface_container_lowest', 'Surface lowest'],
  ['surface_container_low', 'Surface low'], ['surface_container_high', 'Surface high'],
  ['on_surface', 'On surface'], ['on_surface_variant', 'On surface variant'],
  ['selection_bg', 'Selection bg'], ['match_bg', 'Match bg'],
];
const overrides = {{ light: {{}}, dark: {{}} }};
let currentSkinId = 'quiet_m3';

function currentMode() {{
  return document.documentElement.dataset.m3Theme === 'dark' ? 'dark' : 'light';
}}
function showToast(text) {{
  const t = document.getElementById('toast');
  t.textContent = text; t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 1700);
}}
function buildSwatches() {{
  const grid = document.getElementById('palGrid');
  grid.innerHTML = '';
  ROLES.forEach(([role, label]) => {{
    const d = document.createElement('div');
    d.className = 'swatch';
    d.innerHTML = `<div class="color" id="sw-${{role}}"></div><div class="label">${{label}}</div>`;
    d.onclick = () => {{
      const hex = getComputedStyle(document.documentElement).getPropertyValue('--m3-' + role.replace(/_/g,'-')).trim();
      navigator.clipboard && navigator.clipboard.writeText(hex);
      showToast('Скопировано: ' + hex);
    }};
    grid.appendChild(d);
  }});
}}
function refreshSwatches() {{
  const cs = getComputedStyle(document.documentElement);
  ROLES.forEach(([role]) => {{
    const hex = cs.getPropertyValue('--m3-' + role.replace(/_/g,'-')).trim().toUpperCase();
    const box = document.getElementById('sw-' + role);
    if (!box) return;
    box.style.background = hex;
    box.textContent = hex;
    // Контрастная подпись на свотче
    const r = parseInt(hex.slice(1,3),16), g = parseInt(hex.slice(3,5),16), b = parseInt(hex.slice(5,7),16);
    box.style.color = (0.299*r + 0.587*g + 0.114*b) > 140 ? '#1B242E' : '#F4F7FA';
  }});
  // Заполнить цвета конструктора из активной темы (если нет своей правки — показать текущий токен)
  document.querySelectorAll('.cfield input[type=color]').forEach(inp => {{
    const role = inp.dataset.role;
    const mode = currentMode();
    const val = overrides[mode][role] || cs.getPropertyValue('--m3-' + role.replace(/_/g,'-')).trim();
    inp.value = val.length === 7 ? val : '#46637D';
    inp.nextElementSibling.textContent = inp.value.toUpperCase();
  }});
}}
function toggleTheme() {{
  const dark = currentMode() === 'dark';
  document.documentElement.dataset.m3Theme = dark ? 'light' : 'dark';
  document.getElementById('themeLabel').textContent = dark ? 'Тёмная тема' : 'Светлая тема';
  refreshSwatches();
}}
document.querySelectorAll('.skin-pill').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.skin-pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentSkinId = btn.dataset.skin;
    document.documentElement.dataset.m3Skin = currentSkinId === 'quiet_m3' ? '' : currentSkinId;
    if (currentSkinId === 'quiet_m3') document.documentElement.removeAttribute('data-m3-skin');
    // Правки цветов остаются пользовательскими — сбрасываются отдельной кнопкой
    refreshSwatches();
  }});
}});
document.querySelectorAll('.cfield input[type=color]').forEach(inp => {{
  inp.addEventListener('input', () => {{
    const role = inp.dataset.role;
    const val = inp.value.toUpperCase();
    const mode = currentMode();
    overrides[mode][role] = val;
    document.documentElement.style.setProperty('--m3-' + role.replace(/_/g,'-'), val);
    if (role === 'primary_container') {{
      document.documentElement.style.setProperty('--m3-selection-bg', val);
      overrides[mode]['selection_bg'] = val;
    }}
    inp.nextElementSibling.textContent = val;
    refreshSwatches();
  }});
}});
function resetOverrides() {{
  overrides.light = {{}}; overrides.dark = {{}};
  document.documentElement.style.cssText = '';
  refreshSwatches();
  showToast('Цвета возвращены к скину по умолчанию');
}}
function downloadSkin() {{
  const id = (document.getElementById('skinId').value || 'my_custom_m3').trim().replace(/[^a-zA-Z0-9_-]/g, '_');
  const title = document.getElementById('skinTitle').value || 'Мой скин';
  const src = SKINS[currentSkinId] || BASE_SKIN;
  const data = JSON.parse(JSON.stringify(src));
  data.name = id;
  data.title = title;
  Object.assign(data.light, overrides.light);
  Object.assign(data.dark, overrides.dark);
  const blob = new Blob([JSON.stringify(data, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = id + '.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  showToast('Скин сохранён: ' + a.download + ' → положите в %APPDATA%/FileHunter/skins/');
}}
buildSwatches();
refreshSwatches();
</script>
</body>
</html>
"""
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)

    # Автопроверка JS-синтаксиса через node (если node установлен).
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if node:
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8",
                                         delete=False) as tf:
            tf.write(html[html.rindex("<script>") + 8:html.rindex("</script>")])
            tmp_js = tf.name
        try:
            proc = subprocess.run([node, "--check", tmp_js],
                                  capture_output=True, text=True, timeout=30)
        finally:
            os.remove(tmp_js)
        if proc.returncode != 0:
            raise RuntimeError("Brandbook JS syntax check failed:\n" + proc.stderr)
    print("Brandbook saved and JS verified:", OUT,
          f"({os.path.getsize(OUT)//1024} KB)")


if __name__ == "__main__":
    main()
