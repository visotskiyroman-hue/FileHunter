# -*- coding: utf-8 -*-
"""Переносимый каталог файлов: запись и чтение Excel/CSV и сравнение двух каталогов.

Каталог открывается в Excel без FileHunter. Сравниваются имя и размер, поэтому
подходит и свежий список, и каталог, сохранённый раньше, и файл, присланный
кем угодно. Полные локальные пути в файл по умолчанию не попадают.
"""
from __future__ import annotations

import csv
import io
import os
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

import core

FORMAT_ID = "FileHunter-Catalog"
FORMAT_VERSION = 1

STATUS_SAME = "same"
STATUS_LEFT = "left"
STATUS_RIGHT = "right"
STATUS_DIFFERENT = "different"

STATUS_TITLES = {
    STATUS_SAME: "Совпадает",
    STATUS_LEFT: "Только в этом каталоге",
    STATUS_RIGHT: "Только в другом каталоге",
    STATUS_DIFFERENT: "Размер отличается",
}

CATALOG_HEADERS = ["Папка", "Имя", "Расширение", "Категория", "Размер (байт)",
                   "Размер", "Изменён", "Относительный путь"]
CATALOG_HEADERS_WITH_PATH = CATALOG_HEADERS + ["Полный путь"]

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_MAX_ROWS = 1_000_000


@dataclass
class CatalogItem:
    name: str
    size: int
    ext: str = ""
    category: str = ""
    mtime: float = 0.0
    folder: str = ""
    relpath: str = ""
    abspath: str = ""

    def __post_init__(self) -> None:
        self.name = self.name or ""
        self.ext = (self.ext or os.path.splitext(self.name)[1].lstrip(".")).lower()
        self.category = self.category or core.category_of(self.ext)
        self.size = int(self.size or 0)
        self.folder = _slash(self.folder)
        self.relpath = _slash(self.relpath) or _join_rel(self.folder, self.name)
        self.abspath = self.abspath or ""


@dataclass
class Catalog:
    title: str
    items: "List[CatalogItem]"
    created: str = ""
    source: str = ""
    version: int = FORMAT_VERSION

    def __post_init__(self) -> None:
        if not self.created:
            self.created = datetime.now().strftime("%d.%m.%Y %H:%M")

    @property
    def count(self) -> int:
        return len(self.items)

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.items)


@dataclass
class CompareRow:
    status: str
    name: str
    category: str = ""
    size_left: Optional[int] = None
    size_right: Optional[int] = None
    folder_left: str = ""
    folder_right: str = ""
    relpath_left: str = ""
    relpath_right: str = ""


@dataclass
class CatalogDiff:
    left_title: str
    right_title: str
    rows: "List[CompareRow]" = field(default_factory=list)

    def of(self, status: str) -> "List[CompareRow]":
        return [row for row in self.rows if row.status == status]


def _slash(path: str) -> str:
    return (path or "").replace("/", "\\").strip("\\")


def _join_rel(folder: str, name: str) -> str:
    folder = _slash(folder)
    if folder:
        return folder + "\\" + name
    return name


def _clean(value) -> str:
    text = "" if value is None else str(value)
    return _INVALID_XML.sub("", text)


def _xml(value) -> str:
    return (_clean(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _safe_sheet_name(name: str, used: set) -> str:
    cleaned = re.sub(r"[:\\/?*\[\]]", " ", _clean(name)).strip() or "Лист"
    cleaned = cleaned[:31]
    candidate = cleaned
    n = 2
    while candidate.casefold() in used:
        suffix = " (%d)" % n
        candidate = cleaned[:31 - len(suffix)] + suffix
        n += 1
    used.add(candidate.casefold())
    return candidate


def _col_name(index: int) -> str:
    name = ""
    n = index + 1
    while n:
        n, rem = divmod(n - 1, 26)
        name = chr(65 + rem) + name
    return name


def items_from_files(files: Sequence[core.FileInfo], root: Optional[str] = None
                      ) -> "List[CatalogItem]":
    """Строит элементы каталога. Пути относительно root, без диска и профиля."""
    root_abs = os.path.abspath(root) if root else ""
    items: "List[CatalogItem]" = []
    for info in files:
        rel = info.name
        if root_abs:
            try:
                rel = os.path.relpath(info.path, root_abs)
            except ValueError:
                rel = info.name
        rel = _slash(rel)
        if rel.startswith("..\\") or rel == "..":
            rel = info.name
        folder = os.path.dirname(rel)
        items.append(CatalogItem(
            name=info.name, size=info.size, ext=info.ext,
            category=core.category_of(info.ext), mtime=info.mtime,
            folder=folder, relpath=rel))
    items.sort(key=lambda item: (item.relpath.casefold(), item.name.casefold()))
    return items


def _category_rows(items: Sequence[CatalogItem]) -> "List[list]":
    counts: "Dict[str, List[int]]" = {}
    order = [name for name, _desc, _exts in core.CATEGORIES] + [core.OTHER_CATEGORY]
    for item in items:
        bucket = counts.setdefault(item.category, [0, 0])
        bucket[0] += 1
        bucket[1] += item.size
    rows = []
    for name in order:
        if name in counts:
            count, size = counts.pop(name)
            rows.append([name, count, size, core.format_size(size)])
    for name in sorted(counts):
        count, size = counts[name]
        rows.append([name, count, size, core.format_size(size)])
    return rows


def _extension_rows(items: Sequence[CatalogItem]) -> "List[list]":
    counts: "Dict[str, List[int]]" = {}
    for item in items:
        key = item.ext or "—"
        bucket = counts.setdefault(key, [0, 0])
        bucket[0] += 1
        bucket[1] += item.size
    rows = []
    for ext, (count, size) in sorted(counts.items(), key=lambda pair: (-pair[1][1], pair[0])):
        rows.append([ext, count, size, core.format_size(size)])
    return rows


def _catalog_sheets(catalog: Catalog, include_paths: bool) -> "List[tuple]":
    summary = [
        ["Каталог", catalog.title],
        ["Создан", catalog.created],
        ["Источник", catalog.source],
        ["Файлов", catalog.count],
        ["Общий размер (байт)", catalog.total_size],
        ["Общий размер", core.format_size(catalog.total_size)],
        ["Формат", "%s %d" % (FORMAT_ID, FORMAT_VERSION)],
        [],
        ["Категория", "Файлов", "Размер (байт)", "Размер"],
    ]
    summary.extend(_category_rows(catalog.items))
    summary.append([])
    summary.append(["Расширение", "Файлов", "Размер (байт)", "Размер"])
    summary.extend(_extension_rows(catalog.items))

    headers = CATALOG_HEADERS_WITH_PATH if include_paths else CATALOG_HEADERS
    rows = []
    for item in catalog.items:
        row = [item.folder, item.name, item.ext, item.category, item.size,
               core.format_size(item.size),
               core.format_time(item.mtime) if item.mtime else "",
               item.relpath]
        if include_paths:
            row.append(item.abspath)
        rows.append(row)
    return [("Сводка", None, summary), ("Каталог", headers, rows)]


def _diff_sheets(diff: CatalogDiff) -> "List[tuple]":
    def size_of(status: str, side: str) -> int:
        total = 0
        for row in diff.of(status):
            value = row.size_left if side == "left" else row.size_right
            if value:
                total += value
        return total

    summary = [
        ["Сравнение каталогов", ""],
        ["Этот каталог", diff.left_title],
        ["Другой каталог", diff.right_title],
        ["Дата", datetime.now().strftime("%d.%m.%Y %H:%M")],
        [],
        ["Статус", "Файлов", "Размер в этом", "Размер в другом"],
    ]
    for status in (STATUS_SAME, STATUS_LEFT, STATUS_RIGHT, STATUS_DIFFERENT):
        rows = diff.of(status)
        summary.append([STATUS_TITLES[status], len(rows),
                        size_of(status, "left"), size_of(status, "right")])
    headers = ["Статус", "Имя", "Категория", "Размер в этом (байт)", "Размер в этом",
               "Размер в другом (байт)", "Размер в другом", "Папка в этом", "Папка в другом"]
    body = []
    order = {STATUS_DIFFERENT: 0, STATUS_RIGHT: 1, STATUS_LEFT: 2, STATUS_SAME: 3}
    for row in sorted(diff.rows, key=lambda item: (order.get(item.status, 9),
                                                    item.name.casefold())):
        body.append([
            STATUS_TITLES.get(row.status, row.status), row.name, row.category,
            "" if row.size_left is None else row.size_left,
            "" if row.size_left is None else core.format_size(row.size_left),
            "" if row.size_right is None else row.size_right,
            "" if row.size_right is None else core.format_size(row.size_right),
            row.folder_left, row.folder_right,
        ])
    return [("Сводка", None, summary), ("Результат", headers, body)]


def write_xlsx(path: str, sheets: Sequence[tuple]) -> None:
    """Пишет книгу: список (имя листа, заголовки или None, строки)."""
    if sum(len(rows) + (1 if headers else 0) for _n, headers, rows in sheets) > _MAX_ROWS:
        raise ValueError("Слишком много строк для одного файла Excel (больше %d)" % _MAX_ROWS)
    used = set()
    sheet_names = [_safe_sheet_name(name, used) for name, _h, _r in sheets]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types(len(sheets)))
        zf.writestr("_rels/.rels", _root_rels())
        zf.writestr("xl/workbook.xml", _workbook(sheet_names))
        zf.writestr("xl/_rels/workbook.xml.rels", _workbook_rels(len(sheets)))
        zf.writestr("xl/styles.xml", _styles())
        for index, ((_name, headers, rows), sheet_name) in enumerate(zip(sheets, sheet_names), 1):
            zf.writestr("xl/worksheets/sheet%d.xml" % index, _sheet_xml(headers, rows))
        # sheet_name is written via workbook; keep the argument used.
        del sheet_name
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(buffer.getvalue())


def write_catalog(catalog: Catalog, path: str, include_paths: bool = False) -> int:
    """Сохраняет каталог в .xlsx или .csv. Возвращает число файлов."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        write_xlsx(path, _catalog_sheets(catalog, include_paths))
        return catalog.count
    if ext == ".csv":
        headers = CATALOG_HEADERS_WITH_PATH if include_paths else CATALOG_HEADERS
        rows = _catalog_sheets(catalog, include_paths)[1][2]
        # Первые строки CSV — короткая шапка, чтобы файл читался и без Excel.
        meta = [["# " + FORMAT_ID, FORMAT_VERSION], ["# Название", catalog.title],
                ["# Создан", catalog.created], ["# Источник", catalog.source]]
        core.export_table(path, headers, meta + rows)
        return catalog.count
    raise ValueError("Каталог сохраняется в .xlsx или .csv")


def write_diff(diff: CatalogDiff, path: str) -> int:
    ext = os.path.splitext(path)[1].lower()
    sheets = _diff_sheets(diff)
    if ext == ".xlsx":
        write_xlsx(path, sheets)
        return len(diff.rows)
    if ext == ".csv":
        headers, rows = sheets[1][1], sheets[1][2]
        core.export_table(path, headers, rows)
        return len(diff.rows)
    raise ValueError("Результат сравнения сохраняется в .xlsx или .csv")


def compare_catalogs(left: Catalog, right: Catalog) -> CatalogDiff:
    """Сравнивает по имени и размеру. Папки остаются справочными."""
    left_groups: "Dict[str, List[CatalogItem]]" = {}
    right_groups: "Dict[str, List[CatalogItem]]" = {}
    for item in left.items:
        left_groups.setdefault(item.name.casefold(), []).append(item)
    for item in right.items:
        right_groups.setdefault(item.name.casefold(), []).append(item)
    rows: "List[CompareRow]" = []
    for name in sorted(set(left_groups) | set(right_groups)):
        rows.extend(_compare_name(left_groups.get(name, []), right_groups.get(name, [])))
    return CatalogDiff(left.title or "Этот каталог", right.title or "Другой каталог", rows)


def _compare_name(left_items: Sequence[CatalogItem],
                  right_items: Sequence[CatalogItem]) -> "List[CompareRow]":
    left = sorted(left_items, key=lambda item: (item.size, item.relpath.casefold()))
    right = sorted(right_items, key=lambda item: (item.size, item.relpath.casefold()))
    i = j = 0
    pending_left: "List[CatalogItem]" = []
    pending_right: "List[CatalogItem]" = []
    rows: "List[CompareRow]" = []
    while i < len(left) and j < len(right):
        if left[i].size == right[j].size:
            rows.append(_pair(STATUS_SAME, left[i], right[j]))
            i += 1
            j += 1
        elif left[i].size < right[j].size:
            pending_left.append(left[i])
            i += 1
        else:
            pending_right.append(right[j])
            j += 1
    pending_left.extend(left[i:])
    pending_right.extend(right[j:])
    while pending_left and pending_right:
        rows.append(_pair(STATUS_DIFFERENT, pending_left.pop(0), pending_right.pop(0)))
    for item in pending_left:
        rows.append(_pair(STATUS_LEFT, item, None))
    for item in pending_right:
        rows.append(_pair(STATUS_RIGHT, None, item))
    return rows


def _pair(status: str, left: Optional[CatalogItem], right: Optional[CatalogItem]) -> CompareRow:
    sample = left or right
    assert sample is not None
    return CompareRow(
        status=status, name=sample.name, category=sample.category,
        size_left=None if left is None else left.size,
        size_right=None if right is None else right.size,
        folder_left="" if left is None else left.folder,
        folder_right="" if right is None else right.folder,
        relpath_left="" if left is None else left.relpath,
        relpath_right="" if right is None else right.relpath)


def read_catalog(path: str) -> Catalog:
    """Читает каталог FileHunter (.xlsx/.csv) или прежний экспорт списка файлов."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return _read_xlsx(path)
    if ext in (".csv", ".txt", ".tsv"):
        return _read_table(path)
    raise ValueError("Ожидается файл .xlsx, .csv или .txt")


def _read_table(path: str) -> Catalog:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        except csv.Error:
            dialect = csv.excel
            dialect.delimiter = ";" if sample.count(";") >= sample.count(",") else ","
        rows = list(csv.reader(fh, dialect))
    title = os.path.splitext(os.path.basename(path))[0]
    created = ""
    data_rows = []
    header = None
    for row in rows:
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        if cells[0].startswith("#"):
            if len(cells) > 1 and "название" in cells[0].casefold():
                title = cells[1] or title
            if len(cells) > 1 and "создан" in cells[0].casefold():
                created = cells[1]
            continue
        if header is None and _looks_like_header(cells):
            header = cells
            continue
        if header is None:
            continue
        data_rows.append(cells)
    if header is None:
        raise ValueError("В файле нет строки заголовков каталога")
    items = [_item_from_mapping(_row_map(header, row)) for row in data_rows]
    items = [item for item in items if item is not None]
    return Catalog(title=title, items=items, created=created, source=os.path.basename(path))


def _looks_like_header(cells: Sequence[str]) -> bool:
    folded = {cell.casefold() for cell in cells}
    has_name = "имя" in folded or "имя файла" in folded
    has_size = ("размер (байт)" in folded or "размер" in folded or "size" in folded)
    return has_name and has_size


def _row_map(header: Sequence[str], row: Sequence[str]) -> dict:
    mapped = {}
    for index, name in enumerate(header):
        mapped[name.strip().casefold()] = row[index].strip() if index < len(row) else ""
    return mapped


def _item_from_mapping(mapped: dict) -> Optional[CatalogItem]:
    name = mapped.get("имя") or mapped.get("имя файла") or ""
    if not name:
        rel = mapped.get("относительный путь") or mapped.get("полный путь") or ""
        name = os.path.basename(rel)
    if not name:
        return None
    size_text = mapped.get("размер (байт)") or mapped.get("size") or ""
    size = _parse_int(size_text)
    if size is None:
        size = _parse_int(mapped.get("размер", ""))
    if size is None:
        size = 0
    ext = mapped.get("расширение") or mapped.get("тип") or ""
    folder = mapped.get("папка") or ""
    relpath = mapped.get("относительный путь") or ""
    abspath = mapped.get("полный путь") or ""
    if not relpath:
        relpath = _join_rel(folder, name) if folder and not _is_abs(folder) else name
    mtime = _parse_time(mapped.get("изменён") or mapped.get("изменен") or "")
    return CatalogItem(name=name, size=size, ext=ext.lstrip("."),
                       category=mapped.get("категория") or "", mtime=mtime,
                       folder=folder if not _is_abs(folder) else "",
                       relpath=relpath if not _is_abs(relpath) else name,
                       abspath=abspath)


def _is_abs(path: str) -> bool:
    return bool(path) and (os.path.isabs(path) or (len(path) > 2 and path[1] == ":"))


def _parse_int(text: str) -> Optional[int]:
    digits = re.sub(r"[^\d]", "", text or "")
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def _parse_time(text: str) -> float:
    text = (text or "").strip()
    if not text or text == "—":
        return 0.0
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).timestamp()
        except ValueError:
            continue
    return 0.0


def _read_xlsx(path: str) -> Catalog:
    with zipfile.ZipFile(path) as zf:
        shared = _shared_strings(zf)
        sheet_paths = _sheet_paths(zf)
        title = os.path.splitext(os.path.basename(path))[0]
        created = ""
        source = os.path.basename(path)
        items: "List[CatalogItem]" = []
        catalog_sheet = None
        for name, sheet_path in sheet_paths:
            if name.casefold() == "каталог":
                catalog_sheet = sheet_path
            if name.casefold() == "сводка":
                meta = _sheet_rows(zf, sheet_path, shared)
                for row in meta:
                    if len(row) >= 2 and row[0].strip().casefold() == "каталог":
                        title = row[1].strip() or title
                    elif len(row) >= 2 and row[0].strip().casefold() == "создан":
                        created = row[1].strip()
                    elif len(row) >= 2 and row[0].strip().casefold() == "источник":
                        source = row[1].strip() or source
        if catalog_sheet is None and sheet_paths:
            catalog_sheet = sheet_paths[-1][1]
        if catalog_sheet is None:
            raise ValueError("В книге нет листов")
        rows = _sheet_rows(zf, catalog_sheet, shared)
    header_index = None
    for index, row in enumerate(rows):
        if _looks_like_header(row):
            header_index = index
            break
    if header_index is None:
        raise ValueError("На листе «Каталог» нет заголовков")
    header = rows[header_index]
    for row in rows[header_index + 1:]:
        if not any(cell.strip() for cell in row):
            continue
        item = _item_from_mapping(_row_map(header, row))
        if item is not None:
            items.append(item)
    return Catalog(title=title, items=items, created=created, source=source)


def _sheet_paths(zf: zipfile.ZipFile) -> "List[Tuple[str, str]]":
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    targets = {}
    for rel in rels:
        rid = rel.attrib.get("Id")
        target = rel.attrib.get("Target", "")
        if rid and target:
            target = target.lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            targets[rid] = target
    found = []
    for sheet in workbook.findall("m:sheets/m:sheet", _NS):
        name = sheet.attrib.get("name", "Лист")
        rid = sheet.attrib.get("{%s}id" % _NS["r"])
        if rid and rid in targets:
            found.append((name, targets[rid]))
    return found


def _shared_strings(zf: zipfile.ZipFile) -> "List[str]":
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    values = []
    for si in root.findall("m:si", _NS):
        texts = [node.text or "" for node in si.iter("{%s}t" % _NS["m"])]
        values.append("".join(texts))
    return values


def _sheet_rows(zf: zipfile.ZipFile, sheet_path: str, shared: Sequence[str]) -> "List[List[str]]":
    root = ET.fromstring(zf.read(sheet_path))
    rows = []
    for row in root.findall("m:sheetData/m:row", _NS):
        values = {}
        for cell in row.findall("m:c", _NS):
            ref = cell.attrib.get("r", "")
            col = _col_index(ref)
            values[col] = _cell_text(cell, shared)
        if not values:
            rows.append([])
            continue
        width = max(values) + 1
        rows.append([values.get(i, "") for i in range(width)])
    return rows


def _col_index(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha())
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch.upper()) - 64)
    return max(0, index - 1)


def _cell_text(cell: ET.Element, shared: Sequence[str]) -> str:
    kind = cell.attrib.get("t", "")
    if kind == "inlineStr":
        return "".join(node.text or "" for node in cell.iter("{%s}t" % _NS["m"]))
    node = cell.find("m:v", _NS)
    if node is None or node.text is None:
        return ""
    if kind == "s":
        try:
            return shared[int(node.text)]
        except (ValueError, IndexError):
            return ""
    return node.text


def _content_types(count: int) -> str:
    sheets = "".join(
        '<Override PartName="/xl/worksheets/sheet%d.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        % i for i in range(1, count + 1))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + sheets + "</Types>"
    )


def _root_rels() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )


def _workbook(names: Sequence[str]) -> str:
    sheets = "".join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_xml(name), i, i)
        for i, name in enumerate(names, 1))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>%s</sheets></workbook>" % sheets
    )


def _workbook_rels(count: int) -> str:
    body = "".join(
        '<Relationship Id="rId%d" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet%d.xml"/>' % (i, i) for i in range(1, count + 1))
    body += (
        '<Relationship Id="rId%d" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>' % (count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        "%s</Relationships>" % body
    )


def _styles() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        "</cellXfs></styleSheet>"
    )


def _sheet_xml(headers: Optional[Sequence[str]], rows: Iterable[Sequence]) -> str:
    table: "List[Sequence]" = []
    header_len = 0
    if headers:
        table.append(list(headers))
        header_len = len(headers)
    table.extend(rows)
    width = header_len
    for row in table:
        width = max(width, len(row))
    cols = ""
    if width:
        parts = []
        for index in range(width):
            parts.append('<col min="%d" max="%d" width="%d" customWidth="1"/>'
                         % (index + 1, index + 1, 18 if index else 28))
        cols = "<cols>%s</cols>" % "".join(parts)
    out = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        '<sheetViews><sheetView workbookViewId="0">',
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>',
        "</sheetView></sheetViews>",
        cols,
        "<sheetData>",
    ]
    for r_index, row in enumerate(table, 1):
        cells = []
        for c_index, value in enumerate(row):
            ref = "%s%d" % (_col_name(c_index), r_index)
            style = ' s="1"' if r_index == 1 and headers else ""
            if isinstance(value, bool):
                value = int(value)
            if isinstance(value, int) and not isinstance(value, bool):
                cells.append('<c r="%s"%s><v>%d</v></c>' % (ref, style, value))
            elif value is None or value == "":
                continue
            else:
                cells.append('<c r="%s"%s t="inlineStr"><is><t>%s</t></is></c>'
                             % (ref, style, _xml(value)))
        if cells:
            out.append('<row r="%d">%s</row>' % (r_index, "".join(cells)))
    out.append("</sheetData></worksheet>")
    return "".join(out)


def safe_filename(title: str) -> str:
    """Имя файла каталога без символов, запрещённых в Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title or "").strip().rstrip(". ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned or "Каталог")[:80]
