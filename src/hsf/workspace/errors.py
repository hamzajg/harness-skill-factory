"""Errors raised while provisioning and confining learner workspaces."""

from __future__ import annotations


class WorkspaceError(Exception):
    """Base class for workspace provisioning failures."""


class WorkspacePathError(WorkspaceError):
    """Raised when a workspace path would escape the configured workspace root."""


__all__ = ["WorkspaceError", "WorkspacePathError"]
