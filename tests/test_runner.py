"""Tests for deterministic check execution: adapters and the evaluation service.

These cover the allow-listed ``python-pytest`` adapter (pass/fail/not-run/timeout),
bounded output, the closed adapter registry, and the canonical-check guarantee
that an edited or deleted workspace copy cannot weaken the pass gate (ADR-004).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hsf import resources
from hsf.artifacts.store import FileSystemArtifactStore
from hsf.catalogue.repository import ContentCatalogue
from hsf.domain.assignment import Assignment
from hsf.runner.adapters import (
    MAX_OUTPUT_CHARS,
    PythonPytestAdapter,
    bound_output,
    default_registry,
)
from hsf.runner.errors import AdapterNotFoundError, ChecksNotDeclaredError
from hsf.runner.service import EvaluationService
from hsf.submission.capture import SubmissionCapture
from tests import support

FIRST = support.REAL_FIRST_CHALLENGE
SECOND = support.REAL_SECOND_CHALLENGE

CORRECT_SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)
WRONG_SOLUTION = "def linear_search(values: list[int], target: int) -> int:\n    return -1\n"

_TRUNCATION_MARKER = "\n... [output truncated] ...\n"


# -- Adapter behaviour ------------------------------------------------------


def _checks_dir(tmp_path: Path, body: str) -> Path:
    checks = tmp_path / "checks"
    checks.mkdir()
    (checks / "test_check.py").write_text(body, encoding="utf-8")
    return checks


def test_adapter_reports_passed(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "mod.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    checks = _checks_dir(tmp_path, "from mod import ok\n\n\ndef test_ok():\n    assert ok() == 1\n")

    outcome = PythonPytestAdapter().run(
        workspace=workspace, cwd=checks, check_paths=["test_check.py"], timeout_seconds=30
    )

    assert outcome.adapter == "python-pytest"
    assert outcome.status == "passed"
    assert outcome.exit_code == 0
    assert "-m" in outcome.argv and "pytest" in outcome.argv


def test_adapter_reports_failed(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "mod.py").write_text("def ok():\n    return 2\n", encoding="utf-8")
    checks = _checks_dir(tmp_path, "from mod import ok\n\n\ndef test_ok():\n    assert ok() == 1\n")

    outcome = PythonPytestAdapter().run(
        workspace=workspace, cwd=checks, check_paths=["test_check.py"], timeout_seconds=30
    )

    assert outcome.status == "failed"
    assert outcome.exit_code == 1


def test_adapter_reports_not_run_when_the_interpreter_is_missing(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    checks = _checks_dir(tmp_path, "def test_ok():\n    assert True\n")

    outcome = PythonPytestAdapter(python_executable="/nonexistent/python-interpreter").run(
        workspace=workspace, cwd=checks, check_paths=["test_check.py"], timeout_seconds=30
    )

    assert outcome.status == "not_run"
    assert outcome.exit_code is None
    assert "pytest" in outcome.stderr


def test_adapter_reports_error_on_timeout(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    checks = _checks_dir(tmp_path, "import time\n\n\ndef test_slow():\n    time.sleep(5)\n")

    outcome = PythonPytestAdapter().run(
        workspace=workspace, cwd=checks, check_paths=["test_check.py"], timeout_seconds=1
    )

    assert outcome.status == "error"
    assert outcome.exit_code is None
    assert "timed out" in outcome.stderr


def test_bound_output_keeps_both_ends_and_marks_truncation() -> None:
    text = "A" * 1000 + "B" * 1000

    bounded = bound_output(text, limit=100)

    assert len(bounded) == 100 + len(_TRUNCATION_MARKER)
    assert bounded.startswith("A")
    assert bounded.endswith("B")
    assert "[output truncated]" in bounded


def test_bound_output_preserves_short_text() -> None:
    assert bound_output("short", limit=MAX_OUTPUT_CHARS) == "short"


def test_registry_lists_supported_adapters() -> None:
    registry = default_registry()

    assert registry.names() == ("python-pytest",)
    assert registry.get("python-pytest").name == "python-pytest"


def test_registry_rejects_an_unknown_adapter() -> None:
    with pytest.raises(AdapterNotFoundError):
        default_registry().get("make")


# -- Evaluation service -----------------------------------------------------


def _evaluation(tmp_path: Path, *, challenge_id: str = SECOND) -> tuple[EvaluationService, Assignment]:
    catalogue = ContentCatalogue.load(resources.content_root())
    workspace = tmp_path / "ws" / "asg"
    (workspace / "starter").mkdir(parents=True)
    (workspace / "starter" / "solution.py").write_text(WRONG_SOLUTION, encoding="utf-8")
    service = EvaluationService(catalogue, default_registry(), tmp_path / "ws")
    assignment = support.make_assignment(workspace, challenge_id=challenge_id, version="1.0.0")
    return service, assignment


def test_target_describes_canonical_checks(tmp_path: Path) -> None:
    service, assignment = _evaluation(tmp_path)

    target = service.target(assignment)

    assert target.adapter == "python-pytest"
    assert target.checks_source == "canonical"
    assert target.checks == ("tests/test_solution.py",)
    assert target.requires_consent is True


def test_target_raises_for_a_manual_challenge(tmp_path: Path) -> None:
    service, assignment = _evaluation(tmp_path, challenge_id=FIRST)

    with pytest.raises(ChecksNotDeclaredError):
        service.target(assignment)


def test_canonical_checks_fail_for_an_incomplete_solution(tmp_path: Path) -> None:
    service, assignment = _evaluation(tmp_path)

    evidence = service.run(assignment)

    assert len(evidence) == 1
    item = evidence[0]
    assert item.checks_source == "canonical"
    assert item.authoritative is True
    assert item.status == "failed"
    assert item.exit_code == 1


def test_canonical_checks_pass_for_a_correct_solution(tmp_path: Path) -> None:
    service, assignment = _evaluation(tmp_path)
    (Path(assignment.workspace) / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")

    evidence = service.run(assignment)

    assert evidence[0].status == "passed"
    assert evidence[0].exit_code == 0


def test_canonical_checks_ignore_a_weakened_workspace_copy(tmp_path: Path) -> None:
    service, assignment = _evaluation(tmp_path)
    workspace = Path(assignment.workspace)
    (workspace / "tests").mkdir()
    (workspace / "tests" / "test_solution.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    evidence = service.run(assignment)

    # The canonical check still runs from the read-only catalogue; the workspace
    # copy cannot weaken the deterministic gate.
    assert evidence[0].status == "failed"
    assert evidence[0].authoritative is True


def test_checks_are_bound_to_the_snapshot_digest(tmp_path: Path) -> None:
    # Acceptance 8: a check run against a materialized snapshot records that snapshot's digest.
    service, assignment = _evaluation(tmp_path)

    evidence = service.run(assignment)
    submission = SubmissionCapture(tmp_path / "ws", FileSystemArtifactStore(tmp_path / "artifacts")).capture(
        assignment=assignment, submission_id="sub-1", attempt_number=1, submitted_at="2026-01-01T00:00:00+00:00"
    )

    assert evidence[0].workspace_digest is not None
    assert evidence[0].workspace_digest == submission.manifest_digest


def test_editing_the_workspace_after_a_run_invalidates_that_evidence(tmp_path: Path) -> None:
    # Acceptance 7: a check result from one implementation cannot bind to another.
    service, assignment = _evaluation(tmp_path)

    evidence = service.run(assignment)
    (Path(assignment.workspace) / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    submission = SubmissionCapture(tmp_path / "ws", FileSystemArtifactStore(tmp_path / "artifacts")).capture(
        assignment=assignment, submission_id="sub-1", attempt_number=1, submitted_at="2026-01-01T00:00:00+00:00"
    )

    assert evidence[0].workspace_digest != submission.manifest_digest
