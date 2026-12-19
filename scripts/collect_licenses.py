"""Собирает тексты лицензий Python-зависимостей в каталог для поставки."""

from __future__ import annotations

import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTRA_PACKAGES = ("pyinstaller",)


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_closure() -> list[str]:
    seen: set[str] = set()

    def walk(name: str) -> None:
        name = normalize(name)
        if name in seen:
            return
        seen.add(name)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            return
        for requirement in dist.requires or []:
            if "extra ==" in requirement:
                continue
            match = re.match(r"[A-Za-z0-9_.-]+", requirement)
            if match:
                walk(match.group(0))

    walk("tui-player")
    for package in EXTRA_PACKAGES:
        walk(package)
    return sorted(seen)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: collect_licenses.py TARGET_DIR", file=sys.stderr)
        return 2

    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    for name in runtime_closure():
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        display = dist.metadata.get("Name", name)
        version = dist.version
        for file in dist.files or []:
            basename = file.name
            lower = basename.lower()
            if not lower.startswith(("license", "copying", "notice")):
                continue
            source = Path(dist.locate_file(file))
            if not source.is_file():
                continue
            destination = target / f"{display}-{version}-{basename}"
            shutil.copyfile(source, destination)

    python_license = ROOT / "packaging" / "licenses" / "Python-LICENSE.txt"
    if python_license.is_file():
        shutil.copyfile(python_license, target / "Python-LICENSE.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
