"""Захват скриншотов реального приложения FileHunter в скине Material 3.

Запуск:
    python tools/capture_app_screens.py [--out-dir design/previews]

Скрипт работает полностью изолированно:
- ``APPDATA`` перенаправляется во временную папку ``tempfile.TemporaryDirectory``
  (настройки и файлы пользователя не затрагиваются);
- создаёт реалистичную демо-папку с документами, настоящими JPEG-изображениями
  (рисуются через Pillow), архивом, музыкой и дубликатами;
- выполняет настоящие ``start_search()``, ``start_duplicate_search()`` и
  ``run_preview()`` в цикле ``mainloop`` и ждёт завершения фоновых потоков;
- сохраняет скриншоты через ``PIL.ImageGrab`` с проверкой видимости окна и
  автоматическим переходом на Win32 ``PrintWindow`` (срабатывает даже под экраном
  блокировки Windows).
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import sys
import tempfile
import time
import tkinter as tk
import zipfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from PIL import Image, ImageDraw, ImageGrab

import app as app_module
import audio_tags
import core


PREVIEWS_DIR = os.path.join(REPO_ROOT, "design", "previews")


def grab_client_printwindow(hwnd: int, w: int, h: int) -> Image.Image:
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


def capture_window(root: tk.Tk, path: str) -> str:
    root.lift()
    root.update_idletasks()
    root.update()
    w, h = root.winfo_width(), root.winfo_height()
    # Win32 PrintWindow рисует клиентскую область напрямую из окна и не зависит
    # от lock-screen или перекрывающих окон; PPM-картинки и дочерние HWND уже видны.
    img = grab_client_printwindow(root.winfo_id(), w, h)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# Демо-данные
# ---------------------------------------------------------------------------

def _draw_landscape(path: str, top_rgb, bottom_rgb, sun_rgb, hill_rgb, seed_shift: int = 0) -> None:
    W, H = 900, 620
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / max(1, H - 1)
        col = tuple(int(top_rgb[i] + (bottom_rgb[i] - top_rgb[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = col
    d = ImageDraw.Draw(im)
    sx, sy = 660 + seed_shift, 210
    d.ellipse((sx - 72, sy - 72, sx + 72, sy + 72), fill=sun_rgb)
    # дальний и ближний холмы
    pts_far = [(0, H), (0, 400), (160, 340), (340, 390), (520, 320), (720, 370), (900, 330), (900, H)]
    d.polygon(pts_far, fill=(110, 128, 168) if seed_shift == 0 else (120, 150, 140))
    pts_near = [(0, H), (0, 480), (220, 430), (460, 500), (700, 440), (900, 490), (900, H)]
    d.polygon(pts_near, fill=hill_rgb)
    im.save(path, format="JPEG", quality=92)


def build_demo_data(base_dir: str) -> tuple[str, str]:
    data_dir = os.path.join(base_dir, "Входящие файлы")
    dest_dir = os.path.join(base_dir, "Сортированные")
    os.makedirs(os.path.join(data_dir, "Документы"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "Фото"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "Музыка"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "Проекты"), exist_ok=True)
    os.makedirs(dest_dir, exist_ok=True)

    # 1. Настоящие изображения: закат (с дублем в двух копиях) и горы
    jpg1 = os.path.join(data_dir, "закат_на_море.jpg")
    _draw_landscape(jpg1, (78, 110, 180), (244, 172, 138), (255, 232, 170), (62, 70, 110), seed_shift=0)
    for sub in (os.path.join(data_dir, "Фото", "закат_копия.jpg"),
                os.path.join(data_dir, "Фото", "фото_из_поездки.jpg")):
        with open(jpg1, "rb") as src, open(sub, "wb") as dst:
            dst.write(src.read())

    jpg2 = os.path.join(data_dir, "Фото", "горы_на_рассвете.jpg")
    _draw_landscape(jpg2, (130, 190, 214), (248, 214, 166), (255, 245, 200), (74, 112, 96), seed_shift=45)

    # 2. Текстовый отчёт и его дубликат
    report_lines = [
        "ОТЧЁТ О РАБОТЕ ЗА III КВАРТАЛ 2026 ГОДА",
        "Отдел аналитики и документооборота",
        "",
        "1. Основные показатели",
        "   - Обработано документов: 14 280 (+12% к прошлому периоду)",
        "   - Среднее время обработки заявки: 1.4 мин",
        "   - Доля автоматизированных операций: 68%",
        "",
        "2. Архивация и наведение порядка",
        "   Проведена ревизия сетевых папок, выявлены группы повторных копий.",
        "   Освобождено места на файловых серверах: 38.6 ГБ.",
        "",
        "3. Планы на следующий квартал",
        "   1) Перевести архив договоров в единую структуру по годам.",
        "   2) Настроить регулярный контроль дубликатов.",
        "   3) Обновить регламент именования файлов.",
    ]
    report_text = "\n".join(report_lines) + "\n"
    txt1 = os.path.join(data_dir, "Документы", "Отчёт_за_квартал.txt")
    with open(txt1, "w", encoding="utf-8") as fh:
        fh.write(report_text)
    with open(os.path.join(data_dir, "Отчёт_за_квартал_копия.txt"), "w", encoding="utf-8") as fh:
        fh.write(report_text)

    other_texts = {
        "Документы/Инструкция_пользователя.txt": "Руководство по работе с архивом документов.\n" * 25,
        "План_работ_на_декабрь.md": "# План работ\n\n- Проверить архивы\n- Упорядочить фотографии\n- Очистить дубликаты\n" * 6,
        "Заметки_о_поездке.txt": "Маршрут поездки и список вещей. Отличная поездка, много впечатлений.\n" * 12,
        "Проекты/script_helper.py": '"""Вспомогательный скрипт."""\n\n' + "def run_step():\n    return True\n\n" * 12,
        "Проекты/data_summary.csv": "Город;Количество;Сумма\n" + "Екатеринбург;12;5400\nКазань;8;3200\n" * 8,
    }
    for rel, content in other_texts.items():
        with open(os.path.join(data_dir, rel), "w", encoding="utf-8") as fh:
            fh.write(content)

    # 3. Архив и псевдо-аудио с ID3-тегом (непустые файлы)
    zip_path = os.path.join(data_dir, "Архив_документов.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("readme.txt", "Архив документов\n" * 40)
    mp3_path = os.path.join(data_dir, "Музыка", "evening_track.mp3")
    with open(mp3_path, "wb") as fh:
        fh.write(b"ID3\x03\x00\x00\x00\x00\x21\x00" + b"\x00" * 1000 + b"\xff\xfb" + b"\x90" * 4096)

    return data_dir, dest_dir


# ---------------------------------------------------------------------------
# Драйвер шагов на mainloop
# ---------------------------------------------------------------------------

class StepRunner:
    def __init__(self, root: tk.Tk, steps: list):
        self.root = root
        self.steps = list(steps)
        self.i = 0
        self.failed = None
        self._cond = None
        self._deadline = 0.0

    def start(self) -> None:
        self.root.after(300, self._next)

    def _next(self) -> None:
        if self.i >= len(self.steps):
            return
        step = self.steps[self.i]
        self.i += 1
        try:
            wait = step()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.failed = exc
            self.root.destroy()
            return
        if isinstance(wait, tuple) and wait and wait[0] == "wait":
            self._cond = wait[1]
            self._deadline = time.time() + float(wait[2])
            self.root.after(100, self._poll)
        else:
            self.root.after(60, self._next)

    def _poll(self) -> None:
        try:
            ready = bool(self._cond())
        except Exception:
            ready = False
        if ready:
            self.root.after(120, self._next)
        elif time.time() > self._deadline:
            print("StepRunner: timeout waiting on step #%d" % (self.i - 1))
            self.failed = TimeoutError("wait timeout at step %d" % (self.i - 1))
            self.root.destroy()
        else:
            self.root.after(100, self._poll)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Скриншоты реального приложения FileHunter")
    parser.add_argument("--out-dir", default=PREVIEWS_DIR)
    args = parser.parse_args(argv)
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    old_appdata = os.environ.get("APPDATA")
    saved_paths: list[str] = []

    with tempfile.TemporaryDirectory(prefix="fh_screens_") as tmp:
        try:
            appdata = os.path.join(tmp, "AppData_Roaming")
            os.makedirs(appdata, exist_ok=True)
            os.environ["APPDATA"] = appdata

            data_dir, dest_dir = build_demo_data(tmp)

            app_module.enable_dpi_awareness()
            app = app_module.App()
            app.selftest = True  # подавляем messagebox
            app.geometry("1280x840+30+20")
            app.attributes("-topmost", True)

            def grab(name: str) -> None:
                p = os.path.join(out_dir, name)
                capture_window(app, p)
                saved_paths.append(p)
                print("saved:", p, flush=True)

            def select_search_file(filename: str) -> None:
                idx = next(i for i, f in enumerate(app.view_rows) if f.name == filename)
                app.results.selection_clear()
                app.results.selection_set(str(idx))
                app.results.focus(str(idx))
                app.results.see(str(idx))
                app._on_results_select()

            steps = []

            # Поиск файлов
            def do_search():
                app.folder_var.set(data_dir)
                app.type_var.set("Все файлы")
                app.name_var.set("")
                app.period_var.set("За всё время")
                app.date_from_var.set("")
                app.date_to_var.set("")
                app.start_search()
                return ("wait", lambda: not app.busy and len(app.view_rows) >= 10, 20)
            steps.append(do_search)

            def check_search_and_toggle():
                assert len(app.files) >= 10, "ожидали >=10 файлов, получено %d" % len(app.files)
                select_search_file("Отчёт_за_квартал.txt")
                # Проверяем скрытие/показ панели превью на живом окне
                app.preview_var.set(False)
                app._toggle_preview()
                app.update_idletasks()
                assert app.preview_panel.winfo_manager() == "", "превью не скрылось"
                app.preview_var.set(True)
                app._toggle_preview()
                app.update_idletasks()
                assert app.preview_panel.winfo_manager() == "pack", "превью не вернулось"
                return ("wait", lambda: "ОТЧЁТ О РАБОТЕ" in app.preview_text.get("1.0", "end"), 15)
            steps.append(check_search_and_toggle)

            def make_sleep_step(ms):
                def _step():
                    t0 = time.time()
                    return ("wait", lambda: (time.time() - t0) * 1000.0 >= ms, (ms / 1000.0) + 5.0)
                return _step

            steps.append(make_sleep_step(500))
            steps.append(lambda: grab("app_search_light.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(500))
            steps.append(lambda: grab("app_search_dark.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(300))

            # Превью реального изображения на светлой и тёмной теме
            def select_image():
                select_search_file("закат_на_море.jpg")
                return ("wait", lambda: app._preview_photo is not None, 15)
            steps.append(select_image)
            steps.append(make_sleep_step(300))
            steps.append(lambda: grab("app_search_image_light.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(450))
            steps.append(lambda: grab("app_search_image_dark.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(250))

            # Дубликаты
            def do_dups():
                app.nb.select(app.tab_dups)
                app.dup_folder_var.set(data_dir)
                app.dup_mode_var.set("hash")
                app.dup_type_var.set("Все файлы")
                app.dup_skip_empty_var.set(True)
                app.start_duplicate_search()
                return ("wait", lambda: not app.busy and len(app.duplicate_groups) >= 2, 20)
            steps.append(do_dups)

            def select_dup():
                assert "можно освободить" in app.dup_summary.cget("text"), "пустой dup_summary"
                iid = next((iid for iid, info in zip(app.dup_tree.get_children(), app.dup_view)
                            if info.name.endswith(".jpg")), app.dup_tree.get_children()[0])
                app.dup_tree.selection_set(iid)
                app.dup_tree.focus(iid)
                app._update_dup_preview()
                return ("wait", lambda: app._dup_preview_photo is not None
                        or (app.dup_preview_info.cget("text").strip()
                            and "Фото, PDF" not in app.dup_preview_info.cget("text")), 15)
            steps.append(select_dup)
            steps.append(make_sleep_step(450))
            steps.append(lambda: grab("app_duplicates_light.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(450))
            steps.append(lambda: grab("app_duplicates_dark.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(300))

            # Перенос и сортировка (с частичным коллизионным пресетом для тегов rename)
            def prepare_sort():
                app.nb.select(app.tab_sort)
                app.sort_source_var.set("all")
                app._refresh_source_counts()
                app.dest_var.set(dest_dir)
                app.template_var.set("{category}\\{year}\\{month}")
                # Синхронно считаем целевые пути и заранее кладём несколько чужих файлов
                # по части целей — план покажет строки с тегом rename + обычные строки.
                ops = core.plan_operations(app._files_for_sort(), dest_dir, app.template_var.get(),
                                           False, "mtime", core.POLICY_RENAME,
                                           tag_reader=audio_tags.read_tags)
                for k, op in enumerate(ops):
                    if k % 4 == 1:
                        os.makedirs(os.path.dirname(op.dst), exist_ok=True)
                        with open(op.dst, "wb") as fh:
                            fh.write(b"existing other content" * 20)
                app.run_preview()
                return ("wait", lambda: not app.busy and bool(app.current_ops), 20)
            steps.append(prepare_sort)

            def check_plan():
                rows = app.preview.get_children()
                assert len(rows) == len(app.current_ops) and len(rows) > 5, "мало строк плана: %d" % len(rows)
                tags = {app.preview.item(r, "tags")[0] for r in rows if app.preview.item(r, "tags")}
                print("plan rows:", len(rows), "status tags present:", tags, flush=True)
            steps.append(check_plan)
            steps.append(make_sleep_step(450))
            steps.append(lambda: grab("app_sort_light.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(450))
            steps.append(lambda: grab("app_sort_dark.png"))
            steps.append(lambda: app.toggle_theme_mode())
            steps.append(make_sleep_step(300))

            # Шалфей для демонстрации смены скина
            steps.append(lambda: app.set_skin("quiet_m3_sage"))
            steps.append(make_sleep_step(400))
            steps.append(lambda: grab("app_sort_sage_light.png"))
            steps.append(lambda: app.set_skin("quiet_m3"))

            # Минимальная ширина: проверяем, что кнопки нижних панелей не уходят за край окна
            def check_minsize():
                app.geometry("1040x680+20+20")
                app.update_idletasks()
                app.update()
                root_w = app.winfo_width()
                problems = []
                for attr in ("btn_search", "btn_cancel", "btn_show_rows", "btn_undo",
                             "btn_dup_search", "btn_dup_export", "btn_dup_sort"):
                    b = getattr(app, attr, None)
                    if b is None:
                        continue
                    # Проверяем только вкладки, где они находятся — переключаем по очереди
                for tab_obj, attrs in (
                    (app.tab_search, ("btn_search", "btn_cancel", "btn_show_rows")),
                    (app.tab_dups, ("btn_dup_search", "btn_dup_cancel", "btn_dup_export", "btn_dup_sort")),
                    (app.tab_sort, ("btn_undo",)),
                ):
                    app.nb.select(tab_obj)
                    app.update()
                    for attr in attrs:
                        b = getattr(app, attr)
                        bx = b.winfo_rootx() - app.winfo_rootx()
                        br = bx + b.winfo_width()
                        if bx < 0 or br > root_w + 1 or b.winfo_width() < 20:
                            problems.append((attr, bx, br, root_w))
                print("minsize button bounds check:", "OK" if not problems else problems, flush=True)
                assert not problems, "кнопки выходят за ширину окна: %r" % problems
                app.geometry("1280x840+30+20")
            steps.append(check_minsize)
            # Завершающий шаг
            steps.append(lambda: app.destroy())

            runner = StepRunner(app, steps)
            runner.start()
            app.mainloop()
            if runner.failed is not None:
                raise runner.failed
        finally:
            if old_appdata is not None:
                os.environ["APPDATA"] = old_appdata
            elif "APPDATA" in os.environ:
                del os.environ["APPDATA"]

    print("\nГотово. Скриншоты (%d):" % len(saved_paths))
    for p in saved_paths:
        print(" ", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
