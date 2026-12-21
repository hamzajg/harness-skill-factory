from __future__ import annotations

from pathlib import Path

import pytest

from hsf.config.settings import CONFIG_FILENAME, DEFAULT_LOG_LEVEL, ConfigurationError, load_settings


def test_defaults_resolve_under_the_user_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    settings = load_settings(env={})

    assert settings.home_dir == tmp_path / ".hsf"
    assert settings.config_path == tmp_path / ".hsf" / CONFIG_FILENAME
    assert settings.workspace_root == tmp_path / ".hsf" / "workspaces"
    assert settings.log_level == DEFAULT_LOG_LEVEL


def test_home_environment_variable_overrides_the_default(tmp_path: Path) -> None:
    home = tmp_path / "custom-home"

    settings = load_settings({"HSF_HOME": str(home)})

    assert settings.home_dir == home


def test_config_file_values_are_applied(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text(
        'workspace_root = "/srv/hsf/workspaces"\nlog_level = "debug"\n',
        encoding="utf-8",
    )

    settings = load_settings({"HSF_HOME": str(home)})

    assert settings.workspace_root == Path("/srv/hsf/workspaces")
    assert settings.log_level == "DEBUG"


def test_environment_takes_precedence_over_the_config_file(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text('log_level = "warning"\n', encoding="utf-8")

    settings = load_settings({"HSF_HOME": str(home), "HSF_LOG_LEVEL": "error"})

    assert settings.log_level == "ERROR"


def test_explicit_config_path_is_honoured(tmp_path: Path) -> None:
    home = tmp_path / "home"
    elsewhere = tmp_path / "elsewhere.toml"
    elsewhere.write_text('log_level = "critical"\n', encoding="utf-8")

    settings = load_settings({"HSF_HOME": str(home)}, config_path=elsewhere)

    assert settings.config_path == elsewhere
    assert settings.log_level == "CRITICAL"


@pytest.mark.parametrize("value", ["verbose", "TRACE", "10"])
def test_invalid_log_level_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: str) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ConfigurationError, match="HSF_LOG_LEVEL"):
        load_settings({"HSF_LOG_LEVEL": value})


def test_invalid_log_level_in_config_file_names_its_source(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text('log_level = "noisy"\n', encoding="utf-8")

    with pytest.raises(ConfigurationError, match="log_level"):
        load_settings({"HSF_HOME": str(home)})


def test_relative_home_is_rejected() -> None:
    with pytest.raises(ConfigurationError, match="absolute"):
        load_settings({"HSF_HOME": "relative/home"})


def test_empty_environment_variable_is_rejected() -> None:
    with pytest.raises(ConfigurationError, match="empty"):
        load_settings({"HSF_HOME": "   "})


def test_unknown_config_key_is_rejected(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text('theme = "dark"\n', encoding="utf-8")

    with pytest.raises(ConfigurationError, match="theme"):
        load_settings({"HSF_HOME": str(home)})


def test_malformed_toml_is_rejected(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text("log_level = \n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="not valid TOML"):
        load_settings({"HSF_HOME": str(home)})


def test_database_path_sits_in_the_home_directory(tmp_path: Path) -> None:
    home = tmp_path / "home"

    settings = load_settings({"HSF_HOME": str(home)})

    assert settings.database_path == home / "hsf.db"
