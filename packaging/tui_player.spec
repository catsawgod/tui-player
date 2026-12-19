# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir-сборка TUI Music."""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

ROOT = Path(SPECPATH).resolve().parent

datas = []
datas += collect_data_files("textual")
datas += collect_data_files("textual_image")
for package in (
    "tui-player",
    "textual",
    "textual-image",
    "mutagen",
    "pillow",
):
    try:
        datas += copy_metadata(package)
    except Exception:
        pass

hiddenimports = []
hiddenimports += collect_submodules("mutagen")
hiddenimports += collect_submodules("textual_image")

a = Analysis(
    [str(ROOT / "packaging" / "player_entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "pytest",
        "_pytest",
        "IPython",
        "matplotlib",
        "numpy",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="player",
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=True,
    upx=False,
    name="player",
)
