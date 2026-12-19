#!/usr/bin/env bash
# Собирает standalone tar.gz, .deb, .rpm и SHA256SUMS.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

UV="${UV:-uv}"
PYTHON_VERSION="${PYTHON_VERSION:-3.12}"
DIST_DIR="${DIST_DIR:-dist}"
SKIP_PACKAGES="${SKIP_PACKAGES:-0}"
NFPM="${NFPM:-nfpm}"

if [[ "$UV" == "uv" && ":$PATH:" != *":$HOME/.local/bin:"* && -x "$HOME/.local/bin/uv" ]]; then
    UV="$HOME/.local/bin/uv"
fi

echo "==> Версия и артефакты"
VERSION="$("$UV" run --locked --python "$PYTHON_VERSION" --group build \
    python -c 'import tui_player; print(tui_player.__version__)')"
ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
    x86_64) NFPM_ARCH="amd64" ;;
    aarch64|arm64) NFPM_ARCH="arm64" ;;
    *) echo "Неподдерживаемая архитектура: $ARCH_RAW" >&2; exit 1 ;;
esac
echo "    версия: $VERSION, архитектура: $ARCH_RAW ($NFPM_ARCH)"

STAGE="$DIST_DIR/tui-player-$VERSION-linux-$ARCH_RAW"
TARBALL="$DIST_DIR/tui-player-$VERSION-linux-$ARCH_RAW.tar.gz"

rm -rf "$DIST_DIR/pyinstaller" "$STAGE" "$TARBALL"
rm -rf build/pyinstaller build/package
mkdir -p "$DIST_DIR" build/package

echo "==> PyInstaller onedir"
"$UV" run --locked --python "$PYTHON_VERSION" --group build \
    pyinstaller --clean --noconfirm \
    --workpath build/pyinstaller --distpath "$DIST_DIR/pyinstaller" \
    packaging/tui_player.spec

if [[ ! -x "$DIST_DIR/pyinstaller/player/player" ]]; then
    echo "PyInstaller не создал $DIST_DIR/pyinstaller/player/player" >&2
    exit 1
fi

echo "==> Собираю standalone-каталог"
mkdir -p "$STAGE"
cp -a "$DIST_DIR/pyinstaller/player/player" "$STAGE/player"
cp -a "$DIST_DIR/pyinstaller/player/_internal" "$STAGE/_internal"
cp -a scripts/install.sh "$STAGE/install.sh"
cp -a packaging/tui-player.desktop.in "$STAGE/tui-player.desktop.in"
cp -a LICENSE THIRD_PARTY_NOTICES.md "$STAGE/"
chmod +x "$STAGE/player" "$STAGE/install.sh"
"$UV" run --locked --python "$PYTHON_VERSION" --group build \
    python scripts/collect_licenses.py "$STAGE/licenses"

echo "==> Упаковываю $TARBALL"
tar -C "$DIST_DIR" \
    --sort=name --mtime='UTC 2020-01-01' --owner=0 --group=0 --numeric-owner \
    -cf - "$(basename "$STAGE")" | gzip -n -9 > "$TARBALL"

ARTIFACTS=("$TARBALL")

if [[ "$SKIP_PACKAGES" != "1" ]]; then
    if ! command -v "$NFPM" >/dev/null 2>&1; then
        echo "nfpm не найден. Установите nfpm или запустите с SKIP_PACKAGES=1." >&2
        exit 1
    fi

    echo "==> Генерирую .deb и .rpm через nfpm"
    sed 's|@PLAYER@|player|g' packaging/tui-player.desktop.in \
        > build/package/tui-player.desktop
    sed \
        -e "s|@VERSION@|$VERSION|g" \
        -e "s|@ARCH@|$NFPM_ARCH|g" \
        -e "s|@STAGE@|$STAGE|g" \
        -e "s|@DESKTOP@|build/package/tui-player.desktop|g" \
        packaging/nfpm.yaml.in > build/package/nfpm.yaml

    DEB="$DIST_DIR/tui-player_${VERSION}-1_${NFPM_ARCH}.deb"
    RPM="$DIST_DIR/tui-player-${VERSION}-1.${ARCH_RAW}.rpm"
    rm -f "$DEB" "$RPM"
    "$NFPM" package --config build/package/nfpm.yaml --packager deb --target "$DEB"
    "$NFPM" package --config build/package/nfpm.yaml --packager rpm --target "$RPM"
    ARTIFACTS+=("$DEB" "$RPM")
fi

if [[ -n "${GITHUB_REPOSITORY:-}" ]]; then
    echo "==> Генерирую AUR PKGBUILD и .SRCINFO"
    VERSION="$VERSION" ./scripts/render_aur_pkgbuild.sh "$TARBALL" "$DIST_DIR/aur"
    if command -v rpmbuild >/dev/null 2>&1; then
        echo "==> Собираю SRPM"
        VERSION="$VERSION" ./scripts/build_srpm.sh "$TARBALL" "$DIST_DIR"
        for srpm in "$DIST_DIR"/*.src.rpm; do
            if [[ -f "$srpm" ]]; then
                ARTIFACTS+=("$srpm")
            fi
        done
    else
        echo "==> rpmbuild не найден — SRPM не собирается" >&2
    fi
fi

echo "==> Контрольные суммы"
(
    cd "$DIST_DIR"
    for artifact in "${ARTIFACTS[@]}"; do
        sha256sum "$(basename "$artifact")"
    done > SHA256SUMS
)

echo "==> Готово:"
for artifact in "${ARTIFACTS[@]}"; do
    echo "    $artifact"
done
echo "    $DIST_DIR/SHA256SUMS"
