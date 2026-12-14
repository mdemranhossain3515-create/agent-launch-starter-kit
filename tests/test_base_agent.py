"""Tests for the message-handling logic of BaseChatAgent.

Skipped if uagents is not installed. Constructing the agent does not start it or
touch the network; only ``handle_text`` is exercised.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

import pytest

pytest.importorskip("uagents")

from src.base_agent import MAX_INPUT_CHARS, BaseChatAgent, UserInputError  # noqa: E402
from src.config import Settings  # noqa: E402
from src.db import Database  # noqa: E402
from src.memory import MemoryEntry  # noqa: E402


class DummyAgent(BaseChatAgent):
    """Tiny agent used only in tests."""

    name = "dummy-agent"
    summary = "A test agent."
    usage = "Say anything."
    port_offset = 9

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        if text == "bad":
            raise UserInputError("Please send something better.")
        if text == "empty":
            return "   "
        if text == "boom":
            raise RuntimeError("internal secret detail")
        return f"seen {len(history)}"


def make_agent() -> DummyAgent:
    settings = Settings(agent_seed="unit-test-seed-phrase", db_path=Path(":memory:"))
    return DummyAgent(settings, db=Database())


def ask(agent: DummyAgent, text: str, sender: str = "user-1") -> str:
    return asyncio.run(agent.handle_text(sender, text))


def test_help_describes_the_agent() -> None:
    reply = ask(make_agent(), "help")
    assert "A test agent." in reply
    assert "Say anything." in reply
    assert "forget" in reply


def test_agent_remembers_earlier_messages() -> None:
    agent = make_agent()
    assert ask(agent, "hello") == "seen 0"
    assert ask(agent, "again") == "seen 2"  # one user message + one reply
    assert "1. hello" in ask(agent, "history")


def test_memory_is_per_sender_and_can_be_forgotten() -> None:
    agent = make_agent()
    ask(agent, "hello", sender="alice")
    assert ask(agent, "hello", sender="bob") == "seen 0"
    assert "Done." in ask(agent, "forget", sender="alice")
    assert ask(agent, "history", sender="alice").startswith("I don't have")


def test_user_errors_are_shown_and_unexpected_errors_are_hidden() -> None:
    agent = make_agent()
    assert ask(agent, "bad") == "Please send something better."
    reply = ask(agent, "boom")
    assert "went wrong" in reply
    assert "secret" not in reply


def test_overlong_messages_are_rejected_without_calling_respond() -> None:
    reply = ask(make_agent(), "x" * (MAX_INPUT_CHARS + 1))
    assert "too long" in reply


def test_empty_input_and_empty_replies_do_not_crash() -> None:
    agent = make_agent()
    assert "Type 'help'" in ask(agent, "   ")
    assert "Type 'help'" in ask(agent, "empty")


def test_status_command_reports_that_the_agent_is_running() -> None:
    agent = make_agent()
    for command in ("status", "/status", "ping"):
        reply = ask(agent, command)
        assert "dummy-agent is running." in reply
        assert "Storage: ok" in reply
        assert reply.rstrip().endswith("UTC")


def test_help_mentions_the_status_command() -> None:
    assert "status" in ask(make_agent(), "help")
