"""Echo Agent - Agentverse hosted agent (single file).

Paste this whole file into the Build tab (agent.py) of a hosted agent on Agentverse.
Part of the open-source Agent Launch Starter Kit (MIT license).
"""

import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4

import requests
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)

agent = Agent()
chat_proto = Protocol(spec=chat_protocol_spec)

SUMMARY = "I'm a minimal example agent. I echo what you say and remember your earlier messages."
USAGE = "Send any text and I'll echo it back."
MAX_INPUT_CHARS = 2000
MAX_REPLY_CHARS = 4000
HISTORY_KEEP = 20
HTTP_TIMEOUT = 10


class UserError(Exception):
    """Problem with the user's input or a service; the message is shown to the user."""


def now() -> datetime:
    """Current UTC time."""
    return datetime.now(timezone.utc)


def make_reply(text: str) -> ChatMessage:
    """Build a plain-text chat reply, truncated to a safe length."""
    if len(text) > MAX_REPLY_CHARS:
        text = text[: MAX_REPLY_CHARS - 3] + "..."
    return ChatMessage(
        timestamp=now(),
        msg_id=uuid4(),
        content=[TextContent(type="text", text=text)],
    )


def extract_text(msg: ChatMessage) -> str:
    """Join all text parts of a chat message."""
    parts = [item.text for item in msg.content if isinstance(item, TextContent)]
    return "\n".join(parts).strip()


def has_start_session(msg: ChatMessage) -> bool:
    """True if the message opens a new chat session."""
    return any(isinstance(item, StartSessionContent) for item in msg.content)


def help_text() -> str:
    """Text for the help command."""
    return (
        SUMMARY + "\n\n" + USAGE + "\n\n"
        "General commands: help, history (your recent messages), "
        "forget (delete what I remember about you)."
    )


def greeting() -> str:
    """Text sent when a session starts without any message text."""
    return "Hi! " + SUMMARY + "\nType 'help' to see what I can do."


# ----- memory: Agent Storage keeps data between invocations -------------------


def load_history(ctx: Context, sender: str) -> list:
    """Read this user's remembered messages (oldest first)."""
    try:
        data = ctx.storage.get("hist:" + sender)
    except Exception:  # noqa: BLE001 - memory must never break a reply
        ctx.logger.warning("Could not read memory")
        return []
    return data if isinstance(data, list) else []


def remember(ctx: Context, sender: str, user_text: str, reply: str) -> None:
    """Store the exchange, keeping only the latest messages."""
    history = load_history(ctx, sender)
    history.append({"r": "user", "t": user_text[:300]})
    history.append({"r": "agent", "t": reply[:300]})
    try:
        ctx.storage.set("hist:" + sender, history[-HISTORY_KEEP:])
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not write memory")


def format_history(ctx: Context, sender: str) -> str:
    """Render the user's recent messages."""
    mine = [e["t"] for e in load_history(ctx, sender) if e.get("r") == "user"]
    if not mine:
        return "I don't have any earlier messages from you yet."
    lines = [str(i) + ". " + (t if len(t) <= 80 else t[:77] + "...") for i, t in enumerate(mine[-10:], 1)]
    return "Your recent messages:\n" + "\n".join(lines)


def forget(ctx: Context, sender: str) -> str:
    """Delete this user's remembered messages."""
    count = len(load_history(ctx, sender))
    try:
        ctx.storage.set("hist:" + sender, [])
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not clear memory")
        return "Sorry, I couldn't clear my memory right now."
    return "Done. I deleted " + str(count) + " stored message(s) from our conversation."


# ----- message handling ---------------------------------------------------------


def handle_text(ctx: Context, sender: str, text: str) -> str:
    """Turn one user message into one reply."""
    text = text.strip()
    if not text:
        return greeting()
    if len(text) > MAX_INPUT_CHARS:
        return "That message is too long. Please keep it under " + str(MAX_INPUT_CHARS) + " characters."
    command = text.lower().lstrip("/")
    if command in ("help", "?"):
        return help_text()
    if command == "history":
        return format_history(ctx, sender)
    if command == "forget":
        return forget(ctx, sender)

    history = load_history(ctx, sender)
    try:
        reply = respond(ctx, sender, text, history)
    except UserError as exc:
        reply = str(exc)
    except Exception:  # noqa: BLE001 - keep the agent alive; details go to the log
        ctx.logger.exception("Unhandled error while handling a message")
        reply = "Sorry, something went wrong on my side. Please try again in a moment."
    if not reply.strip():
        reply = "I don't have anything to say to that. Type 'help' to see what I can do."
    remember(ctx, sender, text, reply)
    return reply


@chat_proto.on_message(ChatMessage)
async def on_chat_message(ctx: Context, sender: str, msg: ChatMessage):
    """Acknowledge, handle and answer one incoming chat message."""
    await ctx.send(sender, ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id))
    text = extract_text(msg)
    if not text:
        if has_start_session(msg):
            await ctx.send(sender, make_reply(greeting()))
        return
    await ctx.send(sender, make_reply(handle_text(ctx, sender, text)))


@chat_proto.on_message(ChatAcknowledgement)
async def on_chat_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    """Acknowledgements need no action."""
    ctx.logger.debug("Acknowledgement received")


# ----- echo logic ---------------------------------------------------------------


def respond(ctx: Context, sender: str, text: str, history: list) -> str:
    """Echo the text and mention the previous message if there is one."""
    earlier = [e["t"] for e in history if e.get("r") == "user"]
    reply = "You said: " + text
    if earlier:
        reply += "\nBefore that you told me: " + earlier[-1]
        reply += "\n(I can see " + str(len(earlier)) + " of your earlier message(s).)"
    return reply


agent.include(chat_proto, publish_manifest=True)
