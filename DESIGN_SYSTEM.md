# Quiet Material You — дизайн-система FileHunter

> **File Hunter — тихий проводник по файлам.**  
> Слоган бренда: **«Тихий порядок в файлах»**.

**Quiet Material You** — самодостаточная переносимая дизайн-система в пакете `m3skin/`, вдохновлённая Material 3 (Material You), но адаптированная для настольного инструмента, в котором пользователь проводит часы за поиском, сравнением и наведением порядка в файлах.

### Характер и принципы

- **Тишина вместо визга.** Никаких кислотных синих `#2196F3`, чисто чёрного `#000000` фона и агрессивно-красных ошибок. Пыльно-синий, шалфейно-зелёный, лавандово-серый и пастельный янтарь — цвета поддерживают работу, а не спорят с ней за внимание.
- **Иерархия через поверхности, а не рамки.** Пять ступеней `surface_container_*` строят слои интерфейса за счёт светлоты. `outline_variant` применяется точечно и тонко (1px); тяжёлые тени и сплошные обводки каждой карточки не нужны.
- **Контейнеры важнее сплошного акцента.** Сплошной `primary` — для одного главного действия на экране. Выделение строк, выбранные чипы и активные фоновые плашки живут в пастельном `primary_container` с тёмным `on_primary_container`.
- **Мягкая геометрия Google.** Крупные скругления карточек (`16px`), капсульные кнопки (`full` или `12px`), векторные скруглённые иконки Material Symbols Rounded, знак приложения без единого острого угла.
- **Читаемость как гарантия.** Все основные пары «текст / фон» и «выделение» проходят WCAG AA с запасом (минимум **6.22:1** в светлой и **6.98:1** в тёмной теме по расширенному набору из 16 пар).

![Бренд-борд Quiet Material You](m3skin/assets/brand_preview.png)

## 1. Фирменный знак и бренд-активы

Метафора: скруглённый Material 3 сквиркл пастельного ледяного контейнера, внутри — сплошной силуэт папки в приглушённом синем с **негативным вырезом лупы** (как у классических векторных иконок Google, но мягче за счёт толщины штриха). Знак узнаваем в `16×16` (проверено визуально) и отлично масштабируется до `256×256`.

| Файл в `m3skin/assets/` | Назначение |
| --- | --- |
| `logo.svg` | Чистый ручной векторный SVG `48×48 viewBox`, готов для брендбука и веба |
| `logo_light.png`, `logo_dark.png` | PNG `256×256` (RGBA, прозрачный фон) для светлой и тёмной темы |
| `logo_light_64.png`, `logo_dark_64.png` | Быстрые мастера `64×64` |
| `app.ico` | Многоразмерный Windows ICO: `16, 24, 32, 48, 64, 128, 256` (PNG-compressed кадры) |
| `brand_lockup_light.png`, `brand_lockup_dark.png` | Горизонтальный локап `1040×280`: знак + «File Hunter» (Roboto SemiBold) + «ТИХИЙ ПОРЯДОК В ФАЙЛАХ» (Roboto Medium) |

- Светлая версия знака: плитка `#D8E5F2`, папка `#46637D`.
- Тёмная версия знака: плитка `#2E4B63`, папка `#ABC8E3`.
- API: `brand.logo_image(size=32, mode="light")`, `brand.apply_window_icon(window, mode)` (вызывает и `.iconbitmap(default=...app.ico)`, и `.iconphoto(True, photo)`, сохраняя ссылку в `window._m3_icon_photo`), `brand.set_window_icon_mode(window, mode)`.

## 2. Палитры и роли цвета

В `light` и `dark` одинаковый набор из **43 ролей**. Роль описывает смысл элемента, а не внешний вид — меняя скин, приложение сохраняет визуальную логику.

### Светлая тема (`light`) — «утренний лёд»

| Роль | HEX | Назначение |
| --- | --- | --- |
| `primary` | `#465F78` | Главный акцент: кнопки действия, активные индикаторы, ссылки, фокус |
| `on_primary` | `#FFFFFF` | Текст и иконки на сплошном `primary` |
| `primary_container` | `#D8E5F2` | Пастельный ледяной контейнер: выбранные элементы, мягкие бейджи |
| `on_primary_container` | `#102C40` | Текст и иконки на `primary_container` (и в выделении строк) |
| `secondary` | `#4D6375` | Приглушённый серо-зелёный акцент второго порядка |
| `on_secondary` | `#FFFFFF` | Текст на сплошном `secondary` |
| `secondary_container` | `#DCE8F3` | Пастельный шалфейно-серый контейнер |
| `on_secondary_container` | `#162C3F` | Текст на `secondary_container` |
| `tertiary` | `#5D5870` | Пастельный лавандово-серый акцент третьего порядка (резерв, теги) |
| `on_tertiary` | `#FFFFFF` | Текст на сплошном `tertiary` |
| `tertiary_container` | `#E5E1F0` | Мягкий лавандовый контейнер |
| `on_tertiary_container` | `#211C36` | Текст на `tertiary_container` |
| `error` | `#A83C3C` | Ошибки и разрушительные действия (спокойный приглушённый красный) |
| `on_error` | `#FFFFFF` | Текст на `error` |
| `error_container` | `#F9DEDC` | Мягкий пастельный фон ошибки |
| `on_error_container` | `#410E0B` | Текст на `error_container` |
| `surface` | `#F2F5F8` | Базовый фон окна (серо-голубой, не чисто белый/чёрный) |
| `surface_dim` | `#DCE3EA` | Самая приглушённая поверхность (утопленные области) |
| `surface_bright` | `#F8FAFC` | Самая светлая/яркая поверхность |
| `surface_container_lowest` | `#FCFDFE` | Фон карточек, панелей ввода и списков (почти белый в light) |
| `surface_container_low` | `#EBF0F5` | Поверхность второго уровня приподнятия |
| `surface_container` | `#E5ECF2` | Базовая контейнерная поверхность (панели, тулбары) |
| `surface_container_high` | `#DFE8F0` | Повышенная поверхность (меню, всплывающие подсказки) |
| `surface_container_highest` | `#D8E1EA` | Максимальная ступень elevation без теней |
| `on_surface` | `#1B242E` | Основной текст (графитово-синий в light, мягкий светлый в dark) |
| `on_surface_variant` | `#4B5967` | Вторичный текст, подписи, неактивные иконки |
| `outline` | `#758392` | Видимые границы полей ввода в состоянии покоя |
| `outline_variant` | `#D3DCE5` | Деликатные разделители и контуры карточек (hairline) |
| `inverse_surface` | `#2D3945` | Инвертированная поверхность (тултипы, snackbar) |
| `inverse_on_surface` | `#EDF2F7` | Текст на `inverse_surface` |
| `inverse_primary` | `#ABC8E3` | Светлый голубой акцент на тёмном `inverse_surface` |
| `shadow` | `#000000` | Цвет тени (использовать только в низкой непрозрачности) |
| `scrim` | `#000000` | Затемнение модального фона (накладывать с альфой 0.32–0.40) |
| `row_alt` | `#F1F5F9` | Чередование строк таблицы/списка (zebra-подложка, очень слабая) |
| `selection_bg` | `#D8E5F2` | Фон выделенной строки или выбранного пункта |
| `selection_fg` | `#102C40` | Текст выделенной строки (равен `on_primary_container`) |
| `match_bg` | `#F9EBC0` | Мягкий пастельно-янтарный фон совпадения поискового запроса |
| `match_fg` | `#3D2E00` | Текст внутри совпадения (тёмно-янтарный, не чисто чёрный) |
| `warning_container` | `#F8E6C4` | Пастельный янтарный контейнер предупреждения |
| `on_warning_container` | `#4A3500` | Текст на `warning_container` |
| `success` | `#316B52` | Приглушённый зелёный статус успеха (иконки, точки статуса) |
| `success_container` | `#D7EEE0` | Пастельный зелёный контейнер подтверждения |
| `on_success_container` | `#0E3524` | Текст на `success_container` |

### Тёмная тема (`dark`) — «синевато-графитовый вечер»

| Роль | HEX | Назначение |
| --- | --- | --- |
| `primary` | `#ABC8E3` | Главный акцент: кнопки действия, активные индикаторы, ссылки, фокус |
| `on_primary` | `#0E293D` | Текст и иконки на сплошном `primary` |
| `primary_container` | `#2E4B63` | Пастельный ледяной контейнер: выбранные элементы, мягкие бейджи |
| `on_primary_container` | `#D8E6F3` | Текст и иконки на `primary_container` (и в выделении строк) |
| `secondary` | `#B6C8D8` | Приглушённый серо-зелёный акцент второго порядка |
| `on_secondary` | `#1B2B38` | Текст на сплошном `secondary` |
| `secondary_container` | `#2C3D4D` | Пастельный шалфейно-серый контейнер |
| `on_secondary_container` | `#DCE8F3` | Текст на `secondary_container` |
| `tertiary` | `#C8C2DC` | Пастельный лавандово-серый акцент третьего порядка (резерв, теги) |
| `on_tertiary` | `#302B40` | Текст на сплошном `tertiary` |
| `tertiary_container` | `#47415E` | Мягкий лавандовый контейнер |
| `on_tertiary_container` | `#E6E0F8` | Текст на `tertiary_container` |
| `error` | `#E8A29A` | Ошибки и разрушительные действия (спокойный приглушённый красный) |
| `on_error` | `#4A1510` | Текст на `error` |
| `error_container` | `#692B25` | Мягкий пастельный фон ошибки |
| `on_error_container` | `#FFDAD4` | Текст на `error_container` |
| `surface` | `#111922` | Базовый фон окна (серо-голубой, не чисто белый/чёрный) |
| `surface_dim` | `#0D141B` | Самая приглушённая поверхность (утопленные области) |
| `surface_bright` | `#2A3744` | Самая светлая/яркая поверхность |
| `surface_container_lowest` | `#0D141B` | Фон карточек, панелей ввода и списков (почти белый в light) |
| `surface_container_low` | `#17212B` | Поверхность второго уровня приподнятия |
| `surface_container` | `#1D2934` | Базовая контейнерная поверхность (панели, тулбары) |
| `surface_container_high` | `#26333F` | Повышенная поверхность (меню, всплывающие подсказки) |
| `surface_container_highest` | `#2E3C49` | Максимальная ступень elevation без теней |
| `on_surface` | `#E1E8EF` | Основной текст (графитово-синий в light, мягкий светлый в dark) |
| `on_surface_variant` | `#B4C2CF` | Вторичный текст, подписи, неактивные иконки |
| `outline` | `#8A99A8` | Видимые границы полей ввода в состоянии покоя |
| `outline_variant` | `#354452` | Деликатные разделители и контуры карточек (hairline) |
| `inverse_surface` | `#E1E8EF` | Инвертированная поверхность (тултипы, snackbar) |
| `inverse_on_surface` | `#1B242E` | Текст на `inverse_surface` |
| `inverse_primary` | `#465F78` | Светлый голубой акцент на тёмном `inverse_surface` |
| `shadow` | `#000000` | Цвет тени (использовать только в низкой непрозрачности) |
| `scrim` | `#000000` | Затемнение модального фона (накладывать с альфой 0.32–0.40) |
| `row_alt` | `#18232E` | Чередование строк таблицы/списка (zebra-подложка, очень слабая) |
| `selection_bg` | `#2E4B63` | Фон выделенной строки или выбранного пункта |
| `selection_fg` | `#D8E6F3` | Текст выделенной строки (равен `on_primary_container`) |
| `match_bg` | `#5C4A1E` | Мягкий пастельно-янтарный фон совпадения поискового запроса |
| `match_fg` | `#F9EBC0` | Текст внутри совпадения (тёмно-янтарный, не чисто чёрный) |
| `warning_container` | `#594826` | Пастельный янтарный контейнер предупреждения |
| `on_warning_container` | `#F8E3B0` | Текст на `warning_container` |
| `success` | `#8FD0AE` | Приглушённый зелёный статус успеха (иконки, точки статуса) |
| `success_container` | `#234D39` | Пастельный зелёный контейнер подтверждения |
| `on_success_container` | `#D2F2E1` | Текст на `success_container` |

### Лестница поверхностей и применение

- **Окно**: `surface` (`#F2F5F8` / `#111922`).
- **Карточки, списки, поля ввода**: `surface_container_lowest` (`#FCFDFE` / `#0D141B`) — создают чистый лист на серо-голубом столе.
- **Панели и группировка**: `surface_container_low` → `surface_container_high` по мере «подъёма» элемента.
- **Чередование строк**: `row_alt` только на фоне списка (не заменяет выделение!). Выделение всегда `selection_bg` + `selection_fg`.
- **Поисковые совпадения**: `match_bg` + `match_fg` — пастельный янтарь спокойно подсвечивает совпадение в строках и превью текста, не перекрывая синее выделение (можно совмещать благодаря разным hue).
- **`scrim` и `shadow`**: `#000000`, применять только с альфа-каналом (модальный scrim ~32%, мягкие тени 8–14%).

## 3. WCAG-контрасты (проверено скриптом)

Формула WCAG 2.x относительной яркости, порог **AA ≥ 4.5:1** для обычного текста. Значения ниже рассчитаны автоматически (`python tools/verify_m3_assets.py`) и сохранены в `m3skin/assets/verification_report.json`.

| Пара `fg / bg` | Светлая тема | Тёмная тема | Статус AA (4.5) |
| --- | ---: | ---: | --- |
| `on_primary/primary` | 6.63:1 | 8.62:1 | OK (≥ 4.5) |
| `on_primary_container/primary_container` | 11.27:1 | 7.18:1 | OK (≥ 4.5) |
| `on_surface/surface` | 14.34:1 | 14.33:1 | OK (≥ 4.5) |
| `on_surface/surface_container_lowest` | 15.41:1 | 15.00:1 | OK (≥ 4.5) |
| `on_surface_variant/surface` | 6.56:1 | 9.75:1 | OK (≥ 4.5) |
| `on_surface_variant/surface_container_lowest` | 7.05:1 | 10.20:1 | OK (≥ 4.5) |
| `selection_fg/selection_bg` | 11.27:1 | 7.18:1 | OK (≥ 4.5) |
| `match_fg/match_bg` | 11.12:1 | 7.20:1 | OK (≥ 4.5) |
| `on_secondary/secondary` | 6.46:1 | 7.89:1 | OK (≥ 4.5) |
| `on_secondary_container/secondary_container` | 12.00:1 | 7.60:1 | OK (≥ 4.5) |
| `on_tertiary/tertiary` | 6.78:1 | 7.90:1 | OK (≥ 4.5) |
| `on_tertiary_container/tertiary_container` | 12.74:1 | 7.50:1 | OK (≥ 4.5) |
| `on_error/error` | 6.22:1 | 7.16:1 | OK (≥ 4.5) |
| `on_error_container/error_container` | 12.77:1 | 8.23:1 | OK (≥ 4.5) |
| `on_warning_container/warning_container` | 9.50:1 | 6.98:1 | OK (≥ 4.5) |
| `on_success_container/success_container` | 11.07:1 | 8.00:1 | OK (≥ 4.5) |

**Минимум по 8 обязательным парам**: светлая тема **6.56:1**, тёмная тема **7.18:1**. Минимум по всей расширенной таблице (16 пар): светлая **6.22:1**, тёмная **6.98:1**.

## 4. Типографика

Базовое семейство — **Roboto** (сабсеты с кириллицей, латиницей, цифрами, стрелками и типографской пунктуацией: `→`, `…`, `·`, `«»`, `—`, `№`, `₽`).

На Windows статические TTF регистрируются приватно (`AddFontResourceExW` с `FR_PRIVATE = 0x10`, без установки в систему и без прав администратора) с рассылкой `WM_FONTCHANGE`. В таблице `name` заданы уникальные имена семейств `Roboto`, `Roboto Medium`, `Roboto SemiBold` — Tk выбирает их однозначно, а не синтетическим сгущением.

| Роль `type_scale` | `(size_pt, weight)` | Возвращаемый `font_spec(tokens, role)` | Применение |
| --- | --- | --- | --- |
| `display_small` | `(24, "regular")` | `('Roboto', 24)` | Большие числовые счётчики, пустые состояния |
| `headline_small` | `(18, "medium")` | `('Roboto Medium', 18)` | Заголовки диалогов и разделов |
| `title_large` | `(15, "medium")` | `('Roboto Medium', 15)` | Заголовок панели или карточки верхнего уровня |
| `title_medium` | `(12, "medium")` | `('Roboto Medium', 12)` | Подзаголовки, группы настроек |
| `title_small` | `(11, "medium")` | `('Roboto Medium', 11)` | Заголовки колонок, мелкие подписи блоков |
| `body_large` | `(11, "regular")` | `('Roboto', 11)` | Основной текст описаний, крупные поля |
| `body_medium` | `(10, "regular")` | `('Roboto', 10)` | Основной интерфейсный текст (дефолт) |
| `body_small` | `(9, "regular")` | `('Roboto', 9)` | Вторичные описания, подписи под элементами |
| `label_large` | `(10, "medium")` | `('Roboto Medium', 10)` | Текст кнопок, переключателей, вкладок |
| `label_medium` | `(9, "medium")` | `('Roboto Medium', 9)` | Компактные метки, бейджи, чипы |
| `label_small` | `(9, "medium")` | `('Roboto Medium', 9)` | Микро-метки, плотные счётчики |
| `mono` | `(10, "regular")` | `('Consolas', 10)` | Пути, размеры, хэши, точные имена файлов |

Особенности `fonts.py`:

- `font_family(weight)` принимает `regular | medium | semibold | bold | mono` (а также числа `400/500/600/700`). Возвращает `"Roboto"`, `"Roboto Medium"`, `"Roboto SemiBold"`, `"Roboto"` или `"Consolas"`.
- `medium` и `semibold` возвращают кортеж из **2 элементов** с отдельным семейством, **без** приписки `"bold"` — иначе GDI искусственно утолстил бы и без того полужирный шрифт.
- Только `weight == "bold"` даёт 3-элементный кортеж `("Roboto", size, "bold")`. В комплекте лежит настоящий `Roboto-Bold.ttf` (700), поэтому GDI выбирает настоящее жирное начертание, а не синтетический эмболд.
- Если семейства нет в `tkfont.families()` при существующем root (например, не-Windows ОС или сбой регистрации), срабатывает fallback на `Segoe UI` / `Segoe UI Semibold` / `Courier New`. `ensure_fonts()` никогда не создаёт `tk.Tk()` и идемпотентно кэширует регистрацию путей.
- Проверка реального выбора GDI через `GetFontData` подтвердила `OS/2.usWeightClass`: `Roboto` → `400`, `Roboto Medium` → `500`, `Roboto SemiBold` → `600` (а у `Roboto` + `bold` — `700`).

## 5. Отступы и радиусы

### `spacing` (пиксели, базовая сетка 4px)

| Токен | `xxs` | `xs` | `sm` | `md` | `lg` | `xl` | `xxl` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Значение | `2` | `4` | `8` | `12` | `16` | `24` | `32` |

Рекомендации: расстояние иконки до текста — `xs` (4px) или `sm` (8px); внутренние поля кнопок — `md`/`lg` по горизонтали; отступы внутри карточки — `lg` (16px); межкарточный промежуток и отступы панелей — `xl` (24px).

### `radii` (пиксели)

| Токен | `xs` | `sm` | `md` | `card` / `lg` | `xl` | `full` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Значение | `4` | `8` | `12` | `16` | `28` | `999` |

- `card`/`lg` (`16`): карточки, диалоги, плавающие панели.
- `md` (`12`): поля ввода, компактные контейнеры.
- `full` (`999`) или `xl` (`28`): основные кнопки в стиле M3 (пилюли), переключатели, капсульные чипы.

## 6. Векторные иконки: Material Symbols Rounded (2px / 20–24dp)

Иконки — настоящие глифы Google **Material Symbols Rounded** (не эмодзи и не текстовые юникод-символы). Сабсет TTF хранится в трёх статических инстансах:

- `MaterialSymbolsRounded-Regular.ttf` — `FILL=0, GRAD=0, opsz=24, wght=400` (основной контурный стиль).
- `MaterialSymbolsRounded-Medium.ttf` — `wght=500` (для слегка более плотных иконок по запросу `weight=500`).
- `MaterialSymbolsRounded-Filled.ttf` — `FILL=1` (выбранные состояния, избранное — через `fill=True`).

### Правила размеров и толщины

- **Сетка 24dp, оптический контур ~20dp, штрих ~2px.** Исходная геометрия Google нарисована на квадрате 24×24 с полями ~2dp и толщиной штриха ≈2px при `wght=400`. Мы не искажаем пропорции и не масштабируем иконку неравномерно.
- **Типичные размеры**: `size=20` — строки списков файлов, кнопки панелей, поля ввода (дефолт плотного Tk UI); `size=24` — тулбары, навигация, пустые состояния (в иллюстрациях — до 48dp).
- **Интерактивная область**: кликабельный кадр вокруг иконки не меньше `40×40` (в идеале `44–48px`), сама иконка при этом остаётся `20` или `24`.
- **Качество рендера**: `IconProvider` рисует глиф через Pillow `ImageFont.truetype` напрямую из файла TTF в 4× разрешении (`size*4`), выравнивает по `font.getbbox` в квадрат `size*4 × size*4` и уменьшает `LANCZOS` до `size × size`, перекрашивая альфа-маску в нужный `color`. Системная регистрация иконочного шрифта не нужна и в `.exe` не требуется.
- **Цвета**: по умолчанию `on_surface_variant` (вторичная иконка); активная или наведённая — `on_surface`; выбранная вкладка/действие — `primary`; разрушительное — `error`; на сплошной кнопке — `on_primary` (передавайте `color=` явно из токенов).
- **Кэш**: провайдер хранит сильные ссылки на `PhotoImage` по ключу `(name, size, color, weight, fill)`; не вызывайте `clear_cache()` вручную, пока созданные фото ещё используются виджетами.

![Контрольный лист иконок](m3skin/assets/icon_sheet_light.png)

### Канонические имена (52)

`add`, `archive`, `arrow_back`, `arrow_forward`, `cancel`, `check`, `check_circle`, `chevron_right`, `close`, `code`, `content_copy`, `dark_mode`, `delete`, `description`, `desktop_windows`, `drive_file_move`, `expand_more`, `file_copy`, `filter_alt`, `filter_list`, `find_in_page`, `folder`, `folder_copy`, `folder_open`, `folder_zip`, `hard_drive`, `history`, `home`, `image`, `info`, `light_mode`, `list`, `manage_search`, `more_vert`, `movie`, `music_note`, `open_in_new`, `preview`, `refresh`, `search`, `select_all`, `settings`, `sort`, `sort_by_alpha`, `star`, `star_border`, `text_snippet`, `trash`, `tune`, `view_list`, `visibility`, `warning`

Псевдонимы (алиасы):

| Алиас | Каноническое имя | Алиас | Каноническое имя |
| --- | --- | --- | --- |
| `audio` | `music_note` | `move` | `drive_file_move` |
| `content_copy` | `file_copy` | `sun` | `light_mode` |
| `copy` | `file_copy` | `text` | `description` |
| `file` | `description` | `video` | `movie` |
| `filter` | `filter_alt` | `view_list` | `list` |
| `moon` | `dark_mode` | `visibility` | `preview` |

Если имя совсем неизвестно, `IconProvider.image()` не бросает исключение, а рисует аккуратную круглую плашку/точку; при отсутствии Pillow возвращает `None`. Маппинг и hex-коды глифов лежат в `m3skin/data/icon_names.json`.

## 7. Использование в других проектах

Пакет `m3skin/` не импортирует ничего из FileHunter (`core.py`, `app.py` и т.д. не нужны). Достаточно скопировать папку `m3skin/` в корень другого Python-проекта.

```text
m3skin/
  tokens.py            # SkinTokens, load_skin, load_default_skin, resource_path
  fonts.py             # ensure_fonts, font_family, font_spec
  icons.py             # IconProvider
  brand.py             # logo_image, apply_window_icon, set_window_icon_mode, render_logo_pil
  skins/
    quiet_m3.json      # дефолтный скин
    quiet_m3_sage.json # дополнительная спокойная вариация (шалфейный акцент)
  data/
    icon_names.json    # canonical -> glyph, aliases, codepoints
  assets/
    fonts/             # сабсеты TTF + лицензии (OFL.txt, MaterialSymbols-LICENSE.txt)
    logo.svg, logo_*.png, app.ico, brand_lockup_*.png
```

**Зависимости времени выполнения**: стандартная библиотека Python (`tkinter`, `ctypes`) и **Pillow** (для иконок и ресайза логотипа; без Pillow `IconProvider.image` вернёт `None`, а `logo_image` попробует загрузить готовый PNG через `tk.PhotoImage`). `fontTools` нужен **только** скрипту пересборки ассетов, приложению в рантайме он не требуется.

### Базовое подключение

```python
import tkinter as tk
from m3skin.tokens import load_default_skin
from m3skin.fonts import ensure_fonts, font_spec
from m3skin.icons import IconProvider
from m3skin.brand import apply_window_icon

ensure_fonts()                  # приватная регистрация Roboto (не создаёт Tk)
skin = load_default_skin()
c = skin.colors("light")        # или "dark"

root = tk.Tk()
apply_window_icon(root, "light")
root.configure(bg=c["surface"])

provider = IconProvider(default_color=c["on_surface_variant"])
search_img = provider.image("search", size=20, color=c["primary"])
tk.Label(root, text="Найти файлы", image=search_img, compound="left",
         font=font_spec(skin, "label_large"), bg=c["primary_container"], fg=c["on_primary_container"]).pack(padx=16, pady=16)
```

Если в проекте используются виджеты и тема FileHunter (`m3skin/ttk_theme.py` и `m3skin/widgets.py`), достаточно передать `M3Theme(root, skin, mode="light")` — проверено совместное создание темы, шрифтов и иконок.

### PyInstaller (`.spec` и `sys._MEIPASS`)

Все модули резолвят ресурсы через `_asset_dir()` / `resource_path()`, которые учитывают `sys._MEIPASS/m3skin/...`. В `.spec` добавьте данные так, чтобы внутри бандла они лежали в папке `m3skin/`:

```python
datas = [
    ("m3skin/assets", "m3skin/assets"),
    ("m3skin/skins", "m3skin/skins"),
    ("m3skin/data", "m3skin/data"),
]
```

Иконка exe в `.spec`: `icon="m3skin/assets/app.ico"`. Иконки рендерятся Pillow по пути к TTF внутри `_MEIPASS`, поэтому на компьютере пользователя не требуется ни установка шрифтов, ни прав администратора.

## 8. Пример подключения и создания своего JSON-скина

`load_skin(source)` принимает:

- `None` → `load_default_skin()` (читает `m3skin/skins/quiet_m3.json`, при отсутствии файла использует встроенные дефолты);
- путь `str` / `PathLike` к `.json` → `SkinTokens.from_json(path)`;
- `dict` → `SkinTokens.from_dict(data)`.

Недостающие цвета и токены при `from_dict` мягко дополняются из дефолтного скина, а `type_scale` из JSON-списков `[10, "medium"]` нормализуется в кортежи.

Пример файла `my_sage_theme.json` (фрагмент — остальные роли унаследуются):

```json
{
  "name": "my_sage_theme",
  "version": "1.0.0",
  "light": {
    "primary": "#47654F",
    "on_primary": "#FFFFFF",
    "primary_container": "#D5E8DA",
    "on_primary_container": "#102B19",
    "selection_bg": "#D5E8DA",
    "selection_fg": "#102B19"
  },
  "type_scale": {
    "body_medium": [10, "regular"],
    "label_large": [10, "medium"],
    "mono": [9, "regular"]
  }
}
```

```python
from m3skin.tokens import load_skin

skin = load_skin("my_sage_theme.json")     # из JSON-файла
same = load_skin(skin.to_dict())           # round-trip dict -> SkinTokens
palette = skin.colors("dark")              # "light" или "dark"; неизвестный -> light
```

Готовый пример полного скина с шалфейно-зелёным акцентом уже лежит рядом: `m3skin/skins/quiet_m3_sage.json` (его `primary` и выделение тоже проверены: контрасты `on_primary/primary` = 6.48 и 7.74, `selection_fg/selection_bg` = 11.86 и 7.49).

При смене темы в работающем окне не забудьте обновить иконку окна: `set_window_icon_mode(root, mode)` и перекрасить кэшированные иконки через `provider.image(name, size=..., color=new_color)`.

## 9. Лицензии и воспроизводимая пересборка

- **Roboto**: SIL Open Font License 1.1 (в репозитории `google/fonts` для `ofl/roboto` лежит именно `OFL.txt`). Лицензия сохранена в `m3skin/assets/fonts/OFL.txt`. При распространении сабсетов сохраняйте этот файл рядом.
- **Material Symbols Rounded**: исходники в `google/material-design-icons` распространяются под **Apache License 2.0**. Текст лицензии сохранён в `m3skin/assets/fonts/MaterialSymbols-LICENSE.txt`.
- Полные несабсетнутые исходники шрифтов (Roboto VF ~0.5 МБ, Material Symbols VF ~15 МБ) **не хранятся** в пакете: скрипт кэширует их только во временной папке ОС (`%TEMP%/m3skin_build_cache`).

Обновление ассетов и полная проверка:

```bash
python tools/build_m3_assets.py            # скачать (или взять из temp-кэша), инстансить, сабсетить, собрать лого/ICO/lockup
python tools/build_m3_assets.py --refresh  # принудительно перекачать с GitHub
python tools/verify_m3_assets.py           # контракт токенов, WCAG, cmap TTF, непустые маски, реальная регистрация в Tk, ICO
```

`verify_m3_assets.py` перезаписывает контрольные PNG (`icon_sheet_light.png`, `icon_sheet_dark.png`, `brand_preview.png`) и `verification_report.json`. Окно Tk создаётся скрытым и гарантированно закрывается в `finally` — процесс не зависает.

---

## Перенос пакета `m3skin` в другие проекты

Пакет специально не зависит от `core.py`, `catalog.py` или `app.py` FileHunter —
для подключения в новый проект достаточно скопировать целиком папку `m3skin/`
вместе с подпапками `assets/`, `data/` и `skins/` и установить Pillow
(`pip install "Pillow>=10.0"`).

### Быстрый старт в новом Tkinter-приложении

```python
import tkinter as tk
from tkinter import ttk
import m3skin

root = tk.Tk()
root.title("Новый проект")

# 1. Приватная регистрация шрифтов Roboto (до создания текстовых виджетов)
m3skin.ensure_fonts()

# 2. Загрузка скина (с учётом пользовательских JSON из папки приложения)
USER_SKINS_DIR = r"%APPDATA%\MyApp\skins"  # подставьте реальный путь
tokens = m3skin.load_skin_by_id("quiet_m3", user_dir=USER_SKINS_DIR)
theme = m3skin.apply_theme(root, tokens, mode="light")

# 3. Иконка окна и скруглённые компоненты
m3skin.apply_window_icon(root, mode="light")

card = m3skin.M3Card(root, title="Основная карточка", icon="folder",
                     subtitle="Токены, радиусы и шрифты приходят из скина")
card.pack(fill="x", padx=16, pady=16)

m3skin.M3Button(card.body, text="Основное действие", variant="filled",
                icon="search").pack(side="left")
m3skin.M3Button(card.body, text="Вторичное", variant="tonal").pack(
    side="left", padx=8)
ttk.Entry(card.body).pack(side="left", fill="x", expand=True, padx=8)

# 4. Приводим фоны обычных ttk.Frame / Label / Checkbutton внутри карточек
#    к цвету поверхности карточки (делать один раз после построения UI):
m3skin.polish_children(root)

root.mainloop()
```

### Правила при переключении темы и скина

1. Смена режима: `theme.set_mode("dark" if theme.mode == "light" else "light")`.
   Стили ttk, фон окна, индикаторы чекбоксов/радиокнопок, кастомные карточки и
   кнопки перерисовываются автоматически.
2. Смена скина целиком: загрузите новый `SkinTokens`, присвойте
   `theme.tokens = new_tokens` и вызовите `theme.set_mode(theme.mode)` — метод
   заново применит `apply()` и оповестит все виджеты.
3. **Что нужно перекрасить вручную при смене режима/скина** (стандартное
   поведение Tk, не недостаток библиотеки):
   - теги строк `Treeview.tag_configure(...)` — передавайте **оба** параметра,
     и `background`, и `foreground`, чтобы старый цвет не оставался в памяти Tcl;
   - классические `tk.Menu` и `tk.Text` — через `theme.style_menu(menu)` и
     `theme.style_text(text_widget)` (или `polish_children` для дерева);
   - любые классические `tk.Label` / `tk.Frame`, созданные вручную с явным
     `bg=...` (если есть — храните ссылки и обновляйте из `theme.c(...)`);
   - логотип `brand.logo_image(size, mode)` — пересоздайте с новым `mode`.
4. Не используйте `style.map` для `Treeview` с веткой состояния `("", ...)` —
   она перекроет пользовательские `tag_configure`. В `m3skin` в `style.map`
   оставлена только ветка `("selected", ...)`.

### Пользовательские скины и `skin_manager`

- `m3skin.list_skins(user_dir)` — список `SkinInfo(id, title, path)` встроенных
  и пользовательских скинов. Пользовательский файл с тем же `"name"` перекрывает
  встроенный без редактирования исходников.
- `m3skin.load_skin_by_id(skin_id, user_dir)` — загружает `SkinTokens`, неизвестный
  `skin_id` безопасно заменяется дефолтным `quiet_m3`.
- `m3skin.write_skin_template(path)` — сохраняет полный редактируемый JSON шаблон
  (43 цветовые роли × 2 темы + типографика + отступы + радиусы).

### Сборка PyInstaller

См. рабочий `FileHunter.spec` в корне этого репозитория. Главное:
`datas=[('m3skin/assets', 'm3skin/assets'), ('m3skin/skins', 'm3skin/skins')]`,
`icon='m3skin/assets/app.ico'` и `hiddenimports` для модулей `m3skin` и
`PIL.ImageTk`. Все модули пакета уже разрешают пути через `sys._MEIPASS`, поэтому
приложение остаётся однофайловым (`onefile`).
