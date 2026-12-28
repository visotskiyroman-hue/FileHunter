# -*- coding: utf-8 -*-
"""m3skin — переносимый движок фирменного стиля «Тихий Material You» (Material 3).

Предназначен для Windows-приложений на Python/Tkinter и работает на стандартном
Tkinter/ttk + Pillow (без CustomTkinter и внешних тем). Включает:
- дизайн-токены Material 3 и JSON-скины (светлая и тёмная палитры);
- шрифты Roboto (кириллица, приватная регистрация в процессе без прав админа);
- векторные иконки Google Material Symbols Rounded и фирменный знак/иконку;
- компоненты ``M3Card``, ``M3Button``, ``M3Badge`` и тему ``M3Theme`` для ttk.

Минимальный пример для нового проекта::

    import tkinter as tk
    from m3skin import load_default_skin, apply_theme, M3Card, M3Button

    root = tk.Tk()
    theme = apply_theme(root, load_default_skin(), mode="light")
    card = M3Card(root, title="Привет, Material You")
    card.pack(fill="x", padx=16, pady=16)
    M3Button(card.body, text="Действие", variant="filled",
             command=lambda: print("ok")).pack()
    root.mainloop()
"""
from __future__ import annotations

from .tokens import SkinTokens, load_default_skin, load_skin
from .skin_manager import (
    SkinInfo,
    list_skins,
    load_skin_by_id,
    write_skin_template,
)
from .icons import IconProvider
from .brand import apply_window_icon, logo_image, set_window_icon_mode
from .ttk_theme import M3Theme, apply_theme, polish_children
from .widgets import M3Badge, M3Button, M3Card, style_menu, style_text_widget

__version__ = "1.0.0"

# Fonts are imported after package bootstrap to avoid any cycle on lazy paths.
from .fonts import ensure_fonts, font_family, font_spec  # noqa: E402

__all__ = [
    "__version__",
    "SkinTokens",
    "load_skin",
    "load_default_skin",
    "SkinInfo",
    "list_skins",
    "load_skin_by_id",
    "write_skin_template",
    "IconProvider",
    "ensure_fonts",
    "font_family",
    "font_spec",
    "apply_window_icon",
    "set_window_icon_mode",
    "logo_image",
    "M3Theme",
    "apply_theme",
    "polish_children",
    "M3Card",
    "M3Button",
    "M3Badge",
    "style_menu",
    "style_text_widget",
]
