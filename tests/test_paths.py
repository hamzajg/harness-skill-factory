from __future__ import annotations

from pathlib import Path

import pytest

from hsf.config.settings import CONFIG_FILENAME, ConfigurationError, load_settings


def test_default_workspace_root_nests_under_the_home_directory(tmp_path: Path) -> None:
    home = tmp_path / "home"

    settings = load_settings({"HSF_HOME": str(home)})

    assert settings.workspace_root == home / "workspaces"
    assert settings.workspace_root.is_absolute()


def test_tilde_in_home_is_expanded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    settings = load_settings({"HSF_HOME": "~/.hsf"})

    assert settings.home_dir == tmp_path / ".hsf"


def test_absolute_workspace_root_outside_home_is_honoured(tmp_path: Path) -> None:
    home = tmp_path / "home"
    workspace_root = tmp_path / "elsewhere" / "workspaces"

    settings = load_settings({"HSF_HOME": str(home), "HSF_WORKSPACE_ROOT": str(workspace_root)})

    assert settings.workspace_root == workspace_root
    assert settings.home_dir == home


def test_relative_workspace_root_environment_variable_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ConfigurationError, match="absolute"):
        load_settings({"HSF_WORKSPACE_ROOT": "workspaces"})


def test_relative_workspace_root_in_config_file_is_rejected(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text('workspace_root = "workspaces"\n', encoding="utf-8")

    with pytest.raises(ConfigurationError, match="absolute"):
        load_settings({"HSF_HOME": str(home)})


def test_non_string_workspace_root_in_config_file_is_rejected(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / CONFIG_FILENAME).write_text("workspace_root = 42\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="workspace_root"):
        load_settings({"HSF_HOME": str(home)})


def test_resolved_paths_do_not_depend_on_the_working_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HSF_HOME", str(home))

    from_first = load_settings()
    monkeypatch.chdir(tmp_path)
    from_second = load_settings()

    assert from_first.home_dir == from_second.home_dir
    assert from_first.workspace_root == from_second.workspace_root
