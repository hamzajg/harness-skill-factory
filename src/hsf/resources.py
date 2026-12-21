"""Locations of bundled canonical content and published schemas.

In a source checkout both live next to the package at the repository root. In an
installed wheel they are bundled inside the package under ``hsf/_bundled`` so a
clean install can browse and validate content without a repository checkout.
Resolution never depends on the current working directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

PACKAGE_DIR: Final = Path(__file__).resolve().parent
REPOSITORY_ROOT: Final = PACKAGE_DIR.parents[1]

BUNDLED_DIRNAME: Final = "_bundled"
CONTENT_DIRNAME: Final = "content"
SCHEMAS_DIRNAME: Final = "schemas"


def _bundled_root() -> Path:
    return PACKAGE_DIR / BUNDLED_DIRNAME


def content_root() -> Path:
    """Return the default canonical content root."""
    bundled = _bundled_root() / CONTENT_DIRNAME
    if bundled.is_dir():
        return bundled
    return REPOSITORY_ROOT / CONTENT_DIRNAME


def schemas_dir() -> Path:
    """Return the directory holding the published JSON Schemas."""
    bundled = _bundled_root() / SCHEMAS_DIRNAME
    if bundled.is_dir():
        return bundled
    return REPOSITORY_ROOT / SCHEMAS_DIRNAME
