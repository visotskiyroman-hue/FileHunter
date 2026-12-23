# -*- coding: utf-8 -*-
"""Небольшое хранилище настроек FileHunter (JSON, без внешних зависимостей).

Файл лежит в %APPDATA%\\FileHunter\\settings.json (Windows) или
~/.filehunter/settings.json (остальные системы). Здесь запоминаются последние
папки, чтобы диалоги и поля открывались там, где пользователь остановился.
Любая ошибка чтения/записи не должна мешать работе программы.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from typing import Optional

APP_DIR_NAME = "FileHunter"


def settings_path() -> str:
    """Путь к файлу настроек пользователя."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if base:
            return os.path.join(base, APP_DIR_NAME, "settings.json")
    return os.path.join(os.path.expanduser("~"), "." + APP_DIR_NAME.casefold(),
                        "settings.json")


def _read(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: str, data: dict) -> bool:
    folder = os.path.dirname(path)
    try:
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="settings_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except OSError:
        return False
    return True


class SettingsStore:
    """Словарь настроек с автоматическим сохранением на диск."""

    def __init__(self, path: Optional[str] = None, load: bool = True) -> None:
        self.path = path or settings_path()
        self.data: dict = _read(self.path) if load else {}

    def get(self, key: str, default=""):
        value = self.data.get(key, default)
        return default if value is None else value

    def set(self, key: str, value) -> None:
        if self.data.get(key) == value:
            return
        self.data[key] = value
        _write(self.path, self.data)

    def update(self, values: dict) -> None:
        changed = False
        for key, value in values.items():
            if self.data.get(key) != value:
                self.data[key] = value
                changed = True
        if changed:
            _write(self.path, self.data)

    def save(self) -> bool:
        return _write(self.path, self.data)


def load_settings(path: Optional[str] = None) -> dict:
    return _read(path or settings_path())


def save_settings(data: dict, path: Optional[str] = None) -> bool:
    return _write(path or settings_path(), dict(data or {}))
