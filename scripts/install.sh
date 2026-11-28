#!/usr/bin/env bash
# Устанавливает плеер как команду `player` и регистрирует его в системе.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Устанавливаю команду через uv tool"
uv tool install . --force

PLAYER_BIN="$(command -v player || echo "$HOME/.local/bin/player")"
echo "==> Команда: $PLAYER_BIN"

APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
sed "s|@PLAYER@|$PLAYER_BIN|g" packaging/tui-player.desktop > "$APPS/tui-player.desktop"
echo "==> .desktop: $APPS/tui-player.desktop"

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$APPS/tui-player.desktop" || true
fi

update-desktop-database "$APPS" 2>/dev/null || true

MIME_TYPES=(
    audio/mpeg audio/flac audio/ogg audio/x-wav audio/mp4 audio/opus
    audio/x-m4a audio/vorbis audio/aac audio/x-ms-wma audio/aiff
)
for type in "${MIME_TYPES[@]}"; do
    xdg-mime default tui-player.desktop "$type"
done

echo "==> Плеер назначен обработчиком по умолчанию для аудио"
echo "    Проверка: xdg-mime query default audio/mpeg"
echo "    Запуск:   player ~/Музыка"
