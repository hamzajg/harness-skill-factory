"""Automated guard for the dependency direction the architecture promises (M4.3).

These tests read the shipped source with :mod:`ast` and fail if a layer reaches
across a boundary it must not cross:

* application service modules never import a delivery framework, the concrete
  SQLite driver, or the concrete persistence adapters (acceptance 1);
* domain modules stay pure - only the standard library and ``hsf.domain`` itself
  (acceptance 2);
* concrete persistence is reached only from the composition root
  (:mod:`hsf.runtime`) and the persistence package itself (acceptance 3 and 8);
* the optional MCP SDK couples only to the MCP adapter package, and importing
  the CLI never imports it, so the standalone CLI has no startup coupling to an
  optional delivery dependency (M4.4 acceptance 9);
* likewise, the optional web framework (``hsf[serve]``) couples only to the REST
  adapter package, and importing the CLI never imports it (M4.5 acceptance 8).

They use the standard library only, so guarding the boundary adds no dependency.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import hsf

_PACKAGE_DIR = Path(hsf.__file__).resolve().parent
_COMPOSITION_ROOT = "hsf.runtime"

#: Delivery frameworks and the concrete SQLite driver that must stay behind
#: ports/adapters in the domain and application layers (ADR-006, M4.3).
_INFRASTRUCTURE_ROOTS = frozenset({"typer", "rich", "fastapi", "mcp", "jinja2", "sqlite3"})

#: Packages the application layer must not reach into directly. The concrete
#: SQLite repositories live in ``hsf.persistence``; the Typer adapter is ``hsf.cli``.
_APPLICATION_FORBIDDEN_PREFIXES = ("hsf.persistence", "hsf.cli")


@dataclass(frozen=True)
class _Module:
    """One shipped module and the dotted names it imports."""

    name: str
    imports: tuple[str, ...]


def _module_name(path: Path) -> str:
    relative = path.relative_to(_PACKAGE_DIR).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(["hsf", *parts])


def _imported_names(path: Path) -> tuple[str, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
            found.add(node.module)
    return tuple(sorted(found))


def _shipped_modules() -> tuple[_Module, ...]:
    paths = sorted(_PACKAGE_DIR.rglob("*.py"))
    return tuple(_Module(name=_module_name(path), imports=_imported_names(path)) for path in paths)


def _infrastructure_root(name: str) -> str | None:
    root = name.split(".", 1)[0]
    return root if root in _INFRASTRUCTURE_ROOTS else None


def test_application_does_not_import_delivery_or_concrete_infrastructure() -> None:
    violations = []
    for module in _shipped_modules():
        if not module.name.startswith("hsf.application"):
            continue
        for imported in module.imports:
            if _infrastructure_root(imported) is not None or imported.startswith(_APPLICATION_FORBIDDEN_PREFIXES):
                violations.append(f"{module.name} imports {imported!r}")
    assert not violations, "Application layer must stay behind ports: " + "; ".join(violations)


def test_domain_does_not_import_infrastructure_or_other_layers() -> None:
    violations = []
    for module in _shipped_modules():
        if not module.name.startswith("hsf.domain"):
            continue
        for imported in module.imports:
            crosses_layer = imported.startswith("hsf.") and not imported.startswith("hsf.domain")
            if _infrastructure_root(imported) is not None or crosses_layer:
                violations.append(f"{module.name} imports {imported!r}")
    assert not violations, "Domain must stay free of infrastructure and other layers: " + "; ".join(violations)


def test_concrete_persistence_is_only_reached_from_the_composition_root() -> None:
    violations = []
    for module in _shipped_modules():
        if module.name.startswith("hsf.persistence") or module.name == _COMPOSITION_ROOT:
            continue
        for imported in module.imports:
            if imported.startswith("hsf.persistence"):
                violations.append(f"{module.name} imports {imported!r}")
    assert not violations, "Only the composition root may import concrete persistence: " + "; ".join(violations)


def test_cli_delegates_to_the_runtime_composition_root() -> None:
    session = next(module for module in _shipped_modules() if module.name == "hsf.cli.session")
    assert "hsf.runtime" in session.imports


def test_only_the_mcp_adapter_imports_the_mcp_sdk() -> None:
    """The optional MCP SDK couples to the MCP adapter package and nowhere else."""
    offenders = [
        module.name
        for module in _shipped_modules()
        if not module.name.startswith("hsf.mcp")
        and any(_infrastructure_root(imported) == "mcp" for imported in module.imports)
    ]
    assert not offenders, "Only hsf.mcp may import the MCP SDK: " + "; ".join(offenders)


def test_importing_the_cli_does_not_import_the_mcp_sdk() -> None:
    """M4.4 acceptance 9: ordinary CLI startup is free of the optional SDK.

    This runs in a subprocess because this test module itself may have imported
    the SDK elsewhere; a fresh interpreter isolates the startup path.
    """
    outcome = subprocess.run(
        [sys.executable, "-c", "import hsf.cli.app, sys; print('mcp' in sys.modules)"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert outcome.stdout.strip() == "False"


def test_only_the_rest_adapter_imports_the_web_framework() -> None:
    """The optional FastAPI web framework couples to the REST adapter and nowhere else."""
    offenders = [
        module.name
        for module in _shipped_modules()
        if not module.name.startswith("hsf.api")
        and any(_infrastructure_root(imported) == "fastapi" for imported in module.imports)
    ]
    assert not offenders, "Only hsf.api may import the web framework: " + "; ".join(offenders)


def test_importing_the_cli_does_not_import_the_web_framework() -> None:
    """M4.5 acceptance 8: ordinary CLI startup is free of the optional web stack.

    ``hsf serve`` imports FastAPI/uvicorn lazily, so importing the CLI (and thus
    every other command) must not pull them in. A fresh interpreter isolates the
    startup path from this test module's own imports.
    """
    outcome = subprocess.run(
        [sys.executable, "-c", "import hsf.cli.app, sys; print('fastapi' in sys.modules)"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert outcome.stdout.strip() == "False"
