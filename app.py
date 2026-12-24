# -*- coding: utf-8 -*-
"""FileHunter — поиск файлов по типу и дате, перенос и автоматическая сортировка.

Запуск:            python app.py
Самотест (без GUI-диалогов): python app.py --selftest
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, font as tkfont, messagebox, ttk

import audio_tags
import catalog
import core
import preview
import settings

APP_VERSION = "1.1.0"
APP_TITLE = "FileHunter %s — поиск и сортировка файлов" % APP_VERSION

DATE_FMT = "%d.%m.%Y"
DISPLAY_LIMIT = 15000   # максимум строк в таблице результатов
PREVIEW_LIMIT = 3000    # максимум строк в предпросмотре
DUP_DISPLAY_LIMIT = 30000  # максимум строк в таблице дубликатов

TYPE_VALUES = ["Все файлы"]
for _name, _desc, _exts in core.CATEGORIES:
    TYPE_VALUES.append("%s (%s)" % (_name, ", ".join(sorted(e.lstrip(".") for e in _exts))))

PERIOD_PRESETS = ["За всё время", "Сегодня", "Вчера", "Последние 7 дней", "Последние 30 дней",
                  "Этот месяц", "Прошлый месяц", "Этот год", "Прошлый год", "Свой диапазон"]

FIELD_TITLES = ["Дата изменения", "Дата создания"]


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def apply_window_icon(win: tk.Tk) -> None:
    try:
        win.iconbitmap(default=resource_path("icon.ico"))
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        apply_window_icon(self)
        self.minsize(940, 620)
        self._center(1180, 800)

        # --- состояние -----------------------------------------------------
        self.files: list = []          # все найденные файлы
        self.filtered_files: list = [] # файлы после фильтров результатов
        self.view_rows: list = []      # строки, показанные в таблице
        self.current_ops: list = []    # текущий план переноса
        self.last_undo_ops: list = []  # выполненные перемещения (для отмены)
        self.plan_stale = True
        self.busy = False
        self.cancel_requested = False
        self.search_seconds = 0.0
        self.sort_state = {"col": None, "reverse": False}
        self.show_all_rows = False
        self.last_name_query = ""
        self._keyword_matches: set = set()
        self._keyword_query = ""
        self._hidden_system_count = 0
        self._filter_job = None
        self._filter_refresh_suspended = False
        self._results_revision = 0
        self._preview_queue: "queue.Queue" = queue.Queue()
        self._preview_worker_started = False
        self._preview_request_id = 0
        self._preview_after_id = None
        self._preview_photo = None
        self.duplicate_groups: list = []
        self.dup_view: list = []
        self.dup_seconds = 0.0
        self.selftest = False
        self.selftest_ok = False
        self.q: "queue.Queue" = queue.Queue()
        self._action_buttons: list = []
        self._exec_params = None
        self._settings = settings.SettingsStore()

        # --- переменные интерфейса ----------------------------------------
        self.folder_var = tk.StringVar(value=self._settings.get("search_folder", ""))
        self.recursive_var = tk.BooleanVar(value=True)
        self.name_var = tk.StringVar()
        self.type_var = tk.StringVar(value="Все файлы")
        self.field_var = tk.StringVar(value=FIELD_TITLES[0])
        self.period_var = tk.StringVar(value=PERIOD_PRESETS[0])
        self.date_from_var = tk.StringVar()
        self.date_to_var = tk.StringVar()
        self.sort_source_var = tk.StringVar(value="all")
        self.dest_var = tk.StringVar(value=self._settings.get("dest_folder", ""))
        self.in_place_var = tk.BooleanVar(value=False)
        self.template_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="move")
        self.policy_var = tk.StringVar(value=core.POLICY_TITLES[0][1])
        self.sort_field_var = tk.StringVar(value=FIELD_TITLES[0])
        self.dup_folder_var = tk.StringVar(value=self._settings.get("dup_folder", ""))
        self.dup_recursive_var = tk.BooleanVar(value=True)
        self.dup_type_var = tk.StringVar(value="Все файлы")
        self.dup_mode_var = tk.StringVar(value="hash")
        self.dup_same_name_var = tk.BooleanVar(value=False)
        self.dup_skip_empty_var = tk.BooleanVar(value=True)
        self.result_type_vars: dict = {}
        self.hide_system_var = tk.BooleanVar(value=False)
        self.keyword_var = tk.StringVar()
        self.only_matches_var = tk.BooleanVar(value=False)
        self.preview_var = tk.BooleanVar(value=True)
        self.dup_preview_var = tk.BooleanVar(value=True)
        self._preview_source = ""
        self._dup_preview_photo = None

        self._setup_style()
        self._build_ui()
        self.template_var.trace_add("write", self._invalidate_plan)
        self.dest_var.trace_add("write", self._invalidate_plan)
        self.after(80, self._pump)

    # ------------------------------------------------------------------
    # Общие помощники
    # ------------------------------------------------------------------

    def _center(self, w: int, h: int) -> None:
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 3)
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def _setup_style(self) -> None:
        try:
            ttk.Style().theme_use("vista")
        except tk.TclError:
            pass
        style = ttk.Style()
        try:
            line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
            style.configure("Treeview", rowheight=int(line * 1.55) + 2)
            style.configure("Treeview.Heading", font=(tkfont.nametofont("TkDefaultFont").actual("family"), 9, "bold"))
        except Exception:
            pass

    def _set_status(self, text: str) -> None:
        self.status_label.config(text=text)

    def _set_busy(self, busy: bool, text: str = None) -> None:
        self.busy = busy
        if busy:
            for b in self._action_buttons:
                b.config(state="disabled")
            self.progress.config(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="indeterminate", value=0)
            for b in self._action_buttons:
                b.config(state="normal")
            self._refresh_undo_button()
        if text:
            self._set_status(text)

    def _refresh_undo_button(self) -> None:
        n = len(self.last_undo_ops)
        if n and not self.busy:
            self.btn_undo.config(state="normal", text="Отменить последний перенос (%d)" % n)
        else:
            self.btn_undo.config(state="disabled", text="Отменить последний перенос")

    def _pump(self) -> None:
        try:
            while True:
                msg = self.q.get_nowait()
                try:
                    self._handle_message(msg)
                except Exception as exc:  # noqa: BLE001
                    if not self.selftest:
                        messagebox.showerror(APP_TITLE, "Внутренняя ошибка: %s" % exc)
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def _handle_message(self, msg: tuple) -> None:
        kind = msg[0]
        if kind == "search_progress":
            _, seen, found = msg
            self._set_status("Сканирование: просмотрено %d · подходит %d" % (seen, found))
        elif kind == "search_done":
            self._on_search_done(msg[1], msg[2])
        elif kind == "plan_progress":
            _, i, total = msg
            self.progress.stop()
            self.progress.config(mode="determinate", maximum=max(total, 1), value=i)
        elif kind == "plan_done":
            self._on_plan_done(msg[1])
        elif kind == "exec_progress":
            _, i, total = msg
            self.progress.stop()
            self.progress.config(mode="determinate", maximum=max(total, 1), value=i)
        elif kind == "exec_ready":
            self._on_exec_ready(msg[1])
        elif kind == "exec_done":
            self._on_exec_done(msg[1], msg[2])
        elif kind == "undo_done":
            self._on_undo_done(msg[1], msg[2])
        elif kind == "dup_progress":
            self._set_status(msg[1])
        elif kind == "dup_done":
            self._on_duplicates_done(msg[1], msg[2], msg[3], msg[4])
        elif kind == "select_dups_progress":
            _, done, total = msg
            self._set_status("Сравнение содержимого в результатах: %d из %d" % (done, total))
        elif kind == "select_dups_done":
            self._on_select_dups_done(msg[1], msg[2], msg[3], msg[4])
        elif kind == "preview_done":
            self._on_preview_done(msg[1], msg[2], msg[3], msg[4], msg[5])
        elif kind == "delete_done":
            self._on_delete_done(msg[1], msg[2])
        elif kind == "favorites_done":
            self._on_favorites_done(msg[1], msg[2])
        elif kind == "error":
            self._set_busy(False)
            self.btn_cancel.config(state="disabled")
            try:
                self.btn_dup_cancel.config(state="disabled")
            except (AttributeError, tk.TclError):
                pass
            self._set_status(msg[1])
            if not self.selftest:
                messagebox.showerror(APP_TITLE, msg[1])

    # ------------------------------------------------------------------
    # Построение интерфейса
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self._build_status_bar()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(8, 2))
        self.tab_search = ttk.Frame(self.nb)
        self.tab_dups = ttk.Frame(self.nb)
        self.tab_sort = ttk.Frame(self.nb)
        self.nb.add(self.tab_search, text="  Поиск  ")
        self.nb.add(self.tab_dups, text="  Дубликаты  ")
        self.nb.add(self.tab_sort, text="  Перенос и сортировка  ")
        self._build_search_tab()
        self._build_duplicates_tab()
        self._build_sort_tab()

    def _build_status_bar(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=8, pady=(0, 6))
        self.status_label = ttk.Label(bar, text="Готово", anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=200)
        self.progress.pack(side="right", padx=(8, 0))

    def _build_search_tab(self) -> None:
        tab = self.tab_search

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(8, 2))
        ttk.Label(row, text="Папка поиска:").pack(side="left")
        self.folder_entry = ttk.Entry(row, textvariable=self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True, padx=6)
        b = ttk.Button(row, text="Обзор…", width=10, command=self._browse_search_folder)
        b.pack(side="left")
        self._action_buttons.append(b)
        ttk.Checkbutton(row, text="Включая подпапки", variable=self.recursive_var).pack(side="left", padx=(10, 0))

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=2)
        ttk.Label(row, text="Имя файла:").pack(side="left")
        self.name_entry = ttk.Entry(row, textvariable=self.name_var)
        self.name_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.name_entry.bind("<Return>", lambda e: self.start_search())
        ttk.Label(row, text="часть имени без учёта регистра; * и ? — маска",
                  foreground="#666").pack(side="left")

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=2)
        ttk.Label(row, text="Тип файлов:").pack(side="left")
        self.type_combo = ttk.Combobox(row, textvariable=self.type_var, values=TYPE_VALUES, width=56)
        self.type_combo.pack(side="left", padx=6)
        ttk.Label(row, text="Дата:").pack(side="left", padx=(10, 0))
        ttk.Combobox(row, textvariable=self.field_var, values=FIELD_TITLES, width=16,
                     state="readonly").pack(side="left", padx=6)
        ttk.Label(row, text="(можно ввести свои: «mp3, flac»)", foreground="#666").pack(side="left")

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=2)
        ttk.Label(row, text="Период:").pack(side="left")
        period = ttk.Combobox(row, textvariable=self.period_var, values=PERIOD_PRESETS,
                              width=18, state="readonly")
        period.pack(side="left", padx=6)
        period.bind("<<ComboboxSelected>>", self._period_changed)
        ttk.Label(row, text="с:").pack(side="left", padx=(10, 0))
        ttk.Entry(row, textvariable=self.date_from_var, width=12).pack(side="left", padx=4)
        ttk.Label(row, text="по:").pack(side="left")
        ttk.Entry(row, textvariable=self.date_to_var, width=12).pack(side="left", padx=4)
        ttk.Label(row, text="ДД.ММ.ГГГГ, пусто = без ограничения", foreground="#666").pack(side="left", padx=8)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(6, 4))
        self.btn_search = ttk.Button(row, text="Найти", command=self.start_search)
        self.btn_search.pack(side="left")
        self._action_buttons.append(self.btn_search)
        b = ttk.Button(row, text="Вывести весь список", command=self.show_all_files)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        self.btn_cancel = ttk.Button(row, text="Остановить", command=self._cancel_search, state="disabled")
        self.btn_cancel.pack(side="left", padx=6)
        self.sort_hint = ttk.Label(row, text="F5 — искать · Enter — открыть · Ctrl+C — копировать путь",
                                   foreground="#666")
        self.sort_hint.pack(side="right")

        filter_box = ttk.LabelFrame(tab, text="Фильтр в результатах")
        filter_box.pack(fill="x", padx=6, pady=(0, 2))
        row = ttk.Frame(filter_box)
        row.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Label(row, text="Тип:").pack(side="left")
        for key, label, _category in core.RESULT_TYPE_FILTERS:
            var = tk.BooleanVar(value=False)
            self.result_type_vars[key] = var
            ttk.Checkbutton(row, text=label, variable=var,
                            command=self._apply_result_filters).pack(side="left", padx=(5, 0))
        b = ttk.Button(row, text="Показать все", command=self._reset_result_filters)
        b.pack(side="right")
        self._action_buttons.append(b)

        row = ttk.Frame(filter_box)
        row.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Checkbutton(row, text="Скрывать системные и скрытые",
                        variable=self.hide_system_var,
                        command=self._apply_result_filters).pack(side="left")
        ttk.Label(row, text="Ключевое слово:").pack(side="left", padx=(16, 4))
        self.keyword_entry = ttk.Entry(row, textvariable=self.keyword_var)
        self.keyword_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.keyword_entry.bind("<Return>", lambda e: self._apply_result_filters())
        self.only_matches_cb = ttk.Checkbutton(row, text="Только совпадения",
                                               variable=self.only_matches_var,
                                               command=self._apply_result_filters,
                                               state="disabled")
        self.only_matches_cb.pack(side="left")
        b = ttk.Button(row, text="Очистить", width=9, command=self._clear_keyword)
        b.pack(side="left", padx=(6, 0))
        self._action_buttons.append(b)
        ttk.Label(row, text="имя/путь, совпадения подсвечиваются", foreground="#666").pack(side="left", padx=(8, 0))
        self.keyword_var.trace_add("write", self._on_keyword_changed)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(2, 0))
        self.btn_select_dups = ttk.Button(row, text="Выбрать только дубликаты",
                                          command=self.select_duplicate_results)
        self.btn_select_dups.pack(side="left")
        self._action_buttons.append(self.btn_select_dups)
        b = ttk.Button(row, text="Снять выделение", command=self.clear_results_selection)
        b.pack(side="left", padx=(6, 0))
        self._action_buttons.append(b)
        ttk.Label(row, text="в каждой группе остаётся один оригинал — самый старый; "
                            "выбор можно изменить вручную",
                  foreground="#666").pack(side="left", padx=(10, 0))
        ttk.Checkbutton(row, text="Превью", variable=self.preview_var,
                        command=self._toggle_preview).pack(side="right")

        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True, padx=6, pady=2)
        self.preview_panel = ttk.LabelFrame(body, text="Превью")
        self.preview_panel.pack(side="right", fill="y", padx=(6, 0))
        self.preview_panel.configure(width=340)
        self.preview_panel.pack_propagate(False)
        self.preview_panel.grid_propagate(False)
        self._build_preview_panel(self.preview_panel)
        wrap = ttk.Frame(body)
        wrap.pack(side="left", fill="both", expand=True)
        self.results_wrap = wrap
        columns = [("name", "Имя файла", 300, "w"), ("ext", "Тип", 70, "center"),
                   ("size", "Размер", 90, "e"), ("mtime", "Изменён", 135, "center"),
                   ("ctime", "Создан", 135, "center"), ("folder", "Папка", 420, "w")]
        self.results = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings",
                                    selectmode="extended")
        for col, title, width, anchor in columns:
            self.results.heading(col, text=title, command=lambda c=col: self._sort_results(c))
            self.results.column(col, width=width, anchor=anchor, stretch=(col in ("name", "folder")))
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.results.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.results.xview)
        self.results.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.results.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.results.tag_configure("odd", background="#f7f7f7")
        self.results.tag_configure("match", background="#fff2a8", foreground="#4a3a00")
        self.results.bind("<<TreeviewSelect>>", self._on_results_select)
        self.results.bind("<Double-1>", lambda e: self._open_in_explorer(self._selected_infos()))
        self.results.bind("<Return>", lambda e: self._open_in_explorer(self._selected_infos()))
        self.results.bind("<Delete>", lambda e: self.delete_selected_results())
        self.results.bind("<Control-a>", self._select_all)
        self.results.bind("<Control-c>", lambda e: self._copy_paths())

        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Открыть в проводнике",
                              command=lambda: self._open_in_explorer(self._selected_infos()))
        self.menu.add_command(label="Открыть файл", command=self._open_files)
        self.menu.add_separator()
        self.menu.add_command(label="Копировать имя файла", command=self._copy_names)
        self.menu.add_command(label="Копировать путь", command=self._copy_paths)
        self.menu.add_separator()
        self.menu.add_command(label="Выбрать только дубликаты", command=self.select_duplicate_results)
        self.menu.add_command(label="Снять выделение", command=self.clear_results_selection)
        self.menu.add_separator()
        self.menu.add_command(label="Добавить в избранное", command=self.add_selected_to_favorites)
        self.menu.add_command(label="Открыть папку «Избранное»", command=self.open_favorites_folder)
        self.menu.add_separator()
        self.menu.add_command(label="Удалить в корзину…", command=self.delete_selected_results)
        self.results.bind("<Button-3>", self._show_menu)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(4, 8))
        b = ttk.Button(row, text="Открыть в проводнике",
                       command=lambda: self._open_in_explorer(self._selected_infos()))
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Открыть файл", command=self._open_files)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Копировать путь", command=self._copy_paths)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Экспорт списка…", command=self.export_search_results)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Каталог…", command=self.export_catalog)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Сравнить каталоги…", command=self.compare_catalogs)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        self.btn_show_rows = ttk.Button(row, text="Показать все строки",
                                        command=self._show_all_rows, state="disabled")
        self.btn_show_rows.pack(side="left")
        ttk.Separator(row, orient="vertical").pack(side="left", fill="y", padx=10)
        b = ttk.Button(row, text="Перенести выделенные →", command=self._goto_sort_selected)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Сортировать все в списке →", command=self._goto_sort_all)
        b.pack(side="right")
        self._action_buttons.append(b)

        self.bind("<F5>", lambda e: self.start_search())
        self.bind("<Escape>", lambda e: self._cancel_search())

    def _build_preview_panel(self, parent) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        self.preview_image = ttk.Label(
            parent, text="Выберите файл в таблице,\nчтобы увидеть превью.",
            anchor="center", justify="center", wraplength=300)
        self.preview_image.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))

        self.preview_text_frame = ttk.Frame(parent)
        self.preview_text_frame.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))
        self.preview_text_frame.grid_remove()
        self.preview_text = tk.Text(
            self.preview_text_frame, wrap="word", height=10, width=30,
            state="disabled", borderwidth=1, relief="solid",
            background="#ffffff", foreground="#222222",
            font=tkfont.nametofont("TkFixedFont"))
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        preview_sb = ttk.Scrollbar(self.preview_text_frame, orient="vertical",
                                   command=self.preview_text.yview)
        preview_sb.grid(row=0, column=1, sticky="ns")
        self.preview_text.configure(yscrollcommand=preview_sb.set)
        self.preview_text_frame.rowconfigure(0, weight=1)
        self.preview_text_frame.columnconfigure(0, weight=1)

        self.preview_info = ttk.Label(
            parent, text="Фото, PDF, документы, видео и текст",
            anchor="w", justify="left", wraplength=310, foreground="#444")
        self.preview_info.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))

    def _build_dup_preview_panel(self, parent) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        self.dup_preview_image = ttk.Label(
            parent, text="Выберите дубликат в таблице,\nчтобы увидеть превью.",
            anchor="center", justify="center", wraplength=300)
        self.dup_preview_image.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))
        self.dup_preview_text_frame = ttk.Frame(parent)
        self.dup_preview_text_frame.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))
        self.dup_preview_text_frame.grid_remove()
        self.dup_preview_text = tk.Text(
            self.dup_preview_text_frame, wrap="word", height=10, width=30,
            state="disabled", borderwidth=1, relief="solid",
            background="#ffffff", foreground="#222222",
            font=tkfont.nametofont("TkFixedFont"))
        self.dup_preview_text.grid(row=0, column=0, sticky="nsew")
        preview_sb = ttk.Scrollbar(self.dup_preview_text_frame, orient="vertical",
                                   command=self.dup_preview_text.yview)
        preview_sb.grid(row=0, column=1, sticky="ns")
        self.dup_preview_text.configure(yscrollcommand=preview_sb.set)
        self.dup_preview_text_frame.rowconfigure(0, weight=1)
        self.dup_preview_text_frame.columnconfigure(0, weight=1)
        self.dup_preview_info = ttk.Label(
            parent, text="Фото, PDF, документы, видео и текст",
            anchor="w", justify="left", wraplength=310, foreground="#444")
        self.dup_preview_info.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))

    def _build_duplicates_tab(self) -> None:
        tab = self.tab_dups

        lf = ttk.LabelFrame(tab, text="Где искать дубликаты")
        lf.pack(fill="x", padx=6, pady=(8, 2))
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Label(row, text="Папка:").pack(side="left")
        self.dup_folder_entry = ttk.Entry(row, textvariable=self.dup_folder_var)
        self.dup_folder_entry.pack(side="left", fill="x", expand=True, padx=6)
        b = ttk.Button(row, text="Обзор…", width=10, command=self._browse_dup_folder)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Из «Поиска»", width=12, command=self._dup_folder_from_search)
        b.pack(side="left", padx=(6, 0))
        self._action_buttons.append(b)
        ttk.Checkbutton(row, text="Включая подпапки",
                        variable=self.dup_recursive_var).pack(side="left", padx=(10, 0))

        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Label(row, text="Тип файлов:").pack(side="left")
        ttk.Combobox(row, textvariable=self.dup_type_var, values=TYPE_VALUES,
                     width=44).pack(side="left", padx=6)
        ttk.Checkbutton(row, text="Не учитывать пустые файлы",
                        variable=self.dup_skip_empty_var).pack(side="left", padx=(10, 0))
        ttk.Label(row, text="Можно выбрать категорию или ввести свои расширения",
                  foreground="#666").pack(side="left", padx=8)

        lf = ttk.LabelFrame(tab, text="Способ сравнения")
        lf.pack(fill="x", padx=6, pady=2)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Radiobutton(row, text="Точный: SHA-256 содержимого (находит копии с другими именами)",
                        value="hash", variable=self.dup_mode_var).pack(side="left")
        ttk.Radiobutton(row, text="Быстрый: одинаковое имя + размер (без чтения файлов)",
                        value="name_size", variable=self.dup_mode_var).pack(side="left", padx=(18, 0))
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Checkbutton(row, text="При точном сравнении учитывать только файлы с одинаковым именем",
                        variable=self.dup_same_name_var).pack(side="left")
        ttk.Label(row, text="Точный режим читает файлы и может занять время на больших папках",
                  foreground="#666").pack(side="left", padx=10)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(4, 2))
        self.btn_dup_search = ttk.Button(row, text="Найти дубликаты",
                                         command=self.start_duplicate_search)
        self.btn_dup_search.pack(side="left")
        self._action_buttons.append(self.btn_dup_search)
        self.btn_dup_cancel = ttk.Button(row, text="Остановить", command=self._cancel_search,
                                         state="disabled")
        self.btn_dup_cancel.pack(side="left", padx=6)
        self.btn_dup_export = ttk.Button(row, text="Экспорт дубликатов…",
                                         command=self.export_duplicates)
        self.btn_dup_export.pack(side="left", padx=6)
        self._action_buttons.append(self.btn_dup_export)
        self.btn_dup_sort = ttk.Button(row, text="Передать в «Перенос» →",
                                       command=self._goto_sort_duplicates)
        self.btn_dup_sort.pack(side="left", padx=6)
        self._action_buttons.append(self.btn_dup_sort)
        ttk.Checkbutton(row, text="Превью", variable=self.dup_preview_var,
                        command=self._toggle_dup_preview).pack(side="right")

        lf = ttk.LabelFrame(tab, text="Найденные дубликаты")
        lf.pack(fill="both", expand=True, padx=6, pady=2)
        self.dup_summary = ttk.Label(lf, text="Дубликаты ещё не искались", foreground="#444")
        self.dup_summary.pack(fill="x", padx=8, pady=(4, 0))
        body = ttk.Frame(lf)
        body.pack(fill="both", expand=True, padx=8, pady=4)
        self.dup_preview_panel = ttk.LabelFrame(body, text="Превью")
        self.dup_preview_panel.pack(side="right", fill="y", padx=(6, 0))
        self.dup_preview_panel.configure(width=340)
        self.dup_preview_panel.pack_propagate(False)
        self.dup_preview_panel.grid_propagate(False)
        self._build_dup_preview_panel(self.dup_preview_panel)
        wrap = ttk.Frame(body)
        wrap.pack(side="left", fill="both", expand=True)
        self.dup_wrap = wrap
        columns = [("group", "Группа", 65, "center"), ("copies", "Копий", 55, "center"),
                   ("name", "Имя файла", 260, "w"), ("size", "Размер", 90, "e"),
                   ("mtime", "Изменён", 135, "center"), ("folder", "Папка", 390, "w"),
                   ("hash", "SHA-256", 105, "center")]
        self.dup_tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings",
                                     selectmode="extended")
        for col, title, width, anchor in columns:
            self.dup_tree.heading(col, text=title)
            self.dup_tree.column(col, width=width, anchor=anchor,
                                 stretch=(col in ("name", "folder")))
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.dup_tree.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.dup_tree.xview)
        self.dup_tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.dup_tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.dup_tree.tag_configure("evengroup", background="#f7f7f7")
        self.dup_tree.bind("<<TreeviewSelect>>", self._on_dup_select)
        self.dup_tree.bind("<Double-1>", lambda e: self._open_in_explorer(self._selected_dup_infos()))
        self.dup_tree.bind("<Return>", lambda e: self._open_in_explorer(self._selected_dup_infos()))
        self.dup_tree.bind("<Control-a>", self._select_all_dups)
        self.dup_tree.bind("<Control-c>", lambda e: self._copy_dup_paths())
        self.dup_tree.bind("<Delete>", lambda e: self.delete_selected_duplicates())

        self.dup_menu = tk.Menu(self, tearoff=0)
        self.dup_menu.add_command(label="Открыть в проводнике",
                                  command=lambda: self._open_in_explorer(self._selected_dup_infos()))
        self.dup_menu.add_command(label="Открыть файл", command=self._open_dup_files)
        self.dup_menu.add_command(label="Копировать имя файла", command=self._copy_dup_names)
        self.dup_menu.add_command(label="Копировать путь", command=self._copy_dup_paths)
        self.dup_menu.add_separator()
        self.dup_menu.add_command(label="Удалить в корзину…",
                                  command=self.delete_selected_duplicates)
        self.dup_tree.bind("<Button-3>", self._show_dup_menu)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(2, 8))
        b = ttk.Button(row, text="Открыть в проводнике",
                       command=lambda: self._open_in_explorer(self._selected_dup_infos()))
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Открыть файл", command=self._open_dup_files)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Копировать путь", command=self._copy_dup_paths)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Удалить в корзину…", command=self.delete_selected_duplicates)
        b.pack(side="left", padx=(10, 0))
        self._action_buttons.append(b)
        ttk.Label(row, text="Удаление — с подтверждением, только локальные диски",
                  foreground="#666").pack(side="left", padx=12)

    def _build_sort_tab(self) -> None:
        tab = self.tab_sort

        lf = ttk.LabelFrame(tab, text="Что переносим")
        lf.pack(fill="x", padx=6, pady=(8, 2))
        self.rb_all = ttk.Radiobutton(lf, text="Все в текущем списке (0)", value="all",
                                      variable=self.sort_source_var, command=self._on_source_changed)
        self.rb_all.pack(side="left", padx=(8, 6), pady=4)
        self.rb_sel = ttk.Radiobutton(lf, text="Только выделенные (0)", value="selection",
                                      variable=self.sort_source_var, command=self._on_source_changed)
        self.rb_sel.pack(side="left", padx=6, pady=4)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(0, 4))
        self.rb_dup_sel = ttk.Radiobutton(row, text="Выбранные дубликаты (0)",
                                          value="dup_selection", variable=self.sort_source_var,
                                          command=self._on_source_changed)
        self.rb_dup_sel.pack(side="left")
        self.rb_dup_all = ttk.Radiobutton(row, text="Все найденные дубликаты (0)",
                                          value="dup_all", variable=self.sort_source_var,
                                          command=self._on_source_changed)
        self.rb_dup_all.pack(side="left", padx=(18, 0))

        lf = ttk.LabelFrame(tab, text="Куда")
        lf.pack(fill="x", padx=6, pady=2)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Label(row, text="Папка назначения:").pack(side="left")
        self.dest_entry = ttk.Entry(row, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_browse_btn = ttk.Button(row, text="Обзор…", width=10, command=self._browse_dest)
        self.dest_browse_btn.pack(side="left")
        self._action_buttons.append(self.dest_browse_btn)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Checkbutton(row, text="Не использовать папку назначения: раскладывать подпапки рядом с исходными файлами («на месте»)",
                        variable=self.in_place_var, command=self._on_in_place_toggle).pack(side="left")

        lf = ttk.LabelFrame(tab, text="Правило раскладки по подпапкам")
        lf.pack(fill="x", padx=6, pady=2)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Label(row, text="Шаблон:").pack(side="left")
        self.template_entry = ttk.Entry(row, textvariable=self.template_var)
        self.template_entry.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(row, text="Дата для {year}/{month}:").pack(side="left")
        ttk.Combobox(row, textvariable=self.sort_field_var, values=FIELD_TITLES, width=16,
                     state="readonly").pack(side="left", padx=(6, 0))
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=2)
        ttk.Label(row, text="Вставить переменную:").pack(side="left")
        for var in core.TEMPLATE_VARS:
            ttk.Button(row, text="{%s}" % var, width=len(var) + 3,
                       command=lambda v=var: self._insert_var(v)).pack(side="left", padx=1)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=(2, 6))
        ttk.Label(row, text="Готовые правила:").pack(side="left")
        presets = [("По типу", "{ext}"), ("По категории", "{category}"), ("По годам", "{year}\\{month}"),
                   ("По артисту", "{artist}\\{album}"), ("По букве", "{letter}"), ("Очистить", "")]
        for title, tpl in presets:
            ttk.Button(row, text=title, command=lambda t=tpl: self._set_template(t)).pack(side="left", padx=2)
        ttk.Label(row, text="Пример: {category}\\{year}\\{month} → «Музыка\\2025\\03\\трек.mp3»",
                  foreground="#666").pack(side="left", padx=10)

        lf = ttk.LabelFrame(tab, text="Действие")
        lf.pack(fill="x", padx=6, pady=2)
        row = ttk.Frame(lf)
        row.pack(fill="x", padx=8, pady=4)
        ttk.Radiobutton(row, text="Переместить", value="move", variable=self.mode_var,
                        command=self._invalidate_plan).pack(side="left")
        ttk.Radiobutton(row, text="Копировать", value="copy", variable=self.mode_var,
                        command=self._invalidate_plan).pack(side="left", padx=(8, 20))
        ttk.Label(row, text="Если файл уже существует:").pack(side="left")
        pc = ttk.Combobox(row, textvariable=self.policy_var, values=[t for _, t in core.POLICY_TITLES],
                          width=28, state="readonly")
        pc.pack(side="left", padx=6)
        pc.bind("<<ComboboxSelected>>", self._invalidate_plan)
        b = ttk.Button(row, text="Открыть папку назначения", command=self._open_dest_folder)
        b.pack(side="right")
        self._action_buttons.append(b)

        lf = ttk.LabelFrame(tab, text="Предпросмотр (двойной клик — показать в проводнике)")
        lf.pack(fill="both", expand=True, padx=6, pady=2)
        wrap = ttk.Frame(lf)
        wrap.pack(fill="both", expand=True, padx=8, pady=4)
        cols = [("src", "Откуда", 300, "w"), ("name", "Файл", 220, "w"),
                ("dst", "Куда", 380, "w"), ("note", "Примечание", 160, "w")]
        self.preview = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for col, title, width, anchor in cols:
            self.preview.heading(col, text=title)
            self.preview.column(col, width=width, anchor=anchor, stretch=(col in ("src", "dst")))
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.preview.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.preview.xview)
        self.preview.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.preview.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.preview.tag_configure("skip", foreground="#888888")
        self.preview.tag_configure("same", foreground="#888888")
        self.preview.tag_configure("rename", foreground="#b06a00")
        self.preview.tag_configure("overwrite", foreground="#b00000")
        self.preview.bind("<Double-1>", self._on_preview_double)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(2, 8))
        b = ttk.Button(row, text="Предпросмотр", command=self.run_preview)
        b.pack(side="left")
        self._action_buttons.append(b)
        b = ttk.Button(row, text="Выполнить", command=self.run_execute)
        b.pack(side="left", padx=6)
        self._action_buttons.append(b)
        self.btn_undo = ttk.Button(row, text="Отменить последний перенос", command=self.run_undo, state="disabled")
        self.btn_undo.pack(side="left", padx=6)
        self.summary_label = ttk.Label(row, text="", foreground="#444")
        self.summary_label.pack(side="left", padx=10)

    # ------------------------------------------------------------------
    # Поиск
    # ------------------------------------------------------------------

    def _browse_search_folder(self) -> None:
        path = filedialog.askdirectory(title="Папка для поиска", initialdir=self.folder_var.get() or None)
        if path:
            self.folder_var.set(os.path.normpath(path))

    def _browse_dest(self) -> None:
        path = filedialog.askdirectory(title="Куда переносить", initialdir=self.dest_var.get() or None)
        if path:
            self.dest_var.set(os.path.normpath(path))

    def _browse_dup_folder(self) -> None:
        initial = self.dup_folder_var.get() or self.folder_var.get() or None
        path = filedialog.askdirectory(title="Папка для поиска дубликатов", initialdir=initial)
        if path:
            self.dup_folder_var.set(os.path.normpath(path))

    def _dup_folder_from_search(self) -> None:
        folder = self.folder_var.get().strip().strip('"')
        if not folder:
            messagebox.showinfo(APP_TITLE, "Сначала выберите папку на вкладке «Поиск».")
            return
        self.dup_folder_var.set(folder)

    def _type_filter_text(self, var=None) -> str:
        text = (var or self.type_var).get().strip()
        if not text or text == "Все файлы":
            return ""
        if "(" in text and text.endswith(")"):
            text = text[text.index("(") + 1:-1]
        return text

    def _period_changed(self, event=None) -> None:
        name = self.period_var.get()
        now = datetime.now()
        a = b = ""
        if name == "Сегодня":
            a = b = now.strftime(DATE_FMT)
        elif name == "Вчера":
            y = now - timedelta(days=1)
            a = b = y.strftime(DATE_FMT)
        elif name == "Последние 7 дней":
            a = (now - timedelta(days=6)).strftime(DATE_FMT)
            b = now.strftime(DATE_FMT)
        elif name == "Последние 30 дней":
            a = (now - timedelta(days=29)).strftime(DATE_FMT)
            b = now.strftime(DATE_FMT)
        elif name == "Этот месяц":
            a = now.replace(day=1).strftime(DATE_FMT)
            b = now.strftime(DATE_FMT)
        elif name == "Прошлый месяц":
            last = now.replace(day=1) - timedelta(days=1)
            a = last.replace(day=1).strftime(DATE_FMT)
            b = last.strftime(DATE_FMT)
        elif name == "Этот год":
            a = now.replace(month=1, day=1).strftime(DATE_FMT)
            b = now.strftime(DATE_FMT)
        elif name == "Прошлый год":
            a = datetime(now.year - 1, 1, 1).strftime(DATE_FMT)
            b = datetime(now.year - 1, 12, 31).strftime(DATE_FMT)
        elif name != "За всё время" and name != "Свой диапазон":
            return
        self.date_from_var.set(a)
        self.date_to_var.set(b)

    def _result_filters_active(self) -> bool:
        return bool(self.keyword_var.get().strip() or self.hide_system_var.get()
                    or any(var.get() for var in self.result_type_vars.values()))

    def _on_keyword_changed(self, *_args) -> None:
        if self._filter_refresh_suspended:
            return
        query = self.keyword_var.get().strip()
        try:
            if query:
                self.only_matches_cb.config(state="normal")
            else:
                self.only_matches_var.set(False)
                self.only_matches_cb.config(state="disabled")
        except tk.TclError:
            pass
        self._schedule_result_refresh()

    def _schedule_result_refresh(self) -> None:
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.after(180, self._apply_result_filters)

    def _apply_result_filters(self) -> None:
        self._filter_job = None
        if self._filter_refresh_suspended:
            return
        keyword = self.keyword_var.get().strip()
        selected_categories = {category for key, _label, category in core.RESULT_TYPE_FILTERS
                               if self.result_type_vars[key].get()}
        hide_system = self.hide_system_var.get()
        only_matches = bool(keyword) and self.only_matches_var.get()
        filtered = []
        matches = set()
        hidden_system = 0
        for info in self.files:
            if hide_system and core.is_system_file(info):
                hidden_system += 1
                continue
            if selected_categories and core.category_of(info.ext) not in selected_categories:
                continue
            matched = bool(keyword) and core.keyword_matches(info, keyword)
            if matched:
                matches.add(os.path.normcase(info.path))
            elif only_matches:
                continue
            filtered.append(info)
        self.filtered_files = filtered
        self._keyword_matches = matches
        self._keyword_query = keyword
        self._hidden_system_count = hidden_system
        self._render_results()
        self._refresh_source_counts()
        self._invalidate_plan()

    def _reset_result_filters(self) -> None:
        self._filter_refresh_suspended = True
        try:
            for var in self.result_type_vars.values():
                var.set(False)
            self.hide_system_var.set(False)
            self.only_matches_var.set(False)
            self.keyword_var.set("")
            self.only_matches_cb.config(state="disabled")
        finally:
            self._filter_refresh_suspended = False
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except tk.TclError:
                pass
            self._filter_job = None
        self._apply_result_filters()

    def _clear_keyword(self) -> None:
        self._filter_refresh_suspended = True
        try:
            self.keyword_var.set("")
            self.only_matches_var.set(False)
            self.only_matches_cb.config(state="disabled")
        finally:
            self._filter_refresh_suspended = False
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except tk.TclError:
                pass
            self._filter_job = None
        self._apply_result_filters()

    def show_all_files(self) -> None:
        """Сбрасывает все фильтры и показывает все файлы выбранной папки."""
        self.type_var.set("Все файлы")
        self.period_var.set("За всё время")
        self.date_from_var.set("")
        self.date_to_var.set("")
        self.name_var.set("")
        self._reset_result_filters()
        self.start_search()

    def _show_all_rows(self) -> None:
        if not self.filtered_files:
            return
        if len(self.filtered_files) > 50000 and not self.selftest:
            if not messagebox.askyesno(
                    APP_TITLE,
                    "Показать в таблице %d строк? Это может занять несколько секунд."
                    % len(self.filtered_files)):
                return
        self.show_all_rows = True
        self._render_results()

    def export_search_results(self) -> None:
        if not self.filtered_files:
            messagebox.showinfo(APP_TITLE, "Нет файлов для экспорта — сначала выполните поиск "
                                           "или измените фильтры.")
            return
        initial = "FileHunter_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M")
        path = filedialog.asksaveasfilename(
            title="Экспорт списка файлов",
            defaultextension=".csv",
            initialfile=initial,
            filetypes=[("CSV для Excel", "*.csv"), ("Текст с табуляцией", "*.txt")])
        if not path:
            return
        try:
            count = core.export_files(self.filtered_files, path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось сохранить файл:\n%s" % exc)
            return
        suffix = " (с учётом фильтров)" if self._result_filters_active() else ""
        self._set_status("Экспортировано строк: %d%s → %s" % (count, suffix, path))
        messagebox.showinfo(APP_TITLE, "Экспортировано файлов: %d%s\n\n%s"
                            % (count, suffix, path))

    def export_catalog(self) -> None:
        if not self.filtered_files:
            messagebox.showinfo(APP_TITLE, "Нет файлов для каталога — сначала выполните поиск "
                                           "или измените фильтры.")
            return
        folder = self.folder_var.get().strip().strip('"')
        title = os.path.basename(folder.rstrip("\\/")) or "Каталог"
        initial_dir = self._settings.get("catalog_dir", "") or folder or None
        initial = "Каталог_%s_%s.xlsx" % (
            catalog.safe_filename(title), datetime.now().strftime("%Y-%m-%d"))
        path = filedialog.asksaveasfilename(
            title="Сохранить каталог",
            defaultextension=".xlsx",
            initialdir=initial_dir,
            initialfile=initial,
            filetypes=[("Каталог Excel", "*.xlsx"), ("CSV", "*.csv")])
        if not path:
            return
        include_paths = False
        if not self.selftest:
            include_paths = messagebox.askyesno(
                APP_TITLE,
                "Добавить в каталог полные пути этого компьютера?\n\n"
                "Обычно они не нужны: каталог и так открывается в Excel, "
                "а сравнение идёт по имени и размеру.\n\n"
                "«Нет» — сохранить переносимый каталог без локальных путей.")
        items = catalog.items_from_files(self.filtered_files, folder or None)
        book = catalog.Catalog(
            title=title, items=items,
            source=os.path.basename(folder.rstrip("\\/")) if folder else "")
        try:
            count = catalog.write_catalog(book, path, include_paths=include_paths)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось сохранить каталог:\n%s" % exc)
            return
        self._settings.set("catalog_dir", os.path.dirname(path))
        self._set_status("Каталог сохранён: %d файлов → %s" % (count, path))
        messagebox.showinfo(APP_TITLE,
                            "Каталог сохранён: %d файлов\n\n%s\n\n"
                            "Файл открывается в Excel. Его можно сравнить позже "
                            "кнопкой «Сравнить каталоги…»." % (count, path))

    def compare_catalogs(self) -> None:
        folder = self.folder_var.get().strip().strip('"')
        initial_dir = self._settings.get("catalog_dir", "") or folder or None
        left_path = filedialog.askopenfilename(
            title="Первый каталог",
            initialdir=initial_dir,
            filetypes=[("Каталог", "*.xlsx *.csv *.txt"), ("Все файлы", "*.*")])
        if not left_path:
            return
        right_path = filedialog.askopenfilename(
            title="Второй каталог — с чем сравнить",
            initialdir=os.path.dirname(left_path),
            filetypes=[("Каталог", "*.xlsx *.csv *.txt"), ("Все файлы", "*.*")])
        if not right_path:
            return
        try:
            left = catalog.read_catalog(left_path)
            right = catalog.read_catalog(right_path)
            diff = catalog.compare_catalogs(left, right)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось сравнить каталоги:\n%s" % exc)
            return
        self._settings.set("catalog_dir", os.path.dirname(left_path))
        self._show_catalog_diff(diff, left_path, right_path)

    def _show_catalog_diff(self, diff, left_path: str, right_path: str) -> None:
        counts = {status: len(diff.of(status)) for status in catalog.STATUS_TITLES}
        lines = [
            "«%s» и «%s»" % (diff.left_title, diff.right_title),
            "",
            "Совпадает: %d" % counts[catalog.STATUS_SAME],
            "Только в первом: %d" % counts[catalog.STATUS_LEFT],
            "Только во втором: %d" % counts[catalog.STATUS_RIGHT],
            "Имя совпадает, размер отличается: %d" % counts[catalog.STATUS_DIFFERENT],
            "",
            "Сравнение по имени и размеру. Папки указаны справочно.",
        ]
        self._set_status("Сравнение каталогов: совпадает %d · только в первом %d · "
                         "только во втором %d · размер отличается %d"
                         % (counts[catalog.STATUS_SAME], counts[catalog.STATUS_LEFT],
                            counts[catalog.STATUS_RIGHT], counts[catalog.STATUS_DIFFERENT]))
        if self.selftest:
            self._selftest_diff = diff
            return
        if not messagebox.askyesno(APP_TITLE, "\n".join(lines) + "\n\nСохранить результат в Excel?"):
            return
        initial = "Сравнение_%s.xlsx" % datetime.now().strftime("%Y-%m-%d")
        path = filedialog.asksaveasfilename(
            title="Сохранить результат сравнения",
            defaultextension=".xlsx",
            initialdir=os.path.dirname(left_path) or os.path.dirname(right_path),
            initialfile=initial,
            filetypes=[("Результат Excel", "*.xlsx"), ("CSV", "*.csv")])
        if not path:
            return
        try:
            catalog.write_diff(diff, path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось сохранить сравнение:\n%s" % exc)
            return
        messagebox.showinfo(APP_TITLE, "Результат сравнения сохранён:\n\n%s" % path)

    def start_search(self) -> None:
        if self.busy:
            return
        folder = self.folder_var.get().strip().strip('"')
        if not folder or not os.path.isdir(folder):
            messagebox.showerror(APP_TITLE, "Укажите существующую папку для поиска.")
            return
        self._settings.set("search_folder", os.path.normpath(folder))
        extensions = core.parse_extensions(self._type_filter_text())
        try:
            start_ts = core.date_to_timestamp(self.date_from_var.get(), end_of_day=False)
            end_ts = core.date_to_timestamp(self.date_to_var.get(), end_of_day=True)
        except ValueError as exc:
            messagebox.showerror(APP_TITLE, "Не удалось разобрать дату: %s\nИспользуйте формат ДД.ММ.ГГГГ." % exc)
            return
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            messagebox.showerror(APP_TITLE, "Дата «с» позже даты «по».")
            return
        name_query = self.name_var.get().strip()
        field = "mtime" if self.field_var.get() == FIELD_TITLES[0] else "ctime"
        self.cancel_requested = False
        self.search_seconds = 0.0
        self.last_name_query = name_query
        self.files = []
        self.filtered_files = []
        self.view_rows = []
        self._keyword_matches = set()
        self._hidden_system_count = 0
        self.show_all_rows = False
        self.results.delete(*self.results.get_children())
        self._reset_preview()
        self.btn_show_rows.config(text="Показать все строки", state="disabled")
        self.sort_state = {"col": None, "reverse": False}
        self.btn_cancel.config(state="normal")
        self._set_busy(True, "Сканирование…")
        if not self.dup_folder_var.get().strip():
            self.dup_folder_var.set(folder)
        threading.Thread(target=self._search_worker,
                         args=(folder, extensions, bool(self.recursive_var.get()), field,
                               start_ts, end_ts, name_query),
                         daemon=True).start()

    def _cancel_search(self) -> None:
        if self.busy:
            self.cancel_requested = True
            self._set_status("Останавливаю…")

    def _search_worker(self, folder, extensions, recursive, field, start_ts, end_ts,
                       name_query) -> None:
        started = time.time()

        def cancel():
            return self.cancel_requested

        def prog(seen, found):
            self.q.put(("search_progress", seen, found))

        try:
            files = core.scan_folder(folder, extensions, recursive, cancel=cancel, progress=prog)
            files = core.filter_by_date(files, field, start_ts, end_ts)
            files = core.filter_by_name(files, name_query)
            self.q.put(("search_done", files, time.time() - started))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка сканирования: %s" % exc))

    def _on_search_done(self, files, seconds) -> None:
        self.search_seconds = seconds
        self.files = files
        self.btn_cancel.config(state="disabled")
        self._set_busy(False)
        self._apply_result_filters()
        if self.cancel_requested:
            self._set_status("Поиск остановлен. Найдено: %d" % len(files))
        self._refresh_source_counts()
        self._invalidate_plan()

    # ------------------------------------------------------------------
    # Дубликаты
    # ------------------------------------------------------------------

    def start_duplicate_search(self) -> None:
        if self.busy:
            return
        folder = self.dup_folder_var.get().strip().strip('"')
        if not folder:
            folder = self.folder_var.get().strip().strip('"')
            if folder:
                self.dup_folder_var.set(folder)
        if not folder or not os.path.isdir(folder):
            messagebox.showerror(APP_TITLE, "Укажите существующую папку для поиска дубликатов.")
            return
        self._settings.set("dup_folder", os.path.normpath(folder))
        extensions = core.parse_extensions(self._type_filter_text(self.dup_type_var))
        self.cancel_requested = False
        self.duplicate_groups = []
        self.dup_view = []
        self.dup_tree.delete(*self.dup_tree.get_children())
        self.dup_summary.config(text="Поиск дубликатов…")
        self.btn_dup_cancel.config(state="normal")
        self._set_busy(True, "Поиск дубликатов: сканирование…")
        threading.Thread(
            target=self._dup_worker,
            args=(folder, extensions, bool(self.dup_recursive_var.get()),
                  self.dup_mode_var.get(), bool(self.dup_same_name_var.get()),
                  1 if self.dup_skip_empty_var.get() else 0),
            daemon=True).start()

    def _dup_worker(self, folder, extensions, recursive, mode, same_name, min_size) -> None:
        started = time.time()
        last_progress = [0.0]

        def cancel():
            return self.cancel_requested

        def scan_prog(seen, found):
            now = time.time()
            if now - last_progress[0] >= 0.25:
                last_progress[0] = now
                self.q.put(("dup_progress",
                            "Сканирование: просмотрено %d · файлов %d" % (seen, found)))

        def hash_prog(done, total):
            now = time.time()
            if done >= total or now - last_progress[0] >= 0.25:
                last_progress[0] = now
                self.q.put(("dup_progress",
                            "Сравнение содержимого: %d из %d" % (done, total)))

        try:
            files = core.scan_folder(folder, extensions, recursive, cancel=cancel,
                                     progress=scan_prog)
            if self.cancel_requested:
                self.q.put(("dup_done", [], time.time() - started, len(files), True))
                return
            self.q.put(("dup_progress", "Файлов в области поиска: %d. Сравнение…" % len(files)))
            groups = core.find_duplicates(
                files, mode=mode, require_same_name=same_name, min_size=min_size,
                cancel=cancel, progress=hash_prog if mode == "hash" else None)
            self.q.put(("dup_done", groups, time.time() - started, len(files),
                        self.cancel_requested))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка поиска дубликатов: %s" % exc))

    def _on_duplicates_done(self, groups, seconds, scanned, cancelled) -> None:
        self.dup_seconds = seconds
        self.duplicate_groups = groups
        self.btn_dup_cancel.config(state="disabled")
        self._set_busy(False)
        self._render_duplicates(cancelled=cancelled, scanned=scanned)
        self._refresh_source_counts()
        self._invalidate_plan()

    def _render_duplicates(self, cancelled: bool = False, scanned: int = 0) -> None:
        tree = self.dup_tree
        tree.delete(*tree.get_children())
        self.dup_view = []
        for number, group in enumerate(self.duplicate_groups, 1):
            for info in group.files:
                if len(self.dup_view) >= DUP_DISPLAY_LIMIT:
                    break
                digest = (group.digest[:12] + "…") if group.digest else "имя+размер"
                tree.insert("", "end", iid=str(len(self.dup_view)),
                            values=(number, group.count, info.name, core.format_size(info.size),
                                    core.format_time(info.mtime), info.folder, digest),
                            tags=("evengroup",) if number % 2 == 0 else ())
                self.dup_view.append(info)
            if len(self.dup_view) >= DUP_DISPLAY_LIMIT:
                break
        total_groups = len(self.duplicate_groups)
        total_files = sum(group.count for group in self.duplicate_groups)
        extra = sum(group.count - 1 for group in self.duplicate_groups)
        extra_size = sum((group.count - 1) * group.size for group in self.duplicate_groups)
        if not total_groups:
            if cancelled:
                text = "Поиск остановлен · просмотрено файлов: %d" % scanned
            else:
                text = "Дубликатов не найдено · просмотрено файлов: %d" % scanned
        else:
            text = ("Групп: %d · файлов в группах: %d · лишних копий: %d · "
                    "можно освободить %s"
                    % (total_groups, total_files, extra, core.format_size(extra_size)))
            if scanned:
                text += " · просмотрено: %d" % scanned
        if len(self.dup_view) < total_files:
            text += " · в таблице первые %d" % len(self.dup_view)
        if self.dup_seconds:
            text += " · %.1f с" % self.dup_seconds
        if cancelled:
            text += " · поиск остановлен"
        self.dup_summary.config(text=text)
        self._set_status(text)

    def _selected_dup_infos(self) -> list:
        out = []
        for iid in self.dup_tree.selection():
            try:
                out.append(self.dup_view[int(iid)])
            except (ValueError, IndexError):
                pass
        return out

    def _on_dup_select(self, event=None) -> None:
        infos = self._selected_dup_infos()
        if infos:
            groups = {self.dup_tree.set(iid, "group") for iid in self.dup_tree.selection()}
            self._set_status("Выделено дубликатов: %d (%s) · групп: %d"
                             % (len(infos), core.format_size(sum(f.size for f in infos)),
                                len(groups)))
        self._refresh_source_counts()
        self._invalidate_plan()
        self._update_dup_preview()

    def _select_all_dups(self, event=None):
        self.dup_tree.selection_set(self.dup_tree.get_children())
        return "break"

    def _show_dup_menu(self, event) -> None:
        iid = self.dup_tree.identify_row(event.y)
        if iid and iid not in self.dup_tree.selection():
            self.dup_tree.selection_set(iid)
        self.dup_menu.tk_popup(event.x_root, event.y_root)

    def _open_dup_files(self) -> None:
        infos = self._selected_dup_infos()
        if not infos:
            messagebox.showinfo(APP_TITLE, "Выберите дубликат в таблице.")
            return
        if len(infos) > 10 and not self.selftest:
            if not messagebox.askyesno(APP_TITLE, "Открыть %d файлов?" % len(infos)):
                return
        opened = 0
        for info in infos:
            try:
                os.startfile(info.path)
                opened += 1
            except OSError:
                pass
        if opened != len(infos):
            messagebox.showwarning(APP_TITLE, "Открыто файлов: %d из %d" % (opened, len(infos)))

    def _copy_dup_paths(self) -> None:
        infos = self._selected_dup_infos()
        if not infos:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(f.path for f in infos))
        self._set_status("Скопировано путей: %d" % len(infos))

    def _copy_dup_names(self) -> None:
        infos = self._selected_dup_infos()
        if not infos:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(f.name for f in infos))
        self._set_status("Скопировано имён файлов: %d" % len(infos))

    def _start_delete(self, paths) -> None:
        self._set_busy(True, "Перемещение в корзину…")
        threading.Thread(target=self._delete_worker, args=(list(paths),), daemon=True).start()

    def delete_selected_results(self, event=None):
        if self.busy:
            return "break"
        infos = self._selected_infos()
        if not infos:
            messagebox.showinfo(APP_TITLE, "Сначала выделите файлы в таблице результатов.")
            return "break"
        total = sum(info.size for info in infos)
        preview = ["• %s — %s" % (info.name, info.folder) for info in infos[:8]]
        if len(infos) > 8:
            preview.append("… и ещё %d" % (len(infos) - 8))
        text = ("Переместить в корзину %d файл(ов) общим размером %s?\n\n%s\n\n"
                "Файлы будут перемещены в корзину Windows и останутся доступны "
                "для восстановления.\nУдаление поддерживается только для локальных "
                "дисков.\n\nПродолжить?"
                % (len(infos), core.format_size(total), "\n".join(preview)))
        if not messagebox.askyesno(APP_TITLE, text, icon=messagebox.WARNING,
                                   default=messagebox.NO):
            return "break"
        self._start_delete([info.path for info in infos])
        return "break"

    def delete_selected_duplicates(self, event=None):
        if self.busy:
            return "break"
        selection = list(self.dup_tree.selection())
        infos = self._selected_dup_infos()
        if not infos:
            messagebox.showinfo(APP_TITLE, "Сначала выделите дубликаты в таблице.")
            return "break"
        total = sum(info.size for info in infos)
        preview = []
        for iid in selection[:8]:
            try:
                info = self.dup_view[int(iid)]
                group = self.dup_tree.set(iid, "group")
            except (ValueError, IndexError, tk.TclError):
                continue
            preview.append("• группа %s: %s — %s" % (group, info.name, info.folder))
        if len(infos) > 8:
            preview.append("… и ещё %d" % (len(infos) - 8))
        text = ("Переместить в корзину %d файл(ов) общим размером %s?\n\n%s\n\n"
                "Файлы будут перемещены в корзину Windows и останутся доступны "
                "для восстановления.\nУдаление поддерживается только для локальных "
                "дисков.\n\nПродолжить?"
                % (len(infos), core.format_size(total), "\n".join(preview)))
        if not messagebox.askyesno(APP_TITLE, text, icon=messagebox.WARNING,
                                   default=messagebox.NO):
            return "break"
        self._start_delete([info.path for info in infos])
        return "break"

    def _delete_worker(self, paths) -> None:
        try:
            recycled, errors = core.recycle_files(paths)
            self.q.put(("delete_done", recycled, errors))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка удаления в корзину: %s" % exc))

    def _on_delete_done(self, recycled, errors) -> None:
        self._set_busy(False)
        gone = {os.path.normcase(path) for path in recycled}
        had_duplicates = bool(self.duplicate_groups)
        if gone:
            self.files = [f for f in self.files if os.path.normcase(f.path) not in gone]
            self._apply_result_filters()
            if had_duplicates:
                groups = []
                for group in self.duplicate_groups:
                    kept = [f for f in group.files if os.path.normcase(f.path) not in gone]
                    if len(kept) >= 2:
                        groups.append(core.DuplicateGroup(group.key, kept, group.digest))
                self.duplicate_groups = groups
                self._render_duplicates()
                if not groups and self.sort_source_var.get() in ("dup_selection", "dup_all"):
                    self.sort_source_var.set("all")
                elif (self.sort_source_var.get() == "dup_selection"
                      and not self._selected_dup_infos()):
                    self.sort_source_var.set("dup_all")
                if not groups:
                    self.dup_summary.config(
                        text="Файлы перемещены в корзину. Дубликатов больше не найдено.")
            self._refresh_source_counts()
            self._invalidate_plan()
        lines = ["Перемещено в корзину: %d" % len(recycled)]
        if errors:
            lines.append("Не удалось удалить: %d" % len(errors))
            for path, err in errors[:7]:
                lines.append("• %s — %s" % (os.path.basename(path), err))
            if len(errors) > 7:
                lines.append("… и ещё %d" % (len(errors) - 7))
        text = "\n".join(lines)
        self._set_status(text.replace("\n", " · "))
        if errors:
            messagebox.showwarning(APP_TITLE, text)
        else:
            messagebox.showinfo(APP_TITLE, text)

    def export_duplicates(self) -> None:
        if not self.duplicate_groups:
            messagebox.showinfo(APP_TITLE, "Дубликаты не найдены — сначала выполните поиск.")
            return
        initial = "FileHunter_duplicates_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M")
        path = filedialog.asksaveasfilename(
            title="Экспорт списка дубликатов",
            defaultextension=".csv",
            initialfile=initial,
            filetypes=[("CSV для Excel", "*.csv"), ("Текст с табуляцией", "*.txt")])
        if not path:
            return
        try:
            rows = core.duplicate_export_rows(self.duplicate_groups)
            count = core.export_table(path, core.DUPLICATE_EXPORT_HEADERS, rows)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось сохранить файл:\n%s" % exc)
            return
        self._set_status("Экспортировано строк дубликатов: %d → %s" % (count, path))
        messagebox.showinfo(APP_TITLE, "Экспортировано строк: %d\n\n%s" % (count, path))

    def _goto_sort_duplicates(self) -> None:
        if self._selected_dup_infos():
            self.sort_source_var.set("dup_selection")
        elif self.duplicate_groups:
            self.sort_source_var.set("dup_all")
        else:
            messagebox.showinfo(APP_TITLE, "Сначала найдите дубликаты.")
            return
        self._refresh_source_counts()
        self._invalidate_plan()
        self.nb.select(self.tab_sort)
        self.dest_entry.focus_set()

    # ------------------------------------------------------------------
    # Таблица результатов
    # ------------------------------------------------------------------

    _SORT_KEYS = {
        "name": lambda f: f.name.lower(),
        "ext": lambda f: f.ext,
        "size": lambda f: f.size,
        "mtime": lambda f: f.mtime,
        "ctime": lambda f: f.ctime,
        "folder": lambda f: f.folder.lower(),
    }

    def _sort_results(self, col: str) -> None:
        reverse = self.sort_state["col"] == col and not self.sort_state["reverse"]
        self.sort_state = {"col": col, "reverse": reverse}
        self.files.sort(key=self._SORT_KEYS[col], reverse=reverse)
        self._apply_result_filters()

    def _render_results(self) -> None:
        self._results_revision += 1
        tree = self.results
        tree.delete(*tree.get_children())
        rows = self.filtered_files if self.show_all_rows else self.filtered_files[:DISPLAY_LIMIT]
        self.view_rows = rows
        for i, f in enumerate(rows):
            matched = os.path.normcase(f.path) in self._keyword_matches
            tags = ("match",) if matched else (("odd",) if i % 2 else ())
            tree.insert("", "end", iid=str(i),
                        values=(f.name, f.ext or "—", core.format_size(f.size),
                                core.format_time(f.mtime), core.format_time(f.ctime), f.folder),
                        tags=tags)
        self._update_result_status()
        self._reset_preview()

    def _update_result_status(self) -> None:
        total = len(self.files)
        visible = len(self.filtered_files)
        if total == 0:
            try:
                self.btn_show_rows.config(text="Показать все строки", state="disabled")
            except tk.TclError:
                pass
            self._set_status("Ничего не найдено" + (" (сканирование идёт…)" if self.busy else ""))
            return
        if visible == 0:
            try:
                self.btn_show_rows.config(text="Показать все строки", state="disabled")
            except tk.TclError:
                pass
            text = "Найдено: %d, но фильтры скрыли все файлы" % total
            if self._hidden_system_count:
                text += " · системных скрыто: %d" % self._hidden_system_count
            self._set_status(text)
            return
        size = sum(f.size for f in self.filtered_files)
        if visible == total:
            text = "Найдено: %d · %s" % (total, core.format_size(size))
        else:
            text = "Найдено: %d · после фильтров: %d · %s" % (
                total, visible, core.format_size(size))
        if self._hidden_system_count:
            text += " · системных скрыто: %d" % self._hidden_system_count
        if self._keyword_query:
            text += " · совпадений: %d" % len(self._keyword_matches)
        if len(self.view_rows) < visible:
            text += " · в таблице первые %d" % len(self.view_rows)
        if self.last_name_query:
            text += " · имя: «%s»" % self.last_name_query
        if self.search_seconds:
            text += " · %.1f с" % self.search_seconds
        sel = self._selected_infos()
        if sel:
            text += " · выделено: %d (%s)" % (len(sel), core.format_size(sum(f.size for f in sel)))
        self._set_status(text)
        try:
            if visible > DISPLAY_LIMIT and not self.show_all_rows:
                self.btn_show_rows.config(text="Показать все строки (%d)" % visible, state="normal")
            elif self.show_all_rows and visible > DISPLAY_LIMIT:
                self.btn_show_rows.config(text="Показаны все строки", state="disabled")
            else:
                self.btn_show_rows.config(text="Показать все строки", state="disabled")
        except tk.TclError:
            pass

    def _selected_infos(self) -> list:
        out = []
        for iid in self.results.selection():
            try:
                out.append(self.view_rows[int(iid)])
            except (ValueError, IndexError):
                pass
        return out

    def _on_results_select(self, event=None) -> None:
        self._update_result_status()
        self._refresh_source_counts()
        self._invalidate_plan()
        self._update_preview_for_selection()

    def _toggle_preview(self) -> None:
        self._preview_request_id += 1
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except tk.TclError:
                pass
            self._preview_after_id = None
        if self.preview_var.get():
            try:
                self.preview_panel.pack(side="right", fill="y", padx=(6, 0),
                                        before=self.results_wrap)
            except tk.TclError:
                pass
            self._update_preview_for_selection()
        else:
            self.preview_panel.pack_forget()

    def _update_preview_for_selection(self) -> None:
        if not self.preview_var.get():
            return
        infos = self._selected_infos()
        if not infos:
            self._reset_preview()
            return
        self._schedule_preview("search", infos[0], len(infos))

    def _update_dup_preview(self) -> None:
        if not self.dup_preview_var.get():
            return
        infos = self._selected_dup_infos()
        if not infos:
            self._reset_dup_preview()
            return
        self._schedule_preview("dups", infos[0], len(infos))

    def _toggle_dup_preview(self) -> None:
        if self._preview_source == "dups":
            self._preview_request_id += 1
        if self.dup_preview_var.get():
            try:
                self.dup_preview_panel.pack(side="right", fill="y", padx=(6, 0),
                                            before=self.dup_wrap)
            except tk.TclError:
                pass
            self._update_dup_preview()
        else:
            self.dup_preview_panel.pack_forget()

    def _schedule_preview(self, source: str, info, count: int) -> None:
        self._preview_request_id += 1
        request_id = self._preview_request_id
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except tk.TclError:
                pass
        self._preview_after_id = self.after(
            160, lambda: self._start_preview_job(request_id, source, info, count))

    def _start_preview_job(self, request_id: int, source: str, info, count: int) -> None:
        self._preview_after_id = None
        enabled = self.preview_var.get() if source == "search" else self.dup_preview_var.get()
        if request_id != self._preview_request_id or not enabled:
            return
        self._preview_source = source
        self._show_preview_loading(source, info, count)
        self.update_idletasks()
        image = self.preview_image if source == "search" else self.dup_preview_image
        try:
            available = image.winfo_height() - 8
        except tk.TclError:
            available = preview.THUMB_SIZE[0]
        side = max(120, min(preview.THUMB_SIZE[0], available))
        size = (side, side)
        self._ensure_preview_worker()
        try:
            while True:
                self._preview_queue.get_nowait()
        except queue.Empty:
            pass
        self._preview_queue.put((request_id, source, info, count, size))

    def _ensure_preview_worker(self) -> None:
        if self._preview_worker_started:
            return
        self._preview_worker_started = True
        threading.Thread(target=self._preview_worker_loop, daemon=True).start()

    def _preview_worker_loop(self) -> None:
        while True:
            request_id, source, info, count, size = self._preview_queue.get()
            while True:
                try:
                    request_id, source, info, count, size = self._preview_queue.get_nowait()
                except queue.Empty:
                    break
            try:
                data = preview.render_preview(info.path, size)
                data["details"] = preview.file_details(info.path)
                self.q.put(("preview_done", request_id, source, info, count, data))
            except Exception as exc:  # noqa: BLE001
                self.q.put(("preview_done", request_id, source, info, count,
                            {"kind": "none",
                             "text": "Не удалось построить превью:\n%s" % exc}))

    def _preview_widgets(self, source: str) -> tuple:
        if source == "dups":
            return (self.dup_preview_image, self.dup_preview_text_frame,
                    self.dup_preview_text, self.dup_preview_info)
        return (self.preview_image, self.preview_text_frame,
                self.preview_text, self.preview_info)

    def _preview_info_text(self, info, count: int, details: dict = None) -> str:
        lines = []
        if count > 1:
            lines.append("Выбрано файлов: %d · показан первый" % count)
        lines.append(info.name)
        lines.append("%s · %s · изменён %s" % (
            core.format_size(info.size), core.category_of(info.ext),
            core.format_time(info.mtime)))
        for line in preview.format_details(details or {}):
            lines.append(line)
        lines.append(info.folder)
        return "\n".join(lines)

    def _show_preview_loading(self, source: str, info, count: int) -> None:
        image, text_frame, _text, info_label = self._preview_widgets(source)
        if source == "dups":
            self._dup_preview_photo = None
        else:
            self._preview_photo = None
        try:
            text_frame.grid_remove()
            image.grid()
            image.configure(image="", text="Загрузка превью…", compound="none")
            info_label.config(text=self._preview_info_text(info, count))
        except tk.TclError:
            pass

    def _render_file_preview(self, source: str, info, count: int, data: dict) -> None:
        image, text_frame, text, info_label = self._preview_widgets(source)
        kind = data.get("kind")
        try:
            info_label.config(text=self._preview_info_text(info, count, data.get("details")))
            if kind in ("image", "icon"):
                ppm = data.get("ppm") or b""
                try:
                    photo = tk.PhotoImage(data=ppm)
                except tk.TclError:
                    photo = None
                if photo is None:
                    if source == "dups":
                        self._dup_preview_photo = None
                    else:
                        self._preview_photo = None
                    text_frame.grid_remove()
                    image.grid()
                    image.configure(image="", text="Не удалось показать изображение.",
                                    compound="none")
                    return
                if source == "dups":
                    self._dup_preview_photo = photo
                else:
                    self._preview_photo = photo
                text_frame.grid_remove()
                image.grid()
                note = ("Превью недоступно — показан значок типа файла."
                        if kind == "icon" else "")
                image.configure(image=photo, text=note, compound="top")
            elif kind == "text":
                if source == "dups":
                    self._dup_preview_photo = None
                else:
                    self._preview_photo = None
                image.grid_remove()
                text_frame.grid()
                text.configure(state="normal")
                text.delete("1.0", "end")
                text.insert("1.0", data.get("text") or "")
                text.configure(state="disabled")
                text.yview_moveto(0)
            else:
                if source == "dups":
                    self._dup_preview_photo = None
                else:
                    self._preview_photo = None
                text_frame.grid_remove()
                image.grid()
                image.configure(image="", text=data.get("text") or "Превью недоступно.",
                                compound="none")
        except tk.TclError:
            pass

    def _on_preview_done(self, request_id, source, info, count, data) -> None:
        if request_id != self._preview_request_id or source != self._preview_source:
            return
        enabled = self.preview_var.get() if source == "search" else self.dup_preview_var.get()
        if not enabled:
            return
        self._render_file_preview(source, info, count, data)

    def _reset_preview(self) -> None:
        self._preview_request_id += 1
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except tk.TclError:
                pass
            self._preview_after_id = None
        self._preview_photo = None
        try:
            self.preview_text_frame.grid_remove()
            self.preview_image.grid()
            self.preview_image.configure(
                image="", text="Выберите файл в таблице,\nчтобы увидеть превью.",
                compound="none")
            self.preview_info.config(text="Фото, PDF, документы, видео и текст")
        except (AttributeError, tk.TclError):
            pass

    def _reset_dup_preview(self) -> None:
        if self._preview_source == "dups":
            self._preview_request_id += 1
        self._dup_preview_photo = None
        try:
            self.dup_preview_text_frame.grid_remove()
            self.dup_preview_image.grid()
            self.dup_preview_image.configure(
                image="", text="Выберите дубликат в таблице,\nчтобы увидеть превью.",
                compound="none")
            self.dup_preview_info.config(text="Фото, PDF, документы, видео и текст")
        except (AttributeError, tk.TclError):
            pass

    def _select_all(self, event=None):
        self.results.selection_set(self.results.get_children())
        return "break"

    def _show_menu(self, event) -> None:
        iid = self.results.identify_row(event.y)
        if iid and iid not in self.results.selection():
            self.results.selection_set(iid)
        self.menu.tk_popup(event.x_root, event.y_root)

    def select_duplicate_results(self) -> None:
        """Оставляет по одному оригиналу в каждой группе, выбирая остальные копии."""
        if self.busy:
            return
        rows = list(self.view_rows)
        if not rows:
            messagebox.showinfo(APP_TITLE, "Сначала выполните поиск — в таблице нет файлов.")
            return
        self.cancel_requested = False
        revision = self._results_revision
        self.btn_cancel.config(state="normal")
        self._set_busy(True, "Поиск дубликатов в результатах…")
        threading.Thread(target=self._select_dups_worker, args=(rows, revision),
                         daemon=True).start()

    def _select_dups_worker(self, rows, revision) -> None:
        last_progress = [0.0]

        def cancel():
            return self.cancel_requested

        def progress(done, total):
            now = time.time()
            if done >= total or now - last_progress[0] >= 0.25:
                last_progress[0] = now
                self.q.put(("select_dups_progress", done, total))

        try:
            copies, groups = core.select_duplicate_copies(
                rows, mode="hash", min_size=1, cancel=cancel, progress=progress)
            self.q.put(("select_dups_done", copies, groups, self.cancel_requested, revision))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка выбора дубликатов: %s" % exc))

    def _on_select_dups_done(self, copies, groups, cancelled, revision) -> None:
        self.btn_cancel.config(state="disabled")
        self._set_busy(False)
        if cancelled:
            self._set_status("Выбор дубликатов отменён — выделение не изменено")
            return
        if revision != self._results_revision:
            self._set_status("Список результатов изменился — повторите выбор дубликатов")
            return
        copy_ids = {id(info) for info in copies}
        iids = [str(i) for i, info in enumerate(self.view_rows) if id(info) in copy_ids]
        self.results.selection_remove(*self.results.selection())
        if iids:
            self.results.selection_set(*iids)
            self.results.focus(iids[0])
            self.results.see(iids[0])
        self._update_result_status()
        self._refresh_source_counts()
        self._invalidate_plan()
        if groups:
            total_files = sum(group.count for group in groups)
            extra_size = sum(group.size * (group.count - 1) for group in groups)
            note = ("Выбрано копий: %d из %d · групп: %d · можно освободить %s"
                    % (len(copies), total_files, len(groups), core.format_size(extra_size)))
            if len(self.view_rows) < len(self.filtered_files):
                note += " · учтены строки таблицы: %d из %d" % (
                    len(self.view_rows), len(self.filtered_files))
        else:
            note = "Дубликатов не найдено — выделение снято"
            if len(self.view_rows) < len(self.filtered_files):
                note += " · показаны строки: %d из %d — нажмите «Показать все строки»" % (
                    len(self.view_rows), len(self.filtered_files))
        self.after_idle(lambda: self._set_status(note))

    def clear_results_selection(self) -> None:
        if self.busy:
            return
        if self.results.selection():
            self.results.selection_remove(*self.results.selection())
        self._update_result_status()
        self._refresh_source_counts()
        self._invalidate_plan()

    # ------------------------------------------------------------------
    # Действия с файлами
    # ------------------------------------------------------------------

    def _reveal_path(self, path: str) -> None:
        path = path.replace('"', "")
        try:
            subprocess.Popen('explorer /select,"%s"' % path)
        except Exception:
            try:
                os.startfile(os.path.dirname(path))
            except OSError as exc:
                messagebox.showerror(APP_TITLE, "Не удалось открыть проводник:\n%s" % exc)

    def _open_in_explorer(self, infos) -> None:
        if not infos:
            messagebox.showinfo(APP_TITLE, "Выберите файл в таблице.")
            return
        self._reveal_path(infos[0].path)

    def _open_files(self) -> None:
        infos = self._selected_infos()
        if not infos:
            messagebox.showinfo(APP_TITLE, "Выберите файл в таблице.")
            return
        if len(infos) > 10 and not self.selftest:
            if not messagebox.askyesno(APP_TITLE, "Открыть %d файлов?" % len(infos)):
                return
        opened = 0
        for f in infos:
            try:
                os.startfile(f.path)
                opened += 1
            except OSError:
                pass
        if opened != len(infos):
            messagebox.showwarning(APP_TITLE, "Открыто файлов: %d из %d" % (opened, len(infos)))

    def _copy_paths(self) -> None:
        infos = self._selected_infos()
        if not infos:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(f.path for f in infos))
        self._set_status("Скопировано путей: %d" % len(infos))

    def _copy_names(self) -> None:
        infos = self._selected_infos()
        if not infos:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(f.name for f in infos))
        self._set_status("Скопировано имён файлов: %d" % len(infos))

    def add_selected_to_favorites(self) -> None:
        if self.busy:
            return
        infos = self._selected_infos()
        if not infos:
            messagebox.showinfo(APP_TITLE, "Выберите файл в таблице.")
            return
        self._set_busy(True, "Копирование в избранное…")
        threading.Thread(target=self._favorites_worker, args=(list(infos),),
                         daemon=True).start()

    def _favorites_worker(self, infos) -> None:
        try:
            result, destination = core.copy_to_favorites(infos)
            self.q.put(("favorites_done", result, destination))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Не удалось скопировать в избранное: %s" % exc))

    def _on_favorites_done(self, result, destination) -> None:
        self._set_busy(False)
        copied = len(result.done)
        skipped = len(result.skipped)
        lines = []
        if copied:
            lines.append("Скопировано в избранное: %d" % copied)
        elif not skipped and not result.errors:
            lines.append("Файлы уже находятся в папке избранного")
        else:
            lines.append("Скопировано в избранное: 0")
        if skipped:
            lines.append("Пропущено: %d" % skipped)
        if result.errors:
            lines.append("Ошибок: %d" % len(result.errors))
            for op, err in result.errors[:5]:
                lines.append("• %s — %s" % (os.path.basename(op.src), err))
            if len(result.errors) > 5:
                lines.append("… и ещё %d" % (len(result.errors) - 5))
        lines.append("Папка: %s" % destination)
        text = "\n".join(lines)
        self._set_status(text.replace("\n", " · "))
        if result.errors:
            messagebox.showwarning(APP_TITLE, text)
        else:
            messagebox.showinfo(APP_TITLE, text)

    def open_favorites_folder(self) -> None:
        try:
            destination = core.favorites_folder(create=True)
            os.startfile(destination)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, "Не удалось открыть папку избранного:\n%s" % exc)

    # ------------------------------------------------------------------
    # Вкладка «Перенос и сортировка»
    # ------------------------------------------------------------------

    def _refresh_source_counts(self) -> None:
        try:
            self.rb_all.config(text="Все в текущем списке (%d)" % len(self.filtered_files))
            self.rb_sel.config(text="Только выделенные (%d)" % len(self._selected_infos()))
            self.rb_dup_sel.config(text="Выбранные дубликаты (%d)"
                                   % len(self._selected_dup_infos()))
            self.rb_dup_all.config(text="Все найденные дубликаты (%d)"
                                   % sum(group.count for group in self.duplicate_groups))
        except tk.TclError:
            pass

    def _invalidate_duplicates(self) -> None:
        if not self.duplicate_groups:
            return
        self.duplicate_groups = []
        self.dup_view = []
        try:
            self.dup_tree.delete(*self.dup_tree.get_children())
            self.dup_summary.config(text="Список дубликатов устарел после операции — выполните поиск заново")
        except tk.TclError:
            pass
        if self.sort_source_var.get() in ("dup_selection", "dup_all"):
            self.sort_source_var.set("all")
        self._refresh_source_counts()

    def _on_source_changed(self) -> None:
        self._invalidate_plan()

    def _on_in_place_toggle(self) -> None:
        state = "disabled" if self.in_place_var.get() else "normal"
        self.dest_entry.config(state=state)
        self.dest_browse_btn.config(state=state)
        self._invalidate_plan()

    def _insert_var(self, var: str) -> None:
        try:
            idx = self.template_entry.index("insert")
            self.template_entry.insert(idx, "{%s}" % var)
        except tk.TclError:
            self.template_var.set(self.template_var.get() + "{%s}" % var)

    def _set_template(self, tpl: str) -> None:
        self.template_var.set(tpl)
        try:
            self.template_entry.icursor("end")
        except tk.TclError:
            pass

    def _invalidate_plan(self, *_args) -> None:
        if not self.plan_stale:
            self.plan_stale = True
            try:
                self.summary_label.config(text="Настройки изменились — нажмите «Предпросмотр».")
            except tk.TclError:
                pass

    def _files_for_sort(self) -> list:
        source = self.sort_source_var.get()
        if source == "selection":
            return self._selected_infos()
        if source == "dup_selection":
            return self._selected_dup_infos()
        if source == "dup_all":
            return [info for group in self.duplicate_groups for info in group.files]
        return list(self.filtered_files)

    def _current_dest(self):
        return self.dest_var.get().strip().strip('"'), bool(self.in_place_var.get())

    def _current_policy(self) -> str:
        title = self.policy_var.get()
        for key, t in core.POLICY_TITLES:
            if t == title:
                return key
        return core.POLICY_RENAME

    def _sort_date_field(self) -> str:
        return "mtime" if self.sort_field_var.get() == FIELD_TITLES[0] else "ctime"

    def _goto_sort_selected(self) -> None:
        if not self._selected_infos():
            messagebox.showinfo(APP_TITLE, "Сначала выделите файлы в таблице результатов.")
            return
        self.sort_source_var.set("selection")
        self._refresh_source_counts()
        self._invalidate_plan()
        self.nb.select(self.tab_sort)
        self.dest_entry.focus_set()

    def _goto_sort_all(self) -> None:
        if not self.filtered_files:
            messagebox.showinfo(APP_TITLE, "В текущем списке нет файлов — сначала выполните поиск "
                                           "или измените фильтры.")
            return
        self.sort_source_var.set("all")
        self._refresh_source_counts()
        self._invalidate_plan()
        self.nb.select(self.tab_sort)
        self.dest_entry.focus_set()

    def _open_dest_folder(self) -> None:
        dest, in_place = self._current_dest()
        if in_place:
            messagebox.showinfo(APP_TITLE, "Режим «на месте»: подпапки создаются рядом с исходными файлами.")
            return
        if dest and os.path.isdir(dest):
            os.startfile(dest)
        else:
            messagebox.showwarning(APP_TITLE, "Папка назначения ещё не существует.")

    # --- план ----------------------------------------------------------

    def run_preview(self) -> None:
        if self.busy:
            return
        files = self._files_for_sort()
        if not files:
            messagebox.showinfo(APP_TITLE, "Сначала выполните поиск или выделите файлы (вкладка «Поиск»).")
            return
        dest, in_place = self._current_dest()
        if not in_place and not dest:
            messagebox.showerror(APP_TITLE, "Укажите папку назначения или включите режим «на месте».")
            return
        params = (dest, in_place, self.template_var.get(), self._current_policy(), self._sort_date_field())
        self._set_busy(True, "Построение плана…")
        threading.Thread(target=self._preview_worker, args=(files, params), daemon=True).start()

    def _preview_worker(self, files, params) -> None:
        dest, in_place, template, policy, date_field = params
        try:
            ops = core.plan_operations(files, None if in_place else dest, template, in_place,
                                       date_field, policy, tag_reader=audio_tags.read_tags,
                                       progress=lambda i, t: self.q.put(("plan_progress", i, t)))
            self.q.put(("plan_done", ops))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Не удалось построить план: %s" % exc))

    def _on_plan_done(self, ops) -> None:
        self.current_ops = ops
        self.plan_stale = False
        self._set_busy(False)
        self._render_preview()

    def _render_preview(self) -> None:
        ops = self.current_ops
        tree = self.preview
        tree.delete(*tree.get_children())
        for i, op in enumerate(ops[:PREVIEW_LIMIT]):
            tree.insert("", "end", iid=str(i),
                        values=(os.path.dirname(op.src), os.path.basename(op.src), op.dst, op.note),
                        tags=(op.status,) if op.status in ("skip", "same", "rename", "overwrite") else ())
        counts = {}
        for op in ops:
            counts[op.status] = counts.get(op.status, 0) + 1
        run = sum(1 for op in ops if op.will_run)
        parts = ["Всего: %d" % len(ops), "к выполнению: %d" % run]
        if counts.get("rename"):
            parts.append("переименований: %d" % counts["rename"])
        if counts.get("overwrite"):
            parts.append("замен: %d" % counts["overwrite"])
        if counts.get("skip"):
            parts.append("пропусков: %d" % counts["skip"])
        if counts.get("same"):
            parts.append("уже на месте: %d" % counts["same"])
        dest, in_place = self._current_dest()
        parts.append("режим: «на месте»" if in_place else "→ %s" % (dest or "?"))
        self.summary_label.config(text=" · ".join(parts))
        verb = "переносу" if self.mode_var.get() == "move" else "копированию"
        self._set_status("План готов: %d файл(ов) к %s%s" % (run, verb, "" if not counts.get("skip") else ", пропуск: %d" % counts["skip"]))

    def _on_preview_double(self, event) -> None:
        iid = self.preview.identify_row(event.y)
        if not iid:
            return
        idx = int(iid)
        if idx < len(self.current_ops):
            op = self.current_ops[idx]
            self._reveal_path(op.dst if os.path.exists(op.dst) else op.src)

    # --- выполнение ----------------------------------------------------

    def run_execute(self) -> None:
        if self.busy:
            return
        files = self._files_for_sort()
        if not files:
            messagebox.showinfo(APP_TITLE, "Сначала выполните поиск или выделите файлы.")
            return
        dest, in_place = self._current_dest()
        if not in_place and not dest:
            messagebox.showerror(APP_TITLE, "Укажите папку назначения или включите режим «на месте».")
            return
        if not in_place:
            self._settings.set("dest_folder", os.path.normpath(dest))
        if not in_place and not os.path.isdir(dest):
            if not messagebox.askyesno(APP_TITLE, "Папки\n%s\nещё нет. Создать её?" % dest):
                return
            try:
                os.makedirs(dest, exist_ok=True)
            except OSError as exc:
                messagebox.showerror(APP_TITLE, "Не удалось создать папку:\n%s" % exc)
                return
        self._exec_params = (files, dest, in_place, self.template_var.get(),
                             self._current_policy(), self._sort_date_field(), self.mode_var.get())
        self._set_busy(True, "Подготовка…")
        threading.Thread(target=self._prepare_execute_worker, daemon=True).start()

    def _prepare_execute_worker(self) -> None:
        files, dest, in_place, template, policy, date_field, _mode = self._exec_params
        try:
            ops = core.plan_operations(files, None if in_place else dest, template, in_place,
                                       date_field, policy, tag_reader=audio_tags.read_tags,
                                       progress=lambda i, t: self.q.put(("plan_progress", i, t)))
            self.q.put(("exec_ready", ops))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Не удалось построить план: %s" % exc))

    def _on_exec_ready(self, ops) -> None:
        files, dest, in_place, template, policy, date_field, mode = self._exec_params
        to_run = [op for op in ops if op.will_run]
        self.current_ops = ops
        self.plan_stale = False
        if not to_run:
            self._set_busy(False)
            self._render_preview()
            messagebox.showinfo(APP_TITLE, "Нечего выполнять: все файлы уже на месте или пропускаются.")
            return
        ren = sum(1 for op in to_run if op.status == "rename")
        over = sum(1 for op in to_run if op.status == "overwrite")
        verb = "переместить" if mode == "move" else "скопировать"
        where = "в подпапки рядом с исходными файлами" if in_place else "в папку:\n%s" % dest
        text = "Готовы %s %d файл(ов) %s.\n\nПереименований: %d · замен: %d" % (verb, len(to_run), where, ren, over)
        if over:
            text += "\n\nВНИМАНИЕ: существующие файлы будут перезаписаны безвозвратно."
        if not messagebox.askyesno(APP_TITLE, text + "\n\nПродолжить?"):
            self._set_busy(False)
            self._render_preview()
            return
        self._render_preview()
        self._set_busy(True, "Выполняется…")
        threading.Thread(target=self._execute_worker, args=(ops, mode), daemon=True).start()

    def _execute_worker(self, ops, mode) -> None:
        try:
            result = core.execute_operations(ops, mode,
                                             progress=lambda i, t: self.q.put(("exec_progress", i, t)))
            self.q.put(("exec_done", result, mode))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка выполнения: %s" % exc))

    def _on_exec_done(self, result, mode) -> None:
        self._set_busy(False)
        moved = {os.path.normcase(op.src) for op in result.done}
        if mode == "move" and moved:
            self.files = [f for f in self.files
                          if os.path.normcase(f.path) not in moved]
            self._apply_result_filters()
            self.last_undo_ops = list(result.done)
        if result.done:
            self._invalidate_duplicates()
        self._refresh_undo_button()
        self._refresh_source_counts()
        self._invalidate_plan()
        lines = [("Перенесено: %d" % len(result.done)) if mode == "move" else ("Скопировано: %d" % len(result.done))]
        if result.skipped:
            lines.append("Пропущено: %d" % len(result.skipped))
        if result.errors:
            lines.append("Ошибок: %d" % len(result.errors))
            for op, err in result.errors[:7]:
                lines.append("• %s — %s" % (os.path.basename(op.src), err))
            if len(result.errors) > 7:
                lines.append("… и ещё %d" % (len(result.errors) - 7))
        text = "\n".join(lines)
        self._set_status(text.replace("\n", " · "))
        if result.errors:
            messagebox.showwarning(APP_TITLE, text)
        else:
            messagebox.showinfo(APP_TITLE, text)

    # --- отмена --------------------------------------------------------

    def run_undo(self) -> None:
        if self.busy or not self.last_undo_ops:
            return
        n = len(self.last_undo_ops)
        if not messagebox.askyesno(APP_TITLE, "Вернуть обратно %d файл(ов) на прежние места?" % n):
            return
        self._set_busy(True, "Отмена переноса…")
        threading.Thread(target=self._undo_worker, args=(list(self.last_undo_ops),), daemon=True).start()

    def _undo_worker(self, ops) -> None:
        try:
            restored, errors = core.undo_moves(ops, progress=lambda i, t: self.q.put(("exec_progress", i, t)))
            self.q.put(("undo_done", restored, errors))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", "Ошибка отмены: %s" % exc))

    def _on_undo_done(self, restored, errors) -> None:
        self._set_busy(False)
        self.last_undo_ops = [op for op, _msg in errors]
        self._refresh_undo_button()
        have = {f.path for f in self.files}
        added = 0
        for op in restored:
            if op.src in have:
                continue
            try:
                st = os.stat(op.src)
                birth = getattr(st, "st_birthtime", None)
                if birth is None:
                    birth = st.st_ctime
                self.files.append(core.FileInfo(
                    op.src, st.st_size, st.st_mtime, float(birth),
                    int(getattr(st, "st_file_attributes", 0))))
                added += 1
            except OSError:
                pass
        if added:
            self._apply_result_filters()
        if restored:
            self._invalidate_duplicates()
        self._refresh_source_counts()
        self._invalidate_plan()
        lines = ["Возвращено на место: %d" % len(restored)]
        if errors:
            lines.append("Не удалось вернуть: %d" % len(errors))
            for op, err in errors[:5]:
                lines.append("• %s — %s" % (os.path.basename(op.dst), err))
        text = "\n".join(lines)
        self._set_status(text.replace("\n", " · "))
        if errors:
            messagebox.showwarning(APP_TITLE, text)
        else:
            messagebox.showinfo(APP_TITLE, text)

    # ------------------------------------------------------------------
    # Самотест (python app.py --selftest)
    # ------------------------------------------------------------------

    def run_selftest(self) -> None:
        self.selftest = True
        try:
            tmp = tempfile.mkdtemp(prefix="filehunter_selftest_")
            self._selftest_export_dir = tempfile.mkdtemp(prefix="filehunter_selftest_export_")
            os.makedirs(os.path.join(tmp, "a"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "b"), exist_ok=True)
            for rel in ("a/song one.mp3", "b/song two.flac", "b/project.flp", "b/note.txt"):
                with open(os.path.join(tmp, rel), "wb") as fh:
                    fh.write(b"x" * 10)
            self._selftest_tmp = tmp
            self.folder_var.set(tmp)
            self.dup_folder_var.set(tmp)
            self.type_var.set("Все файлы")
            self.period_var.set("За всё время")
            self.date_from_var.set("")
            self.date_to_var.set("")
            self.start_search()
            self._selftest_wait(lambda: not self.busy, self._selftest_step2)
        except Exception as exc:  # noqa: BLE001
            print("SELFTEST FAILED (подготовка): %s" % exc)
            self.after(10, self.destroy)

    def _selftest_wait(self, condition, then, tries: int = 50) -> None:
        if condition():
            then()
        elif tries <= 0:
            print("SELFTEST FAILED: превышено время ожидания (ждём %s)" %
                  getattr(then, "__name__", then))
            self.after(10, self.destroy)
        else:
            self.after(100, lambda: self._selftest_wait(condition, then, tries - 1))

    def _selftest_step2(self) -> None:
        try:
            assert len(self.files) == 4, "найдено %d файлов вместо 4" % len(self.files)
            assert len(self.view_rows) == 4, "в таблице %d строк вместо 4" % len(self.view_rows)
            self.keyword_var.set("song")
            self.only_matches_var.set(True)
            self._apply_result_filters()
            assert len(self.filtered_files) == 2, "по ключевому слову %d файлов вместо 2" % len(self.filtered_files)
            assert len(self._keyword_matches) == 2, "подсветка ключевого слова не сработала"
            self._reset_result_filters()
            assert len(self.filtered_files) == 4, "сброс фильтров не вернул 4 файла"
            assert not self._result_filters_active(), "фильтры не сброшены"
            self.result_type_vars["documents"].set(True)
            self._apply_result_filters()
            assert len(self.filtered_files) == 1 and self.filtered_files[0].name == "note.txt", \
                "фильтр по типу «Документы» не сработал"
            assert len(self._files_for_sort()) == 1, "перенос не учёл фильтр результатов"
            self._reset_result_filters()
            self.name_var.set("song")
            self.start_search()
            self._selftest_wait(lambda: not self.busy, self._selftest_step2b)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step2b(self) -> None:
        try:
            assert len(self.files) == 2, "по имени найдено %d файлов вместо 2" % len(self.files)
            assert all("song" in f.name.casefold() for f in self.files), "фильтр по имени не сработал"
            export_path = os.path.join(self._selftest_export_dir, "selftest_export.csv")
            exported = core.export_files(self.files, export_path)
            assert exported == 2 and os.path.isfile(export_path), "не удался экспорт списка"
            self.name_var.set("")
            self.show_all_files()
            assert self.name_var.get() == "" and self.type_var.get() == "Все файлы"
            assert self.period_var.get() == "За всё время"
            self._selftest_wait(lambda: not self.busy, self._selftest_step2c)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step2c(self) -> None:
        try:
            assert len(self.view_rows) == 4, "перед выбором дублей %d строк вместо 4" % len(self.view_rows)
            note_index = next(i for i, f in enumerate(self.view_rows) if f.name == "note.txt")
            self.results.selection_set(str(note_index))
            self.results.focus(str(note_index))
            self._update_preview_for_selection()
            self._selftest_wait(
                lambda: "xxxxxxxxxx" in self.preview_text.get("1.0", "end"),
                self._selftest_step2d)
        except (AssertionError, StopIteration) as exc:
            print("SELFTEST FAILED (превью):", exc)
            self.after(10, self.destroy)

    def _selftest_step2d(self) -> None:
        try:
            preview_text = self.preview_text.get("1.0", "end").strip()
            assert "xxxxxxxxxx" in preview_text, "текстовое превью не появилось"
            assert self.preview_text_frame.grid_info(), "панель текстового превью скрыта"
            assert self._preview_photo is None, "для текста создана картинка"
            self.clear_results_selection()
            self.select_duplicate_results()
            self._selftest_wait(lambda: not self.busy, self._selftest_step2e)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step2e(self) -> None:
        try:
            selected = self._selected_infos()
            assert len(selected) == 3, "автовыбор оставил %d копий вместо 3" % len(selected)
            assert len(self.results.selection()) == 3, "выделено строк %d вместо 3" % len(self.results.selection())
            assert len({f.path for f in selected}) == 3, "автовыбор выделил один файл дважды"
            self._goto_sort_selected()
            assert self.sort_source_var.get() == "selection", "дубликаты не передались в «Перенос»"
            assert len(self._files_for_sort()) == 3, \
                "в перенос попало %d копий вместо 3" % len(self._files_for_sort())
            self.sort_source_var.set("all")
            self.clear_results_selection()
            assert not self._selected_infos(), "снятие выделения не сработало"
            self._selftest_wait(lambda: not self.busy, self._selftest_step3)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step3(self) -> None:
        try:
            assert len(self.files) == 4, "после «Вывести весь список» найдено %d вместо 4" % len(self.files)
            assert self.dup_folder_var.get() == self._selftest_tmp, "папка дублей не взялась из поиска"
            self.dup_type_var.set("Все файлы")
            self.dup_mode_var.set("hash")
            self.dup_skip_empty_var.set(True)
            self.start_duplicate_search()
            self._selftest_wait(lambda: not self.busy, self._selftest_step3b)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step3b(self) -> None:
        try:
            assert len(self.duplicate_groups) == 1, "групп дублей %d вместо 1" % len(self.duplicate_groups)
            assert self.duplicate_groups[0].count == 4, "в группе дублей %d файлов вместо 4" % self.duplicate_groups[0].count
            assert len(self.dup_view) == 4, "в таблице дублей %d строк вместо 4" % len(self.dup_view)
            export_path = os.path.join(self._selftest_export_dir, "selftest_duplicates.csv")
            rows = core.duplicate_export_rows(self.duplicate_groups)
            assert core.export_table(export_path, core.DUPLICATE_EXPORT_HEADERS, rows) == 4
            self.dup_tree.selection_set(self.dup_tree.get_children())
            assert "можно освободить" in self.dup_summary.cget("text"), \
                "в сводке дублей нет экономии места"
            self.dup_tree.selection_set(self.dup_tree.get_children())
            assert "можно освободить" in self.dup_summary.cget("text"), \
                "в сводке дублей нет экономии места"
            self.dup_preview_var.set(True)
            self._update_dup_preview()
            self._selftest_dup_preview_seen = False

            def _dup_preview_ready():
                try:
                    text = self.dup_preview_info.cget("text")
                    return bool(text.strip()) and "Фото" not in text
                except tk.TclError:
                    return False

            self._selftest_wait(_dup_preview_ready, self._selftest_step3c)
            return
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step3c(self) -> None:
        try:
            info_text = self.dup_preview_info.cget("text")
            assert info_text.strip(), "превью дубликата пусто"
            assert "Фото, PDF" not in info_text, "превью дубликата не отрисовалось"
            self._goto_sort_duplicates()
            assert self.sort_source_var.get() == "dup_selection", "дубли не передались в перенос"
            assert len(self._files_for_sort()) == 4, "в перенос попало %d дублей вместо 4" % len(self._files_for_sort())
            self.sort_source_var.set("all")
            self._refresh_source_counts()
            self.dest_var.set(os.path.join(self._selftest_tmp, "out"))
            self.template_var.set("{ext}")
            self.run_preview()
            self._selftest_wait(lambda: not self.busy and bool(self.current_ops), self._selftest_step4)
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
            self.after(10, self.destroy)

    def _selftest_step4(self) -> None:
        try:
            assert len(self.current_ops) == 4, "план содержит %d операций вместо 4" % len(self.current_ops)
            rows = self.preview.get_children()
            assert len(rows) == 4, "в предпросмотре %d строк вместо 4" % len(rows)
            targets = {op.dst for op in self.current_ops}
            assert len(targets) == 4, "цели операций не уникальны"
            assert all(os.path.isfile(op.src) for op in self.current_ops), "исходные файлы пропали"
            catalog_path = os.path.join(self._selftest_export_dir, "selftest_catalog.xlsx")
            self._selftest_catalog_path = catalog_path
            items = catalog.items_from_files(self.filtered_files, self._selftest_tmp)
            assert catalog.write_catalog(catalog.Catalog("Самотест", items), catalog_path) == 4
            loaded = catalog.read_catalog(catalog_path)
            assert loaded.count == 4, "каталог прочитан не полностью: %d" % loaded.count
            other_path = os.path.join(self._selftest_export_dir, "other.csv")
            core.export_table(other_path, ["Имя", "Размер (байт)"],
                              [["note.txt", 10], ["чужой.mkv", 7]])
            self.compare_catalogs = lambda: None  # диалоги в самотесте не открываем
            left = catalog.read_catalog(catalog_path)
            right = catalog.read_catalog(other_path)
            diff = catalog.compare_catalogs(left, right)
            only_right = [row.name for row in diff.of(catalog.STATUS_RIGHT)]
            same = [row.name for row in diff.of(catalog.STATUS_SAME)]
            assert only_right == ["чужой.mkv"], "сравнение не нашло файл только во втором: %r" % only_right
            assert "note.txt" in same, "общий файл не совпал"
            print("SELFTEST OK")
            self.selftest_ok = True
        except AssertionError as exc:
            print("SELFTEST FAILED:", exc)
        self.after(10, self.destroy)


def main() -> None:
    enable_dpi_awareness()
    app = App()
    if "--selftest" in sys.argv:
        app.withdraw()
        app.after(50, app.run_selftest)
        app.mainloop()
        sys.exit(0 if app.selftest_ok else 1)
    app.mainloop()


if __name__ == "__main__":
    main()
