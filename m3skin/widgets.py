"""Кастомные Material 3 виджеты для ``m3skin`` (Tkinter Canvas + Pillow).

Содержимое модуля:
    - ``M3Card`` — скруглённая карточка с тонкой рамкой ``outline_variant`` и
      авто-подстройкой высоты под содержимое (или фиксированной высотой/шириной).
      Кладите свои виджеты в ``card.body`` (или ``card.inner``).
    - ``M3Button`` — пилюльная кнопка с векторной иконкой и вариантами
      ``filled`` / ``tonal`` / ``outlined`` / ``text`` / ``danger``.
      Совместима с API ``ttk.Button`` (``configure``, ``cget``, ``invoke``).
    - ``M3Badge`` — пастельная плашка/чип для счётчиков и статусов.
    - ``polish_children``, ``style_menu``, ``style_text_widget`` — удобные хелперы.

Все виджеты автоматически находят ``M3Theme`` вверх по родителям
(``root._m3_theme``), подписываются на смену режима ``light``/``dark`` и
перерисовываются сами при ``theme.set_mode(...)``.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from m3skin.ttk_theme import blend, hex_to_rgb, rgb_to_hex, polish_children

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except Exception:  # pragma: no cover
    Image = ImageDraw = ImageTk = None
    _HAS_PIL = False


# ---------------------------------------------------------------------------
# Общие хелперы
# ---------------------------------------------------------------------------

def _find_theme(master: tk.Misc):
    w = master
    while w is not None:
        th = getattr(w, "_m3_theme", None)
        if th is not None:
            return th
        w = getattr(w, "master", None)
    try:
        return getattr(master.winfo_toplevel(), "_m3_theme", None)
    except Exception:
        return None


def _resolve_parent_bg(widget: tk.Misc, theme) -> str:
    """Определяет цвет фона родительского контейнера, чтобы углы пилюль/карточек сливались."""
    fallback = theme.c("surface", "#F4F6FA") if theme is not None else "#F4F6FA"
    w = getattr(widget, "master", None)
    depth = 0
    while w is not None and depth < 12:
        depth += 1
        try:
            if isinstance(w, M3Card):
                return theme.c(w._surface_role, fallback) if theme is not None else fallback
            cls = w.winfo_class()
            # Классические tk-виджеты (у корня Tk winfo_class() == "Tk")
            if cls in ("Frame", "Label", "Canvas", "Toplevel", "Tk", "Text", "Listbox", "Labelframe"):
                bg = w.cget("bg")
                if bg:
                    return str(bg)
            if isinstance(w, ttk.Widget):
                st_name = ""
                try:
                    st_name = str(w.cget("style") or "")
                except Exception:
                    pass
                if not st_name:
                    st_name = cls
                bg = ttk.Style(w).lookup(st_name, "background")
                if bg:
                    return str(bg)
        except Exception:
            pass
        w = getattr(w, "master", None)
    return fallback


def style_menu(menu: tk.Menu, theme) -> None:
    """Стилизует ``tk.Menu`` под тему ``M3Theme``."""
    if theme is not None:
        theme.style_menu(menu)


def style_text_widget(text_widget: tk.Text, theme) -> None:
    """Стилизует ``tk.Text`` под тему ``M3Theme``."""
    if theme is not None:
        theme.style_text(text_widget)


# ---------------------------------------------------------------------------
# Рисование скруглённых прямоугольников через Pillow supersampling
# ---------------------------------------------------------------------------

def _rounded_image(w: int, h: int, outer_bg: str, fill: str,
                   outline: str | None, radius: float,
                   outline_w: float = 1.0, inset: float = 0.0,
                   focus_color: str | None = None,
                   ss: int = 4) -> "ImageTk.PhotoImage":
    """RGB-картинка (без альфа-артефактов): outer_bg снаружи, скруглённая пилюля внутри."""
    w, h = max(int(2 * inset) + 4, int(w)), max(int(2 * inset) + 4, int(h))
    im = Image.new("RGB", (w * ss, h * ss), hex_to_rgb(outer_bg))
    d = ImageDraw.Draw(im)
    ins = inset * ss
    x0, y0 = ins, ins
    x1, y1 = (w - inset) * ss - 1, (h - inset) * ss - 1
    r = max(0, min(radius * ss, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if focus_color:
        # внешняя фокусная обводка 2px
        d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1),
                            radius=(radius + inset) * ss,
                            fill=hex_to_rgb(focus_color))
    d.rounded_rectangle((x0, y0, x1, y1), radius=r,
                        fill=hex_to_rgb(fill),
                        outline=hex_to_rgb(outline) if outline else None,
                        width=max(1, int(round(outline_w * ss))) if outline else 1)
    return ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS))


def _rounded_canvas_poly(canvas: tk.Canvas, w: int, h: int, fill: str,
                         outline: str | None, radius: float):
    """Fallback без Pillow: сглаженный полигон на Canvas."""
    r = max(0, min(radius, w / 2, h / 2))
    pts = [
        r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h, r, h,
        0, h, 0, h - r, 0, r, 0, 0,
    ]
    kw = {"fill": fill, "smooth": True, "splinesteps": 36}
    if outline:
        kw["outline"] = outline
        kw["width"] = 1
    return canvas.create_polygon(*pts, **kw)


# ---------------------------------------------------------------------------
# M3Card
# ---------------------------------------------------------------------------

class M3Card(tk.Canvas):
    """Скруглённая Material 3 карточка.

    Параметры:
        master: родительский виджет.
        title, subtitle, icon: опциональный заголовок карточки.
        theme: ``M3Theme`` (по умолчанию ищется по ``root._m3_theme``).
        surface_role: цветовая роль заливки (обычно ``surface_container_lowest``).
        bordered: рисовать ли тонкую рамку 1px ``outline_variant``.
        padding: внутренние отступы в пикселях (по умолчанию 16).
        radius: радиус скругления (по умолчанию ``tokens.radii['card'|'lg']`` или 16).
        width, height (в kwargs): фиксированные размеры Canvas в пикселях.
            Если высота не задана — высота карточки подстраивается под содержимое
            (при ``pack(fill="x")`` карточка растягивается по ширине и держит
            высоту контента). Если задана — размер не меняется автоматически.

    Атрибуты:
        body (``ttk.Frame``): контейнер для пользовательских виджетов.
        inner (``ttk.Frame``): внутренний контейнер (header + body).
        header (``ttk.Frame`` | ``None``): строка заголовка, если задан title/subtitle/icon.
    """

    _m3_custom = True

    def __init__(self, master, title: str | None = None, subtitle: str | None = None,
                 icon: str | None = None, theme=None,
                 surface_role: str = "surface_container_lowest", bordered: bool = True,
                 padding: int = 16, radius: int | None = None, **kwargs):
        self._theme = theme or _find_theme(master)
        self._title = title
        self._subtitle = subtitle
        self._icon = icon
        self._surface_role = surface_role
        self._bordered = bool(bordered)
        self._padding = int(padding)
        self._explicit_w = kwargs.get("width")
        self._explicit_h = kwargs.get("height")
        if radius is None and self._theme is not None:
            radii = getattr(self._theme.tokens, "radii", {}) or {}
            radius = radii.get("card", radii.get("lg", 16))
        self._radius = int(radius if radius is not None else 16)

        # Мягко игнорируем внешний bg/background — фон под углами берём от родителя
        kwargs.pop("bg", None)
        kwargs.pop("background", None)
        kwargs.pop("highlightthickness", None)
        kwargs.pop("bd", None)

        parent_bg = _resolve_parent_bg(master, self._theme)
        super().__init__(master, highlightthickness=0, bd=0, bg=parent_bg,
                         relief="flat", **kwargs)

        self._bg_img = None
        self._bg_sig = None
        self._in_auto = False
        self._last_auto_h = int(self._explicit_h) if self._explicit_h else None

        self.inner = ttk.Frame(self, style=self._inner_style())
        self.header = None
        self._title_lbl = None
        self._sub_lbl = None
        self._icon_lbl = None
        self._icon_img = None

        self.body = ttk.Frame(self.inner, style=self._inner_style())
        self.body.pack(fill="both", expand=True)
        if title is not None or subtitle is not None or icon is not None:
            self._ensure_header()

        self._win_id = self.create_window(self._padding, self._padding,
                                          anchor="nw", window=self.inner)

        self.bind("<Configure>", self._on_configure, add="+")
        self.inner.bind("<Configure>", self._on_inner_configure, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

        if self._theme is not None:
            self._theme.add_listener(self._m3_apply_theme)
        self._redraw_bg()
        self._update_inner_window()

    # -- стили и заголовок --------------------------------------------------

    def _card_bg(self) -> str:
        if self._theme is not None:
            return self._theme.c(self._surface_role, self._theme.c("surface_container_lowest", "#FFFFFF"))
        return "#FFFFFF"

    def _inner_style(self) -> str:
        if self._surface_role == "surface_container_lowest":
            return "Card.TFrame"
        if self._surface_role == "surface_container_low":
            return "SurfaceLow.TFrame"
        if self._surface_role == "surface_container":
            return "SurfaceContainer.TFrame"
        name = f"M3Role_{self._surface_role}.TFrame"
        if self._theme is not None:
            ttk.Style(self).configure(name, background=self._theme.c(self._surface_role))
        return name

    def _ensure_header(self):
        if self.header is None:
            self.header = ttk.Frame(self.inner, style=self._inner_style())
        self._rebuild_header_content()
        return self.header

    def _rebuild_header_content(self) -> None:
        if self.header is None:
            return
        self.header.configure(style=self._inner_style())
        for ch in list(self.header.winfo_children()):
            try:
                ch.destroy()
            except Exception:
                pass
        self._icon_lbl = self._title_lbl = self._sub_lbl = None
        self._icon_img = None

        if not (self._title or self._subtitle or self._icon):
            self.header.pack_forget()
            return
        self.header.pack(fill="x", padx=0, pady=(0, 10), before=self.body)
        self._refresh_header_widgets(create=True)

    def _refresh_header_widgets(self, create: bool = False) -> None:
        bg = self._card_bg()
        th = self._theme
        on_s = th.c("on_surface") if th else "#1B242E"
        muted = th.c("on_surface_variant") if th else "#5A6675"
        t_font = th.font("title_small") if th else ("Segoe UI", 10, "bold")
        s_font = th.font("body_small") if th else ("Segoe UI", 9)

        if self._icon:
            # ВАЖНО: сначала получаем новую PhotoImage в локальную переменную и
            # переключаем Label на неё, и только потом сбрасываем старую ссылку —
            # иначе GC удалит Tcl image, которое ещё висит на Label (-image).
            new_icon = None
            if th is not None and hasattr(th, "icons"):
                try:
                    new_icon = th.icons.image(self._icon, size=20, color=th.c("primary"))
                except Exception:
                    new_icon = None
            if create or self._icon_lbl is None:
                kw = {"bg": bg, "bd": 0, "highlightthickness": 0}
                self._icon_lbl = tk.Label(self.header, **kw)
                self._icon_lbl.pack(side="left", anchor="n", padx=(0, 10))
            self._icon_lbl.configure(image=new_icon if new_icon is not None else "", bg=bg)
            self._icon_img = new_icon
        elif self._icon_lbl is not None:
            self._icon_lbl.pack_forget()

        # Текстовая колонка (Frame внутри header — обновляем/пересоздаём точечно)
        if self._title is not None or self._subtitle is not None:
            if create or self._title_lbl is None and self._title is not None or self._sub_lbl is None and self._subtitle is not None:
                for ch in list(self.header.winfo_children()):
                    if ch is not self._icon_lbl:
                        ch.destroy()
                col = ttk.Frame(self.header, style=self._inner_style())
                col.pack(side="left", fill="both", expand=True)
                self._title_lbl = tk.Label(col, text=self._title or "", anchor="w", justify="left",
                                           bg=bg, fg=on_s, font=t_font, bd=0, highlightthickness=0)
                self._sub_lbl = tk.Label(col, text=self._subtitle or "", anchor="w", justify="left",
                                         bg=bg, fg=muted, font=s_font, bd=0, highlightthickness=0)
                self._title_lbl.pack(fill="x", anchor="w")
                self._sub_lbl.pack(fill="x", anchor="w")
            if self._title_lbl is not None:
                if self._title is None:
                    self._title_lbl.pack_forget()
                else:
                    self._title_lbl.configure(text=self._title, bg=bg, fg=on_s, font=t_font)
                    self._title_lbl.pack(fill="x", anchor="w")
            if self._sub_lbl is not None:
                if self._subtitle is None:
                    self._sub_lbl.pack_forget()
                else:
                    self._sub_lbl.configure(text=self._subtitle, bg=bg, fg=muted, font=s_font)
                    self._sub_lbl.pack(fill="x", anchor="w")

    # -- отрисовка и геометрия ---------------------------------------------

    def _parent_outer_bg(self) -> str:
        return _resolve_parent_bg(self.master, self._theme) if self.master is not None else self.cget("bg")

    def _redraw_bg(self) -> None:
        try:
            w = max(int(self.cget("width") or 0), self.winfo_width(), 10)
            h = max(int(self.cget("height") or 0), self.winfo_height(), 10)
        except Exception:
            return
        if self._explicit_w is not None and not self.winfo_ismapped():
            w = int(self._explicit_w)
        outer_bg = self._parent_outer_bg()
        try:
            super().configure(bg=outer_bg)
        except Exception:
            pass

        th = self._theme
        fill = self._card_bg()
        outline = th.c("outline_variant") if (th is not None and self._bordered) else None
        # Если рамки нет и заливка сливается с фоном родителя — можно мягкий контейнер
        sig = (w, h, outer_bg, fill, outline, self._radius)
        if sig == self._bg_sig and self._bg_img is not None:
            return
        self._bg_sig = sig

        if _HAS_PIL:
            self._bg_img = _rounded_image(w, h, outer_bg, fill, outline, self._radius, outline_w=1.0)
        else:
            self._bg_img = None

        if getattr(self, "_bg_item", None) is not None:
            try:
                self.delete(self._bg_item)
            except Exception:
                pass
        if self._bg_img is not None:
            self._bg_item = self.create_image(0, 0, anchor="nw", image=self._bg_img)
        else:
            r = self._radius
            self._bg_item = self.create_oval(-1000, -1000, -999, -999)  # заглушка id
            self.delete(self._bg_item)
            pts = [r, 2, w - r, 2, w - 2, 2, w - 2, r, w - 2, h - r, w - 2, h - 2, w - r, h - 2, r, h - 2, 2, h - 2, 2, h - r, 2, r, 2, 2]
            self._bg_item = self.create_polygon(*pts, fill=fill, smooth=True, outline=outline or fill, width=1)
        self.tag_lower(self._bg_item)
        self._update_inner_window()

    def _update_inner_window(self) -> None:
        try:
            w = max(self.winfo_width(), int(self.cget("width") or 0), 10)
            h = max(self.winfo_height(), int(self.cget("height") or 0), 10)
            iw = max(10, w - 2 * self._padding)
            # height=0 в create_window означает «естественная reqheight окна»:
            # при росте контента окно получает новую высоту и шлёт <Configure> на inner.
            ih = 0 if self._explicit_h is None else max(10, h - 2 * self._padding)
            self.itemconfigure(self._win_id, width=iw, height=ih)
            self.coords(self._win_id, self._padding, self._padding)
        except Exception:
            pass

    def _on_configure(self, event) -> None:
        self._redraw_bg()

    def _on_inner_configure(self, event) -> None:
        # Обновляем wraplength подзаголовка, чтобы длинный текст переносился
        if self._sub_lbl is not None:
            try:
                icon_w = (self._icon_img.width() + 10) if (self._icon_img and self._icon_lbl) else 0
                wrap = max(80, event.width - icon_w)
                self._sub_lbl.configure(wraplength=wrap)
            except Exception:
                pass
        if self._explicit_h is None and not self._in_auto:
            self._in_auto = True
            try:
                req = max(int(self.inner.winfo_reqheight()), int(event.height)) + 2 * self._padding
                cur = self.winfo_height() or int(self.cget("height") or 0)
                if req >= 36 and abs(cur - req) > 1 and (self._last_auto_h != req):
                    self._last_auto_h = req
                    tk.Canvas.configure(self, height=req)
            finally:
                self._in_auto = False

    def configure(self, cnf=None, **kw):
        custom = False
        if cnf and isinstance(cnf, str) and not kw:
            return super().configure(cnf)
        opts = dict(cnf) if isinstance(cnf, dict) else {}
        opts.update(kw)
        if "theme" in opts:
            self._theme = opts.pop("theme"); custom = True
        if "title" in opts:
            self._title = opts.pop("title"); custom = True
        if "subtitle" in opts:
            self._subtitle = opts.pop("subtitle"); custom = True
        if "icon" in opts:
            self._icon = opts.pop("icon"); custom = True
        if "surface_role" in opts:
            self._surface_role = opts.pop("surface_role"); custom = True
        if "bordered" in opts:
            self._bordered = bool(opts.pop("bordered")); custom = True
        if "padding" in opts:
            self._padding = int(opts.pop("padding")); custom = True
        if "radius" in opts:
            self._radius = int(opts.pop("radius")); custom = True
        if "height" in opts:
            self._explicit_h = opts["height"]
            self._last_auto_h = None
        if "width" in opts:
            self._explicit_w = opts["width"]
        res = super().configure(**opts) if opts else None
        if custom:
            self.inner.configure(style=self._inner_style())
            self.body.configure(style=self._inner_style())
            if self.header is None and (self._title or self._subtitle or self._icon):
                self._ensure_header()
            elif self.header is not None:
                self._rebuild_header_content()
            self._bg_sig = None
            self._redraw_bg()
            self._update_inner_window()
        return res

    config = configure

    def cget(self, key):
        mapping = {"title": self._title, "subtitle": self._subtitle,
                   "icon": self._icon, "surface_role": self._surface_role,
                   "bordered": self._bordered, "radius": self._radius}
        if key in mapping:
            return mapping[key]
        return super().cget(key)

    def set_theme(self, theme) -> None:
        self._m3_apply_theme(theme)

    def _m3_apply_theme(self, theme) -> None:
        self._theme = theme
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        # Обновляем заголовок in-place без пересоздания фреймов (нет скачков layout)
        self.inner.configure(style=self._inner_style())
        self.body.configure(style=self._inner_style())
        if self.header is not None:
            self.header.configure(style=self._inner_style())
            self._refresh_header_widgets(create=False)
        self._bg_sig = None
        self._redraw_bg()
        self._update_inner_window()

    def _on_destroy(self, event) -> None:
        if event.widget is self and self._theme is not None:
            try:
                self._theme.remove_listener(self._m3_apply_theme)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# M3Button
# ---------------------------------------------------------------------------

_VARIANT_TO_STYLE = {
    "filled": "Primary.TButton", "tonal": "Tonal.TButton", "outlined": "Outlined.TButton",
    "text": "Text.TButton", "danger": "Danger.TButton",
}
_STYLE_TO_VARIANT = {
    "Primary.TButton": "filled", "TButton": "tonal", "Tonal.TButton": "tonal",
    "Outlined.TButton": "outlined", "Text.TButton": "text", "Danger.TButton": "danger",
}


class M3Button(tk.Canvas):
    """Пилюльная кнопка Material 3 на Canvas с векторной иконкой.

    Совместимость с ``ttk.Button``:
        - ``width``: **в символах** (как в ttk.Button / tk.Button; пересчитывается
          в пиксели по ширине шрифта + горизонтальные отступы). Это позволяет
          передавать существующие ``width=10``, ``width=9`` без сюрпризов.
          Для точной ширины в пикселях используйте ``pixel_width``.
        - ``config``/``configure`` поддерживают ``text``, ``state``
          (``"normal"``/``"disabled"`` или kwarg ``disabled=True``), ``command``,
          ``variant``, ``icon``, ``icon_size``, ``width``, ``pixel_width``,
          ``height``, ``compact``, ``style`` (мягко маппится на variant),
          ``bg``/``background``/``fg`` (мягко игнорируются).
        - ``cget`` для ``text``, ``state``, ``command``, ``variant``, ``width``.
        - ``invoke()`` вызывает ``command`` (если ``state == "normal"``) и
          возвращает его результат. ``command`` также вызывается при отпускании
          левой кнопки мыши внутри кнопки, по ``<space>`` и ``<Return>``.

    Варианты (``variant``):
        ``filled`` (primary), ``tonal`` (secondary_container), ``outlined``
        (рамка outline + текст primary, фон прозрачный под родителя), ``text``
        (прозрачный фон + текст primary), ``danger`` (error_container).
    """

    _m3_custom = True

    def __init__(self, master, text: str = "", command=None, variant: str = "filled",
                 icon: str | None = None, icon_size: int = 18,
                 width: int | None = None, height: int = 38, compact: bool = False,
                 state: str = "normal", theme=None, **kwargs):
        self._theme = theme or _find_theme(master)
        self._text = text or ""
        self._command = command
        self._variant = variant if variant in _VARIANT_TO_STYLE else "filled"
        self._icon = icon
        self._icon_size = int(icon_size)
        self._compact = bool(compact)
        self._pixel_w = kwargs.pop("pixel_width", None)
        self._width_chars = width
        self._height = int(height)
        st = str(state)
        if kwargs.pop("disabled", False):
            st = "disabled"
        self._state = st if st in ("normal", "disabled") else "normal"
        self._hover = False
        self._pressed = False
        self._focus = False
        self._bg_img = None
        self._bg_sig = None
        self._icon_img = None
        self._icon_sig = None

        for k in ("bg", "background", "fg", "foreground", "highlightthickness", "bd", "relief", "style"):
            if k == "style" and kwargs.get(k) in _STYLE_TO_VARIANT:
                self._variant = _STYLE_TO_VARIANT[kwargs[k]]
            kwargs.pop(k, None)
        kwargs.pop("takefocus", None)

        pbg = _resolve_parent_bg(master, self._theme)
        super().__init__(master, bg=pbg, highlightthickness=0, bd=0, relief="flat",
                         cursor="arrow", takefocus=1, **kwargs)
        try:
            super().configure(height=self._height)
        except Exception:
            pass

        self._bg_item = None
        self._icon_item = None
        self._text_item = None

        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.bind("<space>", self._on_key_invoke, add="+")
        self.bind("<Return>", self._on_key_invoke, add="+")
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

        if self._theme is not None:
            self._theme.add_listener(self._m3_apply_theme)

        self._resize_and_draw(force=True)

    # -- визуальные токены состояния ---------------------------------------

    def _h_pad(self) -> int:
        if self._variant == "text":
            return 10 if self._compact else 14
        return 12 if self._compact else 22

    def _char_width(self) -> int:
        fnt = self._theme.font("label_large") if self._theme else ("Segoe UI", 10)
        try:
            f = tkfont.Font(font=fnt)
            return max(6, int(f.measure("0")))
        except Exception:
            return 8

    def _desired_size(self) -> tuple[int, int]:
        fnt = self._theme.font("label_large") if self._theme else ("Segoe UI", 10)
        try:
            f = tkfont.Font(font=fnt)
            text_w = f.measure(self._text)
        except Exception:
            text_w = len(self._text) * 8
        icon_extra = (self._icon_size + (8 if self._text else 0)) if self._icon else 0
        pad = self._h_pad()
        content_w = text_w + icon_extra
        if self._pixel_w:
            w = int(self._pixel_w)
        elif self._width_chars is not None:
            w = int(round(int(self._width_chars) * self._char_width() + 2 * pad))
            # Не позволяем обрезать текст совсем впритык
            w = max(w, content_w + 2 * min(pad, 14))
        else:
            w = content_w + 2 * pad
        if not self._text and self._icon:
            w = max(w, self._height)
        return max(w, 36), self._height

    def _palette(self, pbg: str) -> tuple[str, str, str | None, str]:
        """(fill, fg, border, hover_cursor) для текущего варианта и состояния."""
        th = self._theme
        if th is None:
            prim, on_p = "#0B57D0", "#FFFFFF"
            sec_c, on_sec = "#D3E3FD", "#041E49"
            surf, outline, on_s = pbg, "#73777F", "#1F1F1F"
            err_c, on_err = "#F9DEDC", "#410E0B"
        else:
            prim, on_p = th.c("primary"), th.c("on_primary")
            sec_c, on_sec = th.c("secondary_container"), th.c("on_secondary_container")
            surf, outline, on_s = pbg, th.c("outline"), th.c("on_surface")
            err_c, on_err = th.c("error_container"), th.c("on_error_container")

        dis_fg = blend(on_s, surf, 0.38)
        if self._state != "normal":
            if self._variant in ("filled", "tonal", "danger"):
                dis_fill = blend(th.c("surface_container_high") if th else "#E0E0E0",
                                 th.c("surface") if th else surf, 0.5)
                return dis_fill, dis_fg, None, "arrow"
            if self._variant == "outlined":
                return pbg, dis_fg, blend(outline, surf, 0.45), "arrow"
            return pbg, dis_fg, None, "arrow"

        pressed = self._pressed and self._hover
        active = self._hover or pressed

        if self._variant == "filled":
            fill = blend(prim, on_p, 0.14 if pressed else 0.08) if active else prim
            return fill, on_p, None, "hand2"
        if self._variant == "tonal":
            fill = blend(sec_c, on_sec, 0.14 if pressed else 0.08) if active else sec_c
            return fill, on_sec, None, "hand2"
        if self._variant == "outlined":
            fill = blend(pbg, prim, 0.12 if pressed else 0.07) if active else pbg
            bcol = prim if self._focus else outline
            return fill, prim, bcol, "hand2"
        if self._variant == "danger":
            fill = blend(err_c, on_err, 0.12 if pressed else 0.08) if active else err_c
            return fill, on_err, None, "hand2"
        # text
        fill = blend(pbg, prim, 0.12 if pressed else 0.08) if active else pbg
        return fill, prim, None, "hand2"

    def _resize_and_draw(self, force: bool = False) -> None:
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        w, h = self._desired_size()
        cur_w = int(super().cget("width") or 0)
        if force or cur_w != w:
            try:
                super().configure(width=w, height=h)
            except Exception:
                pass
        self._redraw()

    def _redraw(self) -> None:
        try:
            w = max(self.winfo_width(), int(super().cget("width") or 0), 10)
            h = max(self.winfo_height(), int(super().cget("height") or self._height), 10)
        except Exception:
            return
        pbg = _resolve_parent_bg(self.master, self._theme)
        fill, fg, border, cursor = self._palette(pbg)
        th = self._theme

        try:
            if self.cget("cursor") != cursor:
                self.configure(cursor=cursor)
        except Exception:
            pass

        inset = 3  # место под внешний focus ring
        radius = (h - 2 * inset) / 2.0
        foc_col = th.c("primary") if (self._focus and self._state == "normal" and th) else None
        sig = (w, h, pbg, fill, border, radius, foc_col)
        if sig != self._bg_sig or (self._bg_img is None and _HAS_PIL):
            self._bg_sig = sig
            if _HAS_PIL:
                self._bg_img = _rounded_image(
                    w, h, pbg, fill, border, radius,
                    outline_w=1.0, inset=inset, focus_color=foc_col, ss=4,
                )
                if self._bg_item is None:
                    self._bg_item = self.create_image(0, 0, anchor="nw", image=self._bg_img)
                else:
                    self.itemconfigure(self._bg_item, image=self._bg_img)
            else:
                # Fallback без Pillow: обычный скруглённый полигон Canvas
                if self._bg_item is not None:
                    self.delete(self._bg_item)
                    self._bg_item = None
                x0, y0, x1, y1 = inset, inset, w - inset, h - inset
                r = max(1, radius)
                pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
                       x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
                       x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
                self._bg_item = self.create_polygon(
                    *pts, smooth=True, fill=fill,
                    outline=border or fill, width=1 if border else 0,
                )
            self.tag_lower(self._bg_item)

        # Шрифт и текст/иконка
        fnt = th.font("label_large") if th else ("Segoe UI", 10)
        try:
            fobj = tkfont.Font(font=fnt)
            tw = fobj.measure(self._text)
        except Exception:
            fobj = fnt
            tw = len(self._text) * 8
        icon_box = self._icon_size if self._icon else 0
        gap = 8 if (self._icon and self._text) else 0
        total_w = tw + icon_box + gap
        start_x = (w - total_w) / 2.0

        # Иконка (перекрашивается через IconProvider при смене цвета/темы).
        # Сначала переключаем canvas item на новую PhotoImage, потом сбрасываем старую ссылку.
        if self._icon:
            icon_sig = (self._icon, self._icon_size, fg)
            new_icon = self._icon_img
            if icon_sig != self._icon_sig or self._icon_img is None:
                new_icon = None
                if th is not None and hasattr(th, "icons"):
                    try:
                        new_icon = th.icons.image(self._icon, size=self._icon_size, color=fg)
                    except Exception:
                        new_icon = None
            if new_icon is not None:
                if self._icon_item is None:
                    self._icon_item = self.create_image(start_x + icon_box / 2, h / 2, image=new_icon)
                else:
                    self.itemconfigure(self._icon_item, image=new_icon)
                    self.coords(self._icon_item, start_x + icon_box / 2, h / 2)
                self._icon_img = new_icon
                self._icon_sig = icon_sig
            else:
                if self._icon_item is not None:
                    self.delete(self._icon_item)
                    self._icon_item = None
                self._icon_img = None
                self._icon_sig = icon_sig
        elif self._icon_item is not None:
            self.delete(self._icon_item)
            self._icon_item = None
            self._icon_img = None

        text_x = start_x + (icon_box + gap if (self._icon and self._text) else (icon_box if self._icon else 0)) + tw / 2
        if not self._text:
            if self._text_item is not None:
                self.delete(self._text_item)
                self._text_item = None
        else:
            if self._text_item is None:
                self._text_item = self.create_text(text_x, h / 2, text=self._text,
                                                   fill=fg, font=fobj, anchor="center")
            else:
                self.coords(self._text_item, text_x, h / 2)
                self.itemconfigure(self._text_item, text=self._text, fill=fg, font=fobj)
            self.tag_raise(self._text_item)

    # -- события ------------------------------------------------------------

    def _is_enabled(self) -> bool:
        return self._state == "normal"

    def _on_enter(self, event=None):
        self._hover = True
        self._redraw()

    def _on_leave(self, event=None):
        self._hover = False
        self._pressed = False
        self._redraw()

    def _on_press(self, event):
        if not self._is_enabled():
            return
        try:
            self.focus_set()
        except Exception:
            pass
        self._pressed = True
        self._redraw()

    def _on_release(self, event):
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and self._is_enabled() and self._hover:
            try:
                w, h = self.winfo_width(), self.winfo_height()
                if 0 <= event.x <= w and 0 <= event.y <= h:
                    self.invoke()
            except Exception:
                pass

    def _on_focus_in(self, event=None):
        self._focus = True
        self._redraw()

    def _on_focus_out(self, event=None):
        self._focus = False
        self._pressed = False
        self._redraw()

    def _on_key_invoke(self, event=None):
        self.invoke()
        return "break"

    def _on_configure(self, event=None):
        if event is not None and (event.width != int(self._last_draw_w) if hasattr(self, "_last_draw_w") else True):
            self._last_draw_w = event.width
            self._redraw()

    def _on_destroy(self, event):
        if event.widget is self and self._theme is not None:
            try:
                self._theme.remove_listener(self._m3_apply_theme)
            except Exception:
                pass

    # -- публичный API совместимости с ttk.Button ---------------------------

    def invoke(self):
        if self._state == "normal" and callable(self._command):
            return self._command()
        return None

    def state(self, state_spec=None):
        """Совместимость с ttk.Widget.state: state(['disabled']) / state(['!disabled'])."""
        if state_spec is not None:
            if isinstance(state_spec, str):
                state_spec = (state_spec,)
            if "disabled" in state_spec:
                self.configure(state="disabled")
            elif "!disabled" in state_spec or "!disabled" in " ".join(state_spec):
                self.configure(state="normal")
        return (self._state,)

    def configure(self, cnf=None, **kw):
        if cnf and isinstance(cnf, str) and not kw:
            return super().configure(cnf)
        opts = dict(cnf) if isinstance(cnf, dict) else {}
        opts.update(kw)
        redraw_only = False
        if "text" in opts:
            self._text = str(opts.pop("text") or ""); redraw_only = True
        if "command" in opts:
            self._command = opts.pop("command")
        if "variant" in opts:
            v = str(opts.pop("variant"))
            if v in _VARIANT_TO_STYLE:
                self._variant = v
            redraw_only = True
        if "style" in opts:
            st = str(opts.pop("style") or "")
            if st in _STYLE_TO_VARIANT:
                self._variant = _STYLE_TO_VARIANT[st]
            redraw_only = True
        if "icon" in opts:
            self._icon = opts.pop("icon")
            self._icon_sig = None
            redraw_only = True
        if "icon_size" in opts:
            self._icon_size = int(opts.pop("icon_size"))
            self._icon_sig = None
            redraw_only = True
        if "compact" in opts:
            self._compact = bool(opts.pop("compact")); redraw_only = True
        if "state" in opts:
            st = str(opts.pop("state"))
            self._state = "disabled" if st == "disabled" else "normal"
            if self._state != "normal":
                self._pressed = False
            redraw_only = True
        if "disabled" in opts:
            self._state = "disabled" if opts.pop("disabled") else "normal"
            redraw_only = True
        if "width" in opts:
            self._width_chars = opts.pop("width")
            redraw_only = True
        if "pixel_width" in opts:
            self._pixel_w = opts.pop("pixel_width")
            redraw_only = True
        if "height" in opts:
            self._height = int(opts.pop("height"))
            redraw_only = True
        if "theme" in opts:
            self._theme = opts.pop("theme")
            redraw_only = True
        # Мягко игнорируем чужие опции ttk.Button
        for k in ("bg", "background", "fg", "foreground", "relief", "cursor"):
            opts.pop(k, None)
        super().configure(**opts)
        if redraw_only or opts:
            self._resize_and_draw(force=True)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "command":
            return self._command
        if key == "variant":
            return self._variant
        if key == "width":
            return self._width_chars if self._width_chars is not None else int(super().cget("width"))
        if key == "height":
            return self._height
        if key == "icon":
            return self._icon
        try:
            return super().cget(key)
        except Exception:
            return ""

    def set_theme(self, theme) -> None:
        self._m3_apply_theme(theme)

    def _m3_apply_theme(self, theme) -> None:
        self._theme = theme
        self._bg_sig = None
        self._icon_sig = None
        self._resize_and_draw(force=True)


# ---------------------------------------------------------------------------
# M3Badge — маленькая плашка / счётчик
# ---------------------------------------------------------------------------

class M3Badge(tk.Canvas):
    """Пастельный пилюльный бейдж (например, «Найдено: 128»).

    ``tone``:
        ``"primary"`` (primary_container), ``"secondary"`` (secondary_container),
        ``"neutral"`` (surface_container_high), ``"success"`` (success_container),
        ``"warning"`` (warning_container).
    """

    _m3_custom = True

    def __init__(self, master, text: str = "", tone: str = "primary", theme=None, **kwargs):
        self._theme = theme or _find_theme(master)
        self._text = text
        self._tone = tone
        for k in ("bg", "background", "fg", "foreground", "highlightthickness", "bd"):
            kwargs.pop(k, None)
        pbg = _resolve_parent_bg(master, self._theme)
        super().__init__(master, bg=pbg, highlightthickness=0, bd=0, height=24, **kwargs)
        self._img = None
        self._img_id = None
        self._text_id = None
        self._bg_sig = None
        self.bind("<Destroy>", self._on_destroy, add="+")
        if self._theme is not None:
            self._theme.add_listener(self._m3_apply_theme)
        self._draw()

    def _draw(self):
        th = self._theme
        if th is None:
            bg, fg = "#D3E3FD", "#041E49"
        else:
            if self._tone == "secondary":
                bg, fg = th.c("secondary_container"), th.c("on_secondary_container")
            elif self._tone == "neutral":
                bg, fg = th.c("surface_container_high"), th.c("on_surface_variant")
            elif self._tone == "success":
                bg, fg = th.c("success_container"), th.c("on_success_container")
            elif self._tone == "warning":
                bg, fg = th.c("warning_container"), th.c("on_warning_container")
            else:
                bg, fg = th.c("primary_container"), th.c("on_primary_container")
        fnt = th.font("label_medium") if th else ("Segoe UI", 9)
        try:
            tw = tkfont.Font(font=fnt).measure(self._text)
        except Exception:
            tw = len(self._text) * 7
        w, h = int(tw + 22), 24
        pbg = _resolve_parent_bg(self.master, th)
        super().configure(width=w, height=h, bg=pbg)
        sig = (w, h, pbg, bg)
        if _HAS_PIL and (sig != self._bg_sig or self._img is None):
            self._bg_sig = sig
            self._img = _rounded_image(w, h, pbg, bg, None, h / 2.0)
            if self._img_id is None:
                self._img_id = self.create_image(0, 0, anchor="nw", image=self._img)
            else:
                self.itemconfigure(self._img_id, image=self._img)
            self.tag_lower(self._img_id)
        if self._text_id is None:
            self._text_id = self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=fnt)
        else:
            self.itemconfigure(self._text_id, text=self._text, fill=fg, font=fnt)
            self.coords(self._text_id, w / 2, h / 2)

    def set_text(self, text: str) -> None:
        self._text = str(text)
        self._draw()

    def configure(self, cnf=None, **kw):
        opts = dict(cnf) if isinstance(cnf, dict) else {}
        opts.update(kw)
        if "text" in opts:
            self._text = str(opts.pop("text"))
        if "tone" in opts:
            self._tone = str(opts.pop("tone"))
        super().configure(**opts)
        self._draw()

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        return super().cget(key)

    def _m3_apply_theme(self, theme) -> None:
        self._theme = theme
        self._draw()

    def _on_destroy(self, event):
        if event.widget is self and self._theme is not None:
            try:
                self._theme.remove_listener(self._m3_apply_theme)
            except Exception:
                pass


__all__ = [
    "M3Card", "M3Button", "M3Badge",
    "polish_children", "style_menu", "style_text_widget",
]
