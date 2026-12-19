# TUI Music: сторонние компоненты

TUI Music распространяется под лицензией **GNU General Public License v3.0
или любой более поздней версии** (`GPL-3.0-or-later`). Полный текст лицензии
находится в файле `LICENSE`.

Standalone-сборка включает Python и следующие библиотеки. Тексты их лицензий
копируются в каталог `licenses/` рядом с этим файлом при сборке релиза.

## Встроенные компоненты

| Компонент | Лицензия | Ссылка |
|---|---|---|
| Python 3.12 | PSF-2.0 | https://docs.python.org/3/license.html |
| Textual | MIT | https://github.com/Textualize/textual |
| textual-image | LGPL-3.0-or-later | https://github.com/lnqs/textual-image |
| Pillow | MIT-CMU (HPND) | https://python-pillow.org |
| mutagen | GPL-2.0-or-later | https://mutagen.readthedocs.io |
| Rich | MIT | https://github.com/Textualize/rich |
| Pygments | BSD-2-Clause | https://pygments.org |
| platformdirs | MIT | https://github.com/tox-dev/platformdirs |
| markdown-it-py | MIT | https://github.com/executablebooks/markdown-it-py |
| mdit-py-plugins | MIT | https://github.com/executablebooks/mdit-py-plugins |
| linkify-it-py | MIT | https://github.com/tsutsu3/linkify-it-py |
| mdurl | MIT | https://github.com/executablebooks/mdurl |
| typing-extensions | PSF-2.0 | https://github.com/python/typing_extensions |
| PyInstaller bootloader | GPL-2.0-or-later with bootloader exception | https://pyinstaller.org |
| packaging | Apache-2.0 OR BSD-2-Clause | https://github.com/pypa/packaging |
| altgraph | MIT | https://github.com/ronaldoussoren/altgraph |
| setuptools | MIT | https://github.com/pypa/setuptools |
| pyinstaller-hooks-contrib | Apache-2.0 | https://github.com/pyinstaller/pyinstaller-hooks-contrib |

mutagen распространяется под GPL-2.0-or-later и используется в составе
проекта, лицензированного под GPL-3.0-or-later; это совместимо, поскольку
GPL-2.0-or-later допускает переход на GPL-3.0-or-later. textual-image
распространяется под LGPL-3.0-or-later и используется как отдельная
библиотека.

## Внешние программы (не входят в поставку)

Для работы используются установленные в системе программы, которые
распространяются отдельно:

- **mpv** — воспроизведение аудио;
- **cava** — визуализатор и рамка;
- **xdg-utils** — открытие `keys.toml` и интеграция с рабочим столом.

Необязательные fallback-программы `ffmpeg`, `viu` и `chafa` не входят в
поставку и не требуются для работы функций плеера.
