"""Автономная витрина компонентов ``m3skin`` («Тихий Material You»).

Запуск (интерактивно):
    python tools/skin_showcase.py

Автоматические скриншоты светлой и тёмной темы без ожидания пользователя:
    python tools/skin_showcase.py --headless-shot --screenshot-dir design/previews

Сохраняет ``showcase_light.png`` и ``showcase_dark.png`` в указанный каталог
через ``PIL.ImageGrab``. В обычном режиме при переданном ``--screenshot-dir``
доступна кнопка «Сохранить скриншоты» (снимает обе темы и оставляет текущую).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import tkinter as tk
from tkinter import ttk

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from PIL import Image, ImageGrab, ImageTk

from m3skin.tokens import load_default_skin
from m3skin.ttk_theme import M3Theme, apply_theme, polish_children
from m3skin.widgets import M3Card, M3Button, M3Badge

PREVIEWS_DIR = os.path.join(REPO_ROOT, "design", "previews")


class ShowcaseApp:
    def __init__(self, root: tk.Tk, screenshot_dir: str | None = None, headless: bool = False):
        self.root = root
        self.tokens = load_default_skin()
        self.screenshot_dir = screenshot_dir or PREVIEWS_DIR
        self.headless = headless

        self.root.title("FileHunter · Тихий Material You")
        self.root.geometry("1380x1010+20+8")
        self.root.minsize(1100, 780)

        self.theme: M3Theme = apply_theme(root, self.tokens, "light")
        self._logo_img = None
        self._saved_light = os.path.join(self.screenshot_dir, "showcase_light.png")
        self._saved_dark = os.path.join(self.screenshot_dir, "showcase_dark.png")

        self._build_ui()
        polish_children(root)
        self._refresh_logo()

    # -- построение UI ------------------------------------------------------

    def _build_ui(self) -> None:
        root = self.root
        t = self.theme

        # Шапка
        header = ttk.Frame(root, style="TFrame")
        header.pack(fill="x", padx=24, pady=(18, 8))
        self._logo_lbl = ttk.Label(header, style="TLabel", text="")
        self._logo_lbl.pack(side="left", padx=(0, 12))

        title_col = ttk.Frame(header, style="TFrame")
        title_col.pack(side="left")
        ttk.Label(title_col, text="File Hunter · Material You", style="Headline.TLabel").pack(anchor="w")
        ttk.Label(
            title_col,
            text="Тихий Material You: мягкий серо-голубой фон, чистые карточки и спокойные состояния",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        self._badge = M3Badge(header, text="Палитра: Серо-голубой", tone="primary", theme=t)
        self._badge.pack(side="left", padx=24, pady=8)

        self._theme_btn = M3Button(
            header, text="Тёмная тема", icon="dark_mode", variant="tonal",
            command=self._toggle_theme_and_logo, theme=t,
        )
        self._theme_btn.pack(side="right", padx=(8, 0))
        if self.screenshot_dir and not self.headless:
            M3Button(header, text="Сохранить скриншоты", variant="outlined",
                     command=self.save_both_screenshots, theme=t).pack(side="right")

        # Компонентная сетка: 2 колонки карточек
        grid = ttk.Frame(root, style="TFrame")
        grid.pack(fill="both", expand=True, padx=24, pady=(4, 6))
        grid.columnconfigure(0, weight=1, uniform="col")
        grid.columnconfigure(1, weight=1, uniform="col")
        grid.rowconfigure(0, weight=0)
        grid.rowconfigure(1, weight=1)

        # Левая колонка — карточка кнопок
        card_btns = M3Card(grid, title="Кнопки Material 3",
                           subtitle="Пилюльные формы, иконки и состояния disabled",
                           icon="tune", theme=t)
        card_btns.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=(0, 12))

        r1 = ttk.Frame(card_btns.body, style="Card.TFrame")
        r1.pack(fill="x", pady=(0, 8))
        M3Button(r1, text="Найти", icon="search", variant="filled", command=lambda: None, theme=t).pack(side="left", padx=(0, 8))
        M3Button(r1, text="Обзор…", icon="folder_open", variant="tonal", theme=t).pack(side="left", padx=(0, 8))
        M3Button(r1, text="Фильтр", icon="filter_alt", variant="outlined", theme=t).pack(side="left", padx=(0, 8))
        M3Button(r1, text="Сбросить", variant="text", theme=t).pack(side="left")

        r2 = ttk.Frame(card_btns.body, style="Card.TFrame")
        r2.pack(fill="x", pady=(0, 10))
        M3Button(r2, text="Удалить", icon="trash" if "trash" in t.icons.names() else "delete",
                 variant="danger", theme=t).pack(side="left", padx=(0, 8))
        M3Button(r2, text="Недоступно", variant="filled", state="disabled", theme=t).pack(side="left", padx=(0, 8))
        M3Button(r2, text="Стоп", variant="tonal", state="disabled", theme=t).pack(side="left", padx=(0, 8))
        M3Button(r2, text="Компакт", variant="outlined", compact=True, theme=t).pack(side="left")

        r3 = ttk.Frame(card_btns.body, style="Card.TFrame")
        r3.pack(fill="x")
        for ic in ("search", "folder_open", "refresh", "dark_mode", "settings"):
            M3Button(r3, icon=ic, variant="tonal" if ic != "search" else "filled",
                     theme=t, compact=True).pack(side="left", padx=(0, 6))
        M3Badge(r3, text="Найдено: 128", tone="primary", theme=t).pack(side="left", padx=(10, 6), pady=6)
        M3Badge(r3, text="Дубликаты: 4", tone="secondary", theme=t).pack(side="left", pady=6)

        # Правая колонка — поля ввода, чекбоксы, радиокнопки
        card_inputs = M3Card(grid, title="Ввод и выбор",
                             subtitle="Чистые поля, индикаторы и выпадающий список",
                             icon="edit_note" if "edit_note" in t.icons.names() else "sort", theme=t)
        card_inputs.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(0, 12))

        e_row = ttk.Frame(card_inputs.body, style="Card.TFrame")
        e_row.pack(fill="x", pady=(0, 10))
        self._entry1 = ttk.Entry(e_row, style="Search.TEntry", font=t.font("body_medium"))
        self._entry1.insert(0, "Поиск файлов или папок…")
        self._entry1.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self._combo = ttk.Combobox(e_row, state="readonly", width=20, font=t.font("body_medium"))
        self._combo["values"] = ("Все файлы", "Изображения", "Документы", "Аудио")
        self._combo.current(0)
        self._combo.pack(side="left")

        cb_row = ttk.Frame(card_inputs.body, style="Card.TFrame")
        cb_row.pack(fill="x", pady=(0, 4))
        self._v_cb1 = tk.BooleanVar(value=True)
        self._v_cb2 = tk.BooleanVar(value=False)
        self._v_cb3 = tk.BooleanVar(value=True)
        ttk.Checkbutton(cb_row, text="Включая подпапки", variable=self._v_cb1).pack(side="left", padx=(0, 14))
        ttk.Checkbutton(cb_row, text="Только дубликаты", variable=self._v_cb2).pack(side="left", padx=(0, 14))
        cb_d = ttk.Checkbutton(cb_row, text="Отключён", variable=self._v_cb3)
        cb_d.state(["disabled"])
        cb_d.pack(side="left")

        rb_row = ttk.Frame(card_inputs.body, style="Card.TFrame")
        rb_row.pack(fill="x")
        self._v_rb = tk.StringVar(value="all")
        ttk.Radiobutton(rb_row, text="Все файлы", variable=self._v_rb, value="all").pack(side="left", padx=(0, 14))
        ttk.Radiobutton(rb_row, text="Выбранные", variable=self._v_rb, value="sel").pack(side="left", padx=(0, 14))
        rb_d = ttk.Radiobutton(rb_row, text="Недоступно", value="dis")
        rb_d.state(["disabled"])
        rb_d.pack(side="left")

        # Левая нижняя карточка: LabelFrame + обычные ttk-виджеты + polish_children
        card_lf = M3Card(grid, title="Привычные ttk-контейнеры",
                         subtitle="LabelFrame и ttk-виджеты с правильными фонами (polish_children)",
                         icon="description", theme=t)
        card_lf.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 10))

        lf = ttk.LabelFrame(card_lf.body, text="Фильтр результатов")
        lf.pack(fill="x", pady=(0, 10))
        lf_row = ttk.Frame(lf)
        lf_row.pack(fill="x", pady=(2, 6))
        ttk.Label(lf_row, text="Искать внутри текста:").pack(side="left", padx=(0, 8))
        ttk.Entry(lf_row, width=18).pack(side="left", fill="x", expand=True)
        ttk.Checkbutton(lf, text="Скрывать системные и скрытые файлы").pack(anchor="w", pady=2)
        ttk.Radiobutton(lf, text="Точное совпадение по имени").pack(anchor="w", pady=2)

        ttk.Label(card_lf.body, text="Стандартные ttk-кнопки (clam):", style="CardMuted.TLabel").pack(anchor="w", pady=(4, 6))
        ttk_row = ttk.Frame(card_lf.body, style="Card.TFrame")
        ttk_row.pack(fill="x", pady=(0, 12))
        ttk.Button(ttk_row, text="Primary", style="Primary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(ttk_row, text="Tonal", style="Tonal.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(ttk_row, text="Outlined", style="CardOutlined.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(ttk_row, text="Text", style="CardText.TButton").pack(side="left")

        prog_row = ttk.Frame(card_lf.body, style="Card.TFrame")
        prog_row.pack(fill="x")
        ttk.Label(prog_row, text="Индексация…", style="CardMuted.TLabel").pack(side="left", padx=(0, 12))
        pb = ttk.Progressbar(prog_row, length=220, mode="determinate")
        pb.pack(side="left", fill="x", expand=True)
        pb["value"] = 64

        # Правая нижняя карточка: вкладки + Treeview
        card_tv = M3Card(grid, title="Таблица и вкладки",
                         subtitle="Выделение строк, теги match_bg / row_alt и навигация",
                         icon="list", theme=t)
        card_tv.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(0, 10))

        nb = ttk.Notebook(card_tv.body)
        nb.pack(fill="both", expand=True)
        page1 = ttk.Frame(nb, style="Card.TFrame", padding=(2, 8))
        page2 = ttk.Frame(nb, style="Card.TFrame", padding=(2, 8))
        nb.add(page1, text="Результаты (8)")
        nb.add(page2, text="Дубликаты")
        nb.add(page3 := ttk.Frame(nb, style="Card.TFrame", padding=8), text="Избранное")
        ttk.Label(page2, text="Здесь отображаются группы дубликатов.", style="CardMuted.TLabel").pack(anchor="w")
        ttk.Label(page3, text="Избранные папки и сохранённые поиски.", style="CardMuted.TLabel").pack(anchor="w")

        cols = ("name", "size", "folder")
        tv = ttk.Treeview(page1, columns=cols, show="headings", height=7, selectmode="extended")
        tv.heading("name", text="Имя файла")
        tv.heading("size", text="Размер")
        tv.heading("folder", text="Папка")
        tv.column("name", width=210, anchor="w", stretch=True)
        tv.column("size", width=92, anchor="e", stretch=False)
        tv.column("folder", width=170, anchor="w", stretch=True)
        tv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(page1, orient="vertical", style="Vertical.TScrollbar", command=tv.yview)
        sb.pack(side="right", fill="y")
        tv.configure(yscrollcommand=sb.set)

        tv.tag_configure("odd", background=self.tokens.colors("light")["row_alt"])
        rows = [
            ("Отчёт_2026.pdf", "1.2 МБ", "Документы\\Работа"),
            ("Презентация.pptx", "8.4 МБ", "Документы\\Проекты"),
            ("Отпуск_море.jpg", "4.1 МБ", "Изображения\\Фото"),
            ("archive_backup.zip", "512 МБ", "Архивы"),
            ("notes.txt", "18 КБ", "Документы"),
            ("track_01.mp3", "9.3 МБ", "Музыка"),
            ("movie_intro.mp4", "128 МБ", "Видео"),
            ("config.py", "6 КБ", "Проекты\\src"),
        ]
        self._tv = tv
        for i, (name, size, folder) in enumerate(rows):
            tags = []
            if i == 2:
                tags.append("match")
            elif i % 2 == 1:
                tags.append("odd")
            tv.insert("", "end", values=(name, size, folder), tags=tuple(tags))
        self._tv_rows = rows
        tv.selection_set(tv.get_children()[1])
        self._apply_tree_tags()

        # Статус-бар внизу окна
        status = ttk.Frame(root, style="TFrame")
        status.pack(fill="x", padx=24, pady=(0, 12))
        ttk.Separator(status, orient="horizontal").pack(fill="x", pady=(0, 8))
        st_row = ttk.Frame(status, style="TFrame")
        st_row.pack(fill="x")
        ttk.Label(st_row, text="Готово · Найдено 128 файлов · 4 группы дубликатов",
                  style="Status.TLabel").pack(side="left")
        ttk.Label(st_row, text="FileHunter m3skin · Material You",
                  style="Status.TLabel").pack(side="right")

    def _apply_tree_tags(self) -> None:
        c = self.theme.colors
        self._tv.tag_configure("match", background=c["match_bg"], foreground=c["match_fg"])
        self._tv.tag_configure("odd", background=c["row_alt"], foreground=c["on_surface"])
        # На тёмной теме выделение строки настройки ttk map остаётся контрастным

    def _refresh_logo(self) -> None:
        suffix = "dark" if self.theme.mode == "dark" else "light"
        p = self._logo_path(suffix)
        self._logo_img = None
        if os.path.isfile(p):
            try:
                im = Image.open(p).convert("RGBA").resize((44, 44), Image.Resampling.LANCZOS)
                self._logo_img = ImageTk.PhotoImage(im)
                self._logo_lbl.configure(image=self._logo_img)
                return
            except Exception:
                pass
        self._logo_lbl.configure(text="")

    def _logo_path(self, suffix: str) -> str:
        import m3skin.tokens as tok_mod
        return os.path.join(os.path.dirname(os.path.abspath(tok_mod.__file__)),
                            "assets", f"logo_{suffix}_64.png")

    @staticmethod
    def tokens_path_base():
        import m3skin.tokens as tok_mod
        return os.path.dirname(os.path.abspath(tok_mod.__file__))

    def _toggle_theme_and_logo(self) -> None:
        self.theme.toggle_mode()
        self._after_mode_changed()

    def _after_mode_changed(self) -> None:
        self._apply_tree_tags()
        self._refresh_logo()
        self._theme_btn.configure(
            text="Тёмная тема" if self.theme.mode == "light" else "Светлая тема",
            icon="dark_mode" if self.theme.mode == "light" else "light_mode",
        )

    # -- скриншоты ----------------------------------------------------------

    @staticmethod
    def _grab_client_printwindow(hwnd: int, w: int, h: int) -> Image.Image:
        """Захват клиентской области окна через Win32 PrintWindow (работает и под lock-screen)."""
        import ctypes
        import ctypes.wintypes as wt

        u32 = ctypes.windll.user32
        g32 = ctypes.windll.gdi32
        rect = wt.RECT()
        u32.GetClientRect(hwnd, ctypes.byref(rect))
        cw, ch = max(w, rect.right - rect.left), max(h, rect.bottom - rect.top)

        hwnd_dc = u32.GetWindowDC(hwnd)
        mem_dc = g32.CreateCompatibleDC(hwnd_dc)
        bmp = g32.CreateCompatibleBitmap(hwnd_dc, cw, ch)
        old = g32.SelectObject(mem_dc, bmp)
        u32.PrintWindow(hwnd, mem_dc, 2)  # PW_RENDERFULLCONTENT

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
            ]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]

        bi = BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = cw
        bi.bmiHeader.biHeight = -ch
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        buf = ctypes.create_string_buffer(cw * ch * 4)
        g32.GetDIBits(mem_dc, bmp, 0, ch, buf, ctypes.byref(bi), 0)
        img = Image.frombuffer("RGB", (cw, ch), buf, "raw", "BGRX", 0, 1).copy()

        g32.SelectObject(mem_dc, old)
        g32.DeleteObject(bmp)
        g32.DeleteDC(mem_dc)
        u32.ReleaseDC(hwnd, hwnd_dc)
        return img.crop((0, 0, w, h))

    def grab_current(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        # Полный цикл обработки событий ДО PrintWindow — иначе Canvas-фоны карточек
        # и пилюль могут не успеть перерисоваться после смены темы.
        self.root.update_idletasks()
        self.root.update()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        # Прямой PrintWindow из окна работает и под lock-screen, и при перекрытии.
        img = self._grab_client_printwindow(self.root.winfo_id(), w, h).convert("RGB")
        if len(img.getcolors(maxcolors=5000) or []) < 80:
            # Запасной вариант на случай экзотического сбоя GDI: снимок экрана,
            # если окно действительно видно и не перекрыто чужим окном.
            x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("RGB")
        img.save(path, format="PNG")
        return path

    def save_both_screenshots(self) -> tuple[str, str]:
        mode0 = self.theme.mode
        paths = []
        for m, p in (("light", self._saved_light), ("dark", self._saved_dark)):
            self.theme.set_mode(m)
            self._after_mode_changed()
            self._pump(250)
            paths.append(self.grab_current(p))
        self.theme.set_mode(mode0)
        self._after_mode_changed()
        self._pump(120)
        return paths[0], paths[1]

    def _pump(self, ms: int) -> None:
        self.root.after(ms, self.root.quit)
        self.root.mainloop()

    def run_headless(self) -> tuple[str, str]:
        self.root.attributes("-topmost", True)
        out: dict[str, str] = {}

        def step_light():
            self.theme.set_mode("light")
            self._after_mode_changed()
            self.root.lift()
            self.root.update_idletasks()
            self.root.after(350, grab_light)

        def grab_light():
            out["light"] = self.grab_current(self._saved_light)
            self.root.after(60, step_dark)

        def step_dark():
            self.theme.set_mode("dark")
            self._after_mode_changed()
            self.root.lift()
            self.root.update_idletasks()
            self.root.after(350, grab_dark)

        def grab_dark():
            out["dark"] = self.grab_current(self._saved_dark)
            self.root.attributes("-topmost", False)
            self.root.destroy()

        self.root.after(450, step_light)
        self.root.mainloop()
        print(f"Сохранены скриншоты:\n  {out.get('light')}\n  {out.get('dark')}")
        return out["light"], out["dark"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Витрина Material 3 скина FileHunter")
    parser.add_argument("--screenshot-dir", default=None,
                        help="Каталог для PNG-скриншотов (по умолчанию design/previews)")
    parser.add_argument("--headless-shot", action="store_true",
                        help="Открыть окно, снять скриншоты light/dark и закрыться")
    args = parser.parse_args(argv)

    shot_dir = args.screenshot_dir or PREVIEWS_DIR
    root = tk.Tk()
    app = ShowcaseApp(root, screenshot_dir=shot_dir, headless=args.headless_shot)
    if args.headless_shot:
        app.run_headless()
    else:
        root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
