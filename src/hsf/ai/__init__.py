"""Infrastructure adapters for the optional AI provider port (M6).

The application depends only on :class:`hsf.application.ports.AiProvider`. This
package holds the replaceable, concrete adapters that satisfy it, so no SDK or
network detail ever reaches :mod:`hsf.application` or :mod:`hsf.domain`.
"""

from __future__ import annotations

from hsf.ai.openai_compatible import OpenAiCompatibleProvider, build_provider

__all__ = ["OpenAiCompatibleProvider", "build_provider"]
