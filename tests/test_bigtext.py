from __future__ import annotations

from tui_player import bigtext


def test_title_renders_multiline_art():
    art = bigtext.title_text("Hi", 120)
    assert "\n" in art.plain


def test_title_falls_back_to_single_line_when_narrow():
    art = bigtext.title_text("A Very Very Long Track Title", 12)
    assert "\n" not in art.plain
    assert len(art.plain) <= 12


def test_title_handles_empty():
    assert bigtext.title_text("", 40).plain == ""


def test_artist_is_uppercase_and_fits():
    artist = bigtext.artist_text("Klaus Veen", 80)
    assert artist.plain.startswith("K")
    assert artist.plain.upper() == artist.plain
    assert len(artist.plain) <= 80


def test_artist_handles_empty():
    assert bigtext.artist_text("", 40).plain == ""
