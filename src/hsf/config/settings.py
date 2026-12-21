"""Deterministic local configuration and path resolution.

Precedence is environment variable, then ``config.toml`` under the HSF home
directory, then a built-in default. Every configured path must be absolute after
``~`` expansion so that an initialised HSF home behaves identically regardless of
the working directory it is invoked from.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from hsf import resources

DEFAULT_HOME_DIRNAME: Final = ".hsf"
CONFIG_FILENAME: Final = "config.toml"
DATABASE_FILENAME: Final = "hsf.db"
WORKSPACES_DIRNAME: Final = "workspaces"
ARTIFACTS_DIRNAME: Final = "artifacts"

HOME_ENV_VAR: Final = "HSF_HOME"
WORKSPACE_ROOT_ENV_VAR: Final = "HSF_WORKSPACE_ROOT"
CONTENT_ROOT_ENV_VAR: Final = "HSF_CONTENT_ROOT"
LOG_LEVEL_ENV_VAR: Final = "HSF_LOG_LEVEL"

LOG_LEVELS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
DEFAULT_LOG_LEVEL: Final = "INFO"

_CONFIG_KEYS: Final = frozenset({"workspace_root", "content_root", "log_level"})


class ConfigurationError(Exception):
    """Raised when local configuration is missing, malformed, or unusable."""


class Settings(BaseModel):
    """Resolved, immutable local configuration."""

    model_config = ConfigDict(frozen=True)

    home_dir: Path
    config_path: Path
    workspace_root: Path
    content_root: Path
    log_level: str

    @property
    def database_path(self) -> Path:
        """Location of the local learner-state database."""
        return self.home_dir / DATABASE_FILENAME

    @property
    def artifacts_root(self) -> Path:
        """Location of the HSF-managed artifact store.

        Kept outside ``workspace_root`` so captured submission contents are never
        themselves scanned as learner workspace files.
        """
        return self.home_dir / ARTIFACTS_DIRNAME


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    config_path: Path | None = None,
) -> Settings:
    """Resolve settings from ``env``, the config file, and built-in defaults.

    ``config_path`` overrides the default ``<home>/config.toml`` lookup location.
    """
    resolved_env = os.environ if env is None else env

    home_dir = _resolve_home_dir(resolved_env)
    resolved_config_path = config_path if config_path is not None else home_dir / CONFIG_FILENAME
    file_values = _read_config_file(resolved_config_path)

    return Settings(
        home_dir=home_dir,
        config_path=resolved_config_path,
        workspace_root=_resolve_workspace_root(resolved_env, file_values, home_dir),
        content_root=_resolve_content_root(resolved_env, file_values),
        log_level=_resolve_log_level(resolved_env, file_values),
    )


def render_default_config() -> str:
    """Return the comment-only config file written by ``hsf init``."""
    return (
        "# Harness Skill Factory local configuration.\n"
        "#\n"
        "# Every path must be absolute. Environment variables override these values:\n"
        f"#   {WORKSPACE_ROOT_ENV_VAR}, {CONTENT_ROOT_ENV_VAR}, {LOG_LEVEL_ENV_VAR}, {HOME_ENV_VAR}\n"
        "#\n"
        '# workspace_root = "/absolute/path/to/workspaces"\n'
        '# content_root = "/absolute/path/to/content"\n'
        f'# log_level = "{DEFAULT_LOG_LEVEL}"\n'
    )


def _resolve_home_dir(env: Mapping[str, str]) -> Path:
    raw_home = _env_value(env, HOME_ENV_VAR)
    if raw_home is None:
        return Path.home() / DEFAULT_HOME_DIRNAME
    return _require_absolute(Path(raw_home).expanduser(), HOME_ENV_VAR)


def _resolve_workspace_root(env: Mapping[str, str], file_values: Mapping[str, Any], home_dir: Path) -> Path:
    raw_env = _env_value(env, WORKSPACE_ROOT_ENV_VAR)
    if raw_env is not None:
        return _require_absolute(Path(raw_env).expanduser(), WORKSPACE_ROOT_ENV_VAR)

    raw_file = file_values.get("workspace_root")
    if raw_file is not None:
        if not isinstance(raw_file, str) or not raw_file.strip():
            raise ConfigurationError(
                f"'workspace_root' in a config file must be a non-empty absolute path, got {raw_file!r}."
            )
        return _require_absolute(Path(raw_file).expanduser(), "workspace_root")

    return home_dir / WORKSPACES_DIRNAME


def _resolve_content_root(env: Mapping[str, str], file_values: Mapping[str, Any]) -> Path:
    raw_env = _env_value(env, CONTENT_ROOT_ENV_VAR)
    if raw_env is not None:
        return _require_absolute(Path(raw_env).expanduser(), CONTENT_ROOT_ENV_VAR)

    raw_file = file_values.get("content_root")
    if raw_file is not None:
        if not isinstance(raw_file, str) or not raw_file.strip():
            raise ConfigurationError(
                f"'content_root' in a config file must be a non-empty absolute path, got {raw_file!r}."
            )
        return _require_absolute(Path(raw_file).expanduser(), "content_root")

    return resources.content_root()


def _resolve_log_level(env: Mapping[str, str], file_values: Mapping[str, Any]) -> str:
    raw = _env_value(env, LOG_LEVEL_ENV_VAR)
    source = LOG_LEVEL_ENV_VAR
    if raw is None:
        file_value = file_values.get("log_level")
        if file_value is None:
            return DEFAULT_LOG_LEVEL
        if not isinstance(file_value, str):
            raise ConfigurationError(f"'log_level' in a config file must be a string, got {file_value!r}.")
        raw = file_value
        source = "log_level"

    level = raw.upper()
    if level not in LOG_LEVELS:
        allowed = ", ".join(sorted(LOG_LEVELS))
        raise ConfigurationError(f"{source} must be one of: {allowed}. Got {raw!r}.")
    return level


def _read_config_file(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    try:
        raw_bytes = config_path.read_bytes()
    except OSError as exc:
        raise ConfigurationError(f"Cannot read config file {config_path}: {exc}.") from exc

    try:
        parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigurationError(f"Config file {config_path} is not valid TOML: {exc}.") from exc

    unknown = sorted(set(parsed) - _CONFIG_KEYS)
    if unknown:
        allowed = ", ".join(sorted(_CONFIG_KEYS))
        raise ConfigurationError(
            f"Config file {config_path} has unsupported keys: {', '.join(unknown)}. Supported keys: {allowed}."
        )
    return parsed


def _env_value(env: Mapping[str, str], name: str) -> str | None:
    raw = env.get(name)
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        raise ConfigurationError(f"{name} is set but empty. Unset it or provide a value.")
    return stripped


def _require_absolute(path: Path, source: str) -> Path:
    if not path.is_absolute():
        raise ConfigurationError(f"{source} must be an absolute path, got {str(path)!r}.")
    return path
