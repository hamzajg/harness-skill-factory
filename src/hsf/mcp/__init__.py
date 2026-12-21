"""MCP delivery adapter exposing HSF learning-lifecycle capabilities.

This package is the Model Context Protocol surface over the existing HSF
application use cases. It contains no progression, persistence, or assessment
business logic: every tool and resource validates its inputs and delegates to
the shared composition root in :mod:`hsf.runtime`.

Importing this package does **not** import the ``mcp`` SDK. The SDK is an
optional dependency (``hsf[mcp]``) that is imported lazily by the ``hsf mcp
serve`` command and by :mod:`hsf.mcp.server`, so ordinary CLI commands never pay
its startup cost (M4.4 acceptance 9).
"""

from __future__ import annotations

__all__: list[str] = []
