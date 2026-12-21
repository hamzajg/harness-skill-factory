"""Optional AI-provider configuration (M6).

AI is optional. This module resolves a provider configuration from the
environment only: nothing here is written to ``config.toml`` and nothing here is
persisted, so an API key can never end up in the progress database, assignment
metadata, a report, or a submission snapshot (AGENTS.md). When the provider
variable is unset, :func:`load_ai_settings` returns ``None`` and every
deterministic workflow runs unchanged.

The returned :class:`AiSettings` keeps the key in memory for the lifetime of the
process only. Its ``repr`` is redacted, so an accidental log or traceback never
prints the secret.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from hsf.config.settings import ConfigurationError

#: Environment variables that configure the optional provider.
AI_PROVIDER_ENV_VAR: Final = "HSF_AI_PROVIDER"
AI_MODEL_ENV_VAR: Final = "HSF_AI_MODEL"
AI_BASE_URL_ENV_VAR: Final = "HSF_AI_BASE_URL"
AI_API_KEY_ENV_VAR: Final = "HSF_AI_API_KEY"

#: Default endpoint for an OpenAI-compatible provider.
DEFAULT_AI_BASE_URL: Final = "https://api.openai.com/v1"

#: The provider kind HSF ships an adapter for in M6.
SUPPORTED_AI_PROVIDERS: Final = frozenset({"openai-compatible"})


@dataclass(frozen=True)
class AiSettings:
    """Resolved, in-memory AI-provider configuration (never persisted).

    ``api_key`` is held as a private field and never included in the value's
    representation, so it cannot leak through logging or an error message.
    """

    provider: str
    model: str
    base_url: str
    api_key: str | None = field(default=None, repr=False)

    def __repr__(self) -> str:
        return (
            f"AiSettings(provider={self.provider!r}, model={self.model!r}, "
            f"base_url={self.base_url!r}, api_key=<redacted>)"
        )


def load_ai_settings(env: Mapping[str, str] | None = None) -> AiSettings | None:
    """Return the optional AI configuration, or ``None`` when AI is not configured.

    A configured-but-incomplete or unsupported provider raises
    :class:`~hsf.config.settings.ConfigurationError` so a misconfiguration is
    reported plainly instead of silently disabling AI.
    """
    resolved = os.environ if env is None else env
    raw_provider = _clean(resolved.get(AI_PROVIDER_ENV_VAR))
    if raw_provider is None:
        return None

    if raw_provider not in SUPPORTED_AI_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_AI_PROVIDERS))
        raise ConfigurationError(f"{AI_PROVIDER_ENV_VAR} must be one of: {supported}. Got {raw_provider!r}.")

    model = _clean(resolved.get(AI_MODEL_ENV_VAR))
    if model is None:
        raise ConfigurationError(
            f"{AI_PROVIDER_ENV_VAR} is set but {AI_MODEL_ENV_VAR} is empty. "
            "Set the model identifier (for example 'gpt-4o-mini') or unset the provider."
        )

    base_url = _clean(resolved.get(AI_BASE_URL_ENV_VAR)) or DEFAULT_AI_BASE_URL
    api_key = _clean(resolved.get(AI_API_KEY_ENV_VAR))
    return AiSettings(provider=raw_provider, model=model, base_url=base_url.rstrip("/"), api_key=api_key)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


__all__ = [
    "AI_API_KEY_ENV_VAR",
    "AI_BASE_URL_ENV_VAR",
    "AI_MODEL_ENV_VAR",
    "AI_PROVIDER_ENV_VAR",
    "DEFAULT_AI_BASE_URL",
    "SUPPORTED_AI_PROVIDERS",
    "AiSettings",
    "load_ai_settings",
]
