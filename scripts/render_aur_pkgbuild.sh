#!/usr/bin/env bash
# Подставляет версию, ссылку на GitHub Release и sha256 в PKGBUILD для AUR.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -z "${VERSION:-}" ]]; then
    VERSION="$("${UV:-uv}" run --locked --python "${PYTHON_VERSION:-3.12}" --group build \
        python -c 'import tui_player; print(tui_player.__version__)')"
fi
REPOSITORY="${GITHUB_REPOSITORY:-${REPOSITORY:-}}"
TARBALL="${1:-dist/tui-player-${VERSION}-linux-x86_64.tar.gz}"
OUT_DIR="${2:-dist/aur}"

if [[ -z "$REPOSITORY" ]]; then
    echo "Укажите GITHUB_REPOSITORY=owner/repo (или REPOSITORY=owner/repo)." >&2
    exit 1
fi
if [[ ! -f "$TARBALL" ]]; then
    echo "Не найден архив: $TARBALL" >&2
    exit 1
fi

SHA256="$(sha256sum "$TARBALL" | awk '{print $1}')"
SOURCE_URL="https://github.com/${REPOSITORY}/releases/download/v${VERSION}/$(basename "$TARBALL")"

mkdir -p "$OUT_DIR"
sed \
    -e "s|@VERSION@|$VERSION|g" \
    -e "s|@REPOSITORY@|$REPOSITORY|g" \
    -e "s|@SOURCE_URL@|$SOURCE_URL|g" \
    -e "s|@SHA256@|$SHA256|g" \
    packaging/aur/PKGBUILD.in > "$OUT_DIR/PKGBUILD"
sed \
    -e "s|@VERSION@|$VERSION|g" \
    -e "s|@REPOSITORY@|$REPOSITORY|g" \
    -e "s|@SOURCE_URL@|$SOURCE_URL|g" \
    -e "s|@SHA256@|$SHA256|g" \
    packaging/aur/SRCINFO.in > "$OUT_DIR/.SRCINFO"

echo "PKGBUILD: $OUT_DIR/PKGBUILD"
echo ".SRCINFO: $OUT_DIR/.SRCINFO"
echo "source:   $SOURCE_URL"
