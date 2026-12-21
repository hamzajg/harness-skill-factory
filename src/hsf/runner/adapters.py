"""Named, allow-listed runner adapters for deterministic checks.

A challenge selects an adapter by name; it never supplies a shell fragment.
Adapters build argument arrays, run from a known directory, apply a timeout, and
bound the captured output while it is streamed. They run with a deliberately
minimal environment: the child never inherits the caller's full environment, so
cloud tokens, SSH agent sockets, registry credentials, and API keys are not
exposed to challenge code.

This is ordinary local subprocess execution, not a hardened sandbox (ADR-003).
The controls here are portable best-effort ones: a wall-clock timeout, bounded
output capture, process-group termination on POSIX, and a minimal environment.
They do **not** provide CPU, memory, filesystem, or network isolation, and a
determined process can still escape the process group or fork. Treat challenge
and learner code as untrusted.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Thread
from typing import IO, Final, Protocol

from hsf.artifacts.errors import UnsafeArtifactPathError
from hsf.artifacts.snapshot import safe_relative
from hsf.domain.models import Environment
from hsf.domain.submission import CheckStatus
from hsf.runner.errors import AdapterNotFoundError
from hsf.workspace.paths import confine_to_root

#: Maximum characters of stdout/stderr retained per run.
MAX_OUTPUT_CHARS = 20_000
#: How long the availability probe may take.
PROBE_TIMEOUT_SECONDS = 20
#: How long to wait for a terminated process (and its readers) to wind down.
TERMINATE_GRACE_SECONDS = 5
#: Seconds to wait for pytest's exit codes.
PYTEST_ALL_PASSED = 0
PYTEST_TESTS_FAILED = 1
#: Path prefix and class-name rule for canonical Maven test sources.
_MAVEN_TEST_ROOT: Final = "src/test/java/"
_JAVA_TEST_CLASS_RE: Final = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
_JAVA_VERSION_RE: Final = re.compile(r"Java version:\s*(\d+)")

#: Environment variables forwarded to a challenge process, unchanged.
#:
#: This is an allowlist, not a denylist: anything not named here is dropped, so
#: credentials injected via the environment (``AWS_*``, ``GITHUB_TOKEN``,
#: ``OPENAI_API_KEY``, ``SSH_AUTH_SOCK``, and similar) are never inherited.
#: ``PATH`` locates the interpreter/executables; ``HOME``/``USERPROFILE`` and the
#: locale/tmp variables are needed by common tooling; ``SYSTEMROOT``, ``SYSTEMDRIVE``,
#: and ``PATHEXT`` are required for process creation on Windows.
ENVIRONMENT_ALLOWLIST: Final = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "JAVA_HOME",
    "TMPDIR",
    "TEMP",
    "TMP",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "PATHEXT",
    "USERPROFILE",
)

_TRUNCATION_MARKER = "\n... [output truncated] ...\n"
_READ_CHUNK_BYTES = 4096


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
    #: The declared ecosystem this adapter serves (ADR-008), for example ``python``.
    ecosystem: str

    def available(self) -> bool:
        """Return whether this adapter's runtime is usable on the current machine."""
        ...

    def run(
        self,
        *,
        workspace: Path,
        cwd: Path,
        check_paths: Sequence[str],
        timeout_seconds: int,
        environment: Environment | None = None,
    ) -> CheckOutcome:
        """Run ``check_paths`` from ``cwd`` against the code in ``workspace``."""
        ...


class PythonPytestAdapter:
    """Run declared pytest check files with the current Python interpreter.

    The checks execute from a caller-provided directory (a pristine copy of the
    canonical checks), while ``workspace`` is placed on ``PYTHONPATH`` so the
    checks can import the learner's code (ADR-004). The child runs with the
    minimal :data:`ENVIRONMENT_ALLOWLIST` environment plus explicit interpreter
    settings, never the caller's full environment.
    """

    name: str = "python-pytest"
    ecosystem: str = "python"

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
                env=base_environment(),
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
        environment: Environment | None = None,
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

        started = time.monotonic()
        try:
            result = _execute(
                argv,
                cwd=cwd,
                env=child_environment(workspace),
                timeout_seconds=timeout_seconds,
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
        duration = time.monotonic() - started

        if result.timed_out:
            return CheckOutcome(
                adapter=self.name,
                argv=argv,
                status="error",
                exit_code=None,
                duration_seconds=duration,
                stdout=result.stdout,
                stderr=bound_output(f"The check timed out after {timeout_seconds}s.\n{result.stderr}"),
            )

        exit_code = result.exit_code
        return CheckOutcome(
            adapter=self.name,
            argv=argv,
            status="error" if exit_code is None else _status_for(exit_code),
            exit_code=exit_code,
            duration_seconds=duration,
            stdout=result.stdout,
            stderr=result.stderr,
        )


class JavaMavenJunitAdapter:
    """Run canonical JUnit test sources in a Maven project (ADR-008).

    The adapter owns every command phase. It probes ``mvn -v``, checks the Java
    version against the declared minimum, copies canonical check sources from
    ``cwd`` into the clean workspace image under ``src/test/java``, and runs
    ``mvn test`` restricted to the declared test classes. Offline mode is the
    default; a missing toolchain or dependency cache yields ``not_run`` or
    ``error``, never ``passed``. Maven plugins and the build execute with the
    learner's permissions; this is not a sandbox (ADR-003).
    """

    name: str = "java-maven-junit"
    ecosystem: str = "java-maven"

    def __init__(self, maven_executable: str | None = None) -> None:
        self._maven = maven_executable if maven_executable is not None else "mvn"

    def _probe(self) -> _ExecutionResult | None:
        """Run ``mvn -v`` and return its result, or ``None`` if it cannot start."""
        try:
            return _execute(
                (self._maven, "-v"),
                cwd=Path.cwd(),
                env=base_environment(),
                timeout_seconds=PROBE_TIMEOUT_SECONDS,
            )
        except OSError:
            return None

    def available(self) -> bool:
        """Return whether ``mvn -v`` succeeds on this machine."""
        probe = self._probe()
        return probe is not None and probe.exit_code == 0

    def run(
        self,
        *,
        workspace: Path,
        cwd: Path,
        check_paths: Sequence[str],
        timeout_seconds: int,
        environment: Environment | None = None,
    ) -> CheckOutcome:
        offline = True if environment is None else environment.offline
        required_java = None if environment is None else environment.toolchain_version
        test_classes = _maven_test_classes(check_paths)
        argv = (
            self._maven,
            "-B",
            *(("-o",) if offline else ()),
            "-Dstyle.color=never",
            *(("-Dtest=" + ",".join(test_classes),) if test_classes else ()),
            "-DfailIfNoTests=true",
            "test",
        )

        def result(
            status: CheckStatus,
            *,
            exit_code: int | None = None,
            duration: float = 0.0,
            stdout: str = "",
            stderr: str = "",
        ) -> CheckOutcome:
            return CheckOutcome(
                adapter=self.name,
                argv=argv,
                status=status,
                exit_code=exit_code,
                duration_seconds=duration,
                stdout=stdout,
                stderr=stderr,
            )

        if test_classes is None:
            return result(
                "error",
                stderr=(
                    "The java-maven-junit adapter only runs Java test sources under "
                    "'src/test/java/' with a valid class file name."
                ),
            )

        probe = self._probe()
        if probe is None or probe.exit_code != 0:
            return result(
                "not_run",
                stderr=(
                    f"Maven executable {self._maven!r} is not available. Install Maven and put 'mvn' on PATH "
                    "to run this challenge's checks."
                ),
            )
        if required_java is not None:
            match = _JAVA_VERSION_RE.search(f"{probe.stdout}\n{probe.stderr}")
            if match is None or int(match.group(1)) < int(required_java):
                found = match.group(1) if match is not None else "unknown"
                return result(
                    "not_run",
                    stderr=(
                        f"This challenge requires Java {required_java} or newer; Maven reports Java version "
                        f"{found}. Select a newer JDK and retry."
                    ),
                )

        try:
            _place_canonical_checks(workspace, cwd, check_paths)
        except OSError as exc:
            return result("error", stderr=f"Could not stage the canonical Java tests into the workspace image: {exc}")

        started = time.monotonic()
        try:
            execution = _execute(argv, cwd=workspace, env=base_environment(), timeout_seconds=timeout_seconds)
        except OSError as exc:
            return result("not_run", duration=time.monotonic() - started, stderr=f"Could not start Maven: {exc}")
        duration = time.monotonic() - started

        if execution.timed_out:
            return result(
                "error",
                duration=duration,
                stdout=execution.stdout,
                stderr=bound_output(f"The check timed out after {timeout_seconds}s.\n{execution.stderr}"),
            )

        exit_code = execution.exit_code
        if exit_code != 0 and offline and _looks_like_offline_missing_dependency(execution):
            return result(
                "error",
                exit_code=exit_code,
                duration=duration,
                stdout=execution.stdout,
                stderr=bound_output(
                    "Maven could not resolve dependencies in offline mode. Prepare the local Maven repository "
                    "cache, or set environment.offline to false and run with consent.\n" + execution.stderr
                ),
            )

        return result(
            "error" if exit_code is None else _status_for(exit_code),
            exit_code=exit_code,
            duration=duration,
            stdout=execution.stdout,
            stderr=execution.stderr,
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
    return RunnerRegistry([PythonPytestAdapter(python_executable), JavaMavenJunitAdapter()])


def base_environment() -> dict[str, str]:
    """Return the minimal environment shared by probes and challenge processes.

    Only allow-listed variables are forwarded, plus explicit, deterministic
    interpreter settings that stop bytecode and user-site packages from leaking
    into or out of the run.
    """
    env = {name: os.environ[name] for name in ENVIRONMENT_ALLOWLIST if name in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def child_environment(workspace: Path) -> dict[str, str]:
    """Return the minimal environment for a challenge process.

    ``workspace`` is the *only* entry on ``PYTHONPATH``; any inherited
    ``PYTHONPATH`` is deliberately dropped so a challenge cannot import code from
    an arbitrary directory the caller happened to have configured.
    """
    env = base_environment()
    env["PYTHONPATH"] = str(workspace)
    return env


def bound_output(text: str, *, limit: int = MAX_OUTPUT_CHARS) -> str:
    """Trim ``text`` to ``limit`` characters, keeping both ends and a marker."""
    if len(text) <= limit:
        return text
    head = limit * 3 // 4
    tail = limit - head
    return f"{text[:head]}{_TRUNCATION_MARKER}{text[-tail:]}"


@dataclass(frozen=True)
class _ExecutionResult:
    """The bounded result of a streamed subprocess run."""

    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool


def _execute(
    argv: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_seconds: int,
    limit_chars: int = MAX_OUTPUT_CHARS,
) -> _ExecutionResult:
    """Run ``argv`` with bounded output capture and a hard wall-clock timeout.

    Output is read from pipes on background threads and retained only up to
    ``limit_chars``; the excess is drained and discarded rather than buffered
    unboundedly. On timeout the whole process group is killed (POSIX) so a
    descendant cannot keep running, and ``KeyboardInterrupt`` triggers the same
    cleanup before propagating.
    """
    process = _spawn(argv, cwd=cwd, env=env)
    assert process.stdout is not None and process.stderr is not None
    out_sink: list[tuple[str, bool]] = []
    err_sink: list[tuple[str, bool]] = []
    readers = (
        Thread(target=_read_bounded, args=(process.stdout, limit_chars, out_sink), daemon=True),
        Thread(target=_read_bounded, args=(process.stderr, limit_chars, err_sink), daemon=True),
    )
    for reader in readers:
        reader.start()

    timed_out = False
    try:
        exit_code: int | None = process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process(process)
        exit_code = None
    except KeyboardInterrupt:
        _terminate_process(process)
        _join_readers(readers)
        raise

    _join_readers(readers)
    stdout, out_truncated = _sink_text(out_sink)
    stderr, err_truncated = _sink_text(err_sink)
    return _ExecutionResult(
        exit_code=exit_code,
        stdout=_mark_truncation(stdout, out_truncated),
        stderr=_mark_truncation(stderr, err_truncated),
        timed_out=timed_out,
    )


def _spawn(argv: Sequence[str], *, cwd: Path, env: dict[str, str]) -> subprocess.Popen[bytes]:
    """Start the child in its own session/group so it can be terminated as a unit."""
    creationflags = 0
    if os.name != "posix":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(
        list(argv),
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=os.name == "posix",
        creationflags=creationflags,
    )


def _read_bounded(stream: IO[bytes], limit_chars: int, sink: list[tuple[str, bool]]) -> None:
    """Read ``stream`` to EOF, retaining at most ``limit_chars`` decoded characters."""
    pieces: list[str] = []
    retained = 0
    truncated = False
    try:
        while True:
            chunk = stream.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            text = chunk.decode("utf-8", errors="replace")
            if retained < limit_chars:
                remaining = limit_chars - retained
                pieces.append(text[:remaining])
                retained += min(len(text), remaining)
                if len(text) > remaining:
                    truncated = True
            else:
                truncated = True
    except (OSError, ValueError):
        pass
    finally:
        with contextlib.suppress(OSError):
            stream.close()
    sink.append(("".join(pieces), truncated))


def _terminate_process(process: subprocess.Popen[bytes]) -> None:
    """Best-effort termination of the process and, on POSIX, its whole group."""
    if process.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            process.kill()
    else:
        process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):  # pragma: no cover - kill should not hang
        process.wait(timeout=TERMINATE_GRACE_SECONDS)


def _join_readers(readers: Sequence[Thread]) -> None:
    for reader in readers:
        reader.join(timeout=TERMINATE_GRACE_SECONDS)


def _sink_text(sink: list[tuple[str, bool]]) -> tuple[str, bool]:
    return sink[0] if sink else ("", False)


def _mark_truncation(text: str, truncated: bool) -> str:
    return f"{text}{_TRUNCATION_MARKER}" if truncated else text


def _maven_test_classes(check_paths: Sequence[str]) -> tuple[str, ...] | None:
    """Return the simple test class names for declared Java check paths, or ``None``."""
    if not check_paths:
        return None
    classes: list[str] = []
    for relative in check_paths:
        try:
            safe = safe_relative(relative).as_posix()
        except UnsafeArtifactPathError:
            return None
        if not safe.startswith(_MAVEN_TEST_ROOT) or not safe.endswith(".java"):
            return None
        stem = safe.rsplit("/", 1)[-1][: -len(".java")]
        if not _JAVA_TEST_CLASS_RE.fullmatch(stem):
            return None
        classes.append(stem)
    return tuple(classes)


def _place_canonical_checks(workspace: Path, source_root: Path, check_paths: Sequence[str]) -> None:
    """Copy materialized canonical check files into ``workspace`` at their project paths."""
    root = workspace.resolve()
    for relative in check_paths:
        source = source_root / relative
        if not source.is_file():
            raise OSError(f"canonical check {relative!r} is missing")
        destination = confine_to_root(root, root / relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)


def _looks_like_offline_missing_dependency(execution: _ExecutionResult) -> bool:
    combined = f"{execution.stdout}\n{execution.stderr}".lower()
    return "offline mode" in combined and ("cannot access" in combined or "could not resolve dependencies" in combined)


def _status_for(exit_code: int) -> CheckStatus:
    if exit_code == PYTEST_ALL_PASSED:
        return "passed"
    if exit_code == PYTEST_TESTS_FAILED:
        return "failed"
    return "error"


__all__ = [
    "ENVIRONMENT_ALLOWLIST",
    "MAX_OUTPUT_CHARS",
    "CheckOutcome",
    "JavaMavenJunitAdapter",
    "PythonPytestAdapter",
    "RunnerAdapter",
    "RunnerRegistry",
    "base_environment",
    "bound_output",
    "child_environment",
    "default_registry",
]
