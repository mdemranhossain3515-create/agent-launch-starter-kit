"""Small helpers around the uAgents Chat Protocol message types."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    StartSessionContent,
    TextContent,
)

MAX_REPLY_CHARS = 4000


def extract_text(msg: ChatMessage) -> str:
    """Join all text parts of a chat message into one stripped string."""
    parts = [item.text for item in msg.content if isinstance(item, TextContent)]
    return "\n".join(parts).strip()


def has_start_session(msg: ChatMessage) -> bool:
    """Return True if the message opens a new chat session."""
    return any(isinstance(item, StartSessionContent) for item in msg.content)


def make_ack(msg: ChatMessage) -> ChatAcknowledgement:
    """Build the acknowledgement the Chat Protocol expects for ``msg``."""
    return ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc),
        acknowledged_msg_id=msg.msg_id,
    )


def make_reply(text: str) -> ChatMessage:
    """Build a plain-text chat reply, truncated to a safe length."""
    if len(text) > MAX_REPLY_CHARS:
        text = text[: MAX_REPLY_CHARS - 3] + "..."
    return ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[TextContent(type="text", text=text)],
    )
