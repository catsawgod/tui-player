from __future__ import annotations

from rich.text import Text

from tui_player import cava
from tui_player.themes import LIME


def test_gradient_color_endpoints_and_middle():
    assert cava.gradient_color(0.0) == cava.BAR_LOW
    assert cava.gradient_color(1.0) == LIME
    low = cava.gradient_color(0.0)
    mid = cava.gradient_color(0.5)
    high = cava.gradient_color(1.0)
    assert low != mid != high
    assert cava.gradient_color(-5) == low
    assert cava.gradient_color(5) == high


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
    # Верхний ряд — самый лаймовый, нижний — самый серый.
    assert LIME in styles[0]
    assert cava.BAR_LOW in styles[-1]


def test_render_bars_empty_and_partial():
    empty = cava.render_bars([], 10, 4)
    assert empty.plain.replace("\n", "").strip() == ""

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
