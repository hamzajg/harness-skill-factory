"""Multi-process regression tests for storage coordination.

These exercise the process-shared lock that guards capture, publication,
submission recording, pruning, and staging cleanup. They must run in separate
processes because the lock is an OS-level ``flock``.
"""

from __future__ import annotations

import contextlib
import multiprocessing
import time
from pathlib import Path
from typing import Any

from hsf.artifacts.store import FileSystemArtifactStore, storage_lock
from hsf.persistence.database import Database
from hsf.persistence.submissions import SqliteSubmissionRecorder, SqliteSubmissionRepository


def _holder(root: str, started: Any, release: Any) -> None:
    from pathlib import Path

    with storage_lock(Path(root)):
        started.set()
        release.wait(timeout=10)


def _pruner(root: str, result: Any) -> None:
    from pathlib import Path

    from hsf.artifacts.store import FileSystemArtifactStore

    store = FileSystemArtifactStore(Path(root))
    t0 = time.monotonic()
    with storage_lock(Path(root)):
        store.discard_staging()
    result.value = time.monotonic() - t0


def test_storage_lock_serializes_across_processes(tmp_path: Path) -> None:
    ctx = multiprocessing.get_context("spawn")
    root = tmp_path / "artifacts"
    root.mkdir()

    started = ctx.Event()
    release = ctx.Event()
    result = ctx.Value("d", 0.0)

    holder = ctx.Process(target=_holder, args=(str(root), started, release))
    pruner = ctx.Process(target=_pruner, args=(str(root), result))

    holder.start()
    assert started.wait(timeout=10), "holder did not acquire the lock"

    pruner.start()
    time.sleep(2.0)
    assert pruner.is_alive(), "pruner finished before the holder released the lock"

    release.set()
    holder.join(timeout=10)
    pruner.join(timeout=10)

    assert not holder.is_alive()
    assert not pruner.is_alive()
    assert result.value >= 1.5, "pruner did not wait for the holder's lock"


def _setup_submission(root: Path, db_path: Path, reference: str) -> None:
    from hsf.artifacts.snapshot import WorkspaceImage
    from hsf.domain.submission import Submission, SubmissionFile

    db = Database(db_path)
    db.apply_migrations()
    recorder = SqliteSubmissionRecorder(db)
    submission = Submission(
        id=reference.split("/")[-1],
        assignment_id="asg-1",
        attempt_number=1,
        challenge_id="ch-1",
        challenge_version="1",
        content_digest="d" * 64,
        submitted_at="2026-01-01T00:00:00Z",
        files=(),
        exclusions=(),
        manifest_digest="m" * 64,
        artifact_reference=reference,
        recoverable=True,
    )
    # Seed an assignment row so the recorder's update succeeds.
    with db.transaction() as connection:
        connection.execute(
            "INSERT INTO assignments (id, profile_id, skill_id, challenge_id, challenge_version, content_digest, "
            "workspace, status, practice_mode, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "asg-1",
                "default",
                "skill-1",
                "ch-1",
                "1",
                "d" * 64,
                str(root / "ws"),
                "open",
                "practice",
                "2026-01-01T00:00:00Z",
                "2026-01-01T00:00:00Z",
            ),
        )
    recorder.record(submission, updated_at="2026-01-01T00:00:00Z")

    store = FileSystemArtifactStore(root)
    staging = store.create_staging()
    (staging / "files").mkdir(parents=True, exist_ok=True)
    (staging / "files" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    from hsf.artifacts.manifest import StoredManifest, write_manifest
    from hsf.domain.submission import compute_manifest_digest

    files = (SubmissionFile(path="app.py", size_bytes=11, sha256="a" * 64),)
    manifest = StoredManifest(manifest_digest=compute_manifest_digest(files), files=files, exclusions=())
    write_manifest(staging, manifest)
    store.publish(
        reference,
        WorkspaceImage(root=staging, manifest=manifest),
    )


def _prune_process(root: str, db_path: str, result: Any) -> None:
    from pathlib import Path

    from hsf.application.storage import StorageService
    from hsf.artifacts.store import FileSystemArtifactStore
    from hsf.persistence.database import Database

    db = Database(Path(db_path))
    db.apply_migrations()
    store = FileSystemArtifactStore(Path(root))
    submissions = SqliteSubmissionRepository(db)
    service = StorageService(store, submissions)
    report = service.prune()
    result.value = len(report.pruned_artifacts)


def test_prune_does_not_delete_a_referenced_artifact(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    root.mkdir()
    db_path = tmp_path / "hsf.db"
    reference = "submissions/sub-1"

    _setup_submission(root, db_path, reference)

    assert (root / "submissions" / "sub-1").is_dir()

    ctx = multiprocessing.get_context("spawn")
    result = ctx.Value("i", -1)
    proc = ctx.Process(target=_prune_process, args=(str(root), str(db_path), result))
    proc.start()
    proc.join(timeout=30)

    assert not proc.is_alive()
    assert result.value == 0
    assert (root / "submissions" / "sub-1").is_dir()


def _publisher(root: str) -> None:
    import time
    from pathlib import Path

    from hsf.artifacts.manifest import StoredManifest, write_manifest
    from hsf.artifacts.snapshot import WorkspaceImage
    from hsf.artifacts.store import FileSystemArtifactStore
    from hsf.domain.submission import SubmissionFile, compute_manifest_digest

    store = FileSystemArtifactStore(Path(root))
    for index in range(5):
        staging = store.create_staging()
        (staging / "files").mkdir(parents=True, exist_ok=True)
        (staging / "files" / "app.py").write_text(f"v{index}\n", encoding="utf-8")
        files = (SubmissionFile(path="app.py", size_bytes=3, sha256="b" * 64),)
        manifest = StoredManifest(manifest_digest=compute_manifest_digest(files), files=files, exclusions=())
        write_manifest(staging, manifest)
        with contextlib.suppress(Exception):
            store.publish(f"submissions/orphan-{index}", WorkspaceImage(root=staging, manifest=manifest))
        time.sleep(0.05)


def _pruner_loop(root: str, db_path: str) -> None:
    import time
    from pathlib import Path

    from hsf.application.storage import StorageService
    from hsf.artifacts.store import FileSystemArtifactStore
    from hsf.persistence.database import Database

    db = Database(Path(db_path))
    db.apply_migrations()
    store = FileSystemArtifactStore(Path(root))
    submissions = SqliteSubmissionRepository(db)
    service = StorageService(store, submissions)
    for _ in range(10):
        with contextlib.suppress(Exception):
            service.prune()
        time.sleep(0.05)


def test_concurrent_publish_and_prune_do_not_crash(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    root.mkdir()
    db_path = tmp_path / "hsf.db"
    Database(db_path).apply_migrations()

    ctx = multiprocessing.get_context("spawn")
    p1 = ctx.Process(target=_publisher, args=(str(root),))
    p2 = ctx.Process(target=_pruner_loop, args=(str(root), str(db_path)))
    p1.start()
    p2.start()
    p1.join(timeout=30)
    p2.join(timeout=30)

    assert not p1.is_alive()
    assert not p2.is_alive()
