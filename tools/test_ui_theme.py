"""Автотест темы и скинов в реальном ``App`` (app.py).

Запуск:
    python tools/test_ui_theme.py

Родительский процесс создаёт временный ``APPDATA`` в ``tempfile.TemporaryDirectory``
и запускает дочерние процессы (основной тест + отдельный тест холодного старта
``App`` с сохранёнными настройками, чтобы в одном процессе не было двух Tk()).
Пользовательские настройки гарантированно не затрагиваются.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _startup_check_child(appdata_dir: str) -> int:
    assert os.path.abspath(os.environ.get("APPDATA", "")) == os.path.abspath(appdata_dir)
    sys.path.insert(0, REPO_ROOT)
    os.chdir(REPO_ROOT)
    import app as app_module

    app_module.enable_dpi_awareness()
    app = app_module.App()
    app.withdraw()
    try:
        ok = (app.theme.mode == "dark" and app.skin_name == "quiet_m3_sage"
              and app.theme.c("primary") != "#465F78")
        print("STARTUP CHECK:", "OK" if ok else "FAILED",
              app.theme.mode, app.skin_name, app.theme.c("primary"), flush=True)
        return 0 if ok else 1
    finally:
        app.destroy()


def run_child(appdata_dir: str) -> int:
    assert os.path.abspath(os.environ.get("APPDATA", "")) == os.path.abspath(appdata_dir)
    sys.path.insert(0, REPO_ROOT)
    os.chdir(REPO_ROOT)

    import app as app_module
    import settings

    print("child: creating App...", flush=True)
    app_module.enable_dpi_awareness()
    app = app_module.App()
    app.withdraw()
    app.selftest = True  # диалоги messagebox не открываются
    print("child: App created", flush=True)

    settings_path = settings.settings_path()
    assert os.path.abspath(settings_path).startswith(os.path.abspath(appdata_dir) + os.sep), \
        "settings_path не изолирован: %s" % settings_path

    checks_done = 0

    def ok(cond: bool, message: str) -> None:
        nonlocal checks_done
        if not cond:
            raise AssertionError(message)
        checks_done += 1

    def tag_bg(tree, tag: str) -> str:
        info = tree.tag_configure(tag)
        return str(info.get("background", "")).upper()

    def run_checks() -> None:
        try:
            # 1. Светлая тема по умолчанию в чистых настройках
            ok(app.theme.mode == "light", "ожидался light по умолчанию, получено %s" % app.theme.mode)
            ok(app.nb.select() == str(app.tab_search), "первой открыта не вкладка Поиск")

            ids = [id(b) for b in app._action_buttons]
            ok(len(ids) == len(set(ids)), "в _action_buttons есть дубли")
            ok(len(ids) >= 20, "слишком мало кнопок в _action_buttons: %d" % len(ids))

            # 2. Показ/скрытие превью через pack_forget и pack(before=...)
            app.preview_var.set(False)
            app._toggle_preview()
            app.update_idletasks()
            ok(app.preview_panel.winfo_manager() == "", "превью поиска не скрыто")
            ok(app.results_wrap.winfo_manager() == "pack", "results_wrap не запакован")
            app.preview_var.set(True)
            app._toggle_preview()
            app.update_idletasks()
            ok(app.preview_panel.winfo_manager() == "pack", "превью поиска не показано обратно")

            app.dup_preview_var.set(False)
            app._toggle_dup_preview()
            app.update_idletasks()
            ok(app.dup_preview_panel.winfo_manager() == "", "превью дубликатов не скрыто")
            app.dup_preview_var.set(True)
            app._toggle_dup_preview()
            app.update_idletasks()
            ok(app.dup_preview_panel.winfo_manager() == "pack", "превью дубликатов не показано обратно")

            # 3. Кнопки в _action_buttons: state disabled/normal и cget
            for b in app._action_buttons:
                b.config(state="disabled")
                ok(b.cget("state") == "disabled", "кнопка не перешла в disabled")
                b.config(state="normal")
                ok(b.cget("state") == "normal", "кнопка не вернулась в normal")

            w_undo_before = app.btn_undo.winfo_reqwidth()
            app.btn_undo.config(text="Отменить последний перенос (3)", state="normal")
            app.update_idletasks()
            ok(app.btn_undo.cget("text") == "Отменить последний перенос (3)", "текст btn_undo не обновился")
            ok(app.btn_undo.cget("state") == "normal", "state btn_undo не обновился")
            ok(app.btn_undo.winfo_reqwidth() >= w_undo_before, "ширина btn_undo не пересчиталась")
            app.btn_show_rows.config(text="Показаны все строки", state="disabled")
            ok(app.btn_show_rows.cget("text") == "Показаны все строки", "текст btn_show_rows не обновился")
            ok(app.btn_show_rows.cget("state") == "disabled", "state btn_show_rows не обновился")

            app.nb.select(app.tab_sort)
            app.update_idletasks()
            ok(app.nb.select() == str(app.tab_sort), "nb.select(tab_sort) не сработал")
            app.nb.select(app.tab_search)

            # Запоминаем цвета light
            light_match_bg = tag_bg(app.results, "match")
            light_even_bg = tag_bg(app.dup_tree, "evengroup")
            light_overwrite_bg = tag_bg(app.preview, "overwrite")
            light_preview_text_bg = str(app.preview_text.cget("bg")).upper()
            ok(light_match_bg != "", "тег match не настроен")

            # 4. Переключение light -> dark и сохранение в JSON
            app.toggle_theme_mode()
            app.update_idletasks()
            ok(app.theme.mode == "dark", "после toggle_theme_mode не dark")
            with open(settings_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            ok(saved.get("theme_mode") == "dark", "theme_mode=dark не сохранён в settings.json")

            dark = app.tokens.colors("dark")
            dark_match_bg = tag_bg(app.results, "match")
            ok(dark_match_bg != light_match_bg, "match bg не изменился в dark")
            ok(dark_match_bg != "#FFF2A8", "остался старый #fff2a8 в dark")
            ok(dark_match_bg == dark["match_bg"].upper(), "match bg не равен токену dark")
            ok(tag_bg(app.dup_tree, "evengroup") != light_even_bg, "evengroup bg не изменился в dark")
            ok(tag_bg(app.dup_tree, "evengroup") == dark["row_alt"].upper(), "evengroup bg не из dark")
            ok(tag_bg(app.preview, "overwrite") != light_overwrite_bg, "overwrite tag не сменился в dark")
            ok(str(app.preview_text.cget("bg")).upper() != light_preview_text_bg,
               "фон tk.Text превью не изменился в dark")
            ok(str(app.menu.cget("bg")).upper() == dark["surface_container_lowest"].upper(),
               "tk.Menu не перекрашен в dark")
            ok(app.btn_theme.cget("text") == "Светлая тема" and app.btn_theme.cget("icon") == "light_mode",
               "кнопка темы не обновила текст/иконку в dark")

            app.toggle_theme_mode()
            app.update_idletasks()
            ok(app.theme.mode == "light", "повторное переключение не вернуло light")
            ok(tag_bg(app.results, "match") == light_match_bg, "match bg не вернулся к light")

            # 5. Смена скина quiet_m3_sage с сохранением и проверкой перекраски
            primary_before = app.theme.c("primary")
            app.theme.set_mode("dark")
            app._apply_theme_colors()
            app.update_idletasks()
            app.set_skin("quiet_m3_sage")
            app.update_idletasks()
            ok(app.theme.mode == "dark", "смена скина неожиданно сбросила режим")
            ok(app.theme.c("primary") != primary_before, "primary не изменился в скине sage")
            ok(app.skin_name == "quiet_m3_sage", "skin_name не обновлён")
            ok(tag_bg(app.results, "match") == app.theme.colors["match_bg"].upper(),
               "теги таблицы не обновлены при смене скина")
            with open(settings_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            ok(saved.get("skin_name") == "quiet_m3_sage", "skin_name не сохранён в JSON")
            ok(saved.get("theme_mode") == "dark", "theme_mode не сохранён при смене скина")

            app.set_skin("quiet_m3")
            ok(app.theme.c("primary") == app.tokens.colors("dark")["primary"],
               "primary quiet_m3 в dark не вернулся после смены скина")
            app.set_skin("quiet_m3_sage")  # оставляем sage + dark для проверки холодного старта

            print("UI THEME TESTS OK (%d проверок)" % checks_done, flush=True)
            app.selftest_ok = True
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print("UI THEME TEST FAILED: %s" % exc, flush=True)
            app.selftest_ok = False
        finally:
            try:
                app.destroy()
            except Exception:
                pass

    app.after(50, run_checks)
    app.after(45000, app.destroy)  # сторожевой таймаут
    app.mainloop()
    print("child: mainloop exited", flush=True)
    return 0 if getattr(app, "selftest_ok", False) else 1


def _run_subprocess(argv_extra, appdata: str, timeout: int = 45) -> subprocess.CompletedProcess:
    env = dict(os.environ, APPDATA=appdata, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-u", os.path.abspath(__file__), *argv_extra, appdata],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=timeout,
    )


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--child"]:
        return run_child(argv[1])
    if argv[:1] == ["--startup-child"]:
        return _startup_check_child(argv[1])

    with tempfile.TemporaryDirectory(prefix="fh_ui_theme_") as tmp:
        appdata = os.path.join(tmp, "AppData_Roaming")
        os.makedirs(appdata, exist_ok=True)
        p1 = _run_subprocess(["--child"], appdata, timeout=60)
        print(p1.stdout.rstrip())
        if p1.stderr.strip():
            print("stderr child:\n" + p1.stderr.rstrip())
        if p1.returncode != 0:
            print("UI theme main subprocess failed, rc=%s" % p1.returncode)
            return p1.returncode

        p2 = _run_subprocess(["--startup-child"], appdata, timeout=45)
        print(p2.stdout.rstrip())
        if p2.stderr.strip():
            print("stderr startup:\n" + p2.stderr.rstrip())
        if p2.returncode != 0:
            print("Startup persistence subprocess failed, rc=%s" % p2.returncode)
            return p2.returncode

        assert os.path.isfile(os.path.join(appdata, "FileHunter", "settings.json"))
        print("OK: настройки пользователя не трогались (использован изолированный APPDATA)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
