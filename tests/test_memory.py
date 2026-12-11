"""Tests for the SQLite conversation memory (no network)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.db import Database
from src.memory import ROLE_AGENT, ROLE_USER, ConversationMemory


def make_memory(namespace: str = "agent-a", db: Database | None = None) -> ConversationMemory:
    """Create a memory backed by an in-memory database unless one is given."""
    return ConversationMemory(db if db is not None else Database(), namespace=namespace)


def test_recent_returns_messages_oldest_first() -> None:
    memory = make_memory()
    memory.add("alice", ROLE_USER, "first")
    memory.add("alice", ROLE_AGENT, "reply one")
    memory.add("alice", ROLE_USER, "second")
    texts = [entry.text for entry in memory.recent("alice")]
    assert texts == ["first", "reply one", "second"]


def test_recent_respects_limit_and_keeps_newest() -> None:
    memory = make_memory()
    for number in range(5):
        memory.add("alice", ROLE_USER, f"message {number}")
    texts = [entry.text for entry in memory.recent("alice", limit=2)]
    assert texts == ["message 3", "message 4"]


def test_users_are_isolated() -> None:
    memory = make_memory()
    memory.add("alice", ROLE_USER, "hello from alice")
    memory.add("bob", ROLE_USER, "hello from bob")
    assert [e.text for e in memory.recent("alice")] == ["hello from alice"]
    assert memory.count("bob") == 1


def test_namespaces_do_not_share_data() -> None:
    db = Database()
    first = make_memory("agent-a", db)
    second = make_memory("agent-b", db)
    first.add("alice", ROLE_USER, "only for agent a")
    assert second.recent("alice") == []


def test_clear_removes_only_that_user() -> None:
    memory = make_memory()
    memory.add("alice", ROLE_USER, "one")
    memory.add("alice", ROLE_USER, "two")
    memory.add("bob", ROLE_USER, "keep me")
    assert memory.clear("alice") == 2
    assert memory.count("alice") == 0
    assert memory.count("bob") == 1


def test_prune_keeps_only_the_newest() -> None:
    memory = make_memory()
    for number in range(6):
        memory.add("alice", ROLE_USER, f"m{number}")
    assert memory.prune("alice", keep=2) == 4
    assert [e.text for e in memory.recent("alice", limit=10)] == ["m4", "m5"]


def test_bad_input_is_rejected() -> None:
    memory = make_memory()
    with pytest.raises(ValueError):
        memory.add("alice", "robot", "text")
    with pytest.raises(ValueError):
        memory.add("alice", ROLE_USER, "   ")
    with pytest.raises(ValueError):
        memory.add("", ROLE_USER, "text")
    with pytest.raises(ValueError):
        memory.recent("alice", limit=0)
    with pytest.raises(ValueError):
        memory.prune("alice", keep=-1)
    with pytest.raises(ValueError):
        ConversationMemory(Database(), namespace="  ")


def test_long_text_is_truncated() -> None:
    memory = ConversationMemory(Database(), namespace="agent-a", max_text_length=10)
    entry = memory.add("alice", ROLE_USER, "x" * 50)
    assert entry.text == "x" * 10
    assert memory.recent("alice")[0].text == "x" * 10


def test_memory_survives_reopening_the_database(tmp_path: Path) -> None:
    db_file = tmp_path / "nested" / "memory.db"
    first = Database(db_file)
    ConversationMemory(first, namespace="agent-a").add("alice", ROLE_USER, "remember me")
    first.close()

    second = Database(db_file)
    entries = ConversationMemory(second, namespace="agent-a").recent("alice")
    second.close()
    assert [entry.text for entry in entries] == ["remember me"]
