# -*- coding: utf-8 -*-
"""Превью файлов без сторонних библиотек.

Для изображений, PDF, офисных документов, видео и аудио используется
системный поставщик миниатюр Windows (IShellItemImageFactory). Если Windows
не умеет строить миниатюру, показывается значок типа файла. Текстовые файлы
читаются напрямую (первые килобайты).
"""
from __future__ import annotations

import ctypes
import os
import uuid
from ctypes import wintypes
from typing import Optional, Tuple

THUMB_SIZE = (300, 300)
MAX_TEXT_BYTES = 128 * 1024
MAX_TEXT_CHARS = 5000

TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".log", ".ini", ".cfg", ".conf",
    ".json", ".xml", ".html", ".htm", ".css", ".js", ".ts", ".py", ".bat", ".cmd",
    ".ps1", ".sql", ".yml", ".yaml", ".toml", ".reg", ".srt", ".vtt",
}

_IS_WINDOWS = os.name == "nt"

# Флаги IShellItemImageFactory::GetImage.
_SIIGBF_RESIZETOFIT = 0x00
_SIIGBF_BIGGERSIZEOK = 0x01
_SIIGBF_ICONONLY = 0x04
_SIIGBF_THUMBNAILONLY = 0x08

_COINIT_APARTMENTTHREADED = 0x2


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> _GUID:
    value = uuid.UUID(text)
    return _GUID(value.fields[0], value.fields[1], value.fields[2],
                 (ctypes.c_ubyte * 8)(*value.bytes[8:]))


_IID_ISHELLITEMIMAGEFACTORY = _guid("BCC18B79-BA16-442F-80C4-8A59C30C463B")


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class _BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG),
        ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG),
        ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD),
        ("bmBitsPixel", wintypes.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


if _IS_WINDOWS:
    _ole32 = ctypes.WinDLL("ole32")
    _shell32 = ctypes.WinDLL("shell32")
    _gdi32 = ctypes.WinDLL("gdi32")

    _ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    _ole32.CoInitializeEx.restype = ctypes.c_long
    _ole32.CoUninitialize.argtypes = []
    _ole32.CoUninitialize.restype = None

    _shell32.SHCreateItemFromParsingName.argtypes = [
        wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _shell32.SHCreateItemFromParsingName.restype = ctypes.c_long

    _gdi32.GetObjectW.argtypes = [wintypes.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
    _gdi32.GetObjectW.restype = ctypes.c_int
    _gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    _gdi32.CreateCompatibleDC.restype = wintypes.HDC
    _gdi32.DeleteDC.argtypes = [wintypes.HDC]
    _gdi32.DeleteDC.restype = wintypes.BOOL
    _gdi32.GetDIBits.argtypes = [
        wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
        ctypes.c_void_p, ctypes.POINTER(_BITMAPINFO), wintypes.UINT,
    ]
    _gdi32.GetDIBits.restype = ctypes.c_int
    _gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _gdi32.DeleteObject.restype = wintypes.BOOL
else:  # pragma: no cover - приложение Windows-only
    _ole32 = _shell32 = _gdi32 = None


def _bgra_to_ppm(data: bytes, width: int, height: int,
                 bg_rgb: Tuple[int, int, int] = (255, 255, 255)) -> Optional[bytes]:
    """Преобразует BGRA-пиксели (сверху вниз) в PPM с подложкой ``bg_rgb``."""
    expected = width * height * 4
    if width <= 0 or height <= 0 or len(data) < expected:
        return None
    try:
        bg_r, bg_g, bg_b = (max(0, min(255, int(v))) for v in bg_rgb[:3])
    except Exception:
        bg_r = bg_g = bg_b = 255
    # У DDB-битмапов альфа может отсутствовать (все нули) — тогда считаем
    # изображение непрозрачным. Иначе накладываем на фон bg_rgb.
    use_alpha = any(data[3:expected:4])
    out = bytearray(width * height * 3)
    out_pos = 0
    for pos in range(0, expected, 4):
        blue = data[pos]
        green = data[pos + 1]
        red = data[pos + 2]
        if use_alpha:
            alpha = data[pos + 3]
            if alpha != 255:
                inv = 255 - alpha
                red = (red * alpha + bg_r * inv) // 255
                green = (green * alpha + bg_g * inv) // 255
                blue = (blue * alpha + bg_b * inv) // 255
        out[out_pos] = red
        out[out_pos + 1] = green
        out[out_pos + 2] = blue
        out_pos += 3
    return b"P6\n%d %d\n255\n" % (width, height) + bytes(out)


def _hbitmap_to_ppm(hbitmap, bg_rgb: Tuple[int, int, int] = (255, 255, 255)) -> Optional[bytes]:
    if not _IS_WINDOWS or not hbitmap:
        return None
    bitmap = _BITMAP()
    if not _gdi32.GetObjectW(hbitmap, ctypes.sizeof(_BITMAP), ctypes.byref(bitmap)):
        return None
    width = int(bitmap.bmWidth)
    height = int(abs(bitmap.bmHeight))
    if width <= 0 or height <= 0 or width * height > 20_000_000:
        return None
    hdc = _gdi32.CreateCompatibleDC(None)
    if not hdc:
        return None
    try:
        info = _BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height  # top-down DIB
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0  # BI_RGB
        info.bmiHeader.biSizeImage = width * height * 4
        buffer = ctypes.create_string_buffer(width * height * 4)
        lines = _gdi32.GetDIBits(hdc, hbitmap, 0, height, buffer,
                                 ctypes.byref(info), 0)
        if lines != height:
            return None
        return _bgra_to_ppm(buffer.raw, width, height, bg_rgb=bg_rgb)
    finally:
        _gdi32.DeleteDC(hdc)


def shell_thumbnail(path: str, size: Tuple[int, int] = THUMB_SIZE,
                    icon_only: bool = False,
                    bg_rgb: Tuple[int, int, int] = (255, 255, 255)) -> Optional[bytes]:
    """Возвращает PPM-миниатюру файла через оболочку Windows или None."""
    if not _IS_WINDOWS:
        return None
    init_hr = _ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
    initialized = init_hr in (0, 1)  # S_OK / S_FALSE
    factory = ctypes.c_void_p()
    release = None
    hbitmap = wintypes.HBITMAP()
    try:
        hr = _shell32.SHCreateItemFromParsingName(
            path, None, ctypes.byref(_IID_ISHELLITEMIMAGEFACTORY),
            ctypes.byref(factory))
        if hr < 0 or not factory.value:
            return None
        vtable_address = ctypes.c_void_p.from_address(factory.value).value
        if not vtable_address:
            return None
        vtable = ctypes.cast(vtable_address, ctypes.POINTER(ctypes.c_void_p))
        get_image = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, _SIZE, ctypes.c_int,
            ctypes.POINTER(wintypes.HBITMAP))(vtable[3])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
        flags = (_SIIGBF_ICONONLY | _SIIGBF_BIGGERSIZEOK
                 if icon_only else _SIIGBF_THUMBNAILONLY)
        hr = get_image(factory, _SIZE(int(size[0]), int(size[1])), flags,
                       ctypes.byref(hbitmap))
        if hr < 0 or not hbitmap.value:
            return None
        return _hbitmap_to_ppm(hbitmap, bg_rgb=bg_rgb)
    except Exception:
        return None
    finally:
        if hbitmap.value:
            _gdi32.DeleteObject(hbitmap)
        if release is not None and factory.value:
            try:
                release(factory)
            except Exception:
                pass
        if initialized:
            _ole32.CoUninitialize()


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_TEXT_BYTES + 1)
    except OSError:
        return None
    truncated = len(raw) > MAX_TEXT_BYTES
    raw = raw[:MAX_TEXT_BYTES]
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        # Блокнот и некоторые экспорты (например, .reg) сохраняют UTF-16.
        try:
            text = raw.decode("utf-16", errors="replace")
        except UnicodeDecodeError:
            return None
    else:
        if b"\x00" in raw[:4096]:
            return None
        text = None
        for encoding in ("utf-8-sig", "cp1251", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            return None
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS].rstrip() + "\n…"
    elif truncated:
        text = text.rstrip() + "\n…"
    return text


def image_size(path: str) -> Optional[Tuple[int, int]]:
    """Ширина и высота PNG/JPEG/GIF/BMP без сторонних библиотек."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
            if head.startswith(b"\x89PNG\r\n\x1a\n") and len(head) >= 24:
                import struct
                width, height = struct.unpack(">II", head[16:24])
                return int(width), int(height)
            if head.startswith(b"GIF8") and len(head) >= 10:
                import struct
                width, height = struct.unpack("<HH", head[6:10])
                return int(width), int(height)
            if head.startswith(b"BM") and len(head) >= 26:
                import struct
                width, height = struct.unpack("<ii", head[18:26])
                return int(width), abs(int(height))
            if head.startswith(b"\xff\xd8"):
                return _jpeg_size(fh, head)
    except OSError:
        return None
    return None


def _jpeg_size(fh, head: bytes) -> Optional[Tuple[int, int]]:
    import struct
    data = head
    pos = 2
    while pos + 8 < len(data) or True:
        if pos + 4 > len(data):
            extra = fh.read(pos + 4 - len(data) + 16)
            if not extra:
                return None
            data += extra
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            if pos + 9 > len(data):
                data += fh.read(pos + 9 - len(data))
            if pos + 9 > len(data):
                return None
            height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
            return int(width), int(height)
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD9:
            pos += 2
            continue
        if pos + 4 > len(data):
            data += fh.read(16)
        if pos + 4 > len(data):
            return None
        length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        pos += 2 + length
        if pos > 1024 * 1024:
            return None


def file_details(path: str) -> dict:
    """Дополнительные сведения для панели превью: размер картинки и теги аудио."""
    details: dict = {}
    ext = os.path.splitext(path)[1].lower()
    if ext in {".png", ".jpg", ".jpeg", ".gif", ".bmp"}:
        size = image_size(path)
        if size:
            details["width"], details["height"] = size
    if ext in {".mp3", ".flac"}:
        try:
            import audio_tags
            tags = audio_tags.read_tags(path) or {}
        except Exception:
            tags = {}
        for key in ("artist", "title", "album", "year"):
            value = str(tags.get(key) or "").strip()
            if value:
                details[key] = value
    return details


def format_details(details: dict) -> list:
    """Короткие строки для подписи под превью."""
    lines = []
    width = details.get("width")
    height = details.get("height")
    if width and height:
        lines.append("%d × %d" % (width, height))
    audio = []
    if details.get("artist"):
        audio.append(str(details["artist"]))
    if details.get("title"):
        audio.append(str(details["title"]))
    if audio:
        lines.append(" — ".join(audio))
    extra = []
    if details.get("album"):
        extra.append(str(details["album"]))
    if details.get("year"):
        extra.append(str(details["year"]))
    if extra:
        lines.append(" · ".join(extra))
    return lines


def render_preview(path: str, size: Tuple[int, int] = THUMB_SIZE,
                   bg_rgb: Tuple[int, int, int] = (255, 255, 255)) -> dict:
    """Строит превью: {'kind': 'text'|'image'|'icon'|'none', ...}.

    ``bg_rgb`` — цвет подложки при альфа-матировании миниатюр (по умолчанию белый).
    """
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXTENSIONS:
        text = _read_text(path)
        if text is not None:
            return {"kind": "text", "text": text}
    thumbnail = shell_thumbnail(path, size, icon_only=False, bg_rgb=bg_rgb)
    if thumbnail is not None:
        return {"kind": "image", "ppm": thumbnail}
    icon_side = max(64, min(160, int(size[0]) - 24))
    icon = shell_thumbnail(path, (icon_side, icon_side), icon_only=True, bg_rgb=bg_rgb)
    if icon is not None:
        return {"kind": "icon", "ppm": icon}
    return {"kind": "none", "text": "Превью для этого файла недоступно."}
