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


def test_render_bars_shape_and_gradient():
    rendered = cava.render_bars([1.0] * cava.CAVA_BARS, 23, 7)
    assert isinstance(rendered, Text)
    lines = rendered.plain.splitlines()
    assert len(lines) == 7
    assert all(len(line) == 23 for line in lines)
    assert set("".join(lines)) == {"█", " "}

    styles = [str(span.style) for span in rendered.spans]
    assert any(LIME in style for style in styles)
    assert any(cava.BAR_LOW in style for style in styles)
    # Нижний ряд — чистый чёрный, верхний — чистый лайм.
    assert cava.BAR_LOW in styles[-1]
    assert LIME in styles[0]
    for style in styles:
        assert "3a3a3a" not in style


def test_render_bars_empty_and_partial():
    empty = cava.render_bars([], 10, 4)
    lines = empty.plain.splitlines()
    assert len(lines) == 4
    assert all(line.strip() == "" for line in lines[:-1])
    # В тишине нижний ряд — видимые толстые полоски, а не пустота.
    bottom = lines[-1]
    assert bottom.strip()
    assert set(bottom) <= {cava.BAR_BASE, " "}
    assert cava.BAR_BASE * cava.CAVA_BAR_WIDTH in bottom
    base_styles = " ".join(
        str(span.style) for span in empty.spans if cava.BAR_BASE_COLOR in str(span.style)
    )
    assert cava.BAR_BASE_COLOR in base_styles
    assert cava.BAR_BASE_COLOR != "#000000"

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
