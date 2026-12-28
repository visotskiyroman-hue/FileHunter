"""Автотесты виджетов ``m3skin`` и совместимости их API.

Запуск:
    python tools/test_widgets.py

Все окна создаются и закрываются в ``setUp``/``tearDown``/``finally``, ожидания
выполняются только через ``after`` с ограниченным временем (без зависаний).
Временные файлы — строго через ``tempfile.TemporaryDirectory``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from tkinter import ttk

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import m3skin.ttk_theme as ttk_theme
import m3skin.widgets as widgets
from m3skin.ttk_theme import (
    M3Theme, apply_theme, blend, hex_to_rgb, hover_color, polish_children, rgb_to_hex,
)
from m3skin.widgets import M3Badge, M3Button, M3Card

try:
    from m3skin.tokens import load_default_skin
except Exception:
    load_default_skin = None


class StubSkinTokens:
    """Минимальный stub SkinTokens по контракту (для проверки независимости от реализации)."""

    def __init__(self):
        self.light = {
            "primary": "#465F78", "on_primary": "#FFFFFF",
            "secondary_container": "#DCE6F1", "on_secondary_container": "#102C40",
            "surface": "#F2F5F8", "surface_container_low": "#EBF0F5",
            "surface_container_lowest": "#FCFDFE", "surface_container": "#E5ECF2",
            "surface_container_high": "#E5ECF2", "surface_container_highest": "#DCE4EC",
            "on_surface": "#1B242E", "on_surface_variant": "#435363",
            "outline": "#6E7A88", "outline_variant": "#C8D3DE",
            "error": "#B3261E", "on_error": "#FFFFFF",
            "error_container": "#F9DEDC", "on_error_container": "#410E0B",
            "selection_bg": "#D8E5F2", "selection_fg": "#102C40",
        }
        self.dark = {
            "primary": "#ABC8E3", "on_primary": "#123044",
            "secondary_container": "#2E3F50", "on_secondary_container": "#D8E6F3",
            "surface": "#111922", "surface_container_low": "#17212B",
            "surface_container_lowest": "#0D141B", "surface_container": "#1D2934",
            "surface_container_high": "#23313E", "surface_container_highest": "#2A3947",
            "on_surface": "#E2E8F0", "on_surface_variant": "#B4C2D1",
            "outline": "#8C99A8", "outline_variant": "#33414F",
            "error": "#FFB4AB", "on_error": "#690005",
            "error_container": "#93000A", "on_error_container": "#FFDAD6",
            "selection_bg": "#2E4B63", "selection_fg": "#D8E6F3",
        }
        # Дополняем недостающие роли из реальных токенов, если они есть, либо минимально
        base = load_default_skin() if load_default_skin else None
        if base is not None:
            for m in ("light", "dark"):
                full = base.colors(m)
                target = self.light if m == "light" else self.dark
                for k, v in full.items():
                    target.setdefault(k, v)
            self.type_scale = dict(base.type_scale)
            self.spacing = dict(base.spacing)
            self.radii = dict(base.radii)
        else:
            self.type_scale = {"body_medium": (10, "regular"), "label_large": (10, "medium")}
            self.spacing = {"md": 12, "lg": 16}
            self.radii = {"lg": 16, "full": 999}

    def colors(self, mode: str = "light") -> dict[str, str]:
        return dict(self.dark if mode == "dark" else self.light)


def get_tokens():
    return load_default_skin() if load_default_skin is not None else StubSkinTokens()


class M3WidgetTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("1000x720+30+30")
        self.root.title("m3skin tests")
        self.tokens = get_tokens()
        self.theme = apply_theme(self.root, self.tokens, "light")

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def pump(self, ms: int = 80) -> None:
        self.root.after(ms, self.root.quit)
        self.root.mainloop()

    def assert_lookup(self, style_name: str, option: str, expected: str) -> None:
        got = self.theme.style.lookup(style_name, option)
        self.assertEqual(str(got).upper(), str(expected).upper(),
                         f"style {style_name} option {option}: expected {expected}, got {got}")

    # ------------------------------------------------------------------
    def test_color_helpers(self):
        self.assertEqual(hex_to_rgb("#465F78"), (0x46, 0x5F, 0x78))
        self.assertEqual(hex_to_rgb("abc"), (0xAA, 0xBB, 0xCC))
        self.assertEqual(rgb_to_hex((255, 0, 128)), "#FF0080")
        self.assertEqual(rgb_to_hex((-5, 300, 128)), "#00FF80")
        self.assertEqual(blend("#000000", "#FFFFFF", 0), "#000000")
        self.assertEqual(blend("#000000", "#FFFFFF", 1), "#FFFFFF")
        self.assertEqual(blend("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(hover_color("#465F78", "#FFFFFF", 0.1), blend("#465F78", "#FFFFFF", 0.1))

    def test_stub_tokens_supported(self):
        stub = StubSkinTokens()
        th = M3Theme(self.root, stub, mode="dark")
        self.assertEqual(th.mode, "dark")
        self.assertEqual(th.c("surface"), stub.dark["surface"])
        b = M3Button(self.root, text="Stub", theme=th)
        b.pack()
        self.pump()
        th.set_mode("light")
        self.pump()
        self.assertEqual(b.cget("state"), "normal")
        b.destroy()

    def test_ttk_styles_applied(self):
        self.assertEqual(self.theme.style.theme_use(), "clam")
        light = self.tokens.colors("light")
        checks = [
            ("TFrame", "background", light["surface"]),
            ("Card.TFrame", "background", light["surface_container_lowest"]),
            ("SurfaceLow.TFrame", "background", light["surface_container_low"]),
            ("SurfaceContainer.TFrame", "background", light["surface_container"]),
            ("TLabel", "background", light["surface"]),
            ("TLabel", "foreground", light["on_surface"]),
            ("Card.TLabel", "background", light["surface_container_lowest"]),
            ("CardMuted.TLabel", "foreground", light["on_surface_variant"]),
            ("CardTitleLabel.TLabel", "background", light["surface_container_lowest"]),
            ("Primary.TButton", "background", light["primary"]),
            ("Primary.TButton", "foreground", light["on_primary"]),
            ("Tonal.TButton", "background", light["secondary_container"]),
            ("Text.TButton", "foreground", light["primary"]),
            ("CardOutlined.TButton", "background", light["surface_container_lowest"]),
            ("CardText.TButton", "foreground", light["primary"]),
            ("TEntry", "fieldbackground", light["surface_container_lowest"]),
            ("TCombobox", "fieldbackground", light["surface_container_lowest"]),
            ("TCheckbutton", "background", light["surface"]),
            ("Card.TCheckbutton", "background", light["surface_container_lowest"]),
            ("TRadiobutton", "background", light["surface"]),
            ("Card.TRadiobutton", "background", light["surface_container_lowest"]),
            ("TLabelframe", "background", light["surface_container_lowest"]),
            ("Card.TLabelframe", "background", light["surface_container_lowest"]),
            ("TNotebook", "background", light["surface"]),
            ("Treeview", "fieldbackground", light["surface_container_lowest"]),
            ("Treeview.Heading", "background", light["surface_container_low"]),
            ("TSeparator", "background", light["outline_variant"]),
        ]
        for st, opt, exp in checks:
            self.assert_lookup(st, opt, exp)

        # Кастомные индикаторы должны быть image-элементами в layout
        lay_str = str(self.theme.style.layout("TCheckbutton"))
        self.assertIn("M3Checkbox", lay_str)
        # Защита от GC: список изображений заполнен
        self.assertTrue(len(self.theme._images) > 0)

    def test_m3button_api_and_mouse(self):
        calls = []

        def cmd():
            calls.append(1)
            return "done"

        b = M3Button(self.root, text="Очистить", width=9, command=cmd, variant="outlined", icon="search")
        b.pack(padx=20, pady=20)
        self.pump(100)
        self.assertIsNone(b.cget("command") if not callable(b.cget("command")) else None)
        # width хранится и возвращается в символах (как ttk), пиксельная ширина шире 60px
        self.assertEqual(int(b.cget("width")), 9)
        self.assertGreater(b.winfo_width(), 60)
        self.assertEqual(b.cget("text"), "Очистить")
        self.assertEqual(b.cget("variant"), "outlined")
        self.assertEqual(b.cget("state"), "normal")

        self.assertEqual(b.invoke(), "done")
        self.assertEqual(len(calls), 1)

        b.config(text="Обновлено", state="disabled", style="Primary.TButton", bg="#ff0000", fg="#00ff00")
        self.assertEqual(b.cget("text"), "Обновлено")
        self.assertEqual(b.cget("state"), "disabled")
        self.assertEqual(b.cget("variant"), "filled")  # мягкий маппинг style
        self.assertIsNone(b.invoke())
        self.assertEqual(len(calls), 1)

        b.configure(state="normal", variant="tonal")
        self.assertEqual(b.cget("state"), "normal")

        # Симуляция клика мышью: press + release внутри вызывает command один раз
        b.event_generate("<Enter>", x=20, y=15)
        b.event_generate("<ButtonPress-1>", x=20, y=15)
        b.event_generate("<ButtonRelease-1>", x=20, y=15)
        self.pump(40)
        self.assertEqual(len(calls), 2)

        # Press внутри, увод мыши наружу и release — не вызывает command
        b.event_generate("<ButtonPress-1>", x=20, y=15)
        b.event_generate("<Leave>", x=-5, y=-5)
        b.event_generate("<ButtonRelease-1>", x=-5, y=-5)
        self.pump(40)
        self.assertEqual(len(calls), 2)
        b.destroy()
        self.pump(20)

    def test_m3card_auto_and_fixed_height(self):
        card = M3Card(self.root, title="Авто", subtitle="Высота подстраивается", icon="folder")
        card.pack(fill="x", padx=20, pady=10)
        self.assertIsNotNone(card.header)
        self.assertIsNotNone(card.body)
        ttk.Label(card.body, text="Первая строка", style="Card.TLabel").pack(anchor="w")
        self.pump(120)
        h1 = card.winfo_height()
        self.assertGreater(h1, 50)

        ttk.Label(card.body, text="Вторая строка\nи ещё одна\nи четвёртая", style="Card.TLabel").pack(anchor="w")
        self.pump(150)
        h2 = card.winfo_height()
        self.assertGreater(h2, h1 + 20, f"auto-height did not grow: {h1} -> {h2}")

        # Без заголовка
        plain = M3Card(self.root)
        self.assertIsNone(plain.header)
        plain.pack(fill="x", padx=20, pady=4)
        self.pump(80)
        self.assertGreater(plain.winfo_height(), 40)

        # Фиксированная высота не перезаписывается контентом
        fixed = M3Card(self.root, title="Фикс", height=240)
        fixed.pack(fill="x", padx=20, pady=4)
        for _ in range(5):
            ttk.Label(fixed.body, text="строка").pack(anchor="w")
        self.pump(150)
        self.assertEqual(fixed.winfo_height(), 240)

        # configure/cget кастомных опций
        fixed.configure(title="Новый заголовок", bordered=False)
        self.assertEqual(fixed.cget("title"), "Новый заголовок")
        self.assertFalse(fixed.cget("bordered"))

    def test_theme_mode_switch_updates_all(self):
        card = M3Card(self.root, title="Тема")
        card.pack(fill="x", padx=16, pady=10)
        btn = M3Button(card.body, text="Найти", variant="filled")
        btn.pack(side="left", padx=4)
        badge = M3Badge(card.body, text="10")
        badge.pack(side="left", padx=4)

        custom_events = []
        listener = lambda th: custom_events.append(th.mode)
        self.theme.add_listener(listener)
        self.pump(100)

        light_fill = self.theme.c("surface_container_lowest")
        self.assert_lookup("TLabel", "background", self.tokens.colors("light")["surface"])

        self.theme.set_mode("dark")
        self.pump(120)
        dark = self.tokens.colors("dark")
        self.assertEqual(self.theme.mode, "dark")
        self.assert_lookup("TLabel", "background", dark["surface"])
        self.assert_lookup("Card.TLabel", "background", dark["surface_container_lowest"])
        self.assert_lookup("Card.TFrame", "background", dark["surface_container_lowest"])
        self.assert_lookup("Primary.TButton", "background", dark["primary"])
        self.assert_lookup("Primary.TButton", "foreground", dark["on_primary"])
        # Внутренняя палитра кнопки и карточки обновилась (цвет заливки pill и карточки изменился)
        self.assertIsNotNone(card._bg_sig)
        self.assertEqual(card._bg_sig[3], dark["surface_container_lowest"])
        self.assertEqual(btn._palette(widgets._resolve_parent_bg(btn, self.theme))[0], dark["primary"])
        self.assertNotEqual(btn._palette(widgets._resolve_parent_bg(btn, self.theme))[0], light_fill)
        self.assertIn("dark", custom_events)

        m = self.theme.toggle_mode()
        self.assertEqual(m, "light")
        self.pump(60)
        self.assertEqual(self.theme.mode, "light")

        self.theme.remove_listener(listener)
        self.theme.set_mode("dark")
        self.assertEqual(custom_events.count("dark"), 1)

    def test_polish_children_and_menus_text(self):
        card = M3Card(self.root, title="Карточка")
        card.pack(fill="x", padx=12, pady=8)
        card_in_frame = ttk.Frame(card.body)
        card_in_frame.pack(fill="x")
        lbl_default = ttk.Label(card_in_frame, text="Обычный label")
        cb = ttk.Checkbutton(card_in_frame, text="Чек")
        rb = ttk.Radiobutton(card_in_frame, text="Радио")
        muted = ttk.Label(card_in_frame, text="Приглушённый", style="Muted.TLabel")
        for w in (lbl_default, cb, rb, muted):
            w.pack(anchor="w")

        lf = ttk.LabelFrame(self.root, text="Группа")
        lf.pack(fill="x", padx=12, pady=8)
        lf_frame = ttk.Frame(lf)
        lf_frame.pack(fill="x")
        lf_lbl = ttk.Label(lf_frame, text="Внутри группы")
        lf_cb = ttk.Checkbutton(lf_frame, text="Чек в группе")
        lf_lbl.pack(side="left")
        lf_cb.pack(side="left")

        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Открыть")
        text = tk.Text(lf, height=2)

        polish_children(self.root, in_card=False)
        polish_children(card, in_card=True)
        self.pump(80)

        lowest = self.tokens.colors("light")["surface_container_lowest"]
        self.assertEqual(str(lbl_default.cget("style")), "Card.TLabel")
        self.assertEqual(str(cb.cget("style")), "Card.TCheckbutton")
        self.assertEqual(str(rb.cget("style")), "Card.TRadiobutton")
        self.assertEqual(str(muted.cget("style")), "CardMuted.TLabel")
        self.assertEqual(str(card_in_frame.cget("style")), "Card.TFrame")
        self.assertEqual(str(lf.cget("style")), "Card.TLabelframe")
        self.assertEqual(str(lf_lbl.cget("style")), "Card.TLabel")
        self.assertEqual(str(lf_cb.cget("style")), "Card.TCheckbutton")

        s = self.theme.style
        self.assertEqual(str(s.lookup("Card.TLabel", "background")).upper(), lowest.upper())
        self.assertEqual(str(s.lookup("Card.TCheckbutton", "background")).upper(), lowest.upper())
        self.assertEqual(str(s.lookup("Card.TRadiobutton", "background")).upper(), lowest.upper())

        self.theme.style_menu(menu)
        self.assertEqual(str(menu.cget("activebackground")).upper(),
                         self.tokens.colors("light")["selection_bg"].upper())
        self.theme.style_text(text)
        self.assertEqual(str(text.cget("insertbackground")).upper(),
                         self.tokens.colors("light")["primary"].upper())
        menu.destroy()
        card.destroy()

    def test_treeview_tags_notebook_progress(self):
        tv = ttk.Treeview(self.root, columns=("a",), show="headings")
        tv.heading("a", text="Колонка")
        light = self.tokens.colors("light")
        tv.tag_configure("match", background=light["match_bg"], foreground=light["match_fg"])
        tv.tag_configure("odd", background=light["row_alt"])
        for i in range(5):
            tv.insert("", "end", values=(f"item {i}",), tags=("odd",) if i % 2 else ())
        tv.selection_set(tv.get_children()[2])
        tv.pack(fill="x")
        self.assertTrue(tv.selection())

        nb = ttk.Notebook(self.root)
        nb.pack(fill="x")
        p1 = ttk.Frame(nb, style="TFrame")
        nb.add(p1, text="Вкладка 1")
        nb.add(ttk.Frame(nb, style="TFrame"), text="Вкладка 2")
        nb.select(0)

        pb = ttk.Progressbar(self.root, mode="determinate")
        pb["value"] = 42
        self.pump(60)
        # Переключение темы при живом Treeview и tag_configure
        self.theme.set_mode("dark")
        dark = self.tokens.colors("dark")
        tv.tag_configure("match", background=dark["match_bg"], foreground=dark["match_fg"])
        tv.tag_configure("odd", background=dark["row_alt"])
        self.pump(60)
        # map selected не должен содержать пустого спецификатора (защита тегов)
        mapped_bg = self.theme.style.map("Treeview", "background")
        self.assertEqual(len(mapped_bg), 1)
        self.assertEqual(mapped_bg[0][0], "selected")

    def test_destroy_cleanup_no_errors(self):
        b = M3Button(self.root, text="Temp")
        c = M3Card(self.root, title="Temp")
        b.pack()
        c.pack()
        self.pump(60)
        b.destroy()
        c.destroy()
        self.pump(40)
        # Смена темы после уничтожения виджетов не вызывает ошибок Tcl
        self.theme.set_mode("dark")
        self.theme.set_mode("light")
        self.pump(60)

    def test_no_pillow_fallback(self):
        old_w, old_t = widgets._HAS_PIL, ttk_theme._HAS_PIL
        try:
            widgets._HAS_PIL = False
            ttk_theme._HAS_PIL = False
            b = M3Button(self.root, text="Без Pillow")
            card = M3Card(self.root, title="Карточка без Pillow")
            b.pack()
            card.pack()
            self.pump(80)
            self.assertIsNotNone(b._bg_item)
            self.assertIsNotNone(card._bg_item)
        finally:
            widgets._HAS_PIL = old_w
            ttk_theme._HAS_PIL = old_t

    def test_showcase_cli_headless(self):
        with tempfile.TemporaryDirectory(prefix="m3skin_shots_") as tmp:
            proc = subprocess.run(
                [sys.executable, os.path.join(REPO_ROOT, "tools", "skin_showcase.py"),
                 "--headless-shot", "--screenshot-dir", tmp],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(proc.returncode, 0, msg=f"{proc.stdout}\n{proc.stderr}")
            for name in ("showcase_light.png", "showcase_dark.png"):
                p = os.path.join(tmp, name)
                self.assertTrue(os.path.isfile(p), f"missing screenshot {p}")
                self.assertGreater(os.path.getsize(p), 20_000, f"suspiciously small PNG: {p}")


if __name__ == "__main__":
    # Защита от случайного зависания основного потока в CI/песочнице: явный выход.
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(M3WidgetTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
