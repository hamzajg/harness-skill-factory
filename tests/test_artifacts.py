"""Tests for the artifact store and workspace snapshotting.

These cover the inclusion/exclusion rules, safe path handling (traversal and
escaping symlinks are rejected), verified/atomic publication, tamper detection,
and staging cleanup.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hsf.artifacts.errors import ArtifactIntegrityError, UnsafeArtifactPathError
from hsf.artifacts.manifest import MANIFEST_VERSION, StoredManifest, read_manifest, write_manifest
from hsf.artifacts.snapshot import image_workspace, scan_workspace, verify_image
from hsf.artifacts.store import FileSystemArtifactStore, submission_reference
from hsf.domain.submission import SubmissionFile, compute_manifest_digest


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "ws"
    (workspace / "src").mkdir(parents=True)
    (workspace / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return workspace


# -- Inclusion / exclusion rules -------------------------------------------


def test_scan_excludes_caches_environment_and_runtime_state(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    (workspace / ".git").mkdir()
    (workspace / ".git" / "config").write_text("x", encoding="utf-8")
    (workspace / ".venv").mkdir()
    (workspace / ".venv" / "pyvenv.cfg").write_text("x", encoding="utf-8")
    (workspace / "__pycache__").mkdir()
    (workspace / "__pycache__" / "app.pyc").write_text("x", encoding="utf-8")
    (workspace / ".hsf").mkdir()
    (workspace / ".hsf" / "state.json").write_text("x", encoding="utf-8")
    (workspace / ".env").write_text("TOKEN=1", encoding="utf-8")

    scan = scan_workspace(workspace)

    assert scan.included == ("src/app.py",)
    assert ".env" in scan.excluded
    # Excluded directories are pruned whole, so the walker records the
    # directory itself rather than enumerating its contents.
    assert ".git" in scan.excluded
    assert ".hsf" in scan.excluded
    assert ".venv" in scan.excluded
    assert "__pycache__" in scan.excluded


def test_scan_excludes_symlinks_without_following_them(tmp_path: Path) -> None:
    # Acceptance 5: escaping symlinks are rejected, not captured.
    workspace = _workspace(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    os.symlink(outside, workspace / "link.txt")
    os.symlink(tmp_path / "outside", workspace / "linkdir")

    scan = scan_workspace(workspace)

    assert "link.txt" in scan.excluded
    assert "linkdir" in scan.excluded
    assert "link.txt" not in scan.included


def test_image_excludes_and_hashes_only_included_files(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    (workspace / ".env").write_text("TOKEN=1", encoding="utf-8")

    image = image_workspace(workspace, tmp_path / "staging")

    assert [item.path for item in image.manifest.files] == ["src/app.py"]
    assert image.manifest_digest == compute_manifest_digest(image.manifest.files)
    assert ".env" in image.manifest.exclusions


# -- Manifest ---------------------------------------------------------------


def test_manifest_round_trips(tmp_path: Path) -> None:
    manifest = StoredManifest(
        manifest_digest="a" * 64,
        files=(SubmissionFile(path="src/app.py", size_bytes=3, sha256="b" * 64),),
        exclusions=(".env",),
    )
    write_manifest(tmp_path, manifest)

    assert read_manifest(tmp_path) == manifest


def test_manifest_rejects_an_unsupported_version(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text(
        json.dumps({"version": "future/9", "manifest_digest": "a" * 64, "files": []}), encoding="utf-8"
    )

    with pytest.raises(ArtifactIntegrityError):
        read_manifest(tmp_path)


# -- Store: publish, verify, restore ---------------------------------------


def test_verify_detects_tampering(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    image = image_workspace(workspace, store.create_staging())
    store.publish(submission_reference("sub-1"), image)

    assert store.verify(submission_reference("sub-1")) is True

    (store.root / "submissions" / "sub-1" / "files" / "src" / "app.py").write_text("evil\n", encoding="utf-8")

    assert store.verify(submission_reference("sub-1")) is False


def test_verify_image_raises_on_a_missing_file(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    image = image_workspace(workspace, tmp_path / "staging")
    (image.root / "files" / "src" / "app.py").unlink()

    with pytest.raises(ArtifactIntegrityError):
        verify_image(image.root, image.manifest)


def test_store_rejects_an_unsafe_reference(tmp_path: Path) -> None:
    # Acceptance 5: traversal references are rejected.
    store = FileSystemArtifactStore(tmp_path / "artifacts")

    with pytest.raises(UnsafeArtifactPathError):
        store.read_manifest("../escape")
    with pytest.raises(UnsafeArtifactPathError):
        store.verify("/etc/passwd")


def test_restore_rejects_a_traversal_manifest_path(tmp_path: Path) -> None:
    # Acceptance 5: a manifest cannot direct restore outside the target directory.
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    target = store.root / "submissions" / "sub-x"
    (target / "files").mkdir(parents=True)
    (target / "manifest.json").write_text(
        json.dumps(
            {
                "version": MANIFEST_VERSION,
                "manifest_digest": "d" * 64,
                "files": [{"path": "../evil", "size_bytes": 1, "sha256": "e" * 64}],
                "exclusions": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(UnsafeArtifactPathError):
        store.restore(submission_reference("sub-x"), tmp_path / "out")


# -- Store: staging cleanup -------------------------------------------------


def test_discard_staging_removes_only_abandoned_directories(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    keep = store.create_staging()
    abandoned = store.create_staging()

    removed = store.discard_staging(keep=(keep.name,))

    assert removed == (abandoned.name,)
    assert keep.is_dir()
    assert not abandoned.exists()


def test_references_lists_published_artifacts_sorted(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    assert store.references() == ()

    workspace = _workspace(tmp_path)
    for submission_id in ("sub-b", "sub-a"):
        image = image_workspace(workspace, store.create_staging())
        store.publish(submission_reference(submission_id), image)

    assert store.references() == (submission_reference("sub-a"), submission_reference("sub-b"))
