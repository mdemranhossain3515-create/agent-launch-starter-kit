"""Reusable base class for Chat Protocol uAgents with memory and clean handlers.

Subclass ``BaseChatAgent``, set ``name``/``summary``/``port_offset``, implement
``respond`` and (optionally) ``setup`` to register extra uAgents handlers.
"""

from __future__ import annotations

import abc
import asyncio
import warnings
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    chat_protocol_spec,
)

from src.chat import extract_text, has_start_session, make_ack, make_reply
from src.config import Settings
from src.db import Database, StorageError
from src.kvstore import KeyValueStore
from src.logging_setup import get_logger
from src.memory import ROLE_AGENT, ROLE_USER, ConversationMemory, MemoryEntry
from src.textkit import UserError, shorten, split_commands, strip_mentions


def _ensure_event_loop() -> None:
    """Make sure the current thread has an event loop (needed by uagents.Agent)."""
    policy = asyncio.get_event_loop_policy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            loop = policy.get_event_loop()
            if not loop.is_closed():
                return
        except RuntimeError:
            pass
    policy.set_event_loop(policy.new_event_loop())


MAX_INPUT_CHARS = 2000
MAX_STORED_PER_USER = 200


# Raise this (or any subclass) from ``respond``; its message is shown to the user.
UserInputError = UserError


class BaseChatAgent(abc.ABC):
    """A uAgent that speaks the Chat Protocol over an Agentverse mailbox."""

    name: ClassVar[str]
    summary: ClassVar[str]
    port_offset: ClassVar[int]
    usage: ClassVar[str] = ""
    readme_path: ClassVar[Path | None] = None

    def __init__(self, settings: Settings, db: Database | None = None) -> None:
        self.settings = settings
        self.logger = get_logger(self.name)
        self.db = db if db is not None else Database(settings.db_path)
        self.memory = ConversationMemory(self.db, namespace=self.name)
        self.kv = KeyValueStore(self.db, namespace=self.name)

        agent_options: dict[str, Any] = {}
        if self.readme_path is not None and self.readme_path.is_file():
            agent_options["readme_path"] = str(self.readme_path)
            agent_options["publish_agent_details"] = True

        # uagents.Agent reads the current event loop at construction time.
        _ensure_event_loop()
        self.agent = Agent(
            name=self.name,
            seed=settings.seed_for(self.name),
            port=settings.port_for(self.port_offset),
            mailbox=True,
            **agent_options,
        )
        self._register_handlers()
        self.setup()

    # ----- extension points -------------------------------------------------

    @abc.abstractmethod
    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Produce the reply for one user message.

        ``history`` holds earlier messages from this sender (oldest first) and
        does not include ``text``. Raise ``UserInputError`` for invalid input.
        """

    def setup(self) -> None:
        """Hook for subclasses to register extra handlers on ``self.agent``."""

    def on_forget(self, sender: str) -> None:
        """Hook for subclasses to delete extra per-user state when the user types ``forget``."""

    def help_text(self) -> str:
        """Text returned for the ``help`` command."""
        parts = [self.summary]
        if self.usage:
            parts.append(self.usage)
        parts.append(
            "General commands: help, history (your recent messages), "
            "forget (delete what I remember about you), status (check that I am working)."
        )
        return "\n\n".join(parts)

    def status_text(self) -> str:
        """Text returned for the ``status`` command: is the agent alive and is storage working?"""
        try:
            self.db.query("SELECT 1")
            storage = "ok"
        except StorageError:
            storage = "problem"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        return f"{self.name} is running.\nStorage: {storage}\nTime: {now} UTC"

    def greeting(self) -> str:
        """Text sent when a chat session starts without any message text."""
        return f"Hi! I'm {self.name}. {self.summary}\nType 'help' to see what I can do."

    # ----- message handling -------------------------------------------------

    async def handle_text(self, sender: str, text: str) -> str:
        """Turn one user message into one reply.

        Independent of the uAgents runtime, so it can be tested directly.
        """
        text = strip_mentions(text.strip())
        if not text:
            return self.greeting()
        if len(text) > MAX_INPUT_CHARS:
            return f"That message is too long. Please keep it under {MAX_INPUT_CHARS} characters."
        parts = split_commands(text)
        if len(parts) > 1:
            replies = [await self.handle_text(sender, part) for part in parts]
            return "\n\n---\n\n".join(replies)

        command = text.lower().lstrip("/")
        if command in {"help", "?"}:
            return self.help_text()
        if command in {"status", "ping"}:
            return self.status_text()
        if command == "history":
            return self._format_history(sender)
        if command == "forget":
            return self._forget(sender)

        history = self._load_history(sender)
        try:
            reply = await self.respond(sender, text, history)
        except UserInputError as exc:
            reply = str(exc)
        except Exception:  # noqa: BLE001 - keep the agent alive; details go to the log
            self.logger.exception("Unhandled error while handling a message")
            reply = "Sorry, something went wrong on my side. Please try again in a moment."
        if not reply.strip():
            reply = "I don't have anything to say to that. Type 'help' to see what I can do."
        self._remember(sender, text, reply)
        return reply

    async def _on_chat_message(
        self, ctx: Context, sender: str, msg: ChatMessage
    ) -> None:
        """Acknowledge, handle and answer one incoming chat message."""
        await ctx.send(sender, make_ack(msg))
        text = extract_text(msg)
        if not text:
            if has_start_session(msg):
                await ctx.send(sender, make_reply(self.greeting()))
            return
        self.logger.info("Message received (%d characters)", len(text))
        reply = await self.handle_text(sender, text)
        await ctx.send(sender, make_reply(reply))

    def _register_handlers(self) -> None:
        """Wire the Chat Protocol and a startup log line into the agent."""
        chat = Protocol(spec=chat_protocol_spec)

        @chat.on_message(ChatMessage)
        async def on_chat_message(ctx: Context, sender: str, msg: ChatMessage) -> None:
            await self._on_chat_message(ctx, sender, msg)

        @chat.on_message(ChatAcknowledgement)
        async def on_chat_ack(
            ctx: Context, sender: str, msg: ChatAcknowledgement
        ) -> None:
            ctx.logger.debug("Acknowledgement received for %s", msg.acknowledged_msg_id)

        @self.agent.on_event("startup")
        async def on_startup(ctx: Context) -> None:
            ctx.logger.info("%s is up. Address: %s", self.name, ctx.agent.address)

        self.agent.include(chat, publish_manifest=True)

    # ----- memory helpers ---------------------------------------------------

    def _load_history(self, sender: str, limit: int | None = None) -> list[MemoryEntry]:
        """Read recent messages; a storage failure degrades to no history."""
        try:
            return self.memory.recent(sender, limit or self.settings.memory_window)
        except StorageError:
            self.logger.warning("Could not read memory; continuing without it", exc_info=True)
            return []

    def _remember(self, sender: str, text: str, reply: str) -> None:
        """Store the exchange; a storage failure is logged, not raised."""
        try:
            self.memory.add(sender, ROLE_USER, text)
            self.memory.add(sender, ROLE_AGENT, reply)
            self.memory.prune(sender, keep=MAX_STORED_PER_USER)
        except StorageError:
            self.logger.warning("Could not write memory", exc_info=True)

    def _format_history(self, sender: str) -> str:
        """Render the user's recent messages for the ``history`` command."""
        entries = [e for e in self._load_history(sender, limit=20) if e.role == ROLE_USER]
        if not entries:
            return "I don't have any earlier messages from you yet."
        lines = [f"{i}. {shorten(e.text)}" for i, e in enumerate(entries[-10:], start=1)]
        return "Your recent messages:\n" + "\n".join(lines)

    def _forget(self, sender: str) -> str:
        """Delete everything stored for this sender."""
        try:
            removed = self.memory.clear(sender)
            self.on_forget(sender)
        except StorageError:
            self.logger.warning("Could not clear memory", exc_info=True)
            return "Sorry, I couldn't clear my memory right now."
        return f"Done. I deleted {removed} stored message(s) from our conversation."

    # ----- lifecycle --------------------------------------------------------

    @property
    def address(self) -> str:
        """The agent's address (``agent1q...``)."""
        return str(self.agent.address)

    def run(self) -> None:
        """Start the agent (blocks until stopped)."""
        self.logger.info(
            "Starting %s on port %d (mailbox mode)",
            self.name,
            self.settings.port_for(self.port_offset),
        )
        self.agent.run()
