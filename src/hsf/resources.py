"""Locations of bundled canonical content, published schemas, and the web UI.

In a source checkout these live next to the package at the repository root. In an
installed wheel the content and schemas are bundled inside the package under
``hsf/_bundled`` so a clean install can browse and validate content without a
repository checkout. Resolution never depends on the current working directory.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

PACKAGE_DIR: Final = Path(__file__).resolve().parent
REPOSITORY_ROOT: Final = PACKAGE_DIR.parents[1]

BUNDLED_DIRNAME: Final = "_bundled"
CONTENT_DIRNAME: Final = "content"
SCHEMAS_DIRNAME: Final = "schemas"
WEB_DIRNAME: Final = "web"

#: Environment override for the built web UI directory (for example ``web/dist``).
WEB_ROOT_ENV_VAR: Final = "HSF_WEB_ROOT"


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


def web_root() -> Path:
    """Return the built web UI directory.

    Precedence is ``HSF_WEB_ROOT``, then a bundled copy inside the package, then
    the repository's ``web/dist`` directory. The directory may not exist yet when
    the frontend has not been built; the REST API still works without it.
    """
    override = os.environ.get(WEB_ROOT_ENV_VAR)
    if override is not None and override.strip():
        return Path(override.strip()).expanduser()
    bundled = _bundled_root() / WEB_DIRNAME
    if bundled.is_dir():
        return bundled
    return REPOSITORY_ROOT / "web" / "dist"
