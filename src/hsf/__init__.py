"""Harness Skill Factory: a local-first engineering practice CLI.

The package is laid out so that domain and application code never import a CLI
framework, database driver, template engine, or LLM SDK directly. Those stay
behind ports and adapters, as required by ``ARCHITECTURE.md``.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.1.0"
