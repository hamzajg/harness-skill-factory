"""Tests for the artifact store and workspace snapshotting.

These cover the inclusion/exclusion rules, safe path handling (traversal and
escaping symlinks are rejected), verified/atomic publication, tamper detection,
and staging cleanup.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import cast

import pytest

from hsf.artifacts.errors import ArtifactIntegrityError, ArtifactRestoreError, UnsafeArtifactPathError
from hsf.artifacts.manifest import MANIFEST_VERSION, StoredManifest, read_manifest, write_manifest
from hsf.artifacts.snapshot import image_workspace, scan_workspace, verify_image
from hsf.artifacts.store import ArtifactStore, FileSystemArtifactStore, submission_reference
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


def test_scan_excludes_a_symlinked_parent_directory(tmp_path: Path) -> None:
    # Regression: a parent directory that is a symlink must never be traversed,
    # even when it points at a directory whose contents look capturable.
    workspace = _workspace(tmp_path)
    outside = tmp_path / "outside"
    (outside / "nested").mkdir(parents=True)
    (outside / "nested" / "secret.py").write_text("secret = 1\n", encoding="utf-8")
    os.symlink(outside, workspace / "linked_parent")

    scan = scan_workspace(workspace)

    assert "linked_parent" in scan.excluded
    assert "linked_parent/nested/secret.py" not in scan.included
    assert not any("secret.py" in item for item in scan.included)


def test_open_workspace_relative_file_rejects_symlinked_parent(tmp_path: Path) -> None:
    # Regression for descriptor-relative capture: traversal must refuse a path
    # whose intermediate directory is a symlink, instead of following it.
    from hsf.artifacts.snapshot import _open_workspace_relative_file

    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("secret\n", encoding="utf-8")
    os.symlink(outside, workspace / "linked")

    with pytest.raises((UnsafeArtifactPathError, OSError)):
        fd = _open_workspace_relative_file(workspace, "linked/secret.py")
        os.close(fd)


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
    files = (SubmissionFile(path="src/app.py", size_bytes=3, sha256="b" * 64),)
    manifest = StoredManifest(
        manifest_digest=compute_manifest_digest(files),
        files=files,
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
        store.restore_verified(submission_reference("sub-x"), tmp_path / "out", expected_digest="d" * 64)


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


# -- Verified restore (Prompt 02) ------------------------------------------


def _published(tmp_path: Path) -> tuple[FileSystemArtifactStore, str]:
    """Publish a valid artifact for ``sub-1`` and return the store and reference."""
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    image = image_workspace(_workspace(tmp_path), store.create_staging())
    reference = submission_reference("sub-1")
    store.publish(reference, image)
    return store, reference


def _stored_path(store: FileSystemArtifactStore, relative: str) -> Path:
    return store.root / "submissions" / "sub-1" / "files" / relative


def test_verified_restore_writes_the_recorded_bytes(tmp_path: Path) -> None:
    # Acceptance 8: a valid artifact still restores exactly.
    store, reference = _published(tmp_path)
    out = tmp_path / "out"

    digest = store.read_manifest(reference).manifest_digest
    restored = store.restore_verified(reference, out, expected_digest=digest)

    assert [item.path for item in restored] == ["src/app.py"]
    assert (out / "src" / "app.py").read_text(encoding="utf-8") == "print('hi')\n"


def test_restore_rejects_a_modified_file(tmp_path: Path) -> None:
    # Acceptance 1: tampered bytes are refused and never restored.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    _stored_path(store, "src/app.py").write_text("evil\n", encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "content"
    assert not (tmp_path / "out").exists()
    assert list(tmp_path.glob("out.restoring-*")) == []


def test_restore_rejects_a_missing_file(tmp_path: Path) -> None:
    # Acceptance 2: a removed stored file is refused.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    _stored_path(store, "src/app.py").unlink()

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "missing"
    assert not (tmp_path / "out").exists()


def test_restore_rejects_an_extra_file(tmp_path: Path) -> None:
    # Acceptance 3: strict policy rejects an entry the manifest does not describe.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    _stored_path(store, "src/sneaky.py").write_text("import os\n", encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "extra"
    assert not (tmp_path / "out").exists()


def test_restore_rejects_an_unexpected_root_entry(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    (store.root / "submissions" / "sub-1" / "extra.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "extra"


def test_restore_rejects_a_modified_manifest(tmp_path: Path) -> None:
    # Acceptance 4: a manifest that no longer matches its file set is refused.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    manifest_path = store.root / "submissions" / "sub-1" / "manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    document["manifest_digest"] = "f" * 64
    manifest_path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "manifest"


def test_restore_checks_the_digest_recorded_on_the_submission(tmp_path: Path) -> None:
    # The manifest must match the submission's identity, not merely itself.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest="a" * 64)

    assert excinfo.value.category == "manifest"
    assert excinfo.value.expected_digest == "a" * 64
    assert not (tmp_path / "out").exists()
    assert store.verify(reference, expected_digest="a" * 64) is False
    assert store.verify(reference, expected_digest=digest) is True


def test_restore_rejects_a_symlinked_file(tmp_path: Path) -> None:
    # Acceptance 5: a substituted symlink is refused even when its bytes match.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    outside = tmp_path / "outside.py"
    outside.write_text("print('hi')\n", encoding="utf-8")
    target = _stored_path(store, "src/app.py")
    target.unlink()
    os.symlink(outside, target)

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert not (tmp_path / "out").exists()
    assert list(tmp_path.glob("out.restoring-*")) == []


def test_restore_publishes_into_an_existing_empty_directory(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    out = tmp_path / "out"
    out.mkdir()

    store.restore_verified(reference, out, expected_digest=digest)

    assert (out / "src" / "app.py").read_text(encoding="utf-8") == "print('hi')\n"


def test_restore_refuses_a_non_empty_target_without_touching_it(tmp_path: Path) -> None:
    # Acceptance 6: a refused restore leaves the caller's output untouched.
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("keep\n", encoding="utf-8")

    with pytest.raises(ArtifactRestoreError):
        store.restore_verified(reference, out, expected_digest=digest)

    assert (out / "keep.txt").read_text(encoding="utf-8") == "keep\n"
    assert list(tmp_path.glob("out.restoring-*")) == []


def test_restore_rejects_a_symlinked_manifest(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    manifest_path = store.root / "submissions" / "sub-1" / "manifest.json"
    outside = tmp_path / "outside-manifest.json"
    outside.write_text(manifest_path.read_text(encoding="utf-8"), encoding="utf-8")
    manifest_path.unlink()
    os.symlink(outside, manifest_path)

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert not (tmp_path / "out").exists()


def test_restore_refuses_a_dangling_symlink_target(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    out = tmp_path / "out"
    os.symlink(tmp_path / "does-not-exist", out)

    with pytest.raises(ArtifactRestoreError):
        store.restore_verified(reference, out, expected_digest=digest)

    assert out.is_symlink()
    assert list(tmp_path.glob("out.restoring-*")) == []


# -- Strict manifest and filesystem validation (Prompt 01) -----------------


def _manifest_path(store: FileSystemArtifactStore) -> Path:
    return store.root / "submissions" / "sub-1" / "manifest.json"


def _manifest_document(store: FileSystemArtifactStore) -> dict[str, object]:
    return cast(dict[str, object], json.loads(_manifest_path(store).read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    "bad_path",
    [
        "../evil",
        "/etc/passwd",
        "C:/evil",
        "src\\app.py",
        "src//app.py",
        "./src/app.py",
        "src/../app.py",
    ],
)
def test_restore_rejects_unsafe_manifest_path_forms(tmp_path: Path, bad_path: str) -> None:
    store, reference = _published(tmp_path)
    document = _manifest_document(store)
    files = document["files"]
    assert isinstance(files, list)
    files[0]["path"] = bad_path
    _manifest_path(store).write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest="f" * 64)

    assert store.verify(reference, expected_digest="f" * 64) is False
    assert not (tmp_path / "out").exists()
    assert list(tmp_path.glob("out.restoring-*")) == []


def test_restore_rejects_an_invalidly_encoded_manifest_path(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    document = _manifest_document(store)
    files = document["files"]
    assert isinstance(files, list)
    files[0]["path"] = "bad\ud800name.py"
    _manifest_path(store).write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest="f" * 64)

    assert not (tmp_path / "out").exists()


def test_restore_rejects_duplicate_manifest_file_entries(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    document = _manifest_document(store)
    files = document["files"]
    assert isinstance(files, list)
    files.append(dict(files[0]))
    _manifest_path(store).write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest="f" * 64)

    assert excinfo.value.category == "manifest"
    assert not (tmp_path / "out").exists()


def test_restore_rejects_path_colliding_manifest_entries(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    document = _manifest_document(store)
    document["files"] = [
        {"path": "src", "size_bytes": 1, "sha256": "a" * 64},
        {"path": "src/app.py", "size_bytes": 3, "sha256": "b" * 64},
    ]
    _manifest_path(store).write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest="f" * 64)

    assert excinfo.value.category == "manifest"
    assert not (tmp_path / "out").exists()


def test_restore_rejects_invalid_manifest_digest_fields(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    document = _manifest_document(store)
    document["manifest_digest"] = "not-a-sha256"
    _manifest_path(store).write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest="f" * 64)

    assert excinfo.value.category == "manifest"


def test_restore_rejects_a_symlinked_parent_directory_before_reading(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    (workspace / "pkg").mkdir(parents=True)
    (workspace / "pkg" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    image = image_workspace(workspace, store.create_staging())
    reference = submission_reference("sub-1")
    store.publish(reference, image)
    digest = store.read_manifest(reference).manifest_digest

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "app.py").write_text("print('hi')\n", encoding="utf-8")
    stored_pkg = store.root / "submissions" / "sub-1" / "files" / "pkg"
    shutil.rmtree(stored_pkg)
    os.symlink(outside, stored_pkg)

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert not (tmp_path / "out").exists()
    assert list(tmp_path.glob("out.restoring-*")) == []


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="requires POSIX FIFO support")
def test_restore_rejects_a_special_file(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    digest = store.read_manifest(reference).manifest_digest
    stored = _stored_path(store, "src/app.py")
    stored.unlink()
    os.mkfifo(stored)

    with pytest.raises(UnsafeArtifactPathError):
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert not (tmp_path / "out").exists()


def test_restore_failure_with_multiple_files_leaves_no_partial_target(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    (workspace / "src").mkdir(parents=True)
    (workspace / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
    (workspace / "src" / "b.py").write_text("b = 2\n", encoding="utf-8")
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    image = image_workspace(workspace, store.create_staging())
    reference = submission_reference("sub-1")
    store.publish(reference, image)
    digest = store.read_manifest(reference).manifest_digest
    _stored_path(store, "src/b.py").write_text("b = 999\n", encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest=digest)

    assert excinfo.value.category == "content"
    assert not (tmp_path / "out").exists()
    assert list(tmp_path.glob("out.restoring-*")) == []


def test_restore_requires_the_recorded_digest_and_verifies_before_copying(tmp_path: Path) -> None:
    store, reference = _published(tmp_path)
    # Even with a missing file, a wrong expected digest is rejected as a manifest
    # identity mismatch before the tree is inspected or any bytes are read.
    _stored_path(store, "src/app.py").unlink()

    with pytest.raises(ArtifactIntegrityError) as excinfo:
        store.restore_verified(reference, tmp_path / "out", expected_digest="a" * 64)

    assert excinfo.value.category == "manifest"
    assert excinfo.value.expected_digest == "a" * 64


def test_protocol_and_filesystem_restore_signatures_agree() -> None:
    import inspect

    protocol_parameters = list(inspect.signature(ArtifactStore.restore_verified).parameters.values())
    concrete_parameters = list(inspect.signature(FileSystemArtifactStore.restore_verified).parameters.values())
    assert [(item.name, item.kind, item.default, item.annotation) for item in protocol_parameters] == [
        (item.name, item.kind, item.default, item.annotation) for item in concrete_parameters
    ]
    assert (
        inspect.signature(ArtifactStore.restore_verified).return_annotation
        == inspect.signature(FileSystemArtifactStore.restore_verified).return_annotation
    )
    expected = inspect.signature(FileSystemArtifactStore.restore_verified).parameters["expected_digest"]
    assert expected.kind is inspect.Parameter.KEYWORD_ONLY
    assert expected.default is inspect.Parameter.empty
    assert not hasattr(FileSystemArtifactStore, "restore")
