from __future__ import annotations

from tui_player import names


def test_names_is_single_bold_line_with_two_colors():
    text = names.names_text("Poison", "Klaus Veen", 80)
    assert "\n" not in text.plain
    assert text.plain == "POISON - KLAUS VEEN"
    styles = " ".join(str(span.style) for span in text.spans)
    assert "ffffff" in styles  # трек белый
    assert "8f8f8f" in styles  # исполнитель серый


def test_names_truncates_to_width():
    text = names.names_text("A long track", "A long artist", 10)
    assert len(text.plain) <= 10
    assert text.plain.endswith("…")


def test_names_without_artist():
    assert names.names_text("Solo", "", 40).plain == "SOLO"


def test_names_handles_empty():
    assert names.names_text("", "", 40).plain == ""
