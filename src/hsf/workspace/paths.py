"""Workspace path confinement shared by provisioning, execution, and capture.

Every learner path the runtime touches must resolve inside the configured
workspace root. Centralising the check keeps the rule identical across the
modules that read or write learner files.
"""

from __future__ import annotations

from pathlib import Path

from hsf.workspace.errors import WorkspacePathError


def confine_to_root(root: Path, path: Path) -> Path:
    """Resolve ``path`` and reject anything outside ``root``."""
    resolved_root = root.resolve()
    resolved = path.resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise WorkspacePathError(f"Workspace path {path} is outside the configured workspace root {resolved_root}.")
    return resolved


__all__ = ["confine_to_root"]
