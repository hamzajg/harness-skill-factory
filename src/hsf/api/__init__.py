"""Local REST delivery adapter for HSF (M4.5).

The web framework (FastAPI/uvicorn) is an optional dependency (``hsf[serve]``)
and is imported only by :mod:`hsf.api.app` and :mod:`hsf.api.server`. This package
initialiser deliberately imports nothing, so ``hsf.cli.serve`` can read the bind
defaults from :mod:`hsf.api.binding` without loading the optional web stack.
"""

from __future__ import annotations

__all__: list[str] = []
