from __future__ import annotations

from pathlib import Path

from tui_player import config


def test_paths_respect_xdg_config_home(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert config.config_dir() == tmp_path / "cfg" / "tui-player"
    assert config.config_path().name == "config.toml"
    assert config.keys_path().name == "keys.toml"


def test_load_config_missing_returns_defaults(tmp_path: Path):
    cfg, warnings = config.load_config(tmp_path / "nope.toml")
    assert cfg == config.AppConfig(accent="#b4dd1e", background="#000000", footer=False)
    assert warnings == []


def test_save_and_load_config_roundtrip(tmp_path: Path):
    path = tmp_path / "tui-player" / "config.toml"
    original = config.AppConfig(accent="#FF00AA", background="#F5F5DC", footer=True)
    config.save_config(original, path)
    text = path.read_text(encoding="utf-8")
    assert "[theme]" in text
    assert 'accent = "#ff00aa"' in text
    assert 'background = "#f5f5dc"' in text
    assert "footer = true" in text

    loaded, warnings = config.load_config(path)
    assert warnings == []
    assert loaded == config.AppConfig(
        accent="#ff00aa", background="#f5f5dc", footer=True
    )


def test_bad_config_values_fall_back_with_warnings(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text(
        '[theme]\naccent = "lime"\nbackground = "#ffffff"\n\n[ui]\nfooter = "yes"\n',
        encoding="utf-8",
    )
    cfg, warnings = config.load_config(path)
    assert cfg.accent == "#b4dd1e"
    assert cfg.background == "#ffffff"
    assert cfg.footer is False
    assert any("accent" in warning for warning in warnings)
    assert any("footer" in warning for warning in warnings)


def test_broken_config_toml_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text("[theme\naccent = ", encoding="utf-8")
    cfg, warnings = config.load_config(path)
    assert cfg == config.AppConfig()
    assert warnings and "config.toml" in warnings[0]


def test_load_keys_creates_default_file(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    keys, warnings = config.load_keys()
    assert warnings == []
    assert keys == config.DEFAULT_KEYS
    path = config.keys_path()
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#")
    assert "[keys]" in text
    assert 'toggle_pause = "space"' in text
    assert 'open_settings = "s"' in text
    assert 'next_track = "n"' in text


def test_load_keys_overrides_and_keeps_missing_defaults(tmp_path: Path):
    path = tmp_path / "keys.toml"
    path.write_text(
        '[keys]\nnext_track = "j"\ntoggle_pause = "k"\n',
        encoding="utf-8",
    )
    keys, warnings = config.load_keys(path)
    assert warnings == []
    assert keys["next_track"] == "j"
    assert keys["toggle_pause"] == "k"
    assert keys["prev_track"] == config.DEFAULT_KEYS["prev_track"]
    assert keys["open_settings"] == "s"


def test_load_keys_reports_unknown_actions_and_bad_values(tmp_path: Path):
    path = tmp_path / "keys.toml"
    path.write_text(
        '[keys]\nnext_track = ""\nprev_track = 5\nunknown_action = "x"\nquit = "q"\n',
        encoding="utf-8",
    )
    keys, warnings = config.load_keys(path)
    assert keys["quit"] == "q"
    assert keys["next_track"] == config.DEFAULT_KEYS["next_track"]
    assert keys["prev_track"] == config.DEFAULT_KEYS["prev_track"]
    assert any("next_track" in warning for warning in warnings)
    assert any("prev_track" in warning for warning in warnings)
    assert any("unknown_action" in warning for warning in warnings)


def test_broken_keys_toml_falls_back_to_defaults_without_overwriting(tmp_path: Path):
    path = tmp_path / "keys.toml"
    broken = "[keys\nnext_track = "
    path.write_text(broken, encoding="utf-8")
    keys, warnings = config.load_keys(path)
    assert keys == config.DEFAULT_KEYS
    assert warnings
    assert path.read_text(encoding="utf-8") == broken


def test_load_keys_warns_about_duplicate_keys(tmp_path: Path):
    path = tmp_path / "keys.toml"
    path.write_text('[keys]\nnext_track = "p"\n', encoding="utf-8")
    keys, warnings = config.load_keys(path)
    assert keys["next_track"] == "p"
    assert keys["prev_track"] == "p"
    assert any("p" in warning and "prev_track" in warning for warning in warnings)
