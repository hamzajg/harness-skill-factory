"""Layer-neutral primitives shared by the domain and its callers.

Timestamps and opaque identifiers are generated here, once, so every layer
formats them identically. This module imports only the standard library, so any
layer may use it without crossing a boundary.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime


def utc_now() -> str:
    """Return the current time as an ISO-8601 UTC timestamp."""
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    """Return a fresh opaque identifier of the form ``<prefix>-<hex>``."""
    return f"{prefix}-{uuid.uuid4().hex}"


__all__ = ["new_id", "utc_now"]
