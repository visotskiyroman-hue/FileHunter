"""Material 3 ("Тихий Material You") ttk-тема на базе ``clam`` + Pillow.

Публичный интерфейс:
    - ``M3Theme(root, tokens, mode="light")`` — применяет ttk-стили, опции, иконки
      чекбоксов/радиокнопок и следит за сменой режима (light/dark).
    - ``apply_theme(root, tokens, mode="light") -> M3Theme`` — создаёт ``M3Theme``
      и сохраняет его в ``root._m3_theme`` (там его ищут M3Card/M3Button).
    - ``polish_children(widget, in_card=False)`` — рекурсивно подгоняет стили
      ttk.Frame / ttk.Label / ttk.LabelFrame / ttk.Checkbutton / ttk.Radiobutton
      под фон карточки или LabelFrame, а также стилизует tk.Menu, tk.Text и
      tk.Listbox. Вызывайте после построения UI (и повторно при смене темы, если
      добавляли виджеты).
    - Цветовые утилиты: ``hex_to_rgb``, ``rgb_to_hex``, ``blend``, ``hover_color``.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import weakref

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except Exception:  # pragma: no cover - fallback без Pillow
    Image = ImageDraw = ImageTk = None
    _HAS_PIL = False


# ---------------------------------------------------------------------------
# Цветовые функции
# ---------------------------------------------------------------------------

def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """``'#RRGGBB'`` -> ``(r, g, b)`` (также поддерживает ``#RGB`` и hex без #)."""
    s = str(color).strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Expected #RRGGBB hex color, got {color!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def rgb_to_hex(rgb: tuple[float, float, float] | list[float]) -> str:
    """``(r, g, b)`` -> ``'#RRGGBB'`` со clamp в диапазон 0..255."""
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb[:3])
    return f"#{r:02X}{g:02X}{b:02X}"


def blend(c1: str, c2: str, t: float) -> str:
    """Линейный mix двух hex-цветов: ``t=0`` -> c1, ``t=1`` -> c2."""
    t = max(0.0, min(1.0, float(t)))
    a = hex_to_rgb(c1)
    b = hex_to_rgb(c2)
    return rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def hover_color(base: str, overlay: str, amount: float = 0.08) -> str:
    """Цвет hover-слоя Material: base + лёгкое смешивание с overlay."""
    return blend(base, overlay, amount)


def _font_string(font_spec_tuple) -> str:
    try:
        parts = list(font_spec_tuple)
        family = str(parts[0])
        size = int(parts[1])
        out = f"{{{family}}} {size}"
        if len(parts) > 2 and parts[2] in ("bold", "semibold"):
            out += " bold"
        return out
    except Exception:
        return "Segoe UI 10"


# ---------------------------------------------------------------------------
# Fallback для lazy-импортов параллельных модулей
# ---------------------------------------------------------------------------

class _FallbackIcons:
    """Заглушка IconProvider, если m3skin.icons ещё не импортируется."""

    def __init__(self, default_color: str = "#1B242E"):
        self.default_color = default_color

    def image(self, name: str, size: int = 20, color: str | None = None,
              weight: int = 400, fill: bool = False):
        return None

    def names(self):
        return []


def _get_icon_provider_class():
    try:
        from m3skin.icons import IconProvider  # type: ignore
        return IconProvider
    except Exception:
        return _FallbackIcons


# ---------------------------------------------------------------------------
# Генерация индикаторов чекбоксов и радиокнопок (Pillow, 4x supersampling)
# ---------------------------------------------------------------------------

def _make_indicator_images(theme: "M3Theme", kind: str) -> dict[str, object]:
    """Возвращает словарь PhotoImage по ключам состояний."""
    if not _HAS_PIL:
        return {}
    S = 4  # supersampling
    box = 20  # логический размер индикатора
    gap = 6   # отступ справа до текста (встроен в ширину картинки)
    W, H = box + gap, box + 2  # 26 x 22 px
    c = theme.colors
    surf = c["surface"]
    card_surf = c["surface_container_lowest"]
    prim = c["primary"]
    on_prim = c["on_primary"]
    outline = c["outline"]
    on_surf = c["on_surface"]

    def disabled_fg(bg):
        return blend(on_surf, bg, 0.40)

    keys = (
        "unchecked", "checked", "unchecked_disabled", "checked_disabled",
        "hover", "checked_hover", "focus",
    )
    photos: dict[str, object] = {}
    for bg_role, prefix in (("surface", ""), ("card", "card_")):
        bg = surf if bg_role == "surface" else card_surf
        for state_key in keys:
            ss = S
            im = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            x0, y0 = 1 * ss, 1 * ss
            x1, y1 = (box - 1) * ss, (box - 1) * ss
            if kind == "checkbox":
                rad = 4 * ss
                if state_key == "checked":
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=prim)
                    # галочка
                    pts = [(5.0 * ss, 10.5 * ss), (8.6 * ss, 14.0 * ss), (15.0 * ss, 6.8 * ss)]
                    d.line(pts, fill=on_prim, width=2 * ss, joint="curve")
                elif state_key == "checked_hover":
                    hov = blend(prim, on_prim, 0.10)
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=hov)
                    pts = [(5.0 * ss, 10.5 * ss), (8.6 * ss, 14.0 * ss), (15.0 * ss, 6.8 * ss)]
                    d.line(pts, fill=on_prim, width=2 * ss, joint="curve")
                elif state_key == "checked_disabled":
                    fill = blend(prim, bg, 0.55)
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=fill)
                    pts = [(5.0 * ss, 10.5 * ss), (8.6 * ss, 14.0 * ss), (15.0 * ss, 6.8 * ss)]
                    d.line(pts, fill=blend(on_prim, fill, 0.2), width=2 * ss, joint="curve")
                elif state_key == "unchecked_disabled":
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad,
                                        outline=blend(outline, bg, 0.5), width=2 * ss)
                elif state_key == "hover":
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=bg)
                    # лёгкая подложка active state
                    hov = blend(bg, prim, 0.08)
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=hov,
                                        outline=prim, width=2 * ss)
                elif state_key == "focus":
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=bg,
                                        outline=prim, width=2 * ss)
                else:
                    d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=bg,
                                        outline=outline, width=2 * ss)
            else:  # radiobutton
                cx = cy = 10 * ss
                r = 9 * ss
                if state_key in ("checked", "checked_hover"):
                    ring = blend(prim, on_prim, 0.10) if state_key == "checked_hover" else prim
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ring, width=2 * ss, fill=bg)
                    dr = 5.0 * ss
                    d.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=ring)
                elif state_key == "checked_disabled":
                    ring = blend(prim, bg, 0.55)
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ring, width=2 * ss, fill=bg)
                    dr = 5.0 * ss
                    d.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=ring)
                elif state_key == "unchecked_disabled":
                    d.ellipse((cx - r, cy - r, cx + r, cy + r),
                              outline=blend(outline, bg, 0.5), width=2 * ss, fill=bg)
                elif state_key == "hover":
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=prim, width=2 * ss, fill=bg)
                else:
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=outline, width=2 * ss, fill=bg)

            im = im.resize((W, H), Image.Resampling.LANCZOS)
            photos[f"{prefix}{state_key}"] = ImageTk.PhotoImage(im)
    return photos


# ---------------------------------------------------------------------------
# Рекурсивная полировка существующих дочерних виджетов
# ---------------------------------------------------------------------------

_CARD_BG = "#FFFFFF"  # используется только если тема недоступна

def _find_theme_for(widget: tk.Misc):
    w = widget
    while w is not None:
        th = getattr(w, "_m3_theme", None)
        if th is not None:
            return th
        w = getattr(w, "master", None)
    try:
        return getattr(widget.winfo_toplevel(), "_m3_theme", None)
    except Exception:
        return None


def _is_custom_m3(w: tk.Misc) -> bool:
    return bool(getattr(w, "_m3_custom", False))


def polish_children(widget: tk.Misc, in_card: bool = False) -> None:
    """Рекурсивно назначает правильные фоны/стили ttk-виджетам внутри контейнера.

    - ``M3Card`` не трогается сам, но его содержимое обрабатывается как карточка.
    - ``ttk.LabelFrame`` получает ``Card.TLabelframe`` (фон surface_container_lowest),
      а его дети — Card-стили.
    - ``tk.Menu`` и ``tk.Text`` / ``tk.Listbox`` стилизуются под текущую тему.
    """
    try:
        kids = list(widget.winfo_children())
    except Exception:
        return
    theme = _find_theme_for(widget)

    for w in kids:
        try:
            if not w.winfo_exists():
                continue
        except Exception:
            continue

        # Кастомные виджеты M3 (M3Button, M3Badge и т.п.) не перекрашиваем
        if _is_custom_m3(w):
            # Для M3Card всё равно полезно полировать вложенный body
            body = getattr(w, "body", None)
            if body is not None:
                polish_children(body, in_card=True)
            inner = getattr(w, "inner", None)
            # M3Card.body уже обработан; других внутренних ttk-детей у M3Card нет
            continue

        cls = ""
        try:
            cls = w.winfo_class()
        except Exception:
            continue

        if isinstance(w, tk.Menu):
            if theme is not None:
                theme.style_menu(w)
        elif isinstance(w, tk.Text):
            if theme is not None:
                theme.style_text(w)
            in_card_next = in_card
        elif isinstance(w, tk.Listbox):
            if theme is not None:
                c = theme.colors
                try:
                    w.configure(
                        bg=c["surface_container_lowest"], fg=c["on_surface"],
                        selectbackground=c["selection_bg"], selectforeground=c["selection_fg"],
                        relief="flat", bd=0, highlightthickness=1,
                        highlightbackground=c["outline_variant"], highlightcolor=c["primary"],
                        font=theme.font("body_medium"),
                    )
                except Exception:
                    pass

        cur_style = ""
        if isinstance(w, ttk.Widget):
            try:
                cur_style = str(w.cget("style") or "")
            except Exception:
                cur_style = ""

        child_in_card = in_card

        if cls == "TLabelframe" or isinstance(w, ttk.LabelFrame):
            try:
                w.configure(style="Card.TLabelframe")
            except Exception:
                pass
            child_in_card = True
        elif cls == "TFrame":
            try:
                if not cur_style or cur_style in ("TFrame", "Card.TFrame"):
                    w.configure(style="Card.TFrame" if in_card else "TFrame")
            except Exception:
                pass
        elif cls == "TLabel":
            try:
                if in_card:
                    muted_styles = ("Muted.TLabel", "Hint.TLabel", "Status.TLabel",
                                    "CardMuted.TLabel")
                    title_styles = ("Headline.TLabel", "Title.TLabel",
                                    "CardTitle.TLabel", "CardTitleLabel.TLabel")
                    if cur_style in muted_styles:
                        w.configure(style="CardMuted.TLabel")
                    elif cur_style in title_styles:
                        w.configure(style="CardTitleLabel.TLabel")
                    elif not cur_style or cur_style in ("TLabel", "Card.TLabel"):
                        w.configure(style="Card.TLabel")
            except Exception:
                pass
        elif cls == "TCheckbutton":
            try:
                if not cur_style or cur_style in ("TCheckbutton", "Card.TCheckbutton"):
                    w.configure(style="Card.TCheckbutton" if in_card else "TCheckbutton")
            except Exception:
                pass
        elif cls == "TRadiobutton":
            try:
                if not cur_style or cur_style in ("TRadiobutton", "Card.TRadiobutton"):
                    w.configure(style="Card.TRadiobutton" if in_card else "TRadiobutton")
            except Exception:
                pass

        # LabelFrame сам рисует свой заголовок; его внутренних ttk.Label нет,
        # но обычным контейнерам рекурсия полезна.
        polish_children(w, in_card=child_in_card)


# ---------------------------------------------------------------------------
# Основной класс темы
# ---------------------------------------------------------------------------

class M3Theme:
    """Тема Material 3 для ttk на базе ``clam``.

    Параметры:
        root: корневой ``tk.Tk`` / ``tk.Misc``.
        tokens: экземпляр ``SkinTokens`` (``colors(mode)``, ``type_scale``, ``radii``).
        mode: ``"light"`` или ``"dark"``.
    """

    def __init__(self, root: tk.Misc, tokens, mode: str = "light"):
        self.root = root
        self.tokens = tokens
        self.mode = "dark" if mode == "dark" else "light"
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.colors = tokens.colors(self.mode)
        IconCls = _get_icon_provider_class()
        try:
            self.icons = IconCls(default_color=self.colors["on_surface"])
        except Exception:
            self.icons = _FallbackIcons(self.colors["on_surface"])
        self._listeners: list = []
        self._images: list = []  # защита PhotoImage от GC
        self._indicator_cache: dict = {}
        self._elem_counter = 0
        self.apply()
        try:
            self.root._m3_theme = self
        except Exception:
            pass

    # -- утилиты ------------------------------------------------------------

    def c(self, role: str, default: str = "#000000") -> str:
        return self.colors.get(role, default)

    def font(self, role: str = "body_medium") -> tuple:
        try:
            from m3skin.fonts import ensure_fonts, font_spec  # type: ignore
            try:
                ensure_fonts()
            except Exception:
                pass
            spec = font_spec(self.tokens, role)
            if isinstance(spec, tuple) and len(spec) >= 2:
                return spec
        except Exception:
            pass
        # fallback, если m3skin.fonts ещё недоступен
        scale = getattr(self.tokens, "type_scale", {}) or {}
        size, weight = scale.get(role, (10, "regular"))
        try:
            size = int(size)
        except Exception:
            size = 10
        if weight in ("bold", "semibold"):
            return ("Segoe UI", size, "bold")
        return ("Segoe UI", size)

    def _card_bg_for_role(self, surface_role: str) -> str:
        return self.c(surface_role, self.c("surface_container_lowest", "#FFFFFF"))

    def _style_for_card_role(self, surface_role: str) -> str:
        if surface_role == "surface_container_low":
            return "SurfaceLow.TFrame"
        if surface_role == "surface_container":
            return "SurfaceContainer.TFrame"
        return "Card.TFrame"

    # -- слушатели смены темы ----------------------------------------------

    def add_listener(self, cb) -> None:
        for item in self._listeners:
            ref = item() if isinstance(item, weakref.ref) else item
            if ref is cb or (hasattr(cb, "__self__") and callable(item) and item == cb):
                return
        # Сохраняем bound-методы через weakref, чтобы не держать виджеты в памяти
        try:
            self._listeners.append(weakref.WeakMethod(cb))  # type: ignore[arg-type]
        except TypeError:
            self._listeners.append(cb)

    def remove_listener(self, cb) -> None:
        kept = []
        for item in self._listeners:
            if isinstance(item, weakref.ref):
                ref = item()
                if ref is None:
                    continue  # мёртвая слабая ссылка
                if ref == cb:
                    continue
            elif item == cb:
                continue
            kept.append(item)
        self._listeners = kept

    def _notify_theme_change(self) -> None:
        alive = []
        for item in self._listeners:
            if isinstance(item, weakref.ref):
                cb = item()
                if cb is not None:
                    alive.append(item)
                    try:
                        cb(self)
                    except Exception:
                        pass
            else:
                alive.append(item)
                try:
                    item(self)
                except Exception:
                    pass
        self._listeners = alive
        # Дополнительно обходим дерево виджетов: надёжная защита, даже если
        # виджет создан без подписки или без weakref.
        self._walk_apply(self.root)

    def _walk_apply(self, w: tk.Misc) -> None:
        try:
            kids = w.winfo_children()
        except Exception:
            return
        for child in kids:
            try:
                if not child.winfo_exists():
                    continue
            except Exception:
                continue
            fn = getattr(child, "_m3_apply_theme", None)
            if callable(fn):
                try:
                    fn(self)
                except Exception:
                    pass
            self._walk_apply(child)

    def set_mode(self, mode: str) -> None:
        self.mode = "dark" if mode == "dark" else "light"
        self.colors = self.tokens.colors(self.mode)
        self._indicator_cache.clear()
        # Сохраняем тот же IconProvider (его кэш ключуется по цвету), обновляя цвет по умолчанию
        try:
            self.icons.default_color = self.colors["on_surface"]
        except Exception:
            self.icons = _FallbackIcons(self.colors["on_surface"])
        self.apply()
        self._notify_theme_change()

    def toggle_mode(self) -> str:
        self.set_mode("dark" if self.mode == "light" else "light")
        return self.mode

    # -- option_add / tk-виджеты -------------------------------------------

    def _apply_options(self) -> None:
        c = self.colors
        root = self.root
        try:
            root.configure(bg=c["surface"])
        except Exception:
            pass
        opts = {
            "*TCombobox*Listbox.background": c["surface_container_lowest"],
            "*TCombobox*Listbox.foreground": c["on_surface"],
            "*TCombobox*Listbox.selectBackground": c["selection_bg"],
            "*TCombobox*Listbox.selectForeground": c["selection_fg"],
            "*TCombobox*Listbox.font": _font_string(self.font("body_medium")),
            "*TCombobox*Listbox.relief": "flat",
            "*TCombobox*Listbox.highlightThickness": "1",
            "*TCombobox*Listbox.highlightBackground": c["outline_variant"],
        }
        for k, v in opts.items():
            try:
                root.option_add(k, v)
            except Exception:
                pass

    def style_menu(self, menu: tk.Menu) -> None:
        """Стилизует классический ``tk.Menu`` (контекстные меню и строки меню)."""
        c = self.colors
        on_surf = c["on_surface"]
        try:
            menu.configure(
                bg=c["surface_container_lowest"], fg=on_surf,
                activebackground=c["selection_bg"], activeforeground=c["selection_fg"],
                disabledforeground=blend(on_surf, c["surface_container_lowest"], 0.4),
                bd=0, relief="flat", font=self.font("body_medium"),
                highlightthickness=0, activeborderwidth=0, tearoff=0 if str(menu.cget("tearoff")) == "0" else menu.cget("tearoff"),
            )
        except Exception:
            try:
                menu.configure(bg=c["surface_container_lowest"], fg=on_surf,
                               activebackground=c["selection_bg"], activeforeground=c["selection_fg"])
            except Exception:
                pass

    def style_text(self, text_widget: tk.Text) -> None:
        """Стилизует классический ``tk.Text`` (панели превью)."""
        c = self.colors
        try:
            text_widget.configure(
                bg=c["surface_container_lowest"], fg=c["on_surface"],
                insertbackground=c["primary"],
                selectbackground=c["selection_bg"], selectforeground=c["selection_fg"],
                relief="flat", bd=0, highlightthickness=1,
                highlightbackground=c["outline_variant"], highlightcolor=c["primary"],
                padx=10, pady=8, font=self.font("body_medium"),
            )
        except Exception:
            pass

    # -- стили ttk ----------------------------------------------------------

    def apply(self) -> None:
        self.style.theme_use("clam")
        self.colors = self.tokens.colors(self.mode)
        self._apply_options()
        self._apply_frames_labels()
        self._apply_buttons()
        self._apply_entries_combos()
        self._apply_indicators()
        self._apply_labelframes()
        self._apply_notebook()
        self._apply_treeview()
        self._apply_misc()
        # Обновляем дерево кастомных виджетов (не только при set_mode — при повторном apply тоже)
        self._walk_apply(self.root)

    # -- Frame / Label ------------------------------------------------------

    def _apply_frames_labels(self) -> None:
        s, c = self.style, self.colors
        surf = c["surface"]
        low = c["surface_container_low"]
        lowest = c["surface_container_lowest"]
        cont = c["surface_container"]
        on_surf = c["on_surface"]
        muted_fg = c["on_surface_variant"]

        s.configure("TFrame", background=surf, borderwidth=0)
        s.configure("Card.TFrame", background=lowest, borderwidth=0)
        s.configure("SurfaceLow.TFrame", background=low, borderwidth=0)
        s.configure("SurfaceContainer.TFrame", background=cont, borderwidth=0)

        label_defs = {
            "TLabel": ("body_medium", on_surf, surf),
            "Headline.TLabel": ("title_large", on_surf, surf),
            "Title.TLabel": ("title_medium", on_surf, surf),
            "CardTitle.TLabel": ("title_small", on_surf, lowest),
            "Muted.TLabel": ("body_small", muted_fg, surf),
            "Hint.TLabel": ("body_small", muted_fg, surf),
            "Status.TLabel": ("label_medium", muted_fg, surf),
            "Card.TLabel": ("body_medium", on_surf, lowest),
            "CardMuted.TLabel": ("body_small", muted_fg, lowest),
            "CardTitleLabel.TLabel": ("title_small", on_surf, lowest),
        }
        for name, (frole, fg, bg) in label_defs.items():
            s.configure(name, background=bg, foreground=fg, font=self.font(frole), borderwidth=0)

    # -- Buttons ------------------------------------------------------------

    def _apply_buttons(self) -> None:
        s, c = self.style, self.colors
        surf = c["surface"]
        on_surf = c["on_surface"]
        low_con = c["secondary_container"]
        on_low_con = c["on_secondary_container"]
        prim = c["primary"]
        on_prim = c["on_primary"]
        outline = c["outline"]
        dis_fg = blend(on_surf, surf, 0.40)
        dis_bg = blend(c["surface_container_high"], surf, 0.55)

        # Чистый плоский layout без системной рамки фокуса clam (Button.focus).
        s.layout("TButton", [
            ("Button.background", {"sticky": "nswe", "children": [
                ("Button.padding", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})
                ]})
            ]})
        ])

        pad = (16, 8)
        # Базовые общие настройки TButton (делаем TButton спокойной tonal-кнопкой)
        s.configure("TButton", font=self.font("label_large"), padding=pad,
                    borderwidth=0, relief="flat", focusthickness=0, focuscolor="none")

        def setup_variant(name, normal_bg, normal_fg, hover_bg, press_bg, dis_bg_c, border_normal=None, border_focus=prim):
            s.configure(name, background=normal_bg, foreground=normal_fg,
                        font=self.font("label_large"), padding=pad,
                        borderwidth=1 if border_normal else 0, relief="flat",
                        focusthickness=0, focuscolor=normal_bg)
            m_bg = [("disabled", dis_bg_c), ("pressed", press_bg), ("active", hover_bg), ("", normal_bg)]
            m_fg = [("disabled", dis_fg), ("", normal_fg)]
            m_map = {"background": m_bg, "foreground": m_fg}
            if border_normal:
                s.layout(name, [
                    ("Button.border", {"sticky": "nswe", "children": [
                        ("Button.padding", {"sticky": "nswe", "children": [
                            ("Button.label", {"sticky": "nswe"})
                        ]})
                    ]})
                ])
                m_map["bordercolor"] = [("focus", border_focus), ("disabled", blend(outline, surf, 0.5)),
                                        ("pressed", border_normal), ("", border_normal)]
                m_map["lightcolor"] = [("", border_normal)]
                m_map["darkcolor"] = [("", border_normal)]
            s.map(name, **m_map)

        # Базовый TButton — tonal (мягкий и современный)
        setup_variant("TButton", low_con, on_low_con,
                      blend(low_con, on_low_con, 0.08), blend(low_con, on_low_con, 0.14), dis_bg)

        setup_variant("Primary.TButton", prim, on_prim,
                      blend(prim, on_prim, 0.10), blend(prim, on_prim, 0.18), dis_bg)

        setup_variant("Tonal.TButton", low_con, on_low_con,
                      blend(low_con, on_low_con, 0.08), blend(low_con, on_low_con, 0.14), dis_bg)

        setup_variant("Outlined.TButton", surf, prim,
                      blend(surf, prim, 0.07), blend(surf, prim, 0.13),
                      surf, border_normal=outline)

        # Text.TButton — прозрачный (цвет фона surface) с текстом primary
        setup_variant("Text.TButton", surf, prim,
                      blend(surf, prim, 0.08), blend(surf, prim, 0.14),
                      surf)

        # Danger.TButton — спокойный error_container
        err_con, on_err_con = c["error_container"], c["on_error_container"]
        setup_variant("Danger.TButton", err_con, on_err_con,
                      blend(err_con, on_err_con, 0.08), blend(err_con, on_err_con, 0.14), dis_bg)

        # Варианты с фоном карточки surface_container_lowest (для кнопок внутри белых карточек)
        lowest = c["surface_container_lowest"]
        setup_variant("CardOutlined.TButton", lowest, prim,
                      blend(lowest, prim, 0.07), blend(lowest, prim, 0.13),
                      lowest, border_normal=outline)
        setup_variant("CardText.TButton", lowest, prim,
                      blend(lowest, prim, 0.08), blend(lowest, prim, 0.14),
                      lowest)

    # -- Entry / Combobox ---------------------------------------------------

    def _apply_entries_combos(self) -> None:
        s, c = self.style, self.colors
        surf = c["surface"]
        field_bg = c["surface_container_lowest"]
        on_surf = c["on_surface"]
        outline_v = c["outline_variant"]
        prim = c["primary"]
        dis_fg = blend(on_surf, surf, 0.4)
        dis_bg = blend(c["surface_container_low"], surf, 0.4)

        entry_map = {
            "bordercolor": [("focus", prim), ("disabled", outline_v), ("", outline_v)],
            "lightcolor": [("", outline_v)],
            "darkcolor": [("", outline_v)],
            "fieldbackground": [("disabled", dis_bg), ("", field_bg)],
            "foreground": [("disabled", dis_fg), ("", on_surf)],
        }
        for name in ("TEntry", "Search.TEntry"):
            s.configure(name, background=field_bg, fieldbackground=field_bg,
                        foreground=on_surf, bordercolor=outline_v,
                        lightcolor=outline_v, darkcolor=outline_v,
                        borderwidth=1, relief="flat", padding=(10, 7),
                        font=self.font("body_medium"), insertcolor=prim)
            s.map(name, **entry_map)

        s.layout("TCombobox", [
            ("Combobox.field", {"sticky": "nswe", "children": [
                ("Combobox.padding", {"sticky": "nswe", "children": [
                    ("Combobox.textarea", {"side": "left", "sticky": "nswe", "expand": "1"}),
                    ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
                ]})
            ]}),
        ])
        s.configure("TCombobox", background=field_bg, fieldbackground=field_bg,
                    foreground=on_surf, arrowcolor=c["on_surface_variant"],
                    bordercolor=outline_v, lightcolor=outline_v, darkcolor=outline_v,
                    borderwidth=1, relief="flat", padding=(10, 6),
                    font=self.font("body_medium"), postoffset=(0, 0, 0, 0))
        s.map("TCombobox",
              fieldbackground=[("readonly disabled", dis_bg), ("readonly", field_bg), ("disabled", dis_bg), ("", field_bg)],
              background=[("readonly", field_bg), ("active", field_bg), ("disabled", field_bg), ("", field_bg)],
              foreground=[("disabled", dis_fg), ("readonly", on_surf), ("", on_surf)],
              arrowcolor=[("disabled", dis_fg), ("active", prim), ("", c["on_surface_variant"])],
              bordercolor=[("focus", prim), ("", outline_v)],
              lightcolor=[("", outline_v)], darkcolor=[("", outline_v)])

    # -- Checkbutton / Radiobutton ------------------------------------------

    def _apply_indicators(self) -> None:
        s, c = self.style, self.colors
        surf = c["surface"]
        lowest = c["surface_container_lowest"]
        on_surf = c["on_surface"]
        dis_fg = blend(on_surf, surf, 0.40)

        self._elem_counter += 1
        mode_tag = f"{self.mode}_{self._elem_counter}"

        for kind, ttk_cls, elem_base, bg_normal, style_names in (
            ("checkbox", "TCheckbutton", "M3Checkbox", surf,
             (("TCheckbutton", surf), ("Card.TCheckbutton", lowest))),
            ("radio", "TRadiobutton", "M3Radio", surf,
             (("TRadiobutton", surf), ("Card.TRadiobutton", lowest))),
        ):
            imgs = _make_indicator_images(self, kind) if _HAS_PIL else {}
            for bg_kind, prefix_bg in (("surf", ""), ("card", "card_")):
                # Создаём отдельный image-элемент под каждый фон (surface / card)
                elem_name = f"{elem_base}.{bg_kind}.{mode_tag}"
                if imgs:
                    get = lambda k: imgs[f"{prefix_bg}{k}"]
                    u = get("unchecked")
                    im_spec = self.root.tk.call(
                        "list",
                        u,
                        "disabled selected", get("checked_disabled"),
                        "disabled", get("unchecked_disabled"),
                        "selected active", get("checked_hover"),
                        "active selected", get("checked_hover"),
                        "selected", get("checked"),
                        "active", get("hover"),
                        "focus", get("focus"),
                    )
                    try:
                        self.root.tk.call(self.style._name, "element", "create",
                                          elem_name, "image", im_spec,
                                          "-width", 26, "-height", 22)
                        self._images.extend(imgs.values())
                    except tk.TclError:
                        pass
                # Каждый вариант стиля ссылается на свой image-элемент с правильным фоном
                for st_name, bg in style_names:
                    target_bg = "card" if st_name.startswith("Card.") else "surf"
                    if target_bg != bg_kind:
                        continue
                    use_elem = elem_name if imgs else ("Checkbutton.indicator" if kind == "checkbox" else "Radiobutton.indicator")
                    if kind == "checkbox":
                        s.layout(st_name, [
                            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                                (use_elem if imgs else "Checkbutton.indicator", {"side": "left", "sticky": "w"}),
                                ("Checkbutton.label", {"side": "left", "sticky": "nswe"}),
                            ]}),
                        ])
                    else:
                        s.layout(st_name, [
                            ("Radiobutton.padding", {"sticky": "nswe", "children": [
                                (use_elem if imgs else "Radiobutton.indicator", {"side": "left", "sticky": "w"}),
                                ("Radiobutton.label", {"side": "left", "sticky": "nswe"}),
                            ]}),
                        ])
                    s.configure(st_name, background=bg, foreground=on_surf,
                                font=self.font("body_medium"), padding=(2, 4),
                                borderwidth=0, focuscolor=bg)
                    s.map(st_name, background=[("active", bg), ("", bg)],
                          foreground=[("disabled", dis_fg), ("", on_surf)])

    # -- LabelFrame ---------------------------------------------------------

    def _apply_labelframes(self) -> None:
        s, c = self.style, self.colors
        lowest = c["surface_container_lowest"]
        outline_v = c["outline_variant"]
        prim = c["primary"]
        s.configure("TLabelframe", background=lowest, bordercolor=outline_v,
                    lightcolor=outline_v, darkcolor=outline_v, borderwidth=1,
                    relief="solid", padding=(14, 12),
                    labeloutside=False)
        s.configure("TLabelframe.Label", background=lowest, foreground=prim,
                    font=self.font("title_small"))
        # В clam Labelframe.label — элемент внутри Labelframe.border
        try:
            s.configure("Labelframe.label", background=lowest, foreground=prim)
        except Exception:
            pass
        s.configure("Card.TLabelframe", background=lowest, bordercolor=outline_v,
                    lightcolor=outline_v, darkcolor=outline_v, borderwidth=1,
                    relief="solid", padding=(14, 12))
        s.configure("Card.TLabelframe.Label", background=lowest, foreground=prim,
                    font=self.font("title_small"))
        s.configure("Surface.TLabelframe", background=c["surface"], bordercolor=outline_v,
                    lightcolor=outline_v, darkcolor=outline_v, borderwidth=1, padding=(14, 12))
        # Для LabelFrame фон label рисуется цветом background стиля TLabelframe.Label;
        # используем Labelframe.label с тем же фоном.
        s.layout("Card.TLabelframe", s.layout("TLabelframe"))

    # -- Notebook -----------------------------------------------------------

    def _apply_notebook(self) -> None:
        s, c = self.style, self.colors
        surf = c["surface"]
        prim_con = c["primary_container"]
        on_prim_con = c["on_primary_container"]
        muted = c["on_surface_variant"]

        # Тонкий подчёркнутый/залитый таб без системных рамок
        s.layout("TNotebook", [("Notebook.client", {"sticky": "nswe"})])
        s.configure("TNotebook", background=surf, borderwidth=0, bordercolor=surf,
                    lightcolor=surf, darkcolor=surf, tabmargins=(0, 4, 0, 0))
        s.configure("TNotebook.Tab", background=surf, foreground=muted,
                    font=self.font("title_small"), padding=(20, 10),
                    borderwidth=0, bordercolor=surf, lightcolor=surf, darkcolor=surf)
        s.map("TNotebook.Tab",
              background=[("selected", prim_con), ("active", blend(surf, c["primary"], 0.08)), ("", surf)],
              foreground=[("selected", on_prim_con), ("active", c["on_surface"]), ("", muted)],
              bordercolor=[("selected", prim_con), ("active", surf), ("", surf)],
              lightcolor=[("selected", prim_con), ("", surf)],
              darkcolor=[("selected", prim_con), ("", surf)])

    # -- Treeview -----------------------------------------------------------

    def _apply_treeview(self) -> None:
        s, c = self.style, self.colors
        lowest = c["surface_container_lowest"]
        low = c["surface_container_low"]
        on_surf = c["on_surface"]
        muted = c["on_surface_variant"]

        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Treeview", background=lowest, fieldbackground=lowest,
                    foreground=on_surf, rowheight=34, borderwidth=0, relief="flat",
                    bordercolor=lowest, lightcolor=lowest, darkcolor=lowest,
                    font=self.font("body_medium"))
        # Важно: не добавляем ("", ...) в map background/foreground — иначе map
        # перекроет пользовательские tag_configure(background=...).
        s.map("Treeview",
              background=[("selected", c["selection_bg"])],
              foreground=[("selected", c["selection_fg"])])

        s.configure("Treeview.Heading", background=low, foreground=muted,
                    font=self.font("title_small"), padding=(10, 8),
                    relief="flat", borderwidth=0, bordercolor=low,
                    lightcolor=low, darkcolor=low)
        s.map("Treeview.Heading",
              background=[("active", c["surface_container"]), ("", low)],
              foreground=[("active", on_surf), ("", muted)])

    # -- Progressbar / Scrollbar / Separator --------------------------------

    def _apply_misc(self) -> None:
        s, c = self.style, self.colors
        prim = c["primary"]
        trough = c["surface_container_high"]
        lowest = c["surface_container_lowest"]

        for st in ("TProgressbar", "Horizontal.TProgressbar"):
            try:
                s.configure(st, troughcolor=trough, background=prim,
                            bordercolor=trough, lightcolor=prim, darkcolor=prim,
                            borderwidth=0, thickness=5, relief="flat")
            except Exception:
                pass
        try:
            s.layout("Horizontal.TProgressbar", [
                ("Horizontal.Progressbar.trough", {"sticky": "nswe", "children": [
                    ("Horizontal.Progressbar.pbar", {"side": "left", "sticky": "ns"})
                ]})
            ])
        except Exception:
            pass

        for st, trough_el, thumb_el, orient_sticky in (
            ("Vertical.TScrollbar", "Vertical.Scrollbar.trough", "Vertical.Scrollbar.thumb", "ns"),
            ("Horizontal.TScrollbar", "Horizontal.Scrollbar.trough", "Horizontal.Scrollbar.thumb", "we"),
        ):
            s.layout(st, [
                (trough_el, {"sticky": orient_sticky, "children": [
                    (thumb_el, {"sticky": "nswe"})
                ]})
            ])
            s.configure(st, background=c["outline_variant"], troughcolor=lowest,
                        arrowcolor=c["on_surface_variant"], bordercolor=lowest,
                        lightcolor=lowest, darkcolor=lowest,
                        borderwidth=0, relief="flat", width=10, arrowsize=10)
            s.map(st, background=[("pressed", c["on_surface_variant"]),
                                  ("active", c["outline"]),
                                  ("", c["outline_variant"])])

        s.configure("TSeparator", background=c["outline_variant"], borderwidth=0)


def apply_theme(root: tk.Misc, tokens, mode: str = "light") -> M3Theme:
    """Создаёт ``M3Theme`` и сохраняет ссылку в ``root._m3_theme``."""
    theme = M3Theme(root, tokens, mode=mode)
    root._m3_theme = theme
    return theme
