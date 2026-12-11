"""Tiny thread-safe SQLite wrapper shared by the memory module and the agents."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple

MEMORY_DB = ":memory:"


class StorageError(RuntimeError):
    """Raised when a database operation fails."""


class ExecResult(NamedTuple):
    """Outcome of a write statement."""

    lastrowid: int | None
    rowcount: int


class Database:
    """One SQLite connection guarded by a lock.

    Agents run handlers on a single event loop, but a lock keeps this safe if a
    caller ever uses it from several threads.
    """

    def __init__(self, path: str | Path = MEMORY_DB) -> None:
        self._path = str(path)
        self._lock = threading.RLock()
        try:
            if self._path != MEMORY_DB:
                Path(self._path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                self._path, check_same_thread=False, timeout=10.0
            )
            self._conn.row_factory = sqlite3.Row
            if self._path != MEMORY_DB:
                self._conn.execute("PRAGMA journal_mode=WAL")
        except (OSError, sqlite3.Error) as exc:
            raise StorageError(f"Cannot open database at {self._path!r}: {exc}") from exc

    def script(self, sql: str) -> None:
        """Run a multi-statement script (used for schema creation)."""
        with self._lock:
            try:
                self._conn.executescript(sql)
            except sqlite3.Error as exc:
                raise StorageError(f"Schema error: {exc}") from exc

    def execute(self, sql: str, params: Sequence[Any] = ()) -> ExecResult:
        """Run one write statement and commit."""
        with self._lock:
            try:
                cursor = self._conn.execute(sql, params)
                self._conn.commit()
                return ExecResult(cursor.lastrowid, cursor.rowcount)
            except sqlite3.Error as exc:
                self._conn.rollback()
                raise StorageError(f"Write failed: {exc}") from exc

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """Run one read statement and return all rows."""
        with self._lock:
            try:
                return self._conn.execute(sql, params).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"Read failed: {exc}") from exc

    def close(self) -> None:
        """Close the connection."""
        with self._lock:
            self._conn.close()
