"""Diagnostics helper: consistent logging plus secret redaction.

Values are redacted by key name before they are logged. This is a guard rail for
the common case, not a substitute for never loading secrets in the first place.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Mapping
from typing import Final

from hsf.config.settings import LOG_LEVELS, ConfigurationError

SECRET_KEY_PATTERN: Final = re.compile(
    r"key|token|secret|password|passwd|credential|authorization|bearer",
    re.IGNORECASE,
)
REDACTED: Final = "***redacted***"
LOG_FORMAT: Final = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def is_secret_key(name: str) -> bool:
    """Return ``True`` when a configuration or metadata key names a secret."""
    return bool(SECRET_KEY_PATTERN.search(name))


def redact_mapping(values: Mapping[str, object]) -> dict[str, str]:
    """Return a loggable copy of ``values`` with secret-like entries masked."""
    return {key: REDACTED if is_secret_key(key) else str(value) for key, value in values.items()}


def configure_logging(level: str) -> None:
    """Configure root logging on stderr using a validated level name."""
    normalised = level.upper()
    if normalised not in LOG_LEVELS:
        allowed = ", ".join(sorted(LOG_LEVELS))
        raise ConfigurationError(f"Unknown log level {level!r}. Expected one of: {allowed}.")
    logging.basicConfig(level=normalised, format=LOG_FORMAT, stream=sys.stderr, force=True)


def get_logger(name: str) -> logging.Logger:
    """Return the namespaced logger for a module."""
    return logging.getLogger(name)
