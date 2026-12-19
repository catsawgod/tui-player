from __future__ import annotations

from tui_player import frame
from tui_player.themes import LIME


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def test_frame_pattern_is_large_and_decorative():
    assert "✿" in frame.FRAME_PATTERN
    assert "★" in frame.FRAME_PATTERN
    assert "❀" in frame.FRAME_PATTERN
    assert "❁" in frame.FRAME_PATTERN
    assert "·" in frame.FRAME_PATTERN
    assert len(set(frame.FRAME_PATTERN)) >= 6


def test_frame_gradient_is_black_and_white():
    assert frame.frame_color(0.0) == frame.FRAME_DIM
    assert frame.frame_color(1.0) == frame.FRAME_BRIGHT
    for t in (0.0, 0.25, 0.5, 0.75, 1.0, -1.0, 2.0):
        color = frame.frame_color(t)
        r, g, b = _rgb(color)
        assert r == g == b
        assert color != LIME


def test_frame_part_renders_pattern_and_reacts_to_sound():
    dark = frame.render_frame_part(20, total=20, levels=[0.0] * 20)
    bright = frame.render_frame_part(20, total=20, levels=[1.0] * 20)
    expected = "".join(frame.frame_char(i) for i in range(20))
    assert dark.plain == expected
    assert bright.plain == expected
    assert any(frame.FRAME_DIM in str(span.style) for span in dark.spans)
    assert any(frame.FRAME_BRIGHT in str(span.style) for span in bright.spans)
    assert not any(frame.FRAME_BRIGHT in str(span.style) for span in dark.spans)


def test_frame_part_reverse_offset_and_vertical_layout():
    text = frame.render_frame_part(
        4,
        offset=10,
        total=16,
        reverse=True,
        levels=[1.0] * 16,
        vertical=True,
    )
    lines = text.plain.splitlines()
    assert len(lines) == 4
    assert lines == [
        frame.frame_char((10 + 4 - 1 - index) % 16) for index in range(4)
    ]
