"""Design tokens and skin loading for the Quiet Material You system.

Self-contained module: safe to import without Tk or Pillow. Resource lookup
honours PyInstaller's ``sys._MEIPASS`` so packaged executables find skins.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

COLOR_ROLES: tuple[str, ...] = (
    "primary", "on_primary", "primary_container", "on_primary_container",
    "secondary", "on_secondary", "secondary_container", "on_secondary_container",
    "tertiary", "on_tertiary", "tertiary_container", "on_tertiary_container",
    "error", "on_error", "error_container", "on_error_container",
    "surface", "surface_dim", "surface_bright",
    "surface_container_lowest", "surface_container_low", "surface_container",
    "surface_container_high", "surface_container_highest",
    "on_surface", "on_surface_variant", "outline", "outline_variant",
    "inverse_surface", "inverse_on_surface", "inverse_primary",
    "shadow", "scrim", "row_alt",
    "selection_bg", "selection_fg", "match_bg", "match_fg",
    "warning_container", "on_warning_container",
    "success", "success_container", "on_success_container",
)

TYPE_ROLES: tuple[str, ...] = (
    "display_small", "headline_small", "title_large", "title_medium",
    "title_small", "body_large", "body_medium", "body_small",
    "label_large", "label_medium", "label_small", "mono",
)

DEFAULT_TYPE_SCALE: dict[str, tuple[int, str]] = {
    "display_small": (24, "regular"),
    "headline_small": (18, "medium"),
    "title_large": (15, "medium"),
    "title_medium": (12, "medium"),
    "title_small": (11, "medium"),
    "body_large": (11, "regular"),
    "body_medium": (10, "regular"),
    "body_small": (9, "regular"),
    "label_large": (10, "medium"),
    "label_medium": (9, "medium"),
    "label_small": (9, "medium"),
    "mono": (10, "regular"),
}

DEFAULT_SPACING: dict[str, int] = {
    "xxs": 2, "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32,
}

DEFAULT_RADII: dict[str, int] = {
    "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 28, "full": 999, "card": 16,
}

DEFAULT_LIGHT: dict[str, str] = {
    "primary": "#465F78",
    "on_primary": "#FFFFFF",
    "primary_container": "#D8E5F2",
    "on_primary_container": "#102C40",
    "secondary": "#4D6375",
    "on_secondary": "#FFFFFF",
    "secondary_container": "#DCE8F3",
    "on_secondary_container": "#162C3F",
    "tertiary": "#5D5870",
    "on_tertiary": "#FFFFFF",
    "tertiary_container": "#E5E1F0",
    "on_tertiary_container": "#211C36",
    "error": "#A83C3C",
    "on_error": "#FFFFFF",
    "error_container": "#F9DEDC",
    "on_error_container": "#410E0B",
    "surface": "#F2F5F8",
    "surface_dim": "#DCE3EA",
    "surface_bright": "#F8FAFC",
    "surface_container_lowest": "#FCFDFE",
    "surface_container_low": "#EBF0F5",
    "surface_container": "#E5ECF2",
    "surface_container_high": "#DFE8F0",
    "surface_container_highest": "#D8E1EA",
    "on_surface": "#1B242E",
    "on_surface_variant": "#4B5967",
    "outline": "#758392",
    "outline_variant": "#D3DCE5",
    "inverse_surface": "#2D3945",
    "inverse_on_surface": "#EDF2F7",
    "inverse_primary": "#ABC8E3",
    "shadow": "#000000",
    "scrim": "#000000",
    "row_alt": "#F1F5F9",
    "selection_bg": "#D8E5F2",
    "selection_fg": "#102C40",
    "match_bg": "#F9EBC0",
    "match_fg": "#3D2E00",
    "warning_container": "#F8E6C4",
    "on_warning_container": "#4A3500",
    "success": "#316B52",
    "success_container": "#D7EEE0",
    "on_success_container": "#0E3524",
}

DEFAULT_DARK: dict[str, str] = {
    "primary": "#ABC8E3",
    "on_primary": "#0E293D",
    "primary_container": "#2E4B63",
    "on_primary_container": "#D8E6F3",
    "secondary": "#B6C8D8",
    "on_secondary": "#1B2B38",
    "secondary_container": "#2C3D4D",
    "on_secondary_container": "#DCE8F3",
    "tertiary": "#C8C2DC",
    "on_tertiary": "#302B40",
    "tertiary_container": "#47415E",
    "on_tertiary_container": "#E6E0F8",
    "error": "#E8A29A",
    "on_error": "#4A1510",
    "error_container": "#692B25",
    "on_error_container": "#FFDAD4",
    "surface": "#111922",
    "surface_dim": "#0D141B",
    "surface_bright": "#2A3744",
    "surface_container_lowest": "#0D141B",
    "surface_container_low": "#17212B",
    "surface_container": "#1D2934",
    "surface_container_high": "#26333F",
    "surface_container_highest": "#2E3C49",
    "on_surface": "#E1E8EF",
    "on_surface_variant": "#B4C2CF",
    "outline": "#8A99A8",
    "outline_variant": "#354452",
    "inverse_surface": "#E1E8EF",
    "inverse_on_surface": "#1B242E",
    "inverse_primary": "#465F78",
    "shadow": "#000000",
    "scrim": "#000000",
    "row_alt": "#18232E",
    "selection_bg": "#2E4B63",
    "selection_fg": "#D8E6F3",
    "match_bg": "#5C4A1E",
    "match_fg": "#F9EBC0",
    "warning_container": "#594826",
    "on_warning_container": "#F8E3B0",
    "success": "#8FD0AE",
    "success_container": "#234D39",
    "on_success_container": "#D2F2E1",
}

DEFAULT_SKIN_DICT: dict[str, Any] = {
    "name": "quiet_m3",
    "version": "1.0.0",
    "light": DEFAULT_LIGHT,
    "dark": DEFAULT_DARK,
    "type_scale": DEFAULT_TYPE_SCALE,
    "spacing": DEFAULT_SPACING,
    "radii": DEFAULT_RADII,
}


def resource_path(*relative_parts: str) -> str:
    """Resolve a path inside ``m3skin`` for source runs and PyInstaller ``_MEIPASS``."""
    rel = os.path.join(*relative_parts) if relative_parts else ""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = os.path.join(meipass, "m3skin", rel)
        if os.path.exists(cand):
            return cand
        # Sometimes bundles place package data relative to m3skin package dir
        cand2 = os.path.join(meipass, rel)
        if os.path.exists(cand2):
            return cand2
        return cand
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), rel)


@dataclass
class SkinTokens:
    name: str = "quiet_m3"
    version: str = "1.0.0"
    light: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_LIGHT))
    dark: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_DARK))
    type_scale: dict[str, tuple] = field(
        default_factory=lambda: {k: tuple(v) for k, v in DEFAULT_TYPE_SCALE.items()}
    )
    spacing: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_SPACING))
    radii: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_RADII))

    def __post_init__(self) -> None:
        # Normalise tuples (JSON round-trip turns them into lists)
        self.type_scale = {k: tuple(v) for k, v in self.type_scale.items()}

    def colors(self, mode: str = "light") -> dict[str, str]:
        """Return palette dict for 'dark' or 'light' (unknown modes fall back to light)."""
        return dict(self.dark if mode == "dark" else self.light)

    @classmethod
    def from_dict(cls, data: dict) -> "SkinTokens":
        if isinstance(data, SkinTokens):
            return data
        data = data or {}
        light = dict(DEFAULT_LIGHT)
        light.update(data.get("light") or {})
        dark = dict(DEFAULT_DARK)
        dark.update(data.get("dark") or {})
        type_scale = {k: tuple(v) for k, v in DEFAULT_TYPE_SCALE.items()}
        for k, v in (data.get("type_scale") or {}).items():
            type_scale[k] = tuple(v)
        spacing = dict(DEFAULT_SPACING)
        spacing.update(data.get("spacing") or {})
        radii = dict(DEFAULT_RADII)
        radii.update(data.get("radii") or {})
        return cls(
            name=data.get("name", "quiet_m3"),
            version=str(data.get("version", "1.0.0")),
            light=light,
            dark=dark,
            type_scale=type_scale,
            spacing=spacing,
            radii=radii,
        )

    @classmethod
    def from_json(cls, path: str) -> "SkinTokens":
        with open(os.fspath(path), "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "light": dict(self.light),
            "dark": dict(self.dark),
            "type_scale": {
                k: list(v) if isinstance(v, tuple) else v
                for k, v in self.type_scale.items()
            },
            "spacing": dict(self.spacing),
            "radii": dict(self.radii),
        }


def load_skin(source: Any = None) -> SkinTokens:
    """Load a skin from None (default), a JSON path (str/PathLike), dict or SkinTokens."""
    if source is None:
        return load_default_skin()
    if isinstance(source, SkinTokens):
        return source
    if isinstance(source, dict):
        return SkinTokens.from_dict(source)
    if isinstance(source, (str, os.PathLike)):
        return SkinTokens.from_json(str(source))
    raise TypeError(f"Unsupported skin source type: {type(source)!r}")


def load_default_skin() -> SkinTokens:
    """Load bundled ``skins/quiet_m3.json`` (with embedded fallback)."""
    path = resource_path("skins", "quiet_m3.json")
    if os.path.isfile(path):
        try:
            return SkinTokens.from_json(path)
        except Exception:
            pass
    return SkinTokens.from_dict(DEFAULT_SKIN_DICT)
