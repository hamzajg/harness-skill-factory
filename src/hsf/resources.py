"""Locations of repository-bundled resources.

The canonical content catalogue and the published JSON Schemas live next to the
package in the repository, not inside the importable package. Packaging them for
distribution is a later concern (see ``ROADMAP.md``); for now both are resolved
relative to this file so behaviour does not depend on the working directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

PACKAGE_DIR: Final = Path(__file__).resolve().parent
REPOSITORY_ROOT: Final = PACKAGE_DIR.parents[1]

CONTENT_DIRNAME: Final = "content"
SCHEMAS_DIRNAME: Final = "schemas"


def content_root() -> Path:
    """Return the default canonical content root."""
    return REPOSITORY_ROOT / CONTENT_DIRNAME


def schemas_dir() -> Path:
    """Return the directory holding the published JSON Schemas."""
    return REPOSITORY_ROOT / SCHEMAS_DIRNAME
