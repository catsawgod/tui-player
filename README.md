# TUI Music

Минималистичный аудиоплеер для терминала: обложка, название трека, исполнитель,
play/pause и перемотка. Больше ничего.

```
┌────────────────────────────────────────────────────┐
│        ▄▀▀▄▄▀▀▄        Poison                       │
│        █ ██ █ █        Klaus Veen                   │
│        ▀▄▄▀▀▄▄▀        Lekker Setje Beats           │
│                                                     │
│   01:12 ━━━━━━━━━━━━●───────────────  03:12         │
│   ⏮   ⏯   ⏭        space · ←/→ · n/p · q           │
└────────────────────────────────────────────────────┘
```

## Запуск

```bash
uv run player ~/Музыка                  # папка (рекурсивно)
uv run player ~/Загрузки/трек.mp3       # один файл
uv run player a.mp3 b.mp3               # несколько файлов
uv run player                           # папка по умолчанию
```

Без аргументов берётся первая существующая папка из `~/Музыка`, `~/Music`,
`~/Загрузки`, `~/Downloads`.

## Управление

| Клавиша | Действие |
|---|---|
| `space` | пауза / продолжить |
| `←` / `→` | перемотка ∓5 с |
| `shift+←` / `shift+→` | перемотка ∓30 с |
| `n` / `p` | следующий / предыдущий трек |
| `q` | выход |

## Установка как плеера по умолчанию

```bash
bash scripts/install.sh
```

Скрипт:

1. ставит команду `player` через `uv tool install`;
2. кладёт `tui-player.desktop` в `~/.local/share/applications`
   (запуск в `kitty --class tui-player`);
3. назначает его обработчиком всех распространённых аудио-MIME-типов.

Проверить и при желании откатить:

```bash
xdg-mime query default audio/mpeg         # tui-player.desktop
xdg-mime default mpv-music.desktop audio/mpeg   # вернуть mpv
```

## Зависимости

- Python 3.14+, [uv](https://docs.astral.sh/uv/)
- `mpv` — воспроизведение
- `ffmpeg` — извлечение обложек из тегов
- `chafa` (или `viu`) — рендер обложки ANSI-блоками
- `kitty` — только для запуска из файлового менеджера

Arch:

```bash
sudo pacman -S mpv ffmpeg chafa kitty
```

## Разработка

```bash
uv run pytest -q
```

Тесты используют `FakePlayer`, поэтому звук и mpv для них не нужны.
