"""Bounty Finder agent: open GitHub issues labelled "bounty" or "help wanted"."""

from __future__ import annotations

import time
from collections.abc import Sequence

import httpx

from agents import README_DIR
from src.base_agent import BaseChatAgent, UserInputError
from src.github_issues import (
    GitHubError,
    InvalidQueryError,
    format_issues,
    parse_query,
    search_issues,
)
from src.memory import MemoryEntry

CACHE_TTL_SECONDS = 120.0
CACHE_MAX_ENTRIES = 50


class BountyFinderAgent(BaseChatAgent):
    """Searches GitHub's public API; caches results briefly to respect rate limits."""

    name = "bounty-finder"
    summary = (
        "I find open GitHub issues labelled 'bounty' or 'help wanted' "
        "that match your keywords."
    )
    usage = "Try: python react   or   find bounties for rust solana"
    port_offset = 2
    readme_path = README_DIR / "bounty-finder.md"

    def setup(self) -> None:
        """Create the small in-memory result cache."""
        self._cache: dict[str, tuple[float, str]] = {}

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Search GitHub for the keywords in ``text``."""
        try:
            keywords = parse_query(text)
        except InvalidQueryError as exc:
            raise UserInputError(str(exc)) from exc

        key = " ".join(keywords)
        cached = self._cache.get(key)
        if cached is not None and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]

        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            try:
                result = await search_issues(keywords, client)
            except GitHubError as exc:
                return str(exc)

        reply = format_issues(keywords, result)
        self._store_in_cache(key, reply)
        return reply

    def _store_in_cache(self, key: str, reply: str) -> None:
        """Cache a reply, evicting the oldest entry when the cache is full."""
        if len(self._cache) >= CACHE_MAX_ENTRIES:
            oldest = min(self._cache, key=lambda k: self._cache[k][0])
            del self._cache[oldest]
        self._cache[key] = (time.monotonic(), reply)
