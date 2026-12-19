from __future__ import annotations

from rich.text import Text

from tui_player import cava
from tui_player.themes import LIME


def test_gradient_color_endpoints_and_middle():
    assert cava.BAR_LOW == "#000000"
    assert cava.gradient_color(0.0) == cava.BAR_LOW
    assert cava.gradient_color(1.0) == LIME
    low = cava.gradient_color(0.0)
    mid = cava.gradient_color(0.25)
    assert low != mid
    # Чистый лайм начинается с середины, выше — без изменений.
    assert cava.gradient_color(0.5) == LIME
    assert cava.gradient_color(0.75) == LIME
    assert cava.gradient_color(-5) == low
    assert cava.gradient_color(5) == LIME


def test_resample_groups_by_max_and_pads():
    assert cava.resample([], 4) == [0.0, 0.0, 0.0, 0.0]
    assert cava.resample([0.0, 0.2, 0.8, 0.4], 2) == [0.2, 0.8]
    assert cava.resample([0.5], 3) == [0.5, 0.5, 0.5]
    assert cava.resample([0.1, 0.9], 4) == [0.1, 0.1, 0.9, 0.9]


def _style_at_line(rendered: Text, lines: list[str], line_index: int) -> str:
    start = sum(len(line) + 1 for line in lines[:line_index])
    line = lines[line_index]
    offset = next((i for i, char in enumerate(line) if char != " "), 0)
    position = start + offset
    for span in rendered.spans:
        if span.start <= position < span.end:
            return str(span.style)
    return ""


def _style_color(style: str) -> str:
    return next((part for part in style.split() if part.startswith("#")), "")


def _brightness(color: str) -> int:
    color = color.lstrip("#")
    return int(color[0:2], 16) + int(color[2:4], 16) + int(color[4:6], 16)


def test_render_bars_shape_and_gradient():
    rendered = cava.render_bars([1.0] * cava.CAVA_BARS, 23, 7)
    assert isinstance(rendered, Text)
    lines = rendered.plain.splitlines()
    assert len(lines) == 7
    assert all(len(line) == 23 for line in lines)
    assert set("".join(lines)) == {"█", " "}

    # Градиент живёт внутри каждого столбика: низ тёмный, верх — лайм.
    top_style = _style_at_line(rendered, lines, 0)
    bottom_style = _style_at_line(rendered, lines, -1)
    assert LIME in top_style
    top_color = _style_color(top_style)
    bottom_color = _style_color(bottom_style)
    assert top_color and bottom_color
    assert _brightness(bottom_color) < _brightness(top_color)
    assert LIME not in bottom_style


def test_render_bars_empty_and_partial():
    empty = cava.render_bars([], 10, 4)
    assert empty.plain.replace("\n", "").strip() == ""

    # Тихий, но живой поток: низкие столбики-блоки, а не ascii «_».
    low = cava.render_bars([0.0] * cava.CAVA_BARS, 20, 5)
    low_lines = low.plain.splitlines()
    assert all(line.strip() == "" for line in low_lines[:-1])
    bottom = low_lines[-1]
    assert bottom.strip()
    assert "_" not in bottom
    assert any(char in cava.PARTIALS for char in bottom)
    assert any(LIME in str(span.style) for span in low.spans)

    partial = cava.render_bars([0.3] * cava.CAVA_BARS, 20, 5)
    chars = partial.plain.replace("\n", "").replace(" ", "")
    assert chars
    assert any(char in cava.PARTIALS for char in chars)
    assert any(char == "█" for char in chars)
    assert cava.render_bars([], 0, 4).plain == ""
    assert cava.render_bars([], 10, 0).plain == ""


def test_cava_enabled_respects_env_and_binary(monkeypatch):
    monkeypatch.delenv("TUI_PLAYER_NO_CAVA", raising=False)
    monkeypatch.setattr(cava.shutil, "which", lambda name: "/usr/bin/cava")
    assert cava.enabled() is True

    monkeypatch.setattr(cava.shutil, "which", lambda name: None)
    assert cava.enabled() is False

    monkeypatch.setattr(cava.shutil, "which", lambda name: "/usr/bin/cava")
    monkeypatch.setenv("TUI_PLAYER_NO_CAVA", "1")
    assert cava.enabled() is False


def test_bar_layout_thick_and_packed_columns():
    pitch, slots = cava.bar_layout(72)
    assert cava.CAVA_BAR_WIDTH == 2
    assert cava.CAVA_GAP == 1
    assert pitch == cava.CAVA_BAR_WIDTH + cava.CAVA_GAP == 3
    assert slots == (72 + cava.CAVA_GAP) // pitch

    rendered = cava.render_bars([1.0] * cava.CAVA_BARS, 72, 4)
    lines = rendered.plain.splitlines()
    assert len(lines) == 4
    assert all(len(line) == 72 for line in lines)

    top = lines[0].rstrip()
    runs = [part for part in top.split(" ") if part]
    assert len(runs) == slots
    # Каждая колонка — два символа шириной, между ними ровно один пробел.
    assert all(run == "██" for run in runs)
    assert top == " ".join(["██"] * slots)


def test_render_bars_survives_tiny_and_wide_widths():
    for width in (1, 2, 10, 40, 120):
        lines = cava.render_bars([1.0] * cava.CAVA_BARS, width, 3).plain.splitlines()
        assert len(lines) == 3
        assert all(len(line) == width for line in lines)


def test_gradient_and_bars_use_custom_accent():
    custom = "#ff00aa"
    assert cava.gradient_color(0.0, custom) == "#000000"
    assert cava.gradient_color(0.5, custom) == custom
    assert cava.gradient_color(1.0, custom) == custom

    rendered = cava.render_bars([1.0] * cava.CAVA_BARS, 23, 7, accent=custom)
    lines = rendered.plain.splitlines()
    top_style = _style_at_line(rendered, lines, 0)
    bottom_style = _style_at_line(rendered, lines, -1)
    assert custom in top_style
    assert LIME not in top_style
    assert "#000000" not in top_style or _style_color(top_style) != "#000000"
    assert _style_color(bottom_style) != custom


def test_gradient_and_bars_start_from_background():
    custom = "#ff00aa"
    background = "#ffffff"
    assert cava.gradient_color(0.0, custom, background) == background
    assert cava.gradient_color(0.25, custom, background) == cava.mix_color(
        background, custom, 0.5
    )
    assert cava.gradient_color(0.5, custom, background) == custom
    assert cava.gradient_color(1.0, custom, background) == custom

    rendered = cava.render_bars(
        [1.0] * cava.CAVA_BARS,
        23,
        7,
        accent=custom,
        background=background,
    )
    lines = rendered.plain.splitlines()
    top_style = _style_at_line(rendered, lines, 0)
    bottom_style = _style_at_line(rendered, lines, -1)
    bottom_color = _style_color(bottom_style)
    assert custom in top_style
    assert bottom_color != custom
    # Низ градиента светлый (смесь белого фона с акцентом), а не чёрный.
    assert _brightness(bottom_color) > _brightness(custom)
    assert _brightness(bottom_color) > 3 * 128
