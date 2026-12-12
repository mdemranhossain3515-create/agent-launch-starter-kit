"""Small persistent key-value store (JSON values) on top of the SQLite wrapper.

Used for per-user state such as "my last search", so an agent can answer follow-ups
like "more" even after a restart.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.db import Database

MAX_VALUE_CHARS = 20_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv_store (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (namespace, key)
);
"""


class KeyValueStore:
    """JSON key-value pairs, separated by ``namespace`` (use the agent name)."""

    def __init__(self, db: Database, namespace: str) -> None:
        if not namespace.strip():
            raise ValueError("namespace must not be empty")
        self._db = db
        self._namespace = namespace
        self._db.script(_SCHEMA)

    def get(self, key: str, default: Any = None) -> Any:
        """Return the stored value, or ``default`` if missing or unreadable."""
        rows = self._db.query(
            "SELECT value FROM kv_store WHERE namespace = ? AND key = ?",
            (self._namespace, key),
        )
        if not rows:
            return default
        try:
            return json.loads(rows[0]["value"])
        except ValueError:
            return default

    def set(self, key: str, value: Any) -> None:
        """Store a JSON-serializable value.

        Raises:
            ValueError: If the key is empty or the value is not serializable or too large.
        """
        if not key:
            raise ValueError("key must not be empty")
        try:
            text = json.dumps(value, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"value is not JSON serializable: {exc}") from exc
        if len(text) > MAX_VALUE_CHARS:
            raise ValueError("value is too large")
        updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._db.execute(
            "INSERT INTO kv_store (namespace, key, value, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(namespace, key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (self._namespace, key, text, updated_at),
        )

    def delete(self, key: str) -> bool:
        """Remove a key. Returns True if it existed."""
        result = self._db.execute(
            "DELETE FROM kv_store WHERE namespace = ? AND key = ?", (self._namespace, key)
        )
        return result.rowcount > 0
