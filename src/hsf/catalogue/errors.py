"""Errors raised by the content catalogue."""

from __future__ import annotations


class CatalogueError(Exception):
    """Base class for content-catalogue failures."""


class ContentRootError(CatalogueError):
    """The catalogue root is missing or not a directory."""


class ContentNotFoundError(CatalogueError):
    """A requested skill or challenge does not exist."""


class ContentValidationError(CatalogueError):
    """Content is malformed, fails schema validation, or references unsafe paths."""


class DuplicateContentError(CatalogueError):
    """Two entries declare the same identifier."""


__all__ = [
    "CatalogueError",
    "ContentNotFoundError",
    "ContentRootError",
    "ContentValidationError",
    "DuplicateContentError",
]
