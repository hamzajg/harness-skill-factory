from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from hsf.persistence.database import BUSY_TIMEOUT_MS, Database, Migration, load_migrations


def test_load_migrations_discovers_versioned_sql_in_order() -> None:
    migrations = load_migrations()

    versions = [migration.version for migration in migrations]
    assert versions == sorted(versions)
    assert versions[:1] == ["0001"]
    assert all(migration.path.suffix == ".sql" for migration in migrations)


def test_load_migrations_returns_empty_for_a_missing_directory(tmp_path: Path) -> None:
    assert load_migrations(tmp_path / "absent") == []


def test_apply_migrations_records_and_is_idempotent(tmp_path: Path) -> None:
    database = Database(tmp_path / "hsf.db")
    expected = [migration.version for migration in load_migrations()]

    first = database.apply_migrations()
    second = database.apply_migrations()

    assert first == expected
    assert second == []
    assert database.applied_versions() == expected


def test_apply_migrations_creates_the_parent_directory(tmp_path: Path) -> None:
    database = Database(tmp_path / "nested" / "home" / "hsf.db")

    database.apply_migrations()

    assert (tmp_path / "nested" / "home" / "hsf.db").is_file()


def test_applied_migrations_are_usable_tables(tmp_path: Path) -> None:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()

    with closing(database.connect()) as connection:
        connection.execute("INSERT INTO local_state (key, value) VALUES (?, ?)", ("k", "v"))
        connection.commit()
        row = connection.execute("SELECT value FROM local_state WHERE key = ?", ("k",)).fetchone()

    assert row["value"] == "v"


def test_connect_waits_for_locks_and_enables_wal(tmp_path: Path) -> None:
    database = Database(tmp_path / "hsf.db")

    with closing(database.connect()) as connection:
        busy_timeout = connection.execute("PRAGMA busy_timeout").fetchone()[0]
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]

    assert busy_timeout == BUSY_TIMEOUT_MS
    assert journal_mode == "wal"


def test_health_check_reports_a_missing_database_without_creating_it(tmp_path: Path) -> None:
    database = Database(tmp_path / "absent.db")

    health = database.health_check()

    assert not health.ok
    assert health.applied_versions == ()
    assert not database.path.exists()


def test_health_check_reports_an_initialised_database(tmp_path: Path) -> None:
    database = Database(tmp_path / "hsf.db")
    database.apply_migrations()
    expected = tuple(migration.version for migration in load_migrations())

    health = database.health_check()

    assert health.ok
    assert health.applied_versions == expected
    assert health.path == database.path


def test_upgrade_from_0003_preserves_legacy_rows_through_0005(tmp_path: Path) -> None:
    database = Database(tmp_path / "hsf.db")
    migrations = [item for item in load_migrations() if item.version <= "0003"]
    assert [item.version for item in migrations] == ["0001", "0002", "0003"]

    with closing(database.connect()) as connection:
        database._ensure_bookkeeping(connection)
        for migration in migrations:
            connection.executescript(migration.path.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (migration.version, "2026-01-01T00:00:00+00:00"),
            )
        connection.execute(
            "INSERT INTO assignments "
            "(id, profile_id, skill_id, challenge_id, challenge_version, content_digest, "
            " practice_mode, status, created_at, workspace) "
            "VALUES ('asg-1', 'local', 'demo/skill', 'c1', '1.0.0', 'aaa', 'pure-craft', 'submitted', "
            " '2026-01-01T00:00:00+00:00', '/tmp/ws')"
        )
        connection.execute(
            "INSERT INTO submissions "
            "(id, assignment_id, attempt_number, challenge_id, challenge_version, content_digest, submitted_at) "
            "VALUES ('sub-1', 'asg-1', 1, 'c1', '1.0.0', 'aaa', '2026-01-01T00:01:00+00:00')"
        )
        connection.execute(
            "INSERT INTO submission_files (submission_id, path, size_bytes, sha256) "
            "VALUES ('sub-1', 'solution.py', 6, 'bbb')"
        )
        connection.execute(
            "INSERT INTO check_evidence "
            "(id, assignment_id, challenge_id, challenge_version, content_digest, adapter, command, checks_source, "
            " authoritative, status, exit_code, duration_seconds, stdout, stderr, recorded_at) "
            "VALUES ('ev-1', 'asg-1', 'c1', '1.0.0', 'aaa', 'pytest', '[]', 'canonical', 1, 'passed', 0, 0.1, "
            " '', '', '2026-01-01T00:00:30+00:00')"
        )
        connection.commit()

    newly_applied = database.apply_migrations()
    assert newly_applied == ["0004", "0005"]
    assert database.apply_migrations() == []

    with closing(database.connect()) as connection:
        sub = connection.execute(
            "SELECT id, recoverable, manifest_digest, artifact_reference FROM submissions WHERE id = 'sub-1'"
        ).fetchone()
        ev = connection.execute("SELECT id, workspace_digest FROM check_evidence WHERE id = 'ev-1'").fetchone()
        file_row = connection.execute("SELECT path FROM submission_files WHERE submission_id = 'sub-1'").fetchone()
        tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }

    assert sub is not None
    assert int(sub["recoverable"]) == 0
    assert sub["manifest_digest"] is None
    assert sub["artifact_reference"] is None
    assert ev is not None
    assert ev["workspace_digest"] is None
    assert file_row is not None
    assert str(file_row["path"]) == "solution.py"
    assert "assessments" in tables


@pytest.mark.parametrize("baseline", ["0001", "0002", "0003", "0004"])
def test_upgrade_from_each_prior_version_reaches_the_current_head(tmp_path: Path, baseline: str) -> None:
    database = Database(tmp_path / "hsf.db")
    all_migrations = load_migrations()
    prefix = [item for item in all_migrations if item.version <= baseline]
    suffix = [item.version for item in all_migrations if item.version > baseline]

    with closing(database.connect()) as connection:
        database._ensure_bookkeeping(connection)
        for migration in prefix:
            connection.executescript(migration.path.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (migration.version, "2026-01-01T00:00:00+00:00"),
            )
        connection.commit()

    assert database.apply_migrations() == suffix
    assert database.apply_migrations() == []
    assert database.health_check().ok is True
    assert str(baseline) in database.applied_versions()
    assert database.applied_versions()[-1] == all_migrations[-1].version


def test_failed_migration_rolls_back_schema_changes_and_bookkeeping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = tmp_path / "0001_good.sql"
    good.write_text("CREATE TABLE first_table (id INTEGER PRIMARY KEY);\n", encoding="utf-8")
    bad = tmp_path / "0002_bad.sql"
    bad.write_text(
        "CREATE TABLE partial_table (id INTEGER PRIMARY KEY);\nTHIS IS NOT VALID SQL;\n",
        encoding="utf-8",
    )
    migrations = [Migration(version="0001", path=good), Migration(version="0002", path=bad)]
    monkeypatch.setattr("hsf.persistence.database.load_migrations", lambda: migrations)
    database = Database(tmp_path / "hsf.db")

    with pytest.raises(sqlite3.Error):
        database.apply_migrations()

    assert database.applied_versions() == ["0001"]
    with closing(database.connect()) as connection:
        tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
    assert "first_table" in tables
    assert "partial_table" not in tables
