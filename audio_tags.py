# -*- coding: utf-8 -*-
"""Минималистичный читатель тегов аудиофайлов без внешних зависимостей.

Поддерживаются: ID3v2 (mp3), ID3v1 (mp3, запасной вариант), FLAC (Vorbis Comment).
Используется только для переменных {artist}, {album}, {title} в шаблоне сортировки.
Любая ошибка чтения не критична: возвращается пустой словарь, а имя исполнителя
тогда угадывается из имени файла (см. core.guess_artist_title).
"""
from __future__ import annotations

import os
import struct

MAX_TAG_READ = 512 * 1024  # не читаем больше 0,5 МБ метаданных

_ID3V2_FRAMES = {
    "TIT2": "title", "TPE1": "artist", "TALB": "album",
    "TYER": "year", "TDRC": "year", "TCOM": "composer",
}
# ID3v2.2 (3-символьные идентификаторы)
_ID3V22_FRAMES = {"TT2": "title", "TP1": "artist", "TAL": "album", "TYE": "year"}


def read_tags(path: str) -> dict:
    """Возвращает {'artist': ..., 'album': ..., 'title': ...} — что удалось прочитать."""
    try:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".flac":
            return _read_flac(path)
        if ext == ".mp3":
            tags = _read_id3v2(path)
            if not (tags.get("artist") and tags.get("title")):
                for k, v in _read_id3v1(path).items():
                    tags.setdefault(k, v)
            return tags
        return {}
    except Exception:
        return {}


def _syncsafe(data: bytes) -> int:
    value = 0
    for b in data[:4]:
        value = (value << 7) | (b & 0x7F)
    return value


def _decode_text(payload: bytes) -> str:
    if not payload:
        return ""
    enc = payload[0]
    raw = payload[1:]
    try:
        if enc == 0:
            text = raw.decode("latin-1", "ignore")
        elif enc == 1:
            text = raw.decode("utf-16", "ignore")
        elif enc == 2:
            text = raw.decode("utf-16-be", "ignore")
        else:
            text = raw.decode("utf-8", "ignore")
    except Exception:
        return ""
    return text.split("\x00")[0].strip()


def _read_id3v2(path: str) -> dict:
    with open(path, "rb") as f:
        head = f.read(10)
        if len(head) < 10 or head[:3] != b"ID3":
            return {}
        major = head[3]
        size = _syncsafe(head[6:10])
        data = f.read(min(size, MAX_TAG_READ))
    if major == 2:
        id_len, size_len = 3, 3
        frames = _ID3V22_FRAMES
    else:
        id_len, size_len = 4, 4
        frames = _ID3V2_FRAMES
    header_len = id_len + size_len + (2 if id_len == 4 else 0)  # v2.3+: +2 байта флагов
    out: dict = {}
    pos = 0
    while pos + header_len <= len(data):
        fid = data[pos:pos + id_len].decode("latin-1")
        if not fid.strip("\x00 "):
            break
        if id_len == 4:
            raw_size = data[pos + 4:pos + 8]
            fsize = _syncsafe(raw_size) if major >= 4 else int.from_bytes(raw_size, "big")
        else:
            fsize = int.from_bytes(data[pos + 3:pos + 6], "big")
        pos += header_len
        if fsize <= 0 or pos + fsize > len(data):
            break
        payload = data[pos:pos + fsize]
        pos += fsize
        key = frames.get(fid)
        if key and key not in out:
            text = _decode_text(payload)
            if text:
                out[key] = text
        if all(k in out for k in ("title", "artist", "album")):
            break
    return out


def _read_id3v1(path: str) -> dict:
    try:
        if os.path.getsize(path) < 128:
            return {}
        with open(path, "rb") as f:
            f.seek(-128, os.SEEK_END)
            block = f.read(128)
    except OSError:
        return {}
    if block[:3] != b"TAG":
        return {}

    def field(a: int, b: int) -> str:
        return block[a:b].split(b"\x00")[0].decode("latin-1", "ignore").strip()

    return {"title": field(3, 33), "artist": field(33, 63),
            "album": field(63, 93), "year": field(93, 97)}


def _read_flac(path: str) -> dict:
    with open(path, "rb") as f:
        if f.read(4) != b"fLaC":
            return {}
        out: dict = {}
        for _ in range(64):
            header = f.read(4)
            if len(header) < 4:
                break
            is_last = bool(header[0] & 0x80)
            block_type = header[0] & 0x7F
            size = int.from_bytes(header[1:4], "big")
            if size > MAX_TAG_READ:
                f.seek(size, os.SEEK_CUR)
            else:
                data = f.read(size)
                if block_type == 4:  # VORBIS_COMMENT
                    out.update(_parse_vorbis(data))
            if is_last:
                break
        return out


def _parse_vorbis(data: bytes) -> dict:
    try:
        pos = 0
        vendor_len = struct.unpack_from("<I", data, pos)[0]
        pos += 4 + vendor_len
        count = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        mapping = {"artist": "artist", "album": "album", "title": "title",
                   "date": "year", "year": "year"}
        out: dict = {}
        for _ in range(count):
            ln = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            comment = data[pos:pos + ln].decode("utf-8", "ignore")
            pos += ln
            if "=" in comment:
                k, v = comment.split("=", 1)
                key = mapping.get(k.strip().lower())
                if key and v.strip() and key not in out:
                    out[key] = v.strip()
        return out
    except Exception:
        return {}
