from __future__ import annotations

import base64
import io
from pathlib import Path
from types import SimpleNamespace

from mutagen.flac import Picture
from mutagen.id3 import APIC, ID3
from PIL import Image

from tui_player import artwork


def png_bytes(color=(20, 120, 220), size=(16, 16)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def make_track(tmp_path: Path, name: str = "song.mp3") -> Path:
    track = tmp_path / name
    track.write_bytes(b"not real audio")
    return track


def test_extract_cover_from_id3(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    tags = ID3()
    tags.add(
        APIC(
            encoding=3,
            mime="image/png",
            type=3,
            desc="cover",
            data=png_bytes((200, 20, 30)),
        )
    )
    monkeypatch.setattr(
        artwork.mutagen, "File", lambda path: SimpleNamespace(tags=tags)
    )
    monkeypatch.setattr(
        artwork,
        "_extract_with_ffmpeg",
        lambda *args: (_ for _ in ()).throw(AssertionError("ffmpeg called")),
    )

    cover = artwork.extract_cover(track)
    assert cover is not None
    assert cover.exists()
    assert cover.parent == artwork.cache_dir()
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (200, 20, 30)


def test_id3_prefers_front_cover(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    tags = ID3()
    tags.add(
        APIC(
            encoding=3,
            mime="image/png",
            type=0,
            desc="other",
            data=png_bytes((10, 10, 10)),
        )
    )
    tags.add(
        APIC(
            encoding=3,
            mime="image/png",
            type=3,
            desc="front",
            data=png_bytes((30, 200, 30)),
        )
    )
    monkeypatch.setattr(
        artwork.mutagen, "File", lambda path: SimpleNamespace(tags=tags)
    )

    cover = artwork.extract_cover(track)
    assert cover is not None
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (30, 200, 30)


def test_extract_cover_from_flac_picture(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path, "song.flac")
    picture = Picture()
    picture.data = png_bytes((50, 60, 70))
    monkeypatch.setattr(
        artwork.mutagen,
        "File",
        lambda path: SimpleNamespace(pictures=[picture], tags=None),
    )

    cover = artwork.extract_cover(track)
    assert cover is not None
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (50, 60, 70)


def test_extract_cover_from_mp4_covr(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path, "song.m4a")
    data = png_bytes((70, 80, 90))
    monkeypatch.setattr(
        artwork.mutagen,
        "File",
        lambda path: SimpleNamespace(tags={"covr": [data]}),
    )

    cover = artwork.extract_cover(track)
    assert cover is not None
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (70, 80, 90)


def test_extract_cover_from_vorbis_picture(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path, "song.ogg")
    picture = Picture()
    picture.data = png_bytes((100, 110, 120))
    encoded = base64.b64encode(picture.write()).decode("ascii")
    monkeypatch.setattr(
        artwork.mutagen,
        "File",
        lambda path: SimpleNamespace(
            tags={"metadata_block_picture": [encoded]}
        ),
    )

    cover = artwork.extract_cover(track)
    assert cover is not None
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (100, 110, 120)


def test_extract_cover_reuses_cache(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    calls = 0

    def fake_file(path):
        nonlocal calls
        calls += 1
        tags = ID3()
        tags.add(
            APIC(
                encoding=3,
                mime="image/png",
                type=3,
                desc="",
                data=png_bytes(),
            )
        )
        return SimpleNamespace(tags=tags)

    monkeypatch.setattr(artwork.mutagen, "File", fake_file)
    first = artwork.extract_cover(track)
    second = artwork.extract_cover(track)
    assert first == second
    assert calls == 1


def test_extract_cover_uses_ffmpeg_only_as_fallback(tmp_path: Path, monkeypatch):
    track = make_track(tmp_path)
    monkeypatch.setattr(artwork.mutagen, "File", lambda path: None)
    monkeypatch.setattr(
        artwork.shutil,
        "which",
        lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(png_bytes((1, 2, 3)))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(artwork.subprocess, "run", fake_run)
    cover = artwork.extract_cover(track)
    assert cover is not None
    with Image.open(cover) as image:
        assert image.getpixel((0, 0))[:3] == (1, 2, 3)


def test_extract_cover_returns_none_without_embedded_or_ffmpeg(
    tmp_path: Path, monkeypatch
):
    track = make_track(tmp_path)
    monkeypatch.setattr(artwork.mutagen, "File", lambda path: None)
    monkeypatch.setattr(artwork.shutil, "which", lambda name: None)
    assert artwork.extract_cover(track) is None


def test_render_ansi_uses_pillow_without_external_tools(
    tmp_path: Path, monkeypatch
):
    cover = tmp_path / "cover.png"
    cover.write_bytes(png_bytes((10, 20, 30), size=(8, 8)))
    monkeypatch.setattr(
        artwork.shutil,
        "which",
        lambda name: (_ for _ in ()).throw(AssertionError("external tool")),
    )

    text = artwork.render_ansi(cover, 6, 3)
    assert text is not None
    assert text.plain.count("▀") == 18
    assert len(text.spans) >= 18


def test_render_ansi_rejects_tiny_area(tmp_path: Path):
    cover = tmp_path / "cover.png"
    cover.write_bytes(png_bytes())
    assert artwork.render_ansi(cover, 3, 2) is None
    assert artwork.render_ansi(cover, 10, 1) is None
    assert artwork.render_ansi(None, 10, 5) is None
