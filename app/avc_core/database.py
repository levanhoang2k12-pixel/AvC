"""The SQLite layer.

The background process is the only writer. Every arrow press commits one transaction with
synchronous=FULL, so a power loss either records the whole step or none of it - never half a
learning cycle.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from . import paths

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS words(
    id        INTEGER PRIMARY KEY,
    en        TEXT    NOT NULL,
    vi        TEXT    NOT NULL,
    level     TEXT    NOT NULL CHECK(level IN ('A1','A2','B1','B2','C1','C2')),
    norm_en   TEXT    NOT NULL UNIQUE,
    pos       TEXT,
    freq_rank INTEGER,
    source    TEXT    NOT NULL DEFAULT 'bundled'
);
CREATE INDEX IF NOT EXISTS ix_words_level ON words(level);

CREATE TABLE IF NOT EXISTS word_state(
    word_id            INTEGER PRIMARY KEY REFERENCES words(id) ON DELETE CASCADE,
    status             TEXT    NOT NULL CHECK(status IN ('learning','completed')),
    cycle              INTEGER NOT NULL DEFAULT 1,
    times_shown        INTEGER NOT NULL DEFAULT 0,
    times_confirmed    INTEGER NOT NULL DEFAULT 0,
    lifetime_shown     INTEGER NOT NULL DEFAULT 0,
    lifetime_confirmed INTEGER NOT NULL DEFAULT 0,
    first_seen_turn    INTEGER NOT NULL,
    last_shown_turn    INTEGER NOT NULL,
    last_shown_at      TEXT    NOT NULL,
    completed_at       TEXT
);

CREATE TABLE IF NOT EXISTS review_queue(
    id         INTEGER PRIMARY KEY,
    word_id    INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    review_no  INTEGER NOT NULL CHECK(review_no IN (1,2)),
    due_turn   INTEGER NOT NULL,
    created_at TEXT    NOT NULL,
    UNIQUE(word_id, review_no)
);
CREATE INDEX IF NOT EXISTS ix_queue_due ON review_queue(due_turn);

CREATE TABLE IF NOT EXISTS events(
    id      INTEGER PRIMARY KEY,
    turn    INTEGER NOT NULL,
    word_id INTEGER,
    kind    TEXT    NOT NULL,
    at      TEXT    NOT NULL
);
"""


class Database:
    def __init__(self, path: str | Path | None = None):
        target = Path(path) if path else paths.database_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(target)
        self.connection = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self._depth = threading.local()

        self.execute("PRAGMA journal_mode=WAL;")
        self.execute("PRAGMA synchronous=FULL;")
        self.execute("PRAGMA foreign_keys=ON;")
        self.execute("PRAGMA busy_timeout=5000;")
        self.script(SCHEMA)

    def _in_transaction(self) -> bool:
        return getattr(self._depth, "value", 0) > 0

    def execute(self, sql: str, parameters: tuple = ()) -> None:
        with self.lock:
            self.connection.execute(sql, parameters)
            if not self._in_transaction():
                self.connection.commit()

    def script(self, sql: str) -> None:
        with self.lock:
            self.connection.executescript(sql)

    def query(self, sql: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.connection.execute(sql, parameters).fetchall()

    def one(self, sql: str, parameters: tuple = ()):
        rows = self.query(sql, parameters)
        if not rows:
            return None
        return rows[0][0]

    @contextmanager
    def transaction(self):
        """Re-entrant: the engine can nest steps, and only the outermost one commits."""
        with self.lock:
            depth = getattr(self._depth, "value", 0)
            if depth == 0:
                self.connection.execute("BEGIN IMMEDIATE;")
            self._depth.value = depth + 1
            try:
                yield self
            except Exception:
                self._depth.value = depth
                if depth == 0:
                    self.connection.rollback()
                raise
            else:
                self._depth.value = depth
                if depth == 0:
                    self.connection.commit()

    def get_meta(self, key: str, default: str = "") -> str:
        value = self.one("SELECT value FROM meta WHERE key = ?;", (key,))
        return default if value is None else str(value)

    def set_meta(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value;",
            (key, value),
        )

    def long_meta(self, key: str, default: int = 0) -> int:
        raw = self.get_meta(key, "")
        try:
            return int(raw)
        except ValueError:
            return default

    def checkpoint(self) -> None:
        try:
            self.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except sqlite3.Error as exc:
            paths.error("Checkpoint failed", exc)

    def close(self) -> None:
        try:
            self.checkpoint()
            self.connection.close()
        except sqlite3.Error as exc:
            paths.error("Close failed", exc)
