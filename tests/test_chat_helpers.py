"""Tests for Chat Protocol helpers. Skipped if uagents-core is not installed."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

chat_module = pytest.importorskip("uagents_core.contrib.protocols.chat")

from src.chat import MAX_REPLY_CHARS, extract_text, make_ack, make_reply  # noqa: E402


def make_message(*texts: str):
    """Build a ChatMessage containing one text part per argument."""
    return chat_module.ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[chat_module.TextContent(type="text", text=text) for text in texts],
    )


def test_extract_text_joins_text_parts() -> None:
    assert extract_text(make_message("hello", "world")) == "hello\nworld"


def test_extract_text_of_empty_message_is_empty() -> None:
    assert extract_text(make_message()) == ""


def test_make_ack_points_at_the_original_message() -> None:
    message = make_message("hi")
    assert make_ack(message).acknowledged_msg_id == message.msg_id


def test_make_reply_wraps_text() -> None:
    reply = make_reply("hello")
    assert extract_text(reply) == "hello"


def test_make_reply_truncates_long_text() -> None:
    reply = make_reply("x" * (MAX_REPLY_CHARS + 500))
    text = extract_text(reply)
    assert len(text) == MAX_REPLY_CHARS
    assert text.endswith("...")
