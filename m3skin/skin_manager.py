# -*- coding: utf-8 -*-
"""Discovery and loading of built-in and user JSON skins for ``m3skin``.

Skins are plain JSON files compatible with :class:`m3skin.tokens.SkinTokens`.
A skin only needs to define the color/type/spacing values it overrides — missing
keys are filled from the default Quiet Material You tokens, which makes writing
custom palettes easy.

Applications can pass their own ``user_dir`` (for example
``%APPDATA%/MyApp/skins``); skins placed there override bundled skins with the
same ``id`` and appear in :func:`list_skins` automatically.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Optional

from .tokens import (
    DEFAULT_SKIN_DICT,
    SkinTokens,
    load_default_skin,
    load_skin,
    resource_path,
)

BUILTIN_TITLES = {
    "quiet_m3": "Серо-голубой",
    "quiet_m3_sage": "Шалфей",
}


@dataclass(frozen=True)
class SkinInfo:
    """Metadata of an available skin (id, human title, path to JSON)."""

    id: str
    title: str
    path: Optional[str] = None


def _read_meta(path: str) -> tuple[str, str] | None:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    stem = os.path.splitext(os.path.basename(path))[0]
    skin_id = str(data.get("name") or stem).strip() or stem
    title = str(data.get("title") or BUILTIN_TITLES.get(skin_id, skin_id)).strip()
    return skin_id, title


def _builtin_skins() -> list[SkinInfo]:
    folder = resource_path("skins")
    result: list[SkinInfo] = []
    seen: set[str] = set()
    if os.path.isdir(folder):
        for fn in sorted(os.listdir(folder)):
            if not fn.lower().endswith(".json"):
                continue
            path = os.path.join(folder, fn)
            if not os.path.isfile(path):
                continue
            meta = _read_meta(path)
            if meta is None:
                continue
            skin_id, title = meta
            if skin_id in seen:
                continue
            seen.add(skin_id)
            result.append(SkinInfo(id=skin_id, title=title, path=path))

    # Guarantee the default skin is always available and listed first, even
    # inside a frozen executable if the skins folder was not bundled.
    if "quiet_m3" not in seen:
        fallback = SkinInfo(id="quiet_m3", title=BUILTIN_TITLES["quiet_m3"],
                            path=None)
        result.insert(0, fallback)
    result.sort(key=lambda s: (0 if s.id == "quiet_m3" else 1, s.id))
    return result


def list_skins(user_dir: Optional[str] = None) -> list[SkinInfo]:
    """Return available skins: bundled first, then user skins from ``user_dir``.

    A user JSON with the same ``name`` as a bundled skin replaces its file path
    (so palettes can be customised without touching application sources).
    Unknown or invalid JSON files are skipped safely.
    """
    by_id: dict[str, SkinInfo] = {s.id: s for s in _builtin_skins()}
    user_order: list[str] = []

    if user_dir:
        try:
            names = sorted(os.listdir(user_dir))
        except OSError:
            names = []
        for fn in names:
            if not fn.lower().endswith(".json"):
                continue
            path = os.path.join(user_dir, fn)
            if not os.path.isfile(path):
                continue
            meta = _read_meta(path)
            if meta is None:
                continue
            skin_id, title = meta
            if skin_id not in by_id:
                user_order.append(skin_id)
            by_id[skin_id] = SkinInfo(id=skin_id, title=title, path=path)

    # Built-ins keep their order (an overridden id simply points to the user
    # JSON), genuinely new user skins are appended sorted by id.
    ordered = [by_id[s.id] for s in _builtin_skins()]
    ordered.extend(by_id[k] for k in sorted(user_order))
    return ordered


def load_skin_by_id(skin_id: Optional[str], user_dir: Optional[str] = None) -> SkinTokens:
    """Load skin tokens by ``id``; unknown ids fall back to default skin."""
    wanted = (skin_id or "quiet_m3").strip()
    for info in list_skins(user_dir=user_dir):
        if info.id == wanted and info.path and os.path.isfile(info.path):
            try:
                return load_skin(info.path)
            except Exception:
                break
    return load_default_skin()


def write_skin_template(path: str, source: SkinTokens | dict | None = None) -> str:
    """Write an editable JSON skin template to ``path`` and return the path.

    ``source`` may be ``None`` (default Quiet Material You), a ``SkinTokens``
    instance or a ``dict``. Parent directories are created automatically.
    """
    if source is None:
        data = json.loads(json.dumps(DEFAULT_SKIN_DICT))
    elif isinstance(source, SkinTokens):
        data = source.to_dict()
    else:
        data = SkinTokens.from_dict(source).to_dict()
    data.setdefault("name", "my_custom_skin")
    folder = os.path.dirname(os.path.abspath(os.fspath(path)))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return os.path.abspath(os.fspath(path))
