# 🎧 TUI Music (EN)

**English** · [Русский](#русский)

<h1 align="center">
  <a href="https://github.com/catsawgod/tui-player/releases/latest">
    Download TUI Music
  </a>
</h1>

<p align="center">
  <b>A cute music player that lives right in your terminal.</b><br>
  Standalone · <code>.deb</code> · <code>.rpm</code> · AUR
</p>

A simple music player for your terminal: HD album art, on-screen controls and customizable keybinds, auto synced lyrics.

<p align="center">
  <img src="docs/screenshots/wide-lyrics.png" alt="TUI Music wide layout with album art and synced lyrics" width="820">
</p>

## Main features

- 🎵 **Simplicity** Point it at a folder or a file and enjoy.
  Playback, pause, seeking and next/previous all work with the mouse or keyboard.
- 🖼️ **HD Album art** Cover images stored inside MP3, FLAC, M4A, OGG and
  Opus files are found and shown automatically right in the terminal.
- 🎤 **Synced lyrics on their own** The player searches for timed lyrics
  automatically, highlights the current line and smoothly fades the rest.
  Already have a `.lrc` file next to your track? It uses that first.
- 🪟 **Wide and compact layouts**
  - **Wide:** cover and metadata on the left, lyrics or visualizer on the right.
  - **Compact:** cover (or lyrics) centered, perfect for small windows.
  - Just resize the terminal — the player switches automatically. Press `1`
    in compact mode to flip between the cover screen and the lyrics screen.
- 📊 **Built-in visualizer** In the wide layout, press `1` to switch the right
  side between synced lyrics and the `cava` visualizer. If no lyrics are found,
  the visualizer appears there by itself.
- ✨ **Glowing frame** Press `2` to turn on a decorative frame around
  the window that pulses with the music. **It is off by default and can be
  turned off at any time** — press `2` again to hide it.
  *(The screenshots on this page show the frame enabled.)*
- 🎨 **Your colors** Change the accent and background colors right in the
  settings menu. The interface automatically adapts to light and dark
  backgrounds, and you can toggle a hint footer if ur *that* person.
- ⌨️ **Hotkeys how you want them** Every hotkey can be remapped in a simple config file,
  and there's a cute lil settings menu (press `s` or click the `⚙` button on top of the window).

## 🚀 Installation

Open the **[latest release](https://github.com/catsawgod/tui-player/releases/latest)**
and pick the package for your system. **Everything needed to run the player is
already bundled.**

<details>
<summary>Debian-based (pick this if unsure)</summary>

  Download the `.deb` file, then install it
  
</details>

<details>
<summary>Fedora/RHEL/OpenSUSE</summary>

  Download the `.rpm` file, then install it
  
</details>

<details>
<summary>Arch Linux (AUR)</summary>

```bash
yay -S tui-player-bin
```
</details>

<details>
<summary>Any Distro - standalone</summary>

Download the `tar.gz`, unpack it and run the installer:

```bash
tar -xzf tui-player-*-linux-x86_64.tar.gz
cd tui-player-*-linux-x86_64
./install.sh
```

Run `./install.sh` as your normal user (not with `sudo`). It installs the
player for your user, creates the `player` and `tui-player` commands, adds a
desktop entry, and offers to install any missing system pieces for you.
Use `./install.sh --no-deps` to skip system packages or
`./install.sh --set-default` to make TUI Music your default audio player.
</details>
  
### Start listening from ur file manager OR terminal

```bash
player ~/Music             # play a whole folder
player ~/Music/song.flac   # play one song and its folder as a playlist
player                     # opens your usual music folder
```

After installation, the **TUI Music** icon appears in your applications
menu: opening a song from your file manager launches the player in a normal
terminal window. No specific terminal emulator is required.

## 🎮 Controls

| What you want | How to do it |
|---|---|
| Pause / resume | `Space` or click `⏸` / `▶` |
| Skip back / forward 5 s | `←` / `→` |
| Skip back / forward 30 s | `Shift+←` / `Shift+→` |
| Jump anywhere in the song | **Click the progress bar** |
| Next track | `n` or click `⏭` |
| Previous track / restart | `p` or click `⏮` |
| Lyrics / visualizer | `1` |
| Toggle the decorative frame | `2` |
| Search for lyrics again | `L` |
| Settings | `s` or click `⚙` |
| Quit | `q` |

At the end of a track the player stops instead of jumping to the next song;
press `▶` to replay it from the beginning.

## 📸 Gallery

<p align="center">
  <img src="docs/screenshots/wide-visualizer.png" alt="Wide layout with the music visualizer" width="820">
</p>

<p align="center"><i>Wide layout with the music visualizer instead of lyrics (frame is optional).</i></p>

| Compact cover screen | Compact lyrics screen |
|---|---|
| <img src="docs/screenshots/compact-cover.png" alt="Compact layout with album art" width="360"> | <img src="docs/screenshots/compact-lyrics.png" alt="Compact layout with synced lyrics" width="360"> |

## Good to know ig

- 🐧 **Linux x86_64** is supported. Ready-made builds work on Ubuntu 22.04+,
  Debian 12+, Fedora, Arch Linux and other modern distributions.
- 📦 **Only three small system programs are needed:** `mpv` (playback),
  `cava` (visualizer) and `xdg-utils` (desktop integration). Package managers
  install them automatically; `install.sh` can install them too.
- 🌐 **Lyrics search needs internet** to reach [LRCLIB](https://lrclib.net).
  Offline, local `.lrc` files and already cached lyrics still work. You can
  disable lyrics and network access completely with `TUI_PLAYER_NO_LYRICS=1`.
- ⚙️ **Your settings** live in `~/.config/tui-player/`. The settings menu is the
  easiest way to change colors, the footer and hotkeys.
- 🖥️ **Any modern true-color terminal** works. In terminals with advanced image
  support the cover looks extra sharp; in others it's drawn with colored
  half-blocks. I personally use Kitty.

<details>
<summary>🎨 <b>Setting files, hotkey remapping and control details</b></summary>

Settings are stored in `~/.config/tui-player/` (respecting `XDG_CONFIG_HOME`).

`config.toml`:

```toml
[theme]
accent = "#b4dd1e"
background = "#000000"

[ui]
footer = false
```

`keys.toml` — every action can be remapped:

```toml
[keys]
toggle_pause = "space"
seek_back = "left"
seek_forward = "right"
seek_back_long = "shift+left"
seek_forward_long = "shift+right"
next_track = "n"
prev_track = "p"
toggle_lyrics = "1"
toggle_frame = "2"
refresh_lyrics = "L"
open_settings = "s"
quit = "q"
```

Press **Apply** in the settings menu after editing. The **Open keys.toml**
button creates the file if needed and opens it in your default editor.
Invalid or unknown values are ignored safely.

Lyrics are looked up in this order: `<track-name>.lrc` next to the audio file,
then the local cache in `~/.cache/tui-player/lyrics/`, then LRCLIB using the
track's tags. Only timed (LRC) lyrics are displayed. `L` clears the cache for
the current track and searches again.

The optional frame (key `2`) uses the `cava` visualizer and takes one cell
around the window, so the internal layout gets slightly smaller when it is on.
With the frame off, `cava` only runs in the wide layout when the visualizer
panel is visible.

</details>

## 🔧 For the curious (under the hood stuff)

<details>
<summary>🧱 <b>Architecture, formats and dependencies</b></summary>

- **Interface:** Python 3.12, [Textual](https://github.com/Textualize/textual),
  Rich, `textual-image`.
- **Playback:** system `mpv` controlled via its JSON IPC socket.
- **Visualizer:** system `cava` streamed as raw ASCII levels and rendered with
  a background-to-accent gradient; thick packed bars in the wide panel.
- **Album art extraction:** `mutagen` reads ID3 `APIC` frames (front cover
  preferred), FLAC pictures, MP4/M4A `covr` and Vorbis/Opus
  `METADATA_BLOCK_PICTURE`. Images are validated/converted to cached PNGs with
  Pillow in `~/.cache/tui-player/`.
- **Album art rendering:** `textual-image` draws real pixels in terminals with
  TGP or Sixel support (`kitty`, WezTerm, foot, Ghostty, …). Otherwise a built-in
  Pillow ANSI half-block (`▀`) true-color renderer is used. `ffmpeg` is an
  optional fallback for exotic embedded covers; `viu`/`chafa` are optional
  fallbacks if the built-in renderer is unavailable. None of them are required
  and none are bundled.
- **Lyrics:** LRCLIB API over `urllib`, with local `.lrc` and on-disk cache.
  Background lookup with debounce; stale responses are discarded.
- **Desktop integration:** packages install `tui-player.desktop` with
  `Exec=player %F`, `Terminal=true`, `Icon=audio-x-generic` and common audio
  MIME types. `xdg-open` is used for opening `keys.toml`.
- **Config:** `config.toml` and `keys.toml` under XDG config; atomic saves;
  invalid values fall back to defaults and are reported safely.

</details>

<details>
<summary>📦 <b>Release build, packaging and CI</b></summary>

The release payload is a PyInstaller `onedir` build of a **bundled Python
3.12** runtime, produced on Ubuntu 22.04 (glibc 2.35 baseline). The same
payload is reused for every Linux x86_64 package:

- `tui-player-<version>-linux-x86_64.tar.gz` — standalone archive with
  `install.sh`;
- `tui-player_<version>-1_amd64.deb` — built with `nfpm`;
- `tui-player-<version>-1.x86_64.rpm` — built with `nfpm`;
- `tui-player-<version>-1.src.rpm` — for Fedora COPR or `rpmbuild --rebuild`;
- `SHA256SUMS` — checksums for all artifacts;
- `aur/PKGBUILD` and `aur/.SRCINFO` — generated `tui-player-bin` package for
  the AUR.

Runtime package dependencies are exactly `mpv`, `cava` and `xdg-utils`.
Licenses for Python, PyInstaller and bundled Python packages are collected
into `licenses/` by `scripts/collect_licenses.py`.

Local build (requires `uv`, `nfpm` 2.49.2 and preferably `rpmbuild`):

```bash
GITHUB_REPOSITORY=catsawgod/tui-player ./scripts/build_artifacts.sh
```

Everything is reproducible in containers:

```bash
podman build -t tui-player-build -f containers/Containerfile.build .
podman run --rm -v "$PWD:/src:z" -w /src \
  -e GITHUB_REPOSITORY=catsawgod/tui-player \
  tui-player-build ./scripts/build_artifacts.sh
```

- `containers/Containerfile.build` — Ubuntu 22.04 build/test and packaging;
- `containers/Containerfile.fedora` — RPM and SRPM validation;
- `containers/Containerfile.arch` — AUR PKGBUILD validation.

GitHub Actions:

- `.github/workflows/ci.yml` runs tests on Python 3.12, 3.13 and 3.14,
  builds the artifacts and validates `.deb`, `.rpm`, SRPM, the frozen binary
  and the standalone installer;
- `.github/workflows/release.yml` runs on `v*` tags, checks that the tag
  matches the version in `pyproject.toml`, and publishes the release assets.

Build from source:

```bash
uv sync --locked --group dev
uv run --locked --group dev pytest -q   # 130 tests, FakePlayer used
uv run --locked --group dev player ~/Music
```

Release notes for maintainers: copy `dist/aur/PKGBUILD` and
`dist/aur/.SRCINFO` to the AUR `tui-player-bin` repository, and optionally
upload the SRPM to Fedora COPR.

</details>

## 📄 License

TUI Music is free software licensed under **GPL-3.0-or-later**. See
[`LICENSE`](LICENSE) for the full text and
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for bundled third-party
components.

## AI Notice

AI assistance was used to write this project's code. The author could not
write the code independently and could not find a similar program.

---

<a id="русский"></a>

# 🎧 TUI Music — по-русски

<h1 align="center">
  <a href="https://github.com/catsawgod/tui-player/releases/latest">
    ⬇️ Скачать TUI Music для Linux ⬇️
  </a>
</h1>

<p align="center">
  <b>Бесплатный музыкальный плеер с открытым кодом, который живёт прямо в терминале.</b><br>
  Готовый архив · <code>.deb</code> · <code>.rpm</code> · AUR · GPL-3.0
</p>

Маленький красивый плеер для терминала: обложка альбома, крупное название
трека, полоса прогресса, синхронизированная лирика и необязательный
визуализатор — и ничего лишнего. Без браузера, аккаунтов и рекламы.

<p align="center">
  <img src="docs/screenshots/wide-lyrics.png" alt="Широкая раскладка TUI Music с обложкой и синхронизированной лирикой" width="820">
</p>

## ✨ Чем он хорош

- 🎵 **Просто играет твою музыку.** Укажи папку или файл — и слушай.
  Воспроизведение, пауза, перемотка и переключение треков работают и мышкой,
  и с клавиатуры.
- 🖼️ **Обложки находятся сами.** Картинки, встроенные в MP3, FLAC, M4A, OGG и
  Opus, подхватываются автоматически.
- 🎤 **Лирика подтягивается сама.** Плеер сам ищет синхронизированный текст,
  подсвечивает текущую строку и плавно приглушает остальные. Если рядом с
  треком уже лежит `.lrc`, он возьмёт его в первую очередь.
- 🪟 **Широкая и компактная раскладки.**
  - **Широкая:** обложка и информация слева, лирика или визуализатор справа.
  - **Компактная:** обложка (или лирика) по центру — идеально для маленького окна.
  - Просто измени размер терминала — плеер перестроится сам. В компактном
    режиме клавиша `1` переключает экран обложки и экран лирики.
- 📊 **Визуализатор музыки.** В широкой раскладке клавиша `1` переключает
  правую сторону между синхронизированной лирикой и визуализатором `cava`.
  Если лирики нет, визуализатор появляется там сам.
- ✨ **Необязательная светящаяся рамка.** Клавиша `2` включает декоративную
  рамку вокруг окна, которая пульсирует в такт музыке. **По умолчанию она
  выключена, и её всегда можно убрать** — нажми `2` ещё раз.
  *(На скриншотах в этом README рамка включена.)*
- 🎨 **Твои цвета.** Оттенок акцента и фон меняются прямо в меню настроек.
  Интерфейс сам адаптируется к светлому и тёмному фону, а подсказки внизу
  можно включить или выключить.
- ⌨️ **Всё настраивается.** Любую горячую клавишу можно переназначить в
  простом файле настроек, а меню настроек открывается клавишей `s` или
  кнопкой `⚙`.

## 🚀 Установка

Открой **[последний релиз](https://github.com/catsawgod/tui-player/releases/latest)**
и выбери пакет для своей системы. Всё необходимое для запуска уже встроено —
**Python, ffmpeg и другие инструменты ставить не нужно.**

### Debian / Ubuntu / Mint

Скачай файл `.deb` и выполни:

```bash
sudo apt install ./tui-player_*_amd64.deb
```

### Fedora и RPM-совместимые системы

Скачай файл `.rpm` и выполни:

```bash
sudo dnf install ./tui-player-*.x86_64.rpm
```

### Arch Linux (AUR)

```bash
yay -S tui-player-bin
# или
paru -S tui-player-bin
```

### Любой Linux — универсальный архив

Скачай `tar.gz`, распакуй и запусти установщик:

```bash
tar -xzf tui-player-*-linux-x86_64.tar.gz
cd tui-player-*-linux-x86_64
./install.sh
```

Запускай `./install.sh` от обычного пользователя (не через `sudo`). Он
установит плеер для твоего пользователя, создаст команды `player` и
`tui-player`, добавит ярлык в меню приложений и при необходимости предложит
доустановить недостающие системные компоненты. Флаг `--no-deps` пропускает
установку системных пакетов, а `--set-default` делает TUI Music обработчиком
аудиофайлов по умолчанию.

### Как начать слушать

```bash
player ~/Музыка             # вся папка
player ~/Музыка/трек.flac   # один трек, а его папка — как плейлист
player                      # твоя обычная папка с музыкой
```

После установки в меню приложений появляется значок **TUI Music**: если
открыть песню из файлового менеджера, плеер запустится в обычном окне
терминала. Никакой конкретный эмулятор терминала не нужен.

## 🎮 Управление

| Что нужно | Как сделать |
|---|---|
| Пауза / продолжить | `Space` или клик по `⏸` / `▶` |
| Назад / вперёд на 5 с | `←` / `→` |
| Назад / вперёд на 30 с | `Shift+←` / `Shift+→` |
| Перемотать в любое место | **Клик по полосе прогресса** |
| Следующий трек | `n` или клик по `⏭` |
| Предыдущий трек / в начало | `p` или клик по `⏮` |
| Лирика / визуализатор | `1` |
| Вкл/выкл декоративную рамку | `2` |
| Искать лирику заново | `L` |
| Настройки | `s` или клик по `⚙` |
| Выход | `q` |

В конце трека плеер останавливается, а не переключается на следующий сам;
нажми `▶`, чтобы запустить текущий трек с начала.

## 📸 Скриншоты

<p align="center">
  <img src="docs/screenshots/wide-visualizer.png" alt="Широкая раскладка с визуализатором музыки" width="820">
</p>

<p align="center"><i>Широкая раскладка с визуализатором вместо лирики (рамка необязательна).</i></p>

| Компактный экран с обложкой | Компактный экран с лирикой |
|---|---|
| <img src="docs/screenshots/compact-cover.png" alt="Компактная раскладка с обложкой" width="360"> | <img src="docs/screenshots/compact-lyrics.png" alt="Компактная раскладка с лирикой" width="360"> |

## 🧩 Полезно знать

- 🐧 **Поддерживается Linux x86_64.** Готовые сборки работают в Ubuntu 22.04+,
  Debian 12+, Fedora, Arch Linux и других современных дистрибутивах.
- 📦 **Нужны всего три небольшие системные программы:** `mpv` (воспроизведение),
  `cava` (визуализатор) и `xdg-utils` (интеграция с рабочим столом). Пакетные
  менеджеры ставят их автоматически; `install.sh` тоже умеет их доустановить.
- 🌐 **Для поиска лирики нужен интернет** — запросы идут в
  [LRCLIB](https://lrclib.net). Без интернета работают локальные `.lrc` и уже
  сохранённые в кэше тексты. Полностью отключить лирику и сеть можно
  переменной `TUI_PLAYER_NO_LYRICS=1`.
- ⚙️ **Настройки** лежат в `~/.config/tui-player/`. Проще всего менять цвета,
  нижние подсказки и горячие клавиши через меню настроек.
- 🖥️ **Подойдёт любой современный терминал с truecolor.** В терминалах с
  поддержкой графики обложка выглядит особенно чётко, в остальных рисуется
  цветными полублоками.

<details>
<summary>🎨 <b>Файлы настроек, переназначение клавиш и подробности управления</b></summary>

Настройки хранятся в `~/.config/tui-player/` (с учётом `XDG_CONFIG_HOME`).

`config.toml`:

```toml
[theme]
accent = "#b4dd1e"
background = "#000000"

[ui]
footer = false
```

`keys.toml` — любую клавишу можно переназначить:

```toml
[keys]
toggle_pause = "space"
seek_back = "left"
seek_forward = "right"
seek_back_long = "shift+left"
seek_forward_long = "shift+right"
next_track = "n"
prev_track = "p"
toggle_lyrics = "1"
toggle_frame = "2"
refresh_lyrics = "L"
open_settings = "s"
quit = "q"
```

После правки нажми **Apply** в меню настроек. Кнопка **Open keys.toml**
создаст файл, если его ещё нет, и откроет его в редакторе по умолчанию.
Неизвестные и некорректные значения безопасно игнорируются.

Лирика ищется по порядку: `<имя-трека>.lrc` рядом с аудиофайлом, затем
локальный кэш `~/.cache/tui-player/lyrics/`, затем LRCLIB по тегам трека.
Показывается только синхронизированный текст (LRC). Клавиша `L` очищает кэш
для текущего трека и ищет заново.

Необязательная рамка (клавиша `2`) использует визуализатор `cava` и занимает
одну клетку по периметру окна, поэтому внутренняя область немного
уменьшается. Когда рамка выключена, `cava` работает только в широкой
раскладке и только если видна панель визуализатора.

</details>

## 🔧 Для знатоков

<details>
<summary>🧱 <b>Архитектура, форматы и зависимости</b></summary>

- **Интерфейс:** Python 3.12, [Textual](https://github.com/Textualize/textual),
  Rich, `textual-image`.
- **Воспроизведение:** системный `mpv`, управление через JSON IPC-сокет.
- **Визуализатор:** системный `cava`, сырые ASCII-уровни, градиент от фона к
  акценту; в широкой панели — толстые плотно упакованные столбики.
- **Извлечение обложек:** `mutagen` читает кадры ID3 `APIC` (с приоритетом
  лицевой обложки), FLAC pictures, MP4/M4A `covr` и Vorbis/Opus
  `METADATA_BLOCK_PICTURE`. Картинки проверяются и сохраняются в PNG-кэш
  через Pillow в `~/.cache/tui-player/`.
- **Отрисовка обложек:** `textual-image` рисует настоящие пиксели в терминалах
  с TGP или Sixel (`kitty`, WezTerm, foot, Ghostty и др.). В остальных
  случаях используется собственный ANSI-рендер полублоками `▀` на Pillow с
  truecolor. `ffmpeg` — необязательный fallback для экзотических встроенных
  обложек; `viu`/`chafa` — необязательные запасные варианты, если встроенный
  рендер недоступен. Ни одна из этих программ не требуется и в поставку не
  входит.
- **Лирика:** API LRCLIB через `urllib`, локальные `.lrc` и дисковый кэш.
  Поиск идёт в фоне с задержкой; устаревшие ответы отбрасываются.
- **Интеграция с рабочим столом:** пакеты ставят `tui-player.desktop` с
  `Exec=player %F`, `Terminal=true`, `Icon=audio-x-generic` и основными
  аудио-MIME-типами. Для открытия `keys.toml` используется `xdg-open`.
- **Конфигурация:** `config.toml` и `keys.toml` в XDG-каталоге; атомарное
  сохранение; некорректные значения откатываются к умолчаниям безопасно.

</details>

<details>
<summary>📦 <b>Сборка релиза, упаковка и CI</b></summary>

Релизный payload — это PyInstaller `onedir`-сборка со **встроенным Python
3.12**, собранная в Ubuntu 22.04 (базовая glibc 2.35). Один и тот же payload
переиспользуется во всех Linux x86_64-пакетах:

- `tui-player-<version>-linux-x86_64.tar.gz` — универсальный архив с
  `install.sh`;
- `tui-player_<version>-1_amd64.deb` — собирается через `nfpm`;
- `tui-player-<version>-1.x86_64.rpm` — собирается через `nfpm`;
- `tui-player-<version>-1.src.rpm` — для Fedora COPR или
  `rpmbuild --rebuild`;
- `SHA256SUMS` — контрольные суммы всех артефактов;
- `aur/PKGBUILD` и `aur/.SRCINFO` — готовый пакет `tui-player-bin` для AUR.

Зависимости пакетов — ровно `mpv`, `cava` и `xdg-utils`. Лицензии Python,
PyInstaller и встроенных Python-библиотек собираются в `licenses/` скриптом
`scripts/collect_licenses.py`.

Локальная сборка (нужны `uv`, `nfpm` 2.49.2 и желательно `rpmbuild`):

```bash
GITHUB_REPOSITORY=catsawgod/tui-player ./scripts/build_artifacts.sh
```

Всё воспроизводится в контейнерах:

```bash
podman build -t tui-player-build -f containers/Containerfile.build .
podman run --rm -v "$PWD:/src:z" -w /src \
  -e GITHUB_REPOSITORY=catsawgod/tui-player \
  tui-player-build ./scripts/build_artifacts.sh
```

- `containers/Containerfile.build` — сборка/тесты и упаковка в Ubuntu 22.04;
- `containers/Containerfile.fedora` — проверка RPM и SRPM;
- `containers/Containerfile.arch` — проверка AUR PKGBUILD.

GitHub Actions:

- `.github/workflows/ci.yml` запускает тесты на Python 3.12, 3.13 и 3.14,
  собирает артефакты и проверяет `.deb`, `.rpm`, SRPM, frozen-бинарник и
  standalone-установщик;
- `.github/workflows/release.yml` запускается по тегам `v*`, проверяет
  совпадение тега с версией в `pyproject.toml` и публикует релизные файлы.

Сборка из исходников:

```bash
uv sync --locked --group dev
uv run --locked --group dev pytest -q   # 130 тестов, используется FakePlayer
uv run --locked --group dev player ~/Музыка
```

Заметка мейнтейнеру: скопируй `dist/aur/PKGBUILD` и `dist/aur/.SRCINFO` в
AUR-репозиторий `tui-player-bin`, а SRPM при желании загрузи в Fedora COPR.

</details>

## 📄 Лицензия

TUI Music — свободное ПО под лицензией **GPL-3.0-or-later**. Полный текст —
в [`LICENSE`](LICENSE), сведения о сторонних компонентах — в
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Примечание об ИИ

Для написания кода проекта использовался ИИ: автор сам не умеет писать код
и не смог найти похожую программу.
