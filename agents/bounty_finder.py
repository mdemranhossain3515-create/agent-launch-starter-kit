"""Bounty Finder agent: open GitHub issues labelled "bounty" or "help wanted".

Understands plain language ("beginner rust", "paid solidity top 10", "more") as well as
``/bounty ...``. The thinking lives in ``src.bounty_core``.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

import httpx

from agents import README_DIR
from src.base_agent import BaseChatAgent
from src.bounty_core import INTRO, USAGE, SearchRequest, format_results, plan_message
from src.github_issues import run_search
from src.memory import MemoryEntry

CACHE_TTL_SECONDS = 120.0
CACHE_MAX_ENTRIES = 50


class BountyFinderAgent(BaseChatAgent):
    """Searches GitHub's public API; remembers each user's last search for "more"."""

    name = "bounty-finder"
    summary = INTRO
    usage = USAGE
    port_offset = 2
    readme_path = README_DIR / "bounty-finder.md"

    def setup(self) -> None:
        """Create the small in-memory result cache (protects GitHub's rate limit)."""
        self._cache: dict[str, tuple[float, str]] = {}

    def on_forget(self, sender: str) -> None:
        """Forget the user's last search too."""
        self.kv.delete(f"last:{sender}")

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Understand the message, search GitHub (widening if needed) and write the reply."""
        last = SearchRequest.from_dict(self.kv.get(f"last:{sender}"))
        plan = plan_message(text, last)
        if plan.reply is not None:
            return plan.reply
        request = plan.request
        assert request is not None

        cache_key = repr(request.to_dict())
        cached = self._cache.get(cache_key)
        if cached is not None and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            self.kv.set(f"last:{sender}", request.to_dict())
            return cached[1]

        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            outcome = await run_search(request, client)
        reply = format_results(outcome.request, outcome.result, outcome.notes)
        self.kv.set(f"last:{sender}", outcome.request.to_dict())
        self._store_in_cache(cache_key, reply)
        return reply

    def _store_in_cache(self, key: str, reply: str) -> None:
        """Cache a reply, evicting the oldest entry when the cache is full."""
        if len(self._cache) >= CACHE_MAX_ENTRIES:
            oldest = min(self._cache, key=lambda k: self._cache[k][0])
            del self._cache[oldest]
        self._cache[key] = (time.monotonic(), reply)
