# -*- coding: utf-8 -*-
"""Минимальный пример переноса фирменного стиля m3skin в новое приложение.

Запуск обычный:
    python examples/m3skin_minimal.py

Проверка без удержания окна (для автотестов):
    python examples/m3skin_minimal.py --smoke
"""
from __future__ import annotations

import os
import sys

# Позволяем запускать пример напрямую из папки examples/ рабочей копии.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path and os.path.isdir(os.path.join(_ROOT, "m3skin")):
    sys.path.insert(0, _ROOT)

import tkinter as tk
from tkinter import ttk

import m3skin


def build_app(skin_dir: str | None = None, mode: str = "light") -> tk.Tk:
    m3skin.ensure_fonts()
    root = tk.Tk()
    root.title("Новый проект · Тихий Material You")
    root.geometry("780x520+120+80")

    skins = m3skin.list_skins(user_dir=skin_dir)
    state = {"skin_id": skins[0].id if skins else "quiet_m3"}
    tokens = m3skin.load_skin_by_id(state["skin_id"], user_dir=skin_dir)
    theme = m3skin.apply_theme(root, tokens, mode=mode)
    m3skin.apply_window_icon(root, mode=theme.mode)

    header = ttk.Frame(root)
    header.pack(fill="x", padx=20, pady=(16, 8))
    logo_lbl = tk.Label(header, image=m3skin.logo_image(38, theme.mode),
                        bg=theme.c("surface"), bd=0, highlightthickness=0)
    logo_lbl.pack(side="left", padx=(0, 12))

    title_col = ttk.Frame(header)
    title_col.pack(side="left", fill="x", expand=True)
    ttk.Label(title_col, text="Новый проект", style="Headline.TLabel").pack(anchor="w")
    ttk.Label(title_col, text="Подключён переносимый фирменный стиль m3skin",
              style="Muted.TLabel").pack(anchor="w")

    def refresh_static_colors(*_args) -> None:
        m3skin.apply_window_icon(root, mode=theme.mode)
        logo_lbl.configure(image=m3skin.logo_image(38, theme.mode),
                           bg=theme.c("surface"))
        btn_theme.configure(
            text="Светлая тема" if theme.mode == "dark" else "Тёмная тема",
            icon="light_mode" if theme.mode == "dark" else "dark_mode",
        )

    def toggle_theme() -> None:
        theme.toggle_mode()
        m3skin.polish_children(root)
        refresh_static_colors()

    def on_skin(_event=None) -> None:
        chosen = combo.get()
        for s in skins:
            if s.title == chosen:
                new_tokens = m3skin.load_skin_by_id(s.id, user_dir=skin_dir)
                theme.tokens = new_tokens
                theme.set_mode(theme.mode)
                m3skin.polish_children(root)
                refresh_static_colors()
                break

    ttk.Label(header, text="Стиль", style="Muted.TLabel").pack(side="left", padx=(8, 4))
    combo = ttk.Combobox(header, state="readonly", width=16,
                         values=[s.title for s in skins])
    combo.set(skins[0].title if skins else "Серо-голубой")
    combo.bind("<<ComboboxSelected>>", on_skin)
    combo.pack(side="left", padx=(0, 8))

    btn_theme = m3skin.M3Button(header, text="Тёмная тема", icon="dark_mode",
                                variant="tonal", command=toggle_theme)
    btn_theme.pack(side="left")

    card = m3skin.M3Card(root, title="Карточка проекта", icon="folder",
                         subtitle="Обычные ttk-виджеты выглядят в едином стиле")
    card.pack(fill="both", expand=True, padx=20, pady=8)

    row = ttk.Frame(card.body)
    row.pack(fill="x", pady=(0, 12))
    ttk.Label(row, text="Папка:").pack(side="left")
    entry = ttk.Entry(row)
    entry.insert(0, "C:\\Пример\\Мои файлы")
    entry.pack(side="left", fill="x", expand=True, padx=8)

    m3skin.M3Button(row, text="Найти", variant="filled", icon="search").pack(side="left")
    m3skin.M3Button(row, text="Обзор…", variant="outlined").pack(side="left", padx=6)

    opts = ttk.Frame(card.body)
    opts.pack(fill="x", pady=(0, 8))
    ttk.Checkbutton(opts, text="Включая подпапки").pack(side="left")
    ttk.Radiobutton(opts, text="Быстро", value="fast").pack(side="left", padx=(16, 4))
    ttk.Radiobutton(opts, text="Точно", value="exact").pack(side="left")

    cols = ("name", "size")
    tree = ttk.Treeview(card.body, columns=cols, show="headings", height=5)
    tree.heading("name", text="Файл")
    tree.heading("size", text="Размер")
    tree.column("name", width=360)
    tree.column("size", width=120, anchor="e")
    for i, (n, s) in enumerate([("Отчёт 2026.pdf", "1,2 МБ"), ("Фото.jpg", "4,8 МБ"),
                                ("Музыка.mp3", "8,1 МБ")]):
        tree.insert("", "end", values=(n, s), tags=("odd",) if i % 2 else ())
    tree.tag_configure("odd", background=theme.c("row_alt"), foreground=theme.c("on_surface"))
    tree.pack(fill="both", expand=True)

    status = ttk.Frame(root)
    status.pack(fill="x", padx=20, pady=(4, 14))
    ttk.Label(status, text="Готово · m3skin работает отдельно от FileHunter",
              style="Status.TLabel").pack(side="left")
    m3skin.M3Badge(status, text="Material 3", tone="primary").pack(side="right")

    refresh_static_colors()
    return root


def main() -> int:
    smoke = "--smoke" in sys.argv
    root = build_app()
    if smoke:
        theme = root._m3_theme
        theme.set_mode("dark")
        assert theme.mode == "dark"
        theme.set_mode("light")
        root.update_idletasks()
        root.destroy()
        print("MINIMAL EXAMPLE OK")
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
