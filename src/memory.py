"""Persistent per-user conversation memory backed by SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from src.db import Database

ROLE_USER = "user"
ROLE_AGENT = "agent"
_ROLES = frozenset({ROLE_USER, ROLE_AGENT})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation_memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    namespace TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'agent')),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_lookup
    ON conversation_memory (namespace, user_id, id);
"""


@dataclass(frozen=True)
class MemoryEntry:
    """One remembered message."""

    id: int
    user_id: str
    role: str
    text: str
    created_at: str


class ConversationMemory:
    """Remember what each user said to one agent.

    ``namespace`` keeps agents that share one database file from seeing each
    other's conversations (use the agent name).
    """

    def __init__(self, db: Database, namespace: str, max_text_length: int = 2000) -> None:
        if not namespace.strip():
            raise ValueError("namespace must not be empty")
        if max_text_length < 1:
            raise ValueError("max_text_length must be >= 1")
        self._db = db
        self._namespace = namespace
        self._max_text_length = max_text_length
        self._db.script(_SCHEMA)

    def add(self, user_id: str, role: str, text: str) -> MemoryEntry:
        """Store one message and return it.

        Raises:
            ValueError: If ``role`` is unknown or ``user_id``/``text`` is empty.
            StorageError: If the database write fails.
        """
        if role not in _ROLES:
            raise ValueError(f"role must be one of {sorted(_ROLES)}, got {role!r}")
        if not user_id:
            raise ValueError("user_id must not be empty")
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("text must not be empty")
        cleaned = cleaned[: self._max_text_length]
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        result = self._db.execute(
            "INSERT INTO conversation_memory (namespace, user_id, role, text, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (self._namespace, user_id, role, cleaned, created_at),
        )
        return MemoryEntry(
            id=int(result.lastrowid or 0),
            user_id=user_id,
            role=role,
            text=cleaned,
            created_at=created_at,
        )

    def recent(self, user_id: str, limit: int = 10) -> list[MemoryEntry]:
        """Return up to ``limit`` latest messages for a user, oldest first."""
        if limit < 1:
            raise ValueError("limit must be >= 1")
        rows = self._db.query(
            "SELECT id, user_id, role, text, created_at FROM conversation_memory "
            "WHERE namespace = ? AND user_id = ? ORDER BY id DESC LIMIT ?",
            (self._namespace, user_id, limit),
        )
        return [
            MemoryEntry(
                id=row["id"],
                user_id=row["user_id"],
                role=row["role"],
                text=row["text"],
                created_at=row["created_at"],
            )
            for row in reversed(rows)
        ]

    def count(self, user_id: str) -> int:
        """Return how many messages are stored for a user."""
        rows = self._db.query(
            "SELECT COUNT(*) AS n FROM conversation_memory "
            "WHERE namespace = ? AND user_id = ?",
            (self._namespace, user_id),
        )
        return int(rows[0]["n"])

    def clear(self, user_id: str) -> int:
        """Delete everything stored for a user. Returns the number of rows removed."""
        result = self._db.execute(
            "DELETE FROM conversation_memory WHERE namespace = ? AND user_id = ?",
            (self._namespace, user_id),
        )
        return result.rowcount

    def prune(self, user_id: str, keep: int) -> int:
        """Keep only the newest ``keep`` messages for a user. Returns rows removed."""
        if keep < 0:
            raise ValueError("keep must be >= 0")
        result = self._db.execute(
            "DELETE FROM conversation_memory WHERE namespace = ? AND user_id = ? "
            "AND id NOT IN ("
            "SELECT id FROM conversation_memory WHERE namespace = ? AND user_id = ? "
            "ORDER BY id DESC LIMIT ?)",
            (self._namespace, user_id, self._namespace, user_id, keep),
        )
        return result.rowcount
