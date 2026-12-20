"""A stdlib-only AI provider adapter for an OpenAI-compatible chat endpoint (M6).

This is the one end-to-end provider HSF ships. It is intentionally built on the
standard library (``urllib``) so enabling AI adds no third-party dependency and
no import root that would change the architecture guard. All network access and
error translation are confined to this module: the application sees only the
:class:`~hsf.application.ports.AiProvider` port and the typed
:class:`~hsf.application.errors.AiProviderError`.

The configuration (including the API key) is supplied by
:mod:`hsf.config.ai` and read from the environment only. The key signs the
request in memory and is never returned by :meth:`name`/:meth:`model`, never put
in an error message, and never persisted.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import IO, Any, cast

from hsf.application.errors import AiProviderError
from hsf.application.ports import AiProvider
from hsf.config.ai import AiSettings
from hsf.domain.ai import AiCompletionRequest, AiCompletionResponse

#: Signature of the seam used to perform the HTTP call, so a test can inject a
#: canned response without touching the network.
_Opener = Callable[[urllib.request.Request, float], IO[bytes]]


class OpenAiCompatibleProvider:
    """An :class:`AiProvider` over an OpenAI-compatible ``/chat/completions`` API.

    It satisfies the port structurally, so binding a different provider never
    changes a use case. The adapter never logs prompt or response text, so learner
    source is not written to a log by enabling AI.
    """

    def __init__(self, settings: AiSettings, *, opener: _Opener | None = None) -> None:
        self._settings = settings
        self._opener: _Opener = opener if opener is not None else _urlopen

    def name(self) -> str:
        """Return the provider's non-secret name (provenance)."""
        return self._settings.provider

    def model(self) -> str:
        """Return the configured model identifier (provenance)."""
        return self._settings.model

    def complete(self, request: AiCompletionRequest) -> AiCompletionResponse:
        """Perform one bounded chat completion, or raise ``AiProviderError``."""
        payload = {
            "model": self._settings.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "max_tokens": request.max_output_tokens,
            "temperature": 0,
        }
        body = json.dumps(payload).encode("utf-8")
        http_request = urllib.request.Request(
            f"{self._settings.base_url}/chat/completions",
            data=body,
            method="POST",
            headers=self._headers(),
        )
        try:
            with self._opener(http_request, request.timeout_seconds) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # Never echo the response body: it may contain provider-side detail
            # about the request. The status code is enough to act on.
            raise AiProviderError(f"AI provider {self.name()!r} returned HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AiProviderError(f"AI provider {self.name()!r} request failed: {exc}.") from exc
        return AiCompletionResponse(text=self._extract_text(raw))

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._settings.api_key:
            headers["Authorization"] = f"Bearer {self._settings.api_key}"
        return headers

    def _extract_text(self, raw: bytes) -> str:
        try:
            decoded: Any = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AiProviderError(f"AI provider {self.name()!r} returned a non-JSON response.") from exc
        try:
            content = decoded["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AiProviderError(
                f"AI provider {self.name()!r} returned a response without a chat completion."
            ) from exc
        if not isinstance(content, str):
            raise AiProviderError(f"AI provider {self.name()!r} returned a non-text completion.")
        return content


def _urlopen(request: urllib.request.Request, timeout: float) -> IO[bytes]:
    return cast("IO[bytes]", urllib.request.urlopen(request, timeout=timeout))


def build_provider(settings: AiSettings | None) -> AiProvider | None:
    """Return the adapter for ``settings``, or ``None`` when AI is not configured.

    The provider kind is already validated by
    :func:`hsf.config.ai.load_ai_settings`, so this only constructs the adapter.
    """
    if settings is None:
        return None
    return OpenAiCompatibleProvider(settings)


__all__ = ["OpenAiCompatibleProvider", "build_provider"]
