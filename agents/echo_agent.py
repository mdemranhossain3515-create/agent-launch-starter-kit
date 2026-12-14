"""Echo agent: the smallest useful agent, meant for learning. It also explains the kit."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from agents import README_DIR
from src.base_agent import BaseChatAgent
from src.echo_core import INTRO, USAGE, respond_echo
from src.memory import ROLE_USER, MemoryEntry


class EchoAgent(BaseChatAgent):
    """Echoes your words, remembers the conversation and answers questions about the kit."""

    name = "echo-agent"
    summary = INTRO
    usage = USAGE
    port_offset = 1
    readme_path = README_DIR / "echo-agent.md"

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Answer one message using the shared echo logic."""
        earlier = [entry.text for entry in history if entry.role == ROLE_USER]
        return respond_echo(sender, text, earlier, datetime.now(timezone.utc))
