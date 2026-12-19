#!/usr/bin/env bash
# Собирает SRPM для загрузки в Fedora COPR.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -z "${VERSION:-}" ]]; then
    VERSION="$("${UV:-uv}" run --locked --python "${PYTHON_VERSION:-3.12}" --group build \
        python -c 'import tui_player; print(tui_player.__version__)')"
fi
REPOSITORY="${GITHUB_REPOSITORY:-${REPOSITORY:-}}"
TARBALL="${1:-dist/tui-player-${VERSION}-linux-x86_64.tar.gz}"
OUT_DIR="${2:-dist}"

if [[ -z "$REPOSITORY" ]]; then
    echo "Укажите GITHUB_REPOSITORY=owner/repo (или REPOSITORY=owner/repo)." >&2
    exit 1
fi
if [[ ! -f "$TARBALL" ]]; then
    echo "Не найден архив: $TARBALL" >&2
    exit 1
fi

TOP="${RPMBUILD_TOPDIR:-$ROOT/build/rpmbuild}"
rm -rf "$TOP"
mkdir -p "$TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS} "$OUT_DIR"

sed \
    -e "s|@VERSION@|$VERSION|g" \
    -e "s|@REPOSITORY@|$REPOSITORY|g" \
    packaging/rpm/tui-player.spec.in > "$TOP/SPECS/tui-player.spec"
rm -f "$OUT_DIR"/*.src.rpm
cp "$TARBALL" "$TOP/SOURCES/$(basename "$TARBALL")"

rpmbuild --define "_topdir $TOP" -bs "$TOP/SPECS/tui-player.spec"
cp "$TOP"/SRPMS/*.src.rpm "$OUT_DIR/"
for srpm in "$OUT_DIR"/*.src.rpm; do
    echo "SRPM: $srpm"
done
