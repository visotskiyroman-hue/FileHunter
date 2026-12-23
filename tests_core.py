# -*- coding: utf-8 -*-
"""Проверка логики ядра без интерфейса: python tests_core.py"""
import os
import shutil
import struct
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import catalog  # noqa: E402
import core  # noqa: E402
import preview  # noqa: E402
import settings  # noqa: E402


def make_file(path: str, size: int = 10, mtime: float = None) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"x" * size)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def make_png(path: str, width: int = 40, height: int = 30) -> str:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            row.extend(((x * 255) // max(1, width - 1),
                        (y * 255) // max(1, height - 1), 100, 255))
        rows.append(bytes(row))
    data = (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"".join(rows))) +
            chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def make_content(path: str, data: bytes, mtime: float = None) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def main() -> int:
    failures = []

    def check(name: str, cond: bool, extra: str = "") -> None:
        if cond:
            print("  ok   %s" % name)
        else:
            print("  FAIL %s %s" % (name, extra))
            failures.append(name)

    root = tempfile.mkdtemp(prefix="filehunter_test_")
    try:
        # --- подготовка ----------------------------------------------------
        old = time.mktime(time.strptime("01.01.2020", "%d.%m.%Y"))
        new = time.mktime(time.strptime("01.06.2025", "%d.%m.%Y"))
        make_file(os.path.join(root, "music", "Artist One - Song A.mp3"), mtime=old)
        make_file(os.path.join(root, "music", "Artist Two - Song B.flac"), mtime=new)
        make_file(os.path.join(root, "music", "sub", "Artist One - Song C.mp3"), mtime=new)
        make_file(os.path.join(root, "projects", "My Project.flp"), mtime=old)
        make_file(os.path.join(root, "notes", "readme.txt"), mtime=new)

        print("1) Сканирование")
        all_files = core.scan_folder(root)
        check("найдены все 5 файлов", len(all_files) == 5, "got %d" % len(all_files))
        music = core.scan_folder(root, core.parse_extensions("mp3, flac"))
        check("фильтр по расширениям", len(music) == 3, "got %d" % len(music))
        flat = core.scan_folder(root, recursive=False)
        check("без подпапок — 0 (файлы в подпапках)", len(flat) == 0, "got %d" % len(flat))

        print("2) Фильтр по дате")
        start = time.mktime(time.strptime("01.03.2025", "%d.%m.%Y"))
        end = time.mktime((2025, 12, 31, 23, 59, 59, 0, 0, -1))
        recent = core.filter_by_date(all_files, "mtime", start, end)
        check("свежие — 3 файла", len(recent) == 3, "got %d" % len(recent))
        check("дата ДД.ММ.ГГГГ парсится", core.date_to_timestamp("01.06.2025") is not None)
        try:
            core.date_to_timestamp("не дата")
            check("ошибка на неверной дате", False)
        except ValueError:
            check("ошибка на неверной дате", True)

        print("3) Шаблоны")
        info = [f for f in all_files if f.name == "Artist One - Song A.mp3"][0]
        parts = core.render_subpath("{artist}\\{ext}", info, "mtime")
        check("исполнитель из имени файла", parts == ["Artist One", "mp3"], "got %r" % (parts,))
        parts = core.render_subpath("{year}\\{month}", info, "mtime")
        check("год/месяц из даты", parts == ["2020", "01"], "got %r" % (parts,))
        parts = core.render_subpath("{category}", info, "mtime")
        check("категория «Музыка»", parts == ["Музыка"], "got %r" % (parts,))
        check("недопустимые символы вычищаются",
              core.sanitize_component('a<b>c:d"e|f?g*h') == "a_b_c_d_e_f_g_h")
        check("пустой шаблон — пустой список", core.render_subpath("   ", info) == [])

        print("4) План переноса")
        dest = os.path.join(root, "out")
        ops = core.plan_operations(all_files, dest, "{ext}", False, "mtime", core.POLICY_RENAME)
        check("операций столько же, сколько файлов", len(ops) == 5, "got %d" % len(ops))
        langs = {os.path.relpath(op.dst, dest) for op in ops}
        check("раскладка по типам", langs == {"mp3\\Artist One - Song A.mp3",
                                              "flac\\Artist Two - Song B.flac",
                                              "mp3\\Artist One - Song C.mp3",
                                              "flp\\My Project.flp",
                                              "txt\\readme.txt"}, "got %r" % (langs,))

        os.makedirs(os.path.join(dest, "mp3"), exist_ok=True)
        make_file(os.path.join(dest, "mp3", "Artist One - Song A.mp3"))
        ops = core.plan_operations(all_files, dest, "{ext}", False, "mtime", core.POLICY_RENAME)
        renamed = [op for op in ops if op.status == "rename"]
        check("конфликт -> переименование", len(renamed) == 1 and renamed[0].dst.endswith(" (2).mp3"),
              "got %r" % [(o.dst, o.status) for o in ops])
        ops = core.plan_operations(all_files, dest, "{ext}", False, "mtime", core.POLICY_SKIP)
        check("конфликт -> пропуск", any(op.status == "skip" for op in ops))
        ops = core.plan_operations(all_files, dest, "{ext}", False, "mtime", core.POLICY_OVERWRITE)
        check("конфликт -> замена", any(op.status == "overwrite" for op in ops))

        print("5) Выполнение и отмена")
        dest2 = os.path.join(root, "out2")
        ops = core.plan_operations(all_files, dest2, "{category}\\{year}", False, "mtime", core.POLICY_RENAME)
        result = core.execute_operations(ops, "move")
        check("перенесены все 5", len(result.done) == 5 and not result.errors,
              "errors=%r" % result.errors)
        check("исходники исчезли", all(not os.path.exists(op.src) for op in result.done))
        check("цели существуют", all(os.path.isfile(op.dst) for op in result.done))
        check("стата отсортирована по категории",
              os.path.isfile(os.path.join(dest2, "Музыка", "2020", "Artist One - Song A.mp3")))

        restored, errors = core.undo_moves(result.done)
        check("отмена вернула все 5", len(restored) == 5 and not errors, "errors=%r" % errors)
        check("файлы на прежних местах", all(os.path.isfile(op.src) for op in result.done))
        check("созданные подпапки убраны", not os.path.isdir(os.path.join(dest2, "Музыка"))
              and not os.path.isdir(os.path.join(dest2, "Другое")))

        print("6) Копирование")
        dest3 = os.path.join(root, "out3")
        ops = core.plan_operations(all_files, dest3, "", False, "mtime", core.POLICY_RENAME)
        result = core.execute_operations(ops, "copy")
        check("скопированы 5, исходники на месте",
              len(result.done) == 5 and all(os.path.isfile(op.src) for op in result.done))

        print("7) Режим «на месте»")
        ops = core.plan_operations([f for f in core.scan_folder(root) if f.ext == "mp3"],
                                   None, "", True, "mtime", core.POLICY_RENAME)
        check("без шаблона — «уже на месте»", all(op.status == "same" for op in ops),
              "got %r" % [(o.status, o.dst) for o in ops])
        ops = core.plan_operations([f for f in core.scan_folder(root) if f.ext == "mp3"],
                                   None, "по годам\\{year}", True, "mtime", core.POLICY_RENAME)
        check("на месте с шаблоном", all(op.status == "ok" for op in ops), "got %r" % [o.status for o in ops])

        print("8) Разбор имён")
        check("Artist - Title", core.guess_artist_title("01. Artist X - My Track.mp3") == ("Artist X", "My Track"))
        check("без исполнителя", core.guess_artist_title("just_name.mp3") == ("", "just_name"))

        print("9) Поиск по имени")
        check("подстрока без учёта регистра",
              len(core.filter_by_name(all_files, "song")) == 3)
        check("регистр не важен",
              len(core.filter_by_name(all_files, "SONG")) == 3)
        check("маска *.flp", [f.name for f in core.filter_by_name(all_files, "*.flp")] ==
              ["My Project.flp"])
        check("маска с префиксом",
              len(core.filter_by_name(all_files, "Artist One*")) == 2)
        check("пустой запрос — все файлы", len(core.filter_by_name(all_files, "  ")) == 5)

        print("10) Экспорт")
        csv_path = os.path.join(root, "export.csv")
        count = core.export_files(all_files, csv_path)
        check("CSV: экспортированы все строки", count == 5)
        with open(csv_path, "rb") as fh:
            raw_csv = fh.read()
        check("CSV: UTF-8 BOM", raw_csv.startswith(b"\xef\xbb\xbf"))
        csv_text = raw_csv.decode("utf-8-sig")
        check("CSV: заголовок и 5 строк", len(csv_text.splitlines()) == 6 and
              csv_text.startswith("Имя;Тип;"))
        check("CSV: полный путь присутствует", "Artist One - Song A.mp3" in csv_text)
        quote_path = os.path.join(root, "quotes.csv")
        core.export_table(quote_path, ["A", "B"], [["x;y", "z"]])
        with open(quote_path, encoding="utf-8-sig") as fh:
            check("CSV: точка с запятой экранируется", '"x;y";z' in fh.read())
        txt_path = os.path.join(root, "export.txt")
        count = core.export_files(all_files, txt_path)
        with open(txt_path, encoding="utf-8-sig") as fh:
            txt_lines = fh.read().splitlines()
        check("TXT: экспортированы все строки", count == 5 and len(txt_lines) == 6)
        check("TXT: разделитель — таб", "\t" in txt_lines[1])
        try:
            core.export_table(os.path.join(root, "export.xyz"), ["A"], [["B"]])
            check("неизвестный формат — ошибка", False)
        except ValueError:
            check("неизвестный формат — ошибка", True)

        print("11) Дубликаты")
        dups_root = os.path.join(root, "dups")
        make_content(os.path.join(dups_root, "alpha.txt"), b"same-content-123")
        make_content(os.path.join(dups_root, "sub", "alpha_copy.txt"), b"same-content-123")
        make_content(os.path.join(dups_root, "one", "shared.txt"), b"AAAAA")
        make_content(os.path.join(dups_root, "two", "shared.txt"), b"BBBBB")
        make_content(os.path.join(dups_root, "empty-a.txt"), b"")
        make_content(os.path.join(dups_root, "empty-b.txt"), b"")
        make_content(os.path.join(dups_root, "unique.bin"), b"not-a-copy")
        dup_files = core.scan_folder(dups_root)
        hash_groups = core.find_duplicates(dup_files, "hash")
        check("хэш: одна группа одинакового содержимого", len(hash_groups) == 1,
              "got %r" % [(g.count, [f.name for f in g.files]) for g in hash_groups])
        check("хэш: разные имена найдены",
              {f.name for f in hash_groups[0].files} == {"alpha.txt", "alpha_copy.txt"} if hash_groups else False)
        same_name_groups = core.find_duplicates(dup_files, "hash", require_same_name=True)
        check("хэш: фильтр одинаковых имён исключает переименованные копии",
              len(same_name_groups) == 0, "got %r" % same_name_groups)
        fast_groups = core.find_duplicates(dup_files, "name_size")
        check("быстро: имя + размер", len(fast_groups) == 1 and fast_groups[0].count == 2,
              "got %r" % [(g.count, [f.name for f in g.files]) for g in fast_groups])
        all_size_groups = core.find_duplicates(dup_files, "hash", min_size=0)
        check("пустые файлы учитываются только при min_size=0",
              len(all_size_groups) == 2 and any(
                  {f.name for f in g.files} == {"empty-a.txt", "empty-b.txt"} for g in all_size_groups))
        cancelled = core.find_duplicates(dup_files, "hash", cancel=lambda: True)
        check("отмена поиска дублей", cancelled == [])
        dup_rows = core.duplicate_export_rows(hash_groups)
        check("экспорт дублей: строки и группы",
              len(dup_rows) == 2 and all(row[0] == 1 for row in dup_rows))
        dup_csv = os.path.join(root, "duplicates.csv")
        dup_count = core.export_table(dup_csv, core.DUPLICATE_EXPORT_HEADERS, dup_rows)
        check("экспорт дублей: CSV", dup_count == 2 and os.path.isfile(dup_csv))

        print("11b) Выбор копий дубликатов")
        select_root = os.path.join(root, "select_dups")
        triple_original = make_content(
            os.path.join(select_root, "keep", "original.txt"), b"triple-content", mtime=old)
        triple_copy = make_content(
            os.path.join(select_root, "copy1", "renamed.txt"), b"triple-content", mtime=new)
        triple_copy_new = make_content(
            os.path.join(select_root, "copy2", "renamed-2.txt"), b"triple-content", mtime=new + 100)
        tie_original = make_content(
            os.path.join(select_root, "tie", "a.txt"), b"tie-content", mtime=new)
        tie_copy = make_content(
            os.path.join(select_root, "tie", "b.txt"), b"tie-content", mtime=new)
        unique_file = make_content(
            os.path.join(select_root, "unique.bin"), b"unique-content", mtime=new)
        select_files = core.scan_folder(select_root)
        copies, select_groups = core.select_duplicate_copies(select_files)
        copy_paths = {os.path.normcase(f.path) for f in copies}
        check("выбор копий: 3 из 5 файлов в двух группах",
              len(copies) == 3 and len(select_groups) == 2,
              "copies=%d groups=%d" % (len(copies), len(select_groups)))
        check("самый старый файл оставлен оригиналом",
              os.path.normcase(triple_original) not in copy_paths)
        expected_copies = {os.path.normcase(triple_copy),
                           os.path.normcase(triple_copy_new),
                           os.path.normcase(tie_copy)}
        check("выбраны все лишние копии", copy_paths == expected_copies,
              "got %r" % (copy_paths,))
        triple_paths = {os.path.normcase(triple_original),
                        os.path.normcase(triple_copy),
                        os.path.normcase(triple_copy_new)}
        check("из трёх одинаковых выбраны ровно две копии",
              len(copy_paths & triple_paths) == 2)
        check("при равной дате оригинал — первый по пути",
              os.path.normcase(tie_original) not in copy_paths and
              os.path.normcase(tie_copy) in copy_paths)
        check("уникальный файл не выбран",
              os.path.normcase(unique_file) not in copy_paths)
        progress_seen = []
        copies, _groups = core.select_duplicate_copies(
            select_files, progress=lambda done, total: progress_seen.append((done, total)))
        check("прогресс сравнения содержимого",
              bool(progress_seen) and progress_seen[-1][0] == progress_seen[-1][1],
              "progress=%r" % (progress_seen[-3:],))
        copies, select_groups = core.select_duplicate_copies(
            select_files, cancel=lambda: True)
        check("отмена выбора копий", copies == [] and select_groups == [])
        copies, select_groups = core.select_duplicate_copies(
            [f for f in select_files if f.path == unique_file])
        check("без дублей выбор пуст", copies == [] and select_groups == [])

        print("12) Корзина")
        check("пустой список — без операций", core.recycle_files([]) == ([], []))
        missing_path = os.path.join(root, "no-such-file.bin")
        recycled, errors = core.recycle_files([missing_path])
        check("отсутствующий файл -> ошибка", recycled == [] and len(errors) == 1)
        recycle_root = os.path.join(root, "recycle")
        first = make_content(os.path.join(recycle_root, "first.txt"), b"first")
        second = make_content(os.path.join(recycle_root, "second.txt"), b"second")
        calls = []

        def fake_recycle(paths):
            calls.append(list(paths))
            os.remove(paths[0])
            return 0, False

        recycled, errors = core.recycle_files([first, second, first], _backend=fake_recycle)
        check("перемещён только реально исчезнувший файл",
              recycled == [os.path.abspath(first)])
        check("оставшийся файл -> ошибка", len(errors) == 1 and
              errors[0][0] == os.path.abspath(second))
        check("повторяющийся путь не передаётся дважды",
              bool(calls) and len(calls[0]) == 2)

        def aborted_recycle(paths):
            return 0, True

        recycled, errors = core.recycle_files([second], _backend=aborted_recycle)
        check("отмена операции -> ошибка", recycled == [] and bool(errors) and
              "отмен" in errors[0][1])

        print("13) Фильтры результатов")
        check("exe относится к программам", core.category_of(".exe") == "Программы")
        check("jpg относится к фото", core.category_of("jpg") == "Изображения")
        check("ключевое слово в имени",
              core.keyword_matches(info, "song"))
        check("ключевое слово в полном пути",
              core.keyword_matches(info, os.path.basename(root)))
        check("фильтр по ключевому слову",
              len(core.filter_by_keyword(all_files, "SONG")) == 3)
        hidden_info = core.FileInfo(os.path.join(root, "hidden.txt"), 10, old, old,
                                    attributes=0x2)
        system_info = core.FileInfo(os.path.join(root, "Windows", "System32", "hosts"),
                                    10, old, old)
        check("скрытый файл определяется как системный", core.is_system_file(hidden_info))
        check("файл внутри Windows — системный", core.is_system_file(system_info))
        check("обычный файл не считается системным", not core.is_system_file(info))
        if sys.platform == "win32":
            raw_attributes = int(getattr(os.stat(info.path), "st_file_attributes", 0))
            check("атрибуты Windows прочитаны при сканировании",
                  info.attributes == raw_attributes)
        check("папка избранного имеет своё имя",
              core.favorites_folder().endswith(core.FAVORITES_FOLDER_NAME))

        print("14) Избранное")
        favorites_root = os.path.join(root, "favorites")
        result, destination = core.copy_to_favorites(all_files[:2], favorites_root)
        check("файлы скопированы в избранное",
              len(result.done) == 2 and not result.errors and
              all(os.path.isfile(op.dst) for op in result.done))
        check("исходники избранного остались на месте",
              all(os.path.isfile(op.src) for op in result.done))
        check("папка избранного создана", os.path.isdir(destination))
        result2, _destination = core.copy_to_favorites(all_files[:1], favorites_root)
        check("повторное добавление не перезаписывает файл",
              len(result2.done) == 1 and
              result2.done[0].dst != result.done[0].dst)

        print("15) Превью")
        ppm = preview._bgra_to_ppm(bytes([255, 0, 0, 255, 0, 0, 255, 255]), 2, 1)
        check("BGRA -> PPM: цвета не перепутаны",
              ppm == b"P6\n2 1\n255\n\x00\x00\xff\xff\x00\x00", "got %r" % (ppm,))
        ppm = preview._bgra_to_ppm(bytes([0, 0, 0, 0, 255, 0, 0, 255]), 2, 1)
        check("прозрачные пиксели заменяются белым",
              ppm == b"P6\n2 1\n255\n\xff\xff\xff\x00\x00\xff", "got %r" % (ppm,))
        preview_root = os.path.join(root, "preview")
        text_path = os.path.join(preview_root, "sample.txt")
        os.makedirs(preview_root, exist_ok=True)
        with open(text_path, "w", encoding="utf-8") as fh:
            fh.write("Привет, FileHunter!\nВторая строка.")
        text_result = preview.render_preview(text_path)
        check("текстовое превью читается",
              text_result["kind"] == "text" and
              "Привет, FileHunter!" in text_result["text"], "got %r" % (text_result,))
        utf16_path = os.path.join(preview_root, "utf16.txt")
        with open(utf16_path, "w", encoding="utf-16") as fh:
            fh.write("Текст в UTF-16")
        utf16_result = preview.render_preview(utf16_path)
        check("текст в UTF-16 читается",
              utf16_result["kind"] == "text" and
              "Текст в UTF-16" in utf16_result["text"],
              "got %r" % (utf16_result,))
        long_path = os.path.join(preview_root, "long.txt")
        with open(long_path, "w", encoding="utf-8") as fh:
            fh.write("a" * (preview.MAX_TEXT_CHARS + 500))
        long_result = preview.render_preview(long_path)
        check("длинный текст обрезается",
              long_result["kind"] == "text" and
              long_result["text"].endswith("…") and
              len(long_result["text"]) <= preview.MAX_TEXT_CHARS + 2,
              "length=%d" % len(long_result.get("text", "")))
        image_path = make_png(os.path.join(preview_root, "sample.png"))
        image_result = preview.render_preview(image_path)
        check("миниатюра изображения строится",
              image_result["kind"] == "image" and
              image_result["ppm"].startswith(b"P6\n"),
              "kind=%r" % image_result.get("kind"))
        binary_path = os.path.join(preview_root, "sample.bin")
        with open(binary_path, "wb") as fh:
            fh.write(b"\x00\x01\x02" * 100)
        binary_result = preview.render_preview(binary_path)
        check("для неизвестного типа показан значок",
              binary_result["kind"] == "icon" and
              binary_result["ppm"].startswith(b"P6\n"),
              "kind=%r" % binary_result.get("kind"))
        png_size = preview.image_size(image_path)
        check("размер PNG читается", png_size == (40, 30), "got %r" % (png_size,))
        check("подпись превью: размер картинки",
              preview.format_details({"width": 40, "height": 30}) == ["40 × 30"])
        check("подпись превью: исполнитель и название",
              preview.format_details({"artist": "A", "title": "B", "album": "C", "year": "2020"}) ==
              ["A — B", "C · 2020"])

        print("16) Каталог")
        catalog_files = core.scan_folder(os.path.join(root, "music"))
        items = catalog.items_from_files(catalog_files, os.path.join(root, "music"))
        check("каталог: относительные пути без диска",
              len(items) == 3 and all(not os.path.isabs(item.relpath) for item in items) and
              any(item.relpath == "sub\\Artist One - Song C.mp3" for item in items),
              "got %r" % ([item.relpath for item in items],))
        book = catalog.Catalog("Мультфильмы", items, created="22.12.2026 10:00",
                               source="music")
        xlsx_path = os.path.join(root, "catalog.xlsx")
        csv_path = os.path.join(root, "catalog.csv")
        check("каталог xlsx записан", catalog.write_catalog(book, xlsx_path) == 3)
        check("каталог csv записан", catalog.write_catalog(book, csv_path) == 3)
        loaded = catalog.read_catalog(xlsx_path)
        check("каталог xlsx читается обратно",
              loaded.title == "Мультфильмы" and loaded.count == 3 and
              {item.name for item in loaded.items} == {item.name for item in items})
        loaded_csv = catalog.read_catalog(csv_path)
        check("каталог csv читается обратно",
              loaded_csv.count == 3 and loaded_csv.title == "Мультфильмы")
        other = catalog.Catalog("Другой", [
            catalog.CatalogItem("Artist One - Song A.mp3", items[0].size, "mp3", "Музыка"),
            catalog.CatalogItem("Новый фильм.mkv", 5000, "mkv", "Видео"),
            catalog.CatalogItem("Artist Two - Song B.flac", 1, "flac", "Музыка"),
        ])
        mine = catalog.Catalog("Мой", items)
        diff = catalog.compare_catalogs(mine, other)
        by_name = {}
        for row in diff.rows:
            by_name.setdefault(row.name.casefold(), set()).add(row.status)
        check("сравнение: совпало по имени и размеру",
              catalog.STATUS_SAME in by_name["artist one - song a.mp3"])
        check("сравнение: только в первом каталоге",
              by_name["artist one - song c.mp3"] == {catalog.STATUS_LEFT})
        check("сравнение: только во втором каталоге",
              by_name["новый фильм.mkv"] == {catalog.STATUS_RIGHT})
        check("сравнение: размер отличается",
              by_name["artist two - song b.flac"] == {catalog.STATUS_DIFFERENT})
        diff_path = os.path.join(root, "diff.xlsx")
        check("сравнение сохраняется", catalog.write_diff(diff, diff_path) == len(diff.rows))
        old_export = os.path.join(root, "old-export.csv")
        core.export_files(catalog_files, old_export)
        from_export = catalog.read_catalog(old_export)
        check("старый экспорт списка тоже читается как каталог",
              from_export.count == 3 and
              all(item.size > 0 and item.name for item in from_export.items))

        print("17) Настройки")
        settings_path = os.path.join(root, "settings.json")
        store = settings.SettingsStore(settings_path, load=False)
        store.set("search_folder", root)
        store.set("search_folder", root)
        again = settings.SettingsStore(settings_path)
        check("настройки сохраняются и читаются",
              again.get("search_folder") == root and os.path.isfile(settings_path))
        again.set("catalog_dir", os.path.join(root, "каталоги"))
        check("настройка дописывается, прежняя остаётся",
              settings.SettingsStore(settings_path).get("search_folder") == root and
              settings.SettingsStore(settings_path).get("catalog_dir").endswith("каталоги"))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if failures:
        print("ПРОВАЛЕНО: %d" % len(failures))
        return 1
    print("ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
