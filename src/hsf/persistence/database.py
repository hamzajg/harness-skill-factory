"""SQLite connection handling and explicit, ordered migration bootstrap.

Migrations are plain SQL files named ``<version>_<description>.sql`` and are
applied in version order. Each applied version is recorded, so re-running is a
no-op. Only connection and migration behaviour is implemented here; domain
persistence arrives with the milestones that own those contracts.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from hsf.diagnostics import get_logger

MIGRATIONS_DIRNAME: Final = "migrations"
MIGRATIONS_TABLE: Final = "schema_migrations"
_MIGRATIONS_GLOB: Final = "*.sql"

#: Milliseconds a connection waits for a held write lock before raising. Without
#: this, a short-lived CLI write racing a long-running ``serve``/``mcp`` write
#: fails immediately with ``database is locked``.
BUSY_TIMEOUT_MS: Final = 5000

logger = get_logger(__name__)


@dataclass(frozen=True)
class Migration:
    """A discovered, not-yet-applied migration file."""

    version: str
    path: Path


@dataclass(frozen=True)
class DatabaseHealth:
    """Outcome of a non-mutating database check."""

    ok: bool
    path: Path
    applied_versions: tuple[str, ...]


def migrations_dir() -> Path:
    """Return the packaged migrations directory."""
    return Path(__file__).parent / MIGRATIONS_DIRNAME


def load_migrations(directory: Path | None = None) -> list[Migration]:
    """Discover migration files and return them in version order."""
    resolved = migrations_dir() if directory is None else directory
    if not resolved.is_dir():
        return []
    migrations = [
        Migration(version=path.name.split("_", 1)[0], path=path) for path in sorted(resolved.glob(_MIGRATIONS_GLOB))
    ]
    return migrations


class Database:
    """Local SQLite database handle."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def connect(self) -> sqlite3.Connection:
        """Open a connection, creating the parent directory if needed.

        The connection waits for a held write lock instead of failing at once, and
        WAL journalling lets the long-running ``serve``/``mcp`` processes read
        concurrently with short-lived CLI writes.
        """
        self._path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run related writes through one connection, committing or rolling back together.

        Every write made through the yielded connection is committed as a single
        unit: if the block raises, the whole transaction is rolled back so a
        multi-table learner-state update can never be left half-applied. The
        connection is always closed. Callers that touch several tables
        consistently (for example persisting a submission and advancing its
        assignment) must use this rather than opening one connection per write.
        """
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def apply_migrations(self) -> list[str]:
        """Apply pending migrations and return the versions applied by this call.

        Each migration runs in its own transaction together with its
        ``schema_migrations`` row. A failing migration is rolled back completely
        so it cannot leave a half-applied schema that blocks the next attempt.
        """
        newly_applied: list[str] = []
        with closing(self.connect()) as connection:
            self._ensure_bookkeeping(connection)
            applied = set(self._applied_versions(connection))
            for migration in load_migrations():
                if migration.version in applied:
                    continue
                script = migration.path.read_text(encoding="utf-8")
                try:
                    # The migration files contain plain statements without
                    # transaction control, so the explicit BEGIN below gives the
                    # whole script and its bookkeeping row one atomic unit.
                    connection.executescript(f"BEGIN IMMEDIATE;\n{script}")
                    connection.execute(
                        f"INSERT INTO {MIGRATIONS_TABLE} (version, applied_at) VALUES (?, ?)",
                        (migration.version, _now()),
                    )
                    connection.commit()
                except BaseException:
                    connection.rollback()
                    raise
                newly_applied.append(migration.version)
        return newly_applied

    def applied_versions(self) -> list[str]:
        """Return applied migration versions in ascending order."""
        with closing(self.connect()) as connection:
            self._ensure_bookkeeping(connection)
            return sorted(self._applied_versions(connection))

    def health_check(self) -> DatabaseHealth:
        """Report whether the database can be opened and queried. Never mutates."""
        if not self._path.exists():
            return DatabaseHealth(ok=False, path=self._path, applied_versions=())
        try:
            with closing(self.connect()) as connection:
                connection.execute("SELECT 1").fetchone()
                applied = tuple(sorted(self._applied_versions(connection)))
        except sqlite3.Error as exc:
            logger.warning("Database health check failed for %s: %s", self._path, exc)
            return DatabaseHealth(ok=False, path=self._path, applied_versions=())
        return DatabaseHealth(ok=True, path=self._path, applied_versions=applied)

    @staticmethod
    def _ensure_bookkeeping(connection: sqlite3.Connection) -> None:
        connection.execute(
            f"CREATE TABLE IF NOT EXISTS {MIGRATIONS_TABLE} (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )

    @staticmethod
    def _applied_versions(connection: sqlite3.Connection) -> list[str]:
        rows = connection.execute(f"SELECT version FROM {MIGRATIONS_TABLE}").fetchall()
        return [str(row["version"]) for row in rows]


def _now() -> str:
    return datetime.now(UTC).isoformat()
