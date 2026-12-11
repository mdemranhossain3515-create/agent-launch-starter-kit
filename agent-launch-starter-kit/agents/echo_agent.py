"""Echo agent: the smallest useful agent, meant for learning the kit."""

from __future__ import annotations

from collections.abc import Sequence

from agents import README_DIR
from src.base_agent import BaseChatAgent
from src.memory import ROLE_USER, MemoryEntry


class EchoAgent(BaseChatAgent):
    """Repeats what you say and shows that it remembers earlier messages."""

    name = "echo-agent"
    summary = (
        "I'm a minimal example agent. I echo what you say and remember "
        "your earlier messages."
    )
    usage = "Send any text and I'll echo it back."
    port_offset = 1
    readme_path = README_DIR / "echo-agent.md"

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Echo ``text`` and mention the previous message if there is one."""
        earlier = [entry for entry in history if entry.role == ROLE_USER]
        reply = f"You said: {text}"
        if earlier:
            reply += (
                f"\nBefore that you told me: {earlier[-1].text}"
                f"\n(I can see {len(earlier)} of your earlier message(s).)"
            )
        return reply
