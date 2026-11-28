# AGENTS.md

Правила для агентов, работающих с этим проектом.

## Что это

Минималистичный TUI-аудиоплеер: обложка, исполнитель, название, play/pause,
перемотка. Без плейлиста, эквалайзера и настроек. Запускается в том числе
из файлового менеджера как обработчик аудио по умолчанию.

## Стек

- Python 3.14, Textual 8.x — UI
- mpv — воспроизведение через JSON IPC (unix-сокет), `src/tui_player/mpv.py`
- mutagen — теги, `src/tui_player/library.py`
- ffmpeg — извлечение встроенной обложки, viu — рендер ANSI-полублоками
  (chafa — только фолбэк), `src/tui_player/artwork.py`
- pyfiglet — крупный ASCII-арт заголовка, `src/tui_player/bigtext.py`
- тема `bratty` (чёрный фон, лаймовый акцент) — `src/tui_player/themes.py`

## Команды

```bash
uv run player ~/Музыка        # запуск
uv run pytest -q              # тесты
bash scripts/install.sh       # установить команду player и .desktop
```

## Структура

- `src/tui_player/__main__.py` — разбор argv (файлы, папка, `file://`, пусто)
- `src/tui_player/app.py` — Textual App, виджеты, биндинги, клики, адаптив
- `src/tui_player/bigtext.py` — крупный заголовок (pyfiglet) и артист
- `src/tui_player/themes.py` — тема `bratty`
- `src/tui_player/mpv.py` — async JSON-IPC клиент
- `src/tui_player/library.py` — `Track`, `scan`, `load_track`
- `src/tui_player/artwork.py` — `extract_cover`, `render_ansi`

## Соглашения и подводные камни

- **Не называй методы `_shutdown`/`_start` и подобные** — можно случайно
  перекрыть внутренние методы Textual `App`. Именно `_shutdown` однажды
  сломал выход из приложения. Используй предметные имена (`_stop_player`).
- Чтение свойств mpv — через `try_get_property`, потому что `time-pos`
  недоступен, когда ничего не играет, и `get_property` бросает `MpvError`.
- Внешние процессы (ffmpeg, viu) вызываются синхронно в `artwork.py`;
  это ок для обложек, но не добавляй туда долгих операций в рендере.
- TUI-тесты — через `async with App.run_test(size=(w, h)) as pilot` и
  `FakePlayer` из `tests/test_app_smoke.py`. Не поднимай настоящий mpv.
- Клавиши: `space`, `←/→`, `shift+←/→`, `n/p`, `q`. Мышь: клик по полосе
  прогресса = перемотка в место, клик по глифам `⏮ ⏯ ⏭` = управление.
- Раскладка адаптивная: при `width >= 100` и `height >= 30` контейнеру
  `#main` добавляется класс `stacked` (обложка сверху по центру).
- pyfiglet рендерится с `width=10000`, чтобы не было переноса: длинные
  заголовки должны обрезаться, а не превращаться в простыню.

## Стиль

- Русские комментарии и docstrings, английские UI-подписи.
- Никаких лишних зависимостей: всё, что можно, — стандартная библиотека.
- Каждая новая фича — с тестом, если она не чисто визуальная.
