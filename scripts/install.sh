#!/usr/bin/env bash
# Устанавливает standalone-сборку TUI Music для текущего пользователя.
set -euo pipefail

usage() {
    cat <<'EOF'
Использование: ./install.sh [--no-deps] [--set-default]

  --no-deps      не пытаться установить системные зависимости (mpv, cava, xdg-utils)
  --set-default  назначить TUI Music обработчиком аудиофайлов по умолчанию
  -h, --help     показать эту справку
EOF
}

ASSUME_DEPS=1
SET_DEFAULT=0
for arg in "$@"; do
    case "$arg" in
        --no-deps) ASSUME_DEPS=0 ;;
        --set-default) SET_DEFAULT=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Неизвестный аргумент: $arg" >&2; usage >&2; exit 2 ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -x "$SCRIPT_DIR/player" || ! -d "$SCRIPT_DIR/_internal" ]]; then
    echo "Ошибка: install.sh нужно запускать из распакованного архива tui-player-*-linux-*." >&2
    echo "Для установки из исходников используйте: uv tool install ." >&2
    exit 1
fi

missing=()
command -v mpv >/dev/null 2>&1 || missing+=(mpv)
command -v cava >/dev/null 2>&1 || missing+=(cava)
command -v xdg-open >/dev/null 2>&1 || missing+=(xdg-utils)

if (( ${#missing[@]} > 0 )) && (( ASSUME_DEPS )); then
    pkg_manager=""
    install_cmd=()
    if command -v apt-get >/dev/null 2>&1; then
        pkg_manager="apt-get"
        install_cmd=(apt-get update "&&" apt-get install -y mpv cava xdg-utils)
    elif command -v dnf >/dev/null 2>&1; then
        pkg_manager="dnf"
        install_cmd=(dnf install -y mpv cava xdg-utils)
    elif command -v pacman >/dev/null 2>&1; then
        pkg_manager="pacman"
        install_cmd=(pacman -S --needed --noconfirm mpv cava xdg-utils)
    elif command -v zypper >/dev/null 2>&1; then
        pkg_manager="zypper"
        install_cmd=(zypper --non-interactive install mpv cava xdg-utils)
    fi

    if [[ -z "$pkg_manager" ]]; then
        echo "Не найдены системные зависимости: ${missing[*]}" >&2
        echo "Установите их вручную или повторите с --no-deps." >&2
        exit 1
    fi

    echo "==> Устанавливаю системные зависимости (${missing[*]}): $pkg_manager"
    if [[ "$EUID" -eq 0 ]]; then
        if [[ "$pkg_manager" == "apt-get" ]]; then
            apt-get update
            apt-get install -y mpv cava xdg-utils
        else
            "${install_cmd[@]}"
        fi
    elif command -v sudo >/dev/null 2>&1; then
        if [[ "$pkg_manager" == "apt-get" ]]; then
            sudo apt-get update
            sudo apt-get install -y mpv cava xdg-utils
        else
            sudo "${install_cmd[@]}"
        fi
    else
        echo "Нужны права root/sudo для установки: ${missing[*]}" >&2
        echo "Установите их вручную или повторите с --no-deps." >&2
        exit 1
    fi
elif (( ${#missing[@]} > 0 )); then
    echo "==> Пропускаю установку зависимостей: ${missing[*]}" >&2
fi

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
INSTALL_DIR="$DATA_HOME/tui-player"
APPS_DIR="$DATA_HOME/applications"

echo "==> Копирую плеер в $INSTALL_DIR"
rm -rf "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp -a "$SCRIPT_DIR/player" "$SCRIPT_DIR/_internal" "$INSTALL_DIR/"
cp -a "$SCRIPT_DIR/LICENSE" "$SCRIPT_DIR/THIRD_PARTY_NOTICES.md" "$INSTALL_DIR/"
if [[ -d "$SCRIPT_DIR/licenses" ]]; then
    cp -a "$SCRIPT_DIR/licenses" "$INSTALL_DIR/"
fi

mkdir -p "$BIN_DIR"
ln -sfn "$INSTALL_DIR/player" "$BIN_DIR/player"
ln -sfn "$INSTALL_DIR/player" "$BIN_DIR/tui-player"
echo "==> Команды: $BIN_DIR/player, $BIN_DIR/tui-player"

mkdir -p "$APPS_DIR"
PLAYER_EXEC="${BIN_DIR//&/\\&}"
sed "s|@PLAYER@|$PLAYER_EXEC|g" "$SCRIPT_DIR/tui-player.desktop.in" \
    > "$APPS_DIR/tui-player.desktop"
chmod 0644 "$APPS_DIR/tui-player.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$APPS_DIR/tui-player.desktop" || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" 2>/dev/null || true
fi
echo "==> Ярлык: $APPS_DIR/tui-player.desktop"

if (( SET_DEFAULT )); then
    if command -v xdg-mime >/dev/null 2>&1; then
        MIME_TYPES=(
            audio/mpeg audio/flac audio/ogg audio/x-wav audio/mp4 audio/opus
            audio/x-opus+ogg audio/x-m4a audio/vorbis audio/aac audio/x-ms-wma audio/aiff
        )
        for type in "${MIME_TYPES[@]}"; do
            xdg-mime default tui-player.desktop "$type"
        done
        echo "==> TUI Music назначен обработчиком аудио по умолчанию"
    else
        echo "==> xdg-mime не найден, обработчик по умолчанию не изменён" >&2
    fi
fi

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        echo "Подсказка: добавьте $BIN_DIR в PATH, чтобы команда player была доступна в новых терминалах."
        ;;
esac

cat <<EOF
==> Готово!
    Запуск из меню приложений: TUI Music
    Или из терминала: player ~/Music
    Настройки и keys.toml: \${XDG_CONFIG_HOME:-~/.config}/tui-player/
EOF
