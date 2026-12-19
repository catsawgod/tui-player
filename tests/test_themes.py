from __future__ import annotations

import pytest

from tui_player import themes


def test_default_palette_is_black_and_lime():
    palette = themes.build_palette("#b4dd1e", "#000000")
    assert palette == themes.DEFAULT_PALETTE
    assert palette.dark is True
    assert palette.accent == "#b4dd1e"
    assert palette.background == "#000000"
    assert palette.foreground == "#ffffff"
    assert palette.accent_text == "#b4dd1e"
    # Затухание лирики идёт к фону (чёрному), а не к фиксированному цвету.
    assert themes.mix_color(palette.muted, palette.background, 1.0) == "#000000"


def test_light_background_gets_dark_contrasting_text_and_accent():
    palette = themes.build_palette("#b4dd1e", "#ffffff")
    assert palette.dark is False
    assert palette.foreground == "#000000"
    assert palette.accent == "#b4dd1e"  # сам акцент для cava/рамки не меняется
    # Акцент для текста/кнопок/лирики затемнён ради читаемости на белом.
    assert palette.accent_text != "#b4dd1e"
    assert themes.contrast_ratio(palette.accent_text, "#ffffff") >= 4.5
    # Приглушённый текст тоже контрастен светлому фону.
    assert themes.contrast_ratio(palette.muted, "#ffffff") >= 4.5
    assert palette.panel != "#000000"
    assert themes.relative_luminance(palette.panel) > 0.5


def test_theme_uses_palette_variables_and_light_flag():
    palette = themes.build_palette("#ff00aa", "#f5f5dc")
    theme = themes.build_theme(palette)
    assert theme.name == "bratty"
    assert theme.dark is False
    assert theme.background == "#f5f5dc"
    assert theme.foreground == palette.foreground
    assert theme.variables["player-accent"] == palette.accent_text
    assert theme.variables["player-accent-raw"] == "#ff00aa"
    assert theme.variables["player-bg"] == "#f5f5dc"
    assert theme.variables["footer-background"] == palette.panel

    dark_theme = themes.build_theme(themes.DEFAULT_PALETTE)
    assert dark_theme.dark is True
    assert dark_theme.background == "#000000"
    assert dark_theme.variables["player-accent"] == "#b4dd1e"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("#B4DD1E", "#b4dd1e"),
        ("  #aabbcc ", "#aabbcc"),
    ],
)
def test_normalize_color(value, expected):
    assert themes.normalize_color(value) == expected


@pytest.mark.parametrize("value", ["", "#fff", "b4dd1e", "#12345g", "red", "#1234567"])
def test_invalid_colors_rejected(value):
    with pytest.raises(ValueError):
        themes.normalize_color(value)


def test_ensure_contrast_handles_bright_accent_on_dark():
    # Яркий акцент на чёрном уже контрастен и не меняется.
    assert themes.ensure_contrast("#b4dd1e", "#000000") == "#b4dd1e"
    # Тёмный акцент на чёрном осветляется до читаемого.
    lifted = themes.ensure_contrast("#101010", "#000000")
    assert lifted != "#101010"
    assert themes.contrast_ratio(lifted, "#000000") >= 4.5
    # Белый акцент на белом фоне затемняется.
    darkened = themes.ensure_contrast("#ffffff", "#ffffff")
    assert themes.contrast_ratio(darkened, "#ffffff") >= 4.5
