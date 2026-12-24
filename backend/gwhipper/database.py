"""The SQLite database and its numbered changes over time."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Never edit an entry that has been released. Add a new one instead.
MIGRATIONS = [
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        expires_at INTEGER NOT NULL
    ) STRICT;
    CREATE TABLE drives (
        id TEXT PRIMARY KEY,
        vendor TEXT NOT NULL,
        model TEXT NOT NULL,
        revision TEXT NOT NULL,
        serial TEXT,
        port TEXT NOT NULL,
        name TEXT NOT NULL,
        location TEXT NOT NULL,
        type TEXT,
        read_offset INTEGER,
        added_at INTEGER NOT NULL DEFAULT (unixepoch())
    ) STRICT;
    """,
    """
    ALTER TABLE drives ADD COLUMN position INTEGER;
    CREATE TABLE rips (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        state TEXT NOT NULL,
        drive_id TEXT NOT NULL,
        drive_name TEXT NOT NULL,
        disc_id TEXT NOT NULL,
        release_id TEXT,
        title TEXT NOT NULL,
        artist TEXT NOT NULL,
        tracks TEXT NOT NULL,
        options TEXT NOT NULL,
        cdr INTEGER NOT NULL,
        reason TEXT,
        folder TEXT,
        messages TEXT NOT NULL,
        on_card INTEGER NOT NULL,
        started_at INTEGER NOT NULL DEFAULT (unixepoch()),
        ended_at INTEGER
    ) STRICT;
    CREATE INDEX rips_by_state ON rips (state);
    """,
    """
    ALTER TABLE rips ADD COLUMN names TEXT;
    CREATE INDEX rips_by_disc ON rips (disc_id);
    """,
    """
    ALTER TABLE rips ADD COLUMN album TEXT;
    UPDATE rips SET state = 'pending'
        WHERE release_id IS NULL AND state IN ('finished', 'kept');
    """,
    """
    ALTER TABLE rips ADD COLUMN chosen_by TEXT;
    ALTER TABLE rips ADD COLUMN country TEXT NOT NULL DEFAULT '';
    """,
    """
    ALTER TABLE rips ADD COLUMN no_cover INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE rip_logs (
        rip_id INTEGER PRIMARY KEY,
        log TEXT NOT NULL
    ) STRICT;
    """,
    "ALTER TABLE drives ADD COLUMN defeats_cache INTEGER",
    "ALTER TABLE rips ADD COLUMN release_group TEXT NOT NULL DEFAULT ''",
]


class DatabaseTooNew(Exception):
    pass


class Database:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, autocommit=False)
        self._db.row_factory = sqlite3.Row
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            self._db.close()
            raise DatabaseTooNew(
                "This database was made by a newer version of gwhipper. Nothing was "
                "changed. Use that version again, or restore an older backup."
            )
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            with self.change() as db:
                for statement in script.split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute(f"PRAGMA user_version = {number:d}")

    @contextmanager
    def change(self) -> Iterator[sqlite3.Connection]:
        """Run changes that all succeed or all fail."""
        with self._lock, self._db:
            yield self._db

    def rows(self, query: str, *values: object) -> list[sqlite3.Row]:
        with self.change() as db:
            return db.execute(query, values).fetchall()

    def close(self) -> None:
        with self._lock:
            self._db.close()
