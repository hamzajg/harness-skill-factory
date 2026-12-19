"""Named, allow-listed runner adapters for deterministic checks.

A challenge selects an adapter by name; it never supplies a shell fragment.
Adapters build argument arrays, run from a known directory, apply a timeout, and
bound the captured output. This is ordinary local subprocess execution, not a
hardened sandbox (see ADR-003): learner code runs on the learner's machine.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from hsf.domain.submission import CheckStatus
from hsf.runner.errors import AdapterNotFoundError

#: Maximum characters of stdout/stderr retained per run.
MAX_OUTPUT_CHARS = 20_000
#: How long the availability probe may take.
PROBE_TIMEOUT_SECONDS = 20
#: Seconds to wait for pytest's exit codes.
PYTEST_ALL_PASSED = 0
PYTEST_TESTS_FAILED = 1

_TRUNCATION_MARKER = "\n... [output truncated] ...\n"


@dataclass(frozen=True)
class CheckOutcome:
    """The raw result of one adapter run, before it is recorded as evidence."""

    adapter: str
    argv: tuple[str, ...]
    status: CheckStatus
    exit_code: int | None
    duration_seconds: float
    stdout: str
    stderr: str


class RunnerAdapter(Protocol):
    """A named, allow-listed way to execute a challenge's declared checks."""

    name: str

    def run(
        self,
        *,
        workspace: Path,
        cwd: Path,
        check_paths: Sequence[str],
        timeout_seconds: int,
    ) -> CheckOutcome:
        """Run ``check_paths`` from ``cwd`` against the code in ``workspace``."""
        ...


class PythonPytestAdapter:
    """Run declared pytest check files with the current Python interpreter.

    The checks execute from a caller-provided directory (a pristine copy of the
    canonical checks), while ``workspace`` is placed on ``PYTHONPATH`` so the
    checks can import the learner's code (ADR-004).
    """

    name: str = "python-pytest"

    def __init__(self, python_executable: str | None = None) -> None:
        self._python = python_executable if python_executable is not None else sys.executable

    @property
    def python_executable(self) -> str:
        return self._python

    def available(self) -> bool:
        """Return whether pytest can be imported by the configured interpreter."""
        try:
            completed = subprocess.run(
                [self._python, "-c", "import pytest"],
                capture_output=True,
                timeout=PROBE_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return completed.returncode == 0

    def run(
        self,
        *,
        workspace: Path,
        cwd: Path,
        check_paths: Sequence[str],
        timeout_seconds: int,
    ) -> CheckOutcome:
        argv = (self._python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *check_paths)

        if not self.available():
            return CheckOutcome(
                adapter=self.name,
                argv=argv,
                status="not_run",
                exit_code=None,
                duration_seconds=0.0,
                stdout="",
                stderr=(
                    "pytest is not available for the configured Python interpreter; "
                    "no checks were executed. Install pytest to run automated checks."
                ),
            )

        env = _child_environment(workspace)
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return CheckOutcome(
                adapter=self.name,
                argv=argv,
                status="error",
                exit_code=None,
                duration_seconds=time.monotonic() - started,
                stdout=bound_output(_decode(exc.stdout)),
                stderr=bound_output(f"The check timed out after {timeout_seconds}s.\n{_decode(exc.stderr)}"),
            )
        except OSError as exc:
            return CheckOutcome(
                adapter=self.name,
                argv=argv,
                status="not_run",
                exit_code=None,
                duration_seconds=time.monotonic() - started,
                stdout="",
                stderr=f"Could not start the check runner: {exc}",
            )

        return CheckOutcome(
            adapter=self.name,
            argv=argv,
            status=_status_for(completed.returncode),
            exit_code=completed.returncode,
            duration_seconds=time.monotonic() - started,
            stdout=bound_output(_decode(completed.stdout)),
            stderr=bound_output(_decode(completed.stderr)),
        )


class RunnerRegistry:
    """A closed set of supported adapters, addressed by name."""

    def __init__(self, adapters: Sequence[RunnerAdapter] = ()) -> None:
        self._adapters: dict[str, RunnerAdapter] = {adapter.name: adapter for adapter in adapters}

    def get(self, name: str) -> RunnerAdapter:
        """Return the adapter named ``name`` or raise :class:`AdapterNotFoundError`."""
        adapter = self._adapters.get(name)
        if adapter is None:
            supported = ", ".join(sorted(self._adapters)) or "none"
            raise AdapterNotFoundError(f"Unsupported runner adapter {name!r}. Supported adapters: {supported}.")
        return adapter

    def names(self) -> tuple[str, ...]:
        """Return the supported adapter names, sorted."""
        return tuple(sorted(self._adapters))


def default_registry(*, python_executable: str | None = None) -> RunnerRegistry:
    """Return the release's supported adapters.

    ``python_executable`` overrides the interpreter used to run Python checks,
    which keeps the adapter testable without depending on the host environment.
    """
    return RunnerRegistry([PythonPytestAdapter(python_executable)])


def bound_output(text: str, *, limit: int = MAX_OUTPUT_CHARS) -> str:
    """Trim ``text`` to ``limit`` characters, keeping both ends and a marker."""
    if len(text) <= limit:
        return text
    head = limit * 3 // 4
    tail = limit - head
    return f"{text[:head]}{_TRUNCATION_MARKER}{text[-tail:]}"


def _status_for(exit_code: int) -> CheckStatus:
    if exit_code == PYTEST_ALL_PASSED:
        return "passed"
    if exit_code == PYTEST_TESTS_FAILED:
        return "failed"
    return "error"


def _child_environment(workspace: Path) -> dict[str, str]:
    """Copy the environment, putting ``workspace`` first on ``PYTHONPATH``."""
    env = dict(os.environ)
    existing = env.get("PYTHONPATH")
    root = str(workspace)
    env["PYTHONPATH"] = root if not existing else f"{root}{os.pathsep}{existing}"
    return env


def _decode(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


__all__ = [
    "MAX_OUTPUT_CHARS",
    "CheckOutcome",
    "PythonPytestAdapter",
    "RunnerAdapter",
    "RunnerRegistry",
    "bound_output",
    "default_registry",
]
