# -*- coding: utf-8 -*-
"""Ядро FileHunter: сканирование папок, фильтрация по типу/дате,
построение плана переноса и его выполнение (с возможностью отмены).

Не зависит от интерфейса, поэтому используется и тестами (tests_core.py).
"""
from __future__ import annotations

import csv
import fnmatch
import hashlib
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Set, Tuple

# ---------------------------------------------------------------------------
# Категории расширений
# ---------------------------------------------------------------------------

CATEGORIES: "list[tuple[str, str, set[str]]]" = [
    ("Музыка", "аудиофайлы", {".mp3", ".wav", ".flac", ".ogg", ".oga", ".m4a", ".aac",
                              ".wma", ".opus", ".aiff", ".aif", ".ape", ".mid", ".midi"}),
    ("Проекты", "проекты DAW (FL Studio и др.)", {".flp", ".fst", ".als", ".cpr", ".logicx", ".ptx", ".rpp"}),
    ("Видео", "видеофайлы", {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".webm", ".m4v",
                             ".flv", ".mpg", ".mpeg", ".ts", ".3gp"}),
    ("Изображения", "картинки", {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
                                 ".tif", ".tiff", ".svg", ".ico", ".psd", ".raw", ".heic"}),
    ("Документы", "документы", {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls",
                                ".xlsx", ".csv", ".ods", ".ppt", ".pptx", ".md"}),
    ("Программы", "программы, установщики и исполняемые файлы",
     {".exe", ".msi", ".msix", ".appx", ".appxbundle", ".msixbundle", ".bat", ".cmd",
      ".com", ".cpl", ".scr", ".ps1", ".vbs", ".jar", ".apk", ".dll", ".ocx", ".sys"}),
    ("Архивы", "архивы", {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"}),
]

OTHER_CATEGORY = "Другое"

# Группы для быстрого фильтра уже найденных файлов: (ключ, подпись, категория).
RESULT_TYPE_FILTERS = [
    ("video", "Видео", "Видео"),
    ("documents", "Документы", "Документы"),
    ("photos", "Фото", "Изображения"),
    ("programs", "Программы", "Программы"),
    ("music", "Музыка", "Музыка"),
    ("archives", "Архивы", "Архивы"),
]

_EXT_TO_CATEGORY: "dict[str, str]" = {}
for _name, _desc, _exts in CATEGORIES:
    for _e in _exts:
        _EXT_TO_CATEGORY[_e] = _name


def category_of(ext: str) -> str:
    """Категория файла по расширению (с точкой или без)."""
    key = (ext or "").strip().lower()
    if key and not key.startswith("."):
        key = "." + key
    return _EXT_TO_CATEGORY.get(key, OTHER_CATEGORY)


def preset_extension_text(category_name: str) -> str:
    """Строка расширений для поля «Тип файлов» по названию категории."""
    for name, _desc, exts in CATEGORIES:
        if name == category_name:
            return ", ".join(sorted(e.lstrip(".") for e in exts))
    return ""


# ---------------------------------------------------------------------------
# Данные о файле и форматирование
# ---------------------------------------------------------------------------

@dataclass
class FileInfo:
    path: str
    size: int
    mtime: float          # время изменения
    ctime: float          # время создания (best effort)
    attributes: int = 0   # st_file_attributes (Windows): скрытые/системные и т.п.

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def ext(self) -> str:
        return os.path.splitext(self.name)[1].lstrip(".").lower()

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    def time_value(self, field: str = "mtime") -> float:
        return self.mtime if field == "mtime" else self.ctime


_FILE_ATTRIBUTE_HIDDEN = 0x2
_FILE_ATTRIBUTE_SYSTEM = 0x4
_SYSTEM_DIR_NAMES = {"windows", "windows.old", "winsxs", "system volume information",
                     "$recycle.bin", "$windows.~bt", "$windows.~ws"}


def is_system_file(info: FileInfo) -> bool:
    """Системный/скрытый файл или файл внутри системного каталога Windows."""
    if info.attributes & (_FILE_ATTRIBUTE_HIDDEN | _FILE_ATTRIBUTE_SYSTEM):
        return True
    parts = [part.casefold() for part in re.split(r"[\\/]+", info.path) if part]
    return any(part in _SYSTEM_DIR_NAMES for part in parts)


_SIZE_UNITS = ("Б", "КБ", "МБ", "ГБ", "ТБ")


def format_size(n: int) -> str:
    x = float(n)
    for i, unit in enumerate(_SIZE_UNITS):
        if x < 1024 or i == len(_SIZE_UNITS) - 1:
            if i == 0:
                return "%d %s" % (int(x), unit)
            return ("%.1f %s" % (x, unit)).replace(".", ",")
        x /= 1024.0
    return "%d Б" % n


def format_time(ts: float) -> str:
    try:
        return time.strftime("%d.%m.%Y %H:%M", time.localtime(ts))
    except (OSError, ValueError):
        return "—"


def format_date(ts: float) -> str:
    try:
        return time.strftime("%d.%m.%Y", time.localtime(ts))
    except (OSError, ValueError):
        return ""


# ---------------------------------------------------------------------------
# Экспорт списка в CSV/TXT
# ---------------------------------------------------------------------------

EXPORT_HEADERS = ["Имя", "Тип", "Размер (байт)", "Размер", "Изменён", "Создан",
                  "Папка", "Полный путь"]


def file_export_row(info: FileInfo) -> "List[str]":
    """Строка таблицы для экспорта одного файла."""
    return [info.name, info.ext or "", str(info.size), format_size(info.size),
            format_time(info.mtime), format_time(info.ctime), info.folder, info.path]


def export_table(path: str, headers: "List[str]", rows: "List[list]") -> int:
    """Пишет таблицу в CSV (UTF-8 BOM, «;» для Excel) или TXT (табы).

    Формат определяется расширением файла. Возвращает число строк данных.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".csv", ".txt", ".tsv"):
        raise ValueError("Поддерживаются только CSV и TXT")
    prepared = []
    for row in rows:
        prepared.append(["" if value is None else str(value) for value in row])
    if ext == ".csv":
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=";", lineterminator="\r\n")
            writer.writerow(headers)
            writer.writerows(prepared)
    else:
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("\t".join(headers) + "\r\n")
            for row in prepared:
                clean = [value.replace("\t", " ").replace("\r", " ").replace("\n", " ")
                         for value in row]
                fh.write("\t".join(clean) + "\r\n")
    return len(prepared)


def export_files(files: "List[FileInfo]", path: str) -> int:
    """Экспортирует найденные файлы с полными путями."""
    return export_table(path, EXPORT_HEADERS, [file_export_row(f) for f in files])


FAVORITES_FOLDER_NAME = "Избранное FileHunter"


def _documents_folder() -> str:
    """Папка «Документы» пользователя (с учётом OneDrive/переноса в Windows)."""
    home = os.path.expanduser("~")
    if sys.platform == "win32":
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _kind = winreg.QueryValueEx(key, "Personal")
            expanded = os.path.expandvars(str(value)).strip().strip('"')
            if expanded and os.path.isdir(expanded):
                return os.path.abspath(expanded)
        except Exception:
            pass
    candidate = os.path.join(home, "Documents")
    if os.path.isdir(candidate):
        return candidate
    return home or os.getcwd()


def favorites_folder(create: bool = False) -> str:
    """Отдельная папка избранного FileHunter в «Документах»."""
    path = os.path.join(_documents_folder(), FAVORITES_FOLDER_NAME)
    if create:
        os.makedirs(path, exist_ok=True)
    return path


def parse_extensions(text: str) -> "Set[str]":
    """'mp3, .wav; flac' -> {'.mp3', '.wav', '.flac'} (пустая строка -> пусто = все файлы)."""
    if not text or not text.strip():
        return set()
    ext: "Set[str]" = set()
    for part in re.split(r"[,;\s]+", text.strip().lower()):
        part = part.strip().lstrip("*").lstrip(".").strip()
        if part:
            ext.add("." + part)
    return ext


def date_to_timestamp(text: str, end_of_day: bool = False) -> Optional[float]:
    """'ДД.ММ.ГГГГ' (или ГГГГ-ММ-ДД) -> timestamp. Пусто -> None. Ошибка -> ValueError."""
    text = (text or "").strip()
    if not text:
        return None
    tm = None
    for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            tm = time.strptime(text, fmt)
            break
        except ValueError:
            continue
    if tm is None:
        raise ValueError(text)
    if end_of_day:
        return time.mktime((tm.tm_year, tm.tm_mon, tm.tm_mday, 23, 59, 59, 0, 0, -1))
    return time.mktime((tm.tm_year, tm.tm_mon, tm.tm_mday, 0, 0, 0, 0, 0, -1))


# ---------------------------------------------------------------------------
# Сканирование и фильтрация
# ---------------------------------------------------------------------------

def scan_folder(root: str, extensions: Optional["Set[str]"] = None, recursive: bool = True,
                cancel: Optional[Callable[[], bool]] = None,
                progress: Optional[Callable[[int, int], None]] = None) -> "List[FileInfo]":
    """Сканирует папку (рекурсивно) и возвращает файлы, подходящие по расширениям."""
    results: "List[FileInfo]" = []
    stack = [root]
    seen = 0
    tick = 0
    while stack:
        current = stack.pop()
        try:
            entries = os.scandir(current)
        except OSError:
            continue
        with entries:
            for entry in entries:
                if cancel is not None and cancel():
                    if progress is not None:
                        progress(seen, len(results))
                    return results
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        is_junction = getattr(entry, "is_junction", None)
                        if callable(is_junction) and is_junction():
                            continue  # защита от петель junction-ов
                        if recursive:
                            stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    seen += 1
                    ext = os.path.splitext(entry.name)[1].lower()
                    if extensions and ext not in extensions:
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                birth = getattr(st, "st_birthtime", None)
                if birth is None:
                    birth = st.st_ctime
                results.append(FileInfo(entry.path, st.st_size, st.st_mtime, float(birth),
                                        int(getattr(st, "st_file_attributes", 0))))
                tick += 1
                if progress is not None and tick % 400 == 0:
                    progress(seen, len(results))
    if progress is not None:
        progress(seen, len(results))
    return results


def filter_by_date(files: "List[FileInfo]", field: str = "mtime",
                   start_ts: Optional[float] = None,
                   end_ts: Optional[float] = None) -> "List[FileInfo]":
    """Оставляет файлы, у которых время (изменения/создания) входит в диапазон."""
    out: "List[FileInfo]" = []
    for f in files:
        t = f.time_value(field)
        if start_ts is not None and t < start_ts:
            continue
        if end_ts is not None and t > end_ts:
            continue
        out.append(f)
    return out


def filter_by_name(files: "List[FileInfo]", query: str) -> "List[FileInfo]":
    """Фильтр по имени: подстрока без учёта регистра или маска с * и ?."""
    query = (query or "").strip()
    if not query:
        return list(files)
    pattern = query.casefold()
    use_mask = "*" in pattern or "?" in pattern
    out: "List[FileInfo]" = []
    for f in files:
        name = f.name.casefold()
        if (fnmatch.fnmatchcase(name, pattern) if use_mask else pattern in name):
            out.append(f)
    return out


def keyword_matches(info: FileInfo, query: str) -> bool:
    """Есть ли ключевое слово в имени или полном пути (без учёта регистра)."""
    query = (query or "").strip().casefold()
    if not query:
        return False
    return query in info.name.casefold() or query in info.path.casefold()


def filter_by_keyword(files: "List[FileInfo]", query: str) -> "List[FileInfo]":
    """Оставляет файлы, в имени или пути которых встречается ключевое слово."""
    query = (query or "").strip()
    if not query:
        return list(files)
    return [f for f in files if keyword_matches(f, query)]


# ---------------------------------------------------------------------------
# Поиск дубликатов
# ---------------------------------------------------------------------------

@dataclass
class DuplicateGroup:
    key: str
    files: "List[FileInfo]"
    digest: str = ""

    @property
    def size(self) -> int:
        return self.files[0].size if self.files else 0

    @property
    def count(self) -> int:
        return len(self.files)


def _sha256_file(path: str, cancel: Optional[Callable[[], bool]] = None) -> Optional[str]:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while True:
                if cancel is not None and cancel():
                    return None
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def find_duplicates(files: "List[FileInfo]", mode: str = "hash",
                    require_same_name: bool = False, min_size: int = 1,
                    cancel: Optional[Callable[[], bool]] = None,
                    progress: Optional[Callable[[int, int], None]] = None
                    ) -> "List[DuplicateGroup]":
    """Ищет группы файлов с одинаковым содержимым.

    mode='hash' — SHA-256 (надёжно, читает файлы);
    mode='name_size' — одинаковые имя и размер (быстро, без чтения).
    require_same_name сужает hash-сравнение до файлов с одинаковым именем.
    min_size=1 по умолчанию исключает пустые файлы.
    """
    if mode not in ("hash", "name_size"):
        raise ValueError("Неизвестный режим сравнения: %s" % mode)
    min_size = max(0, int(min_size or 0))
    groups: "List[DuplicateGroup]" = []
    buckets: "dict[tuple, list[FileInfo]]" = {}
    for info in files:
        if info.size < min_size:
            continue
        if mode == "name_size":
            key = (info.name.casefold(), info.size)
        elif require_same_name:
            key = (info.size, info.name.casefold())
        else:
            key = (info.size,)
        buckets.setdefault(key, []).append(info)
    candidates = [bucket for bucket in buckets.values() if len(bucket) >= 2]

    if mode == "name_size":
        for bucket in candidates:
            ordered = sorted(bucket, key=lambda f: (f.folder.casefold(), f.name.casefold()))
            key = "name_size:%s:%d" % (ordered[0].name.casefold(), ordered[0].size)
            groups.append(DuplicateGroup(key, ordered))
        if progress is not None:
            progress(len(files), len(files))
    else:
        total = sum(len(bucket) for bucket in candidates)
        checked = 0
        aborted = False
        for bucket in candidates:
            hashed: "dict[str, list[FileInfo]]" = {}
            for info in bucket:
                if cancel is not None and cancel():
                    aborted = True
                    break
                digest = _sha256_file(info.path, cancel)
                checked += 1
                if progress is not None:
                    progress(checked, total)
                if digest is None:
                    if cancel is not None and cancel():
                        aborted = True
                        break
                    continue
                hashed.setdefault(digest, []).append(info)
            if aborted:
                break
            for digest_value, bucket_files in hashed.items():
                if len(bucket_files) >= 2:
                    ordered = sorted(bucket_files, key=lambda f: (f.folder.casefold(),
                                                                 f.name.casefold()))
                    groups.append(DuplicateGroup(digest_value, ordered, digest_value))
        if progress is not None and not aborted:
            progress(total, total)
    groups.sort(key=lambda group: (-group.size, group.files[0].name.casefold(),
                                   group.files[0].folder.casefold()))
    return groups


def select_duplicate_copies(files: "List[FileInfo]", mode: str = "hash",
                            require_same_name: bool = False, min_size: int = 1,
                            cancel: Optional[Callable[[], bool]] = None,
                            progress: Optional[Callable[[int, int], None]] = None
                            ) -> "Tuple[List[FileInfo], List[DuplicateGroup]]":
    """Возвращает копии для действий, оставляя в каждой группе один оригинал.

    Оригиналом считается файл с самой ранней датой изменения (mtime).
    При равной дате выбирается первый по пути без учёта регистра, поэтому
    результат всегда детерминирован. Возвращает пару (копии, группы).
    """
    groups = find_duplicates(files, mode=mode, require_same_name=require_same_name,
                             min_size=min_size, cancel=cancel, progress=progress)
    copies: "List[FileInfo]" = []
    for group in groups:
        ordered = sorted(group.files, key=lambda f: (f.mtime, f.path.casefold(), f.path))
        copies.extend(ordered[1:])
    return copies, groups


DUPLICATE_EXPORT_HEADERS = ["Группа", "Копий", "Имя", "Тип", "Размер (байт)", "Размер",
                            "Изменён", "Создан", "Папка", "Полный путь", "SHA-256"]


def duplicate_export_rows(groups: "List[DuplicateGroup]") -> "List[list]":
    rows = []
    for number, group in enumerate(groups, 1):
        for info in group.files:
            rows.append([number, group.count, info.name, info.ext or "", info.size,
                         format_size(info.size), format_time(info.mtime),
                         format_time(info.ctime), info.folder, info.path,
                         group.digest or "имя+размер"])
    return rows


# ---------------------------------------------------------------------------
# Корзина Windows
# ---------------------------------------------------------------------------

def _is_local_fixed_drive(path: str) -> bool:
    """Корзина надёжно работает для локальных дисков; сеть/съёмные — отклоняем."""
    if sys.platform != "win32":
        return False
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    if not drive:
        return False
    try:
        import ctypes
        return int(ctypes.windll.kernel32.GetDriveTypeW(drive + "\\")) == 3  # DRIVE_FIXED
    except Exception:
        return False


def _shell_recycle(paths: "List[str]") -> "Tuple[int, bool]":
    """Удаляет файлы в корзину через SHFileOperationW. Возвращает (код, отменено)."""
    import ctypes
    from ctypes import wintypes

    class _SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    # Список путей для Shell API должен заканчиваться двумя нулями.
    from_buffer = "\0".join(paths) + "\0\0"
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = 3  # FO_DELETE
    op.pFrom = from_buffer
    op.pTo = None
    # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING.
    # Последний флаг важен: если Windows не сможет положить файл в корзину,
    # она предупредит о безвозвратном удалении, а не сделает это молча.
    op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x4000
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None
    shell32 = ctypes.windll.shell32
    shell32.SHFileOperationW.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]
    shell32.SHFileOperationW.restype = ctypes.c_int
    code = shell32.SHFileOperationW(ctypes.byref(op))
    return int(code), bool(op.fAnyOperationsAborted)


def recycle_files(paths: "List[str]",
                  _backend: Optional[Callable[["List[str]"], "Tuple[int, bool]"]] = None
                  ) -> "Tuple[List[str], List[Tuple[str, str]]]":
    """Перемещает выбранные файлы в корзину Windows.

    Возвращает (успешно перемещённые пути, ошибки). Никогда не удаляет
    каталоги и не работает с сетевыми/съёмными дисками.
    """
    cleaned: "List[str]" = []
    errors: "List[Tuple[str, str]]" = []
    seen = set()
    for raw in paths:
        if not raw:
            continue
        try:
            path = os.path.abspath(os.path.normpath(raw))
        except (OSError, ValueError) as exc:
            errors.append((str(raw), "некорректный путь: %s" % exc))
            continue
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        if not os.path.isfile(path):
            errors.append((path, "файл не найден или это не файл"))
            continue
        cleaned.append(path)
    if not cleaned:
        return [], errors

    backend = _backend
    if backend is None:
        if sys.platform != "win32":
            return [], errors + [(p, "корзина доступна только в Windows") for p in cleaned]
        supported = [p for p in cleaned if _is_local_fixed_drive(p)]
        unsupported = [p for p in cleaned if p not in supported]
        if unsupported:
            errors.extend((p, "корзина доступна только для локальных дисков")
                          for p in unsupported)
        cleaned = supported
        if not cleaned:
            return [], errors
        backend = _shell_recycle

    try:
        code, aborted = backend(cleaned)
    except Exception as exc:  # noqa: BLE001
        return [], errors + [(p, "ошибка корзины: %s" % exc) for p in cleaned]

    recycled: "List[str]" = []
    for path in cleaned:
        if not os.path.exists(path):
            recycled.append(path)
            continue
        if aborted:
            reason = "операция отменена"
        elif code:
            reason = "Windows не смогла переместить файл в корзину (код 0x%X)" % int(code)
        else:
            reason = "файл остался на месте"
        errors.append((path, reason))
    return recycled, errors


# ---------------------------------------------------------------------------
# Шаблон подпапок ({artist}\{album} и т.п.)
# ---------------------------------------------------------------------------

_VAR_RE = re.compile(r"\{([a-zA-Zа-яА-Я_]+)\}")
_INVALID_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"con", "prn", "aux", "nul"}
_RESERVED_NAMES |= {"com%d" % i for i in range(1, 10)}
_RESERVED_NAMES |= {"lpt%d" % i for i in range(1, 10)}

TEMPLATE_VARS = ["ext", "category", "year", "month", "date", "artist", "album", "title", "letter", "name"]


def sanitize_component(name: str) -> str:
    """Убирает из имени папки недопустимые для Windows символы."""
    name = _INVALID_CHARS_RE.sub("_", str(name)).strip().rstrip(". ")
    if not name:
        return ""
    if name.split(".")[0].lower() in _RESERVED_NAMES:
        name = "_" + name
    return name[:120]


def guess_artist_title(filename: str) -> "Tuple[str, str]":
    """Пытается разобрать 'Исполнитель - Название.mp3' (номер трека вначале отбрасывается)."""
    base = os.path.splitext(filename)[0]
    base = re.sub(r"^\s*\d{1,3}\s*[-\u2013._)\]]\s+", "", base)
    if " - " in base:
        artist, title = base.split(" - ", 1)
        return artist.strip(), title.strip()
    return "", base.strip()


def guess_letter(name: str) -> str:
    stem = name[:1].upper()
    if not stem:
        return "#"
    if stem.isdigit():
        return "0-9"
    if not stem.isalpha():
        return "#"
    return stem


def render_subpath(template: str, info: FileInfo, date_field: str = "mtime",
                   tags: Optional[dict] = None) -> "List[str]":
    """'{artist}\\{album}' -> ['Исполнитель', 'Альбом'] (безопасные компоненты пути)."""
    template = (template or "").strip()
    if not template:
        return []
    tags = tags or {}
    tm = time.localtime(info.time_value(date_field))
    guessed_artist, guessed_title = guess_artist_title(info.name)
    stem = os.path.splitext(info.name)[0]
    values = {
        "name": stem,
        "filename": info.name,
        "ext": info.ext or "без расширения",
        "extension": info.ext or "без расширения",
        "category": category_of(info.ext),
        "type": category_of(info.ext),
        "year": time.strftime("%Y", tm),
        "month": time.strftime("%m", tm),
        "day": time.strftime("%d", tm),
        "date": time.strftime("%Y-%m-%d", tm),
        "artist": tags.get("artist") or guessed_artist,
        "album": tags.get("album") or "",
        "title": tags.get("title") or guessed_title,
        "letter": guess_letter(stem),
    }

    def _repl(match: "re.Match") -> str:
        key = match.group(1).lower()
        return str(values[key]) if key in values else match.group(0)

    rendered = _VAR_RE.sub(_repl, template)
    parts: "List[str]" = []
    for raw in re.split(r"[\\/]+", rendered):
        comp = sanitize_component(raw)
        if comp:
            parts.append(comp)
    return parts


# ---------------------------------------------------------------------------
# План переноса
# ---------------------------------------------------------------------------

POLICY_RENAME = "rename"        # переименовать копию/файл
POLICY_OVERWRITE = "overwrite"  # заменить существующий
POLICY_SKIP = "skip"            # пропустить

POLICY_TITLES = [
    ("rename", "Переименовать (файл (2).mp3)"),
    ("overwrite", "Заменить существующий"),
    ("skip", "Пропустить"),
]


@dataclass
class Operation:
    src: str
    dst: str
    base_dir: str = ""     # корень, выше которого не удаляем пустые папки при отмене
    status: str = "ok"     # ok | rename | overwrite | skip | same
    note: str = ""

    @property
    def will_run(self) -> bool:
        return self.status in ("ok", "rename", "overwrite")


def _unique_path(dst: str, taken: "Set[str]") -> str:
    root, ext = os.path.splitext(dst)
    i = 2
    while True:
        candidate = "%s (%d)%s" % (root, i, ext)
        if candidate.lower() not in taken and not os.path.exists(candidate):
            return candidate
        i += 1


def _default_tag_reader(path: str) -> dict:
    try:
        from audio_tags import read_tags
        return read_tags(path)
    except Exception:
        return {}


def plan_operations(files: "List[FileInfo]", dest_root: Optional[str], template: str = "",
                    in_place: bool = False, date_field: str = "mtime",
                    policy: str = POLICY_RENAME,
                    tag_reader: Optional[Callable[[str], dict]] = None,
                    progress: Optional[Callable[[int, int], None]] = None) -> "List[Operation]":
    """Строит план переноса/копирования. Файловую систему только читает."""
    if not in_place and not dest_root:
        raise ValueError("Не указана папка назначения")
    if tag_reader is None:
        tag_reader = _default_tag_reader
    template = template or ""
    need_tags = any(("{%s}" % v) in template.lower() for v in ("artist", "album", "title"))
    ops: "List[Operation]" = []
    taken: "Set[str]" = set()
    total = len(files)
    for i, info in enumerate(files):
        tags = {}
        if need_tags:
            try:
                tags = tag_reader(info.path) or {}
            except Exception:
                tags = {}
        subpath = render_subpath(template, info, date_field, tags)
        base_dir = os.path.dirname(info.path) if in_place else dest_root
        dst = os.path.join(base_dir, *(subpath + [info.name]))
        op = Operation(info.path, dst, base_dir or "")
        if os.path.normcase(os.path.abspath(dst)) == os.path.normcase(os.path.abspath(info.path)):
            op.status = "same"
            op.note = "уже на месте"
            ops.append(op)
            continue
        planned_hit = dst.lower() in taken
        exists = (not planned_hit) and os.path.exists(dst)
        if planned_hit or exists:
            if planned_hit or policy == POLICY_RENAME:
                free = _unique_path(dst, taken)
                op.dst = free
                op.status = "rename"
                op.note = "два файла на одно имя" if planned_hit else "имя занято"
            elif policy == POLICY_OVERWRITE:
                op.status = "overwrite"
                op.note = "файл будет заменён"
            else:
                op.status = "skip"
                op.note = "файл уже существует"
        ops.append(op)
        taken.add(op.dst.lower())
        if progress is not None and (i + 1) % 200 == 0:
            progress(i + 1, total)
    if progress is not None:
        progress(total, total)
    return ops


# ---------------------------------------------------------------------------
# Выполнение и отмена
# ---------------------------------------------------------------------------

@dataclass
class MoveResult:
    done: "List[Operation]"
    skipped: "List[Operation]"
    errors: "list[tuple[Operation, str]]"
    mode: str = "move"


def execute_operations(ops: "List[Operation]", mode: str = "move",
                       progress: Optional[Callable[[int, int], None]] = None) -> MoveResult:
    done: "List[Operation]" = []
    skipped: "List[Operation]" = []
    errors: "list[tuple[Operation, str]]" = []
    total = sum(1 for op in ops if op.will_run)
    i = 0
    for op in ops:
        if op.status == "skip":
            skipped.append(op)
            continue
        if not op.will_run:
            continue
        i += 1
        try:
            parent = os.path.dirname(op.dst)
            if parent:
                os.makedirs(parent, exist_ok=True)
            if mode == "move":
                if op.status == "overwrite" and os.path.exists(op.dst):
                    os.replace(op.src, op.dst)
                else:
                    shutil.move(op.src, op.dst)
            else:
                shutil.copy2(op.src, op.dst)
            done.append(op)
        except Exception as exc:  # noqa: BLE001 - хотим показать любую ошибку пользователю
            errors.append((op, str(exc)))
        if progress is not None:
            progress(i, total)
    return MoveResult(done, skipped, errors, mode)


def _cleanup_empty_dirs(start_dir: str, stop_dir: str) -> None:
    """Удаляет пустые папки, созданные при переносе (не выше stop_dir)."""
    stop_abs = os.path.normcase(os.path.abspath(stop_dir)) if stop_dir else ""
    cur = os.path.abspath(start_dir)
    while True:
        if stop_abs and os.path.normcase(cur) == stop_abs:
            return
        parent = os.path.dirname(cur)
        if parent == cur:
            return
        try:
            os.rmdir(cur)
        except OSError:
            return
        cur = parent


def undo_moves(done_ops: "List[Operation]",
               progress: Optional[Callable[[int, int], None]] = None
               ) -> "Tuple[List[Operation], list[tuple[Operation, str]]]":
    """Возвращает перемещённые файлы на прежнее место. -> (возвращённые, ошибки)."""
    restored: "List[Operation]" = []
    errors: "list[tuple[Operation, str]]" = []
    total = len(done_ops)
    for j, op in enumerate(reversed(done_ops)):
        try:
            if not os.path.exists(op.dst):
                errors.append((op, "файл уже отсутствует на новом месте"))
            elif os.path.exists(op.src):
                errors.append((op, "на старом месте уже есть файл"))
            else:
                parent = os.path.dirname(op.src)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                shutil.move(op.dst, op.src)
                restored.append(op)
                _cleanup_empty_dirs(os.path.dirname(op.dst), op.base_dir)
        except Exception as exc:  # noqa: BLE001
            errors.append((op, str(exc)))
        if progress is not None:
            progress(j + 1, total)
    return restored, errors


def copy_to_favorites(files: "List[FileInfo]", dest_root: Optional[str] = None,
                      progress: Optional[Callable[[int, int], None]] = None
                      ) -> "Tuple[MoveResult, str]":
    """Копирует файлы в отдельную папку избранного (исходники не трогает)."""
    destination = os.path.abspath(dest_root) if dest_root else favorites_folder(create=True)
    os.makedirs(destination, exist_ok=True)
    ops = plan_operations(list(files), destination, "", False, "mtime", POLICY_RENAME)
    result = execute_operations(ops, "copy", progress=progress)
    return result, destination
