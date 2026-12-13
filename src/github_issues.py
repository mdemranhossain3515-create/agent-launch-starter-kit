"""Async GitHub client for the Bounty Finder (public REST API, no key needed).

All the thinking (understanding messages, building queries, reading answers) lives in
``src.bounty_core``; this module only does the HTTP call and turns network trouble into
friendly errors. Unauthenticated search is rate limited by GitHub.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from src.bounty_core import (
    DEFAULT_LABELS,
    DEFAULT_LIMIT,
    HEADERS,
    SEARCH_URL,
    GitHubError,
    IssueSummary,
    RateLimitError,
    SearchRequest,
    SearchResult,
    build_params,
    build_search_query,
    check_status,
    fallback_requests,
    format_results,
    parse_search_response,
)

__all__ = [
    "DEFAULT_LABELS",
    "GitHubError",
    "IssueSummary",
    "RateLimitError",
    "SearchOutcome",
    "SearchRequest",
    "SearchResult",
    "build_search_query",
    "fetch_page",
    "format_results",
    "run_search",
]


@dataclass(frozen=True)
class SearchOutcome:
    """The search that produced the result, the result, and notes about widening."""

    request: SearchRequest
    result: SearchResult
    notes: tuple[str, ...]


async def fetch_page(request: SearchRequest, client: httpx.AsyncClient) -> SearchResult:
    """Run one GitHub search.

    Raises:
        GitHubError: On timeouts, network problems, rate limits or bad responses.
    """
    try:
        response = await client.get(SEARCH_URL, params=build_params(request), headers=HEADERS)
    except httpx.TimeoutException as exc:
        raise GitHubError("GitHub did not answer in time. Please try again in a moment.") from exc
    except httpx.HTTPError as exc:
        raise GitHubError("I couldn't reach GitHub (network problem). Please try again later.") from exc
    check_status(response.status_code, response.headers, time.time())
    try:
        payload = response.json()
    except ValueError as exc:
        raise GitHubError("GitHub returned an unreadable response.") from exc
    return parse_search_response(payload, request.limit or DEFAULT_LIMIT)


async def run_search(request: SearchRequest, client: httpx.AsyncClient) -> SearchOutcome:
    """Search, and widen the search step by step if nothing is found.

    Raises:
        GitHubError: If every attempt fails.
    """
    last: SearchOutcome | None = None
    for candidate, note in fallback_requests(request):
        result = await fetch_page(candidate, client)
        notes = (note,) if note else ()
        last = SearchOutcome(candidate, result, notes)
        if result.issues:
            return last
    assert last is not None
    return SearchOutcome(request, last.result, ())
