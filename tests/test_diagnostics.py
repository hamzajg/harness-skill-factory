from __future__ import annotations

from pathlib import Path

import pytest

from hsf.config.settings import ConfigurationError
from hsf.diagnostics import REDACTED, configure_logging, get_logger, is_secret_key, redact_mapping


@pytest.mark.parametrize("key", ["api_key", "API_KEY", "Authorization", "GITHUB_TOKEN", "password", "client_secret"])
def test_secret_like_keys_are_detected(key: str) -> None:
    assert is_secret_key(key)


@pytest.mark.parametrize("key", ["home_dir", "log_level", "workspace_root", "profile_id", "adapter"])
def test_ordinary_keys_are_not_treated_as_secrets(key: str) -> None:
    assert not is_secret_key(key)


def test_redact_mapping_masks_secrets_and_stringifies_the_rest(tmp_path: Path) -> None:
    redacted = redact_mapping({"log_level": "INFO", "api_key": "sk-live-123", "home_dir": tmp_path})

    assert redacted == {"log_level": "INFO", "api_key": REDACTED, "home_dir": str(tmp_path)}


def test_redact_mapping_returns_a_new_mapping() -> None:
    original = {"api_key": "sk-live-123"}

    redacted = redact_mapping(original)

    assert redacted == {"api_key": REDACTED}
    assert original == {"api_key": "sk-live-123"}


def test_configure_logging_accepts_a_valid_level() -> None:
    configure_logging("debug")


def test_configure_logging_rejects_an_unknown_level() -> None:
    with pytest.raises(ConfigurationError, match="Unknown log level"):
        configure_logging("verbose")


def test_get_logger_returns_a_namespaced_logger() -> None:
    assert get_logger("hsf.tests").name == "hsf.tests"
