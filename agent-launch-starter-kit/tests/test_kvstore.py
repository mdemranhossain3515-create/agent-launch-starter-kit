"""Tests for the SQLite key-value store."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.db import Database
from src.kvstore import MAX_VALUE_CHARS, KeyValueStore


def test_set_get_overwrite_delete() -> None:
    store = KeyValueStore(Database(), "agent-a")
    assert store.get("missing") is None
    assert store.get("missing", "fallback") == "fallback"
    store.set("last", {"page": 1, "words": ["a", "b"]})
    assert store.get("last") == {"page": 1, "words": ["a", "b"]}
    store.set("last", {"page": 2})
    assert store.get("last") == {"page": 2}
    assert store.delete("last") is True
    assert store.delete("last") is False


def test_namespaces_are_separate() -> None:
    db = Database()
    first, second = KeyValueStore(db, "a"), KeyValueStore(db, "b")
    first.set("k", 1)
    assert second.get("k") is None


def test_bad_values_are_rejected() -> None:
    store = KeyValueStore(Database(), "agent-a")
    with pytest.raises(ValueError):
        store.set("", 1)
    with pytest.raises(ValueError):
        store.set("k", {1, 2})
    with pytest.raises(ValueError):
        store.set("k", "x" * (MAX_VALUE_CHARS + 1))
    with pytest.raises(ValueError):
        KeyValueStore(Database(), " ")


def test_values_survive_reopening(tmp_path: Path) -> None:
    path = tmp_path / "kv.db"
    first = Database(path)
    KeyValueStore(first, "a").set("k", [1, 2, 3])
    first.close()
    second = Database(path)
    assert KeyValueStore(second, "a").get("k") == [1, 2, 3]
    second.close()
