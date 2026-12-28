# -*- coding: utf-8 -*-
"""Экспортирует JSON-скины m3skin в CSS-переменные для Web / Electron / Qt Web.

Результат: ``m3skin/css/m3-skins.css`` — :root (светлая тема), блоки
[data-m3-skin="..."] для выбора палитры и [data-m3-theme="dark"] внутри каждой.
Плюс базовые классы компонентов Material 3 в этом же файле, чтобы скин можно было
подключить одной строкой ``<link rel="stylesheet" href="m3-skins.css">``.
"""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "m3skin", "css")
OUT_FILE = os.path.join(OUT_DIR, "m3-skins.css")


def _css_color_name(key: str) -> str:
    return "--m3-" + key.replace("_", "-")


def _block(colors: dict, prefix: str = "  ") -> str:
    lines = []
    for k, v in colors.items():
        lines.append(f"{prefix}{_css_color_name(k)}: {v};")
    return "\n".join(lines)


def export() -> str:
    import json
    skins_dir = os.path.join(ROOT, "m3skin", "skins")
    skins = []
    for fn in sorted(os.listdir(skins_dir)):
        if fn.lower().endswith(".json"):
            with open(os.path.join(skins_dir, fn), encoding="utf-8") as fh:
                skins.append(json.load(fh))

    default = next((s for s in skins if s["name"] == "quiet_m3"), skins[0])
    others = [s for s in skins if s is not default]

    parts = [
        "/* m3skin — Quiet Material You design tokens (CSS export). Auto-generated. */",
        ":root {",
        "  color-scheme: light;",
        _block(default["light"]),
        "  --m3-font-family: 'Roboto', 'Segoe UI', system-ui, sans-serif;",
        "  --m3-radius-xs: 4px;",
        "  --m3-radius-sm: 8px;",
        "  --m3-radius-md: 12px;",
        "  --m3-radius-card: 16px;",
        "  --m3-radius-xl: 28px;",
        "  --m3-radius-full: 999px;",
        "  --m3-state-hover: 0.08;",
        "}",
        '[data-m3-theme="dark"] {',
        "  color-scheme: dark;",
        _block(default["dark"]),
        "}",
    ]

    for s in others:
        name = s["name"]
        parts.append(f'[data-m3-skin="{name}"] {{')
        parts.append(_block(s["light"]))
        parts.append("}")
        parts.append(f'[data-m3-skin="{name}"][data-m3-theme="dark"], '
                     f'[data-m3-theme="dark"] [data-m3-skin="{name}"] {{')
        parts.append(_block(s["dark"]))
        parts.append("}")

    parts.append("""
/* Базовые Material 3 компоненты на токенах */
.m3-surface {
  background: var(--m3-surface);
  color: var(--m3-on-surface);
  font-family: var(--m3-font-family);
}
.m3-card {
  background: var(--m3-surface-container-lowest);
  color: var(--m3-on-surface);
  border: 1px solid var(--m3-outline-variant);
  border-radius: var(--m3-radius-card);
  padding: 20px;
}
.m3-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  height: 40px; padding: 0 24px; border-radius: var(--m3-radius-full);
  border: none; font-family: var(--m3-font-family); font-size: 14px; font-weight: 500;
  cursor: pointer; transition: filter 120ms ease, background-color 120ms ease;
}
.m3-btn:hover { filter: brightness(0.96); }
.m3-btn:disabled { opacity: 0.45; cursor: default; }
.m3-btn--filled { background: var(--m3-primary); color: var(--m3-on-primary); }
.m3-btn--tonal { background: var(--m3-secondary-container); color: var(--m3-on-secondary-container); }
.m3-btn--outlined { background: transparent; color: var(--m3-primary); border: 1px solid var(--m3-outline); }
.m3-btn--text { background: transparent; color: var(--m3-primary); padding: 0 12px; }
.m3-badge {
  display: inline-flex; align-items: center; height: 26px; padding: 0 12px;
  border-radius: var(--m3-radius-full); font-size: 12px; font-weight: 500;
  background: var(--m3-primary-container); color: var(--m3-on-primary-container);
}
.m3-input {
  height: 40px; padding: 0 14px; border-radius: var(--m3-radius-sm);
  border: 1px solid var(--m3-outline-variant);
  background: var(--m3-surface-container-lowest); color: var(--m3-on-surface);
  font-family: var(--m3-font-family); font-size: 14px;
}
.m3-input:focus { outline: 2px solid var(--m3-primary); outline-offset: -1px; border-color: var(--m3-primary); }
""")
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n\n".join(p for p in parts if p.strip()))
        fh.write("\n")
    return OUT_FILE


if __name__ == "__main__":
    print("CSS tokens exported:", export())
