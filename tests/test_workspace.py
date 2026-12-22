"""Tests for workspace provisioning: confinement, copying, and read-only catalogue."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from hsf import resources
from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ContentCatalogue
from hsf.workspace.errors import WorkspacePathError
from hsf.workspace.provisioner import WorkspaceProvisioner
from tests import support

CHALLENGE_ID = support.REAL_RUNNER_CHALLENGE


@pytest.fixture
def catalogue() -> ContentCatalogue:
    return ContentCatalogue.load(resources.content_root())


def _workspace(root: Path, name: str = "asg-test") -> Path:
    return root / support.REAL_SKILL_ID / CHALLENGE_ID / name


def test_provision_copies_declared_assets_only(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    record = catalogue.get_challenge(CHALLENGE_ID)
    workspace = _workspace(root)

    result = WorkspaceProvisioner(root).provision(workspace=str(workspace), challenge=record)

    assert result.workspace == workspace.resolve()
    assert tuple(sorted(result.copied)) == tuple(sorted(record.challenge.assets))
    assert result.preserved == ()
    for relative in record.challenge.assets:
        assert (workspace / relative).is_file()
    # Canonical-only files are never copied into the workspace.
    assert not (workspace / "challenge.yaml").exists()
    assert not (workspace / "rubric.yaml").exists()


def test_two_assignments_have_independent_workspaces(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    record = catalogue.get_challenge(CHALLENGE_ID)
    provisioner = WorkspaceProvisioner(root)

    first = provisioner.provision(workspace=str(_workspace(root, "asg-a")), challenge=record)
    second = provisioner.provision(workspace=str(_workspace(root, "asg-b")), challenge=record)

    assert first.workspace != second.workspace
    (first.workspace / "problem.md").write_text("learner A", encoding="utf-8")
    assert (first.workspace / "problem.md").read_text(encoding="utf-8") == "learner A"
    assert (second.workspace / "problem.md").read_text(encoding="utf-8") != "learner A"


def test_reprovision_is_non_destructive(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    record = catalogue.get_challenge(CHALLENGE_ID)
    provisioner = WorkspaceProvisioner(root)
    workspace = _workspace(root)
    provisioner.provision(workspace=str(workspace), challenge=record)
    edited = workspace / "starter" / "solution.py"
    edited.write_text("# learner edit", encoding="utf-8")

    result = provisioner.provision(workspace=str(workspace), challenge=record)

    assert result.copied == ()
    assert tuple(sorted(result.preserved)) == tuple(sorted(record.challenge.assets))
    assert edited.read_text(encoding="utf-8") == "# learner edit"


def test_workspace_outside_root_is_rejected(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    record = catalogue.get_challenge(CHALLENGE_ID)

    with pytest.raises(WorkspacePathError):
        WorkspaceProvisioner(tmp_path / "ws").provision(
            workspace=str(tmp_path / "elsewhere" / "asg"),
            challenge=record,
        )


def test_traversal_workspace_is_rejected(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    record = catalogue.get_challenge(CHALLENGE_ID)

    with pytest.raises(WorkspacePathError):
        WorkspaceProvisioner(root).provision(workspace=str(root / ".." / "escape"), challenge=record)


def test_workspace_check_copy_cannot_change_canonical_checks(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    record = catalogue.get_challenge(CHALLENGE_ID)
    workspace = _workspace(root)
    canonical = record.directory / "tests" / "test_solution.py"
    original = canonical.read_bytes()

    WorkspaceProvisioner(root).provision(workspace=str(workspace), challenge=record)

    copy = workspace / "tests" / "test_solution.py"
    copy.write_text("# weakened checks", encoding="utf-8")
    assert canonical.read_bytes() == original

    copy.unlink()
    assert canonical.read_bytes() == original
    resolved = resolve_declared_file(record.directory, "tests/test_solution.py", owner="check")
    assert resolved.read_bytes() == original


def test_provision_does_not_modify_the_catalogue(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    root = tmp_path / "ws"
    record = catalogue.get_challenge(CHALLENGE_ID)

    def snapshot() -> dict[str, str]:
        return {
            path.relative_to(record.directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in record.directory.rglob("*")
            if path.is_file()
        }

    before = snapshot()
    WorkspaceProvisioner(root).provision(workspace=str(_workspace(root)), challenge=record)

    assert snapshot() == before
