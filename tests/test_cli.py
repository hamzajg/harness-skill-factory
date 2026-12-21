from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hsf import __version__
from hsf.cli.app import app
from hsf.cli.console import EXIT_CONFIGURATION_ERROR, EXIT_STATE_ERROR

runner = CliRunner()


def test_version_flag_prints_the_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_help_lists_the_init_command() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Usage" in result.stdout
    assert "init" in result.stdout


def test_init_creates_the_home_config_workspace_and_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HSF_HOME", str(home))

    result = runner.invoke(app, ["init"])

    assert result.exit_code == 0
    assert (home / "config.toml").is_file()
    assert (home / "workspaces").is_dir()
    assert (home / "hsf.db").is_file()
    assert "Migrations" in result.stdout


def test_init_is_idempotent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HSF_HOME", str(home))

    first = runner.invoke(app, ["init"])
    second = runner.invoke(app, ["init"])

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert "existing" in second.stdout
    assert "already up to date" in second.stdout


def test_init_without_force_leaves_an_existing_config_in_place(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    config = home / "config.toml"
    config.write_text('log_level = "debug"\n', encoding="utf-8")
    monkeypatch.setenv("HSF_HOME", str(home))

    result = runner.invoke(app, ["init"])

    assert result.exit_code == 0
    assert "existing" in result.stdout
    assert config.read_text(encoding="utf-8") == 'log_level = "debug"\n'


def test_init_force_rewrites_the_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    config = home / "config.toml"
    config.write_text('log_level = "debug"\n', encoding="utf-8")
    monkeypatch.setenv("HSF_HOME", str(home))

    result = runner.invoke(app, ["init", "--force"])

    assert result.exit_code == 0
    assert "written" in result.stdout
    assert config.read_text(encoding="utf-8") != 'log_level = "debug"\n'


def test_init_reports_a_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HSF_HOME", "relative/home")

    result = runner.invoke(app, ["init"])

    assert result.exit_code == EXIT_CONFIGURATION_ERROR


def test_commands_report_a_malformed_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text("log_level = \n", encoding="utf-8")
    monkeypatch.setenv("HSF_HOME", str(home))

    result = runner.invoke(app, ["skills", "list"])

    assert result.exit_code == EXIT_CONFIGURATION_ERROR
    assert "not valid TOML" in result.output


def test_commands_report_a_corrupt_database_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "hsf.db").write_bytes(b"this is not a sqlite database")
    monkeypatch.setenv("HSF_HOME", str(home))

    result = runner.invoke(app, ["path", "status"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert "Cannot open the local database" in result.output


def test_doctor_reports_the_execution_boundary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))

    result = runner.invoke(app, ["doctor", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["execution"]["sandboxed"] is False
    assert "PATH" in payload["execution"]["environment_allowlist"]
    assert payload["execution"]["adapters"]
