from __future__ import annotations

from contextlib import closing
from pathlib import Path

from hsf.persistence.database import BUSY_TIMEOUT_MS, Database, load_migrations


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
