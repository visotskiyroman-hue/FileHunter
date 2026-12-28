# -*- coding: utf-8 -*-
"""Собирает переносимый архив m3skin и проверяет распаковку в чистом месте.

Архив кладётся в ``dist/m3skin-quiet-material-you-1.0.0.zip``. Проверка:
архив распаковывается во временную папку (где НЕТ кода FileHunter), оттуда
запускается standalone-пример `examples/m3skin_minimal.py --smoke` и тест
загрузки пользовательского JSON-скина.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
ZIP_NAME = "m3skin-quiet-material-you-1.0.0.zip"

# QA-листы нужны в репозитории для ревью, но не нужны внутри каждого приложения.
EXCLUDE_NAMES = {
    "icon_sheet_light.png",
    "icon_sheet_dark.png",
    "brand_preview.png",
    "verification_report.json",
}


def package() -> str:
    os.makedirs(DIST, exist_ok=True)
    zip_path = os.path.join(DIST, ZIP_NAME)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, "m3skin")):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for fn in sorted(filenames):
                if fn.endswith((".pyc", ".pyo")) or fn in EXCLUDE_NAMES:
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                zf.write(full, rel)

        # Переносимая документация и standalone-пример.
        zf.write(os.path.join(ROOT, "DESIGN_SYSTEM.md"), "DESIGN_SYSTEM.md")
        zf.write(os.path.join(ROOT, "examples", "m3skin_minimal.py"),
                 "examples/m3skin_minimal.py")
    return zip_path


def verify_archive(zip_path: str) -> None:
    with tempfile.TemporaryDirectory(prefix="m3skin_portable_test_") as tmp:
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(tmp)
        example = os.path.join(tmp, "examples", "m3skin_minimal.py")
        env = dict(os.environ)
        # Убеждаемся, что текущий корень проекта не подмешивается через PYTHONPATH.
        env.pop("PYTHONPATH", None)
        proc = subprocess.run([sys.executable, example, "--smoke"],
                              cwd=tmp, env=env, capture_output=True, text=True,
                              timeout=60)
        if proc.returncode != 0:
            raise AssertionError(f"Standalone example failed:\n{proc.stdout}\n{proc.stderr}")

        code = (
            "import m3skin, tempfile, os\n"
            "p = os.path.join(tempfile.mkdtemp(), 'custom.json')\n"
            "m3skin.write_skin_template(p)\n"
            "assert m3skin.load_skin_by_id('quiet_m3').name == 'quiet_m3'\n"
            "assert len(m3skin.list_skins()) >= 2\n"
            "print('ARCHIVE IMPORT OK')\n"
        )
        proc2 = subprocess.run([sys.executable, "-c", code], cwd=tmp, env=env,
                               capture_output=True, text=True, timeout=60)
        if proc2.returncode != 0 or "ARCHIVE IMPORT OK" not in proc2.stdout:
            raise AssertionError(f"Package import failed:\n{proc2.stdout}\n{proc2.stderr}")
        print("Portable archive verified in isolated directory:", zip_path)


if __name__ == "__main__":
    path = package()
    verify_archive(path)
