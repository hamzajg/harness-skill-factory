"""SQLite adapter for generic local key/value learner state.

Records small, single-value settings such as the learner's one-time execution
consent. It never stores canonical content.
"""

from __future__ import annotations

from contextlib import closing

from hsf.persistence.database import Database


class SqliteLocalStateRepository:
    """Store and read simple key/value learner state in ``local_state``."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def get(self, key: str) -> str | None:
        with closing(self._database.connect()) as connection:
            row = connection.execute("SELECT value FROM local_state WHERE key = ?", (key,)).fetchone()
        return None if row is None else str(row["value"])

    def set(self, key: str, value: str) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute(
                "INSERT INTO local_state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            connection.commit()

    def delete(self, key: str) -> None:
        with closing(self._database.connect()) as connection:
            connection.execute("DELETE FROM local_state WHERE key = ?", (key,))
            connection.commit()


__all__ = ["SqliteLocalStateRepository"]
