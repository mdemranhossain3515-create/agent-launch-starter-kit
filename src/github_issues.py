"""Find open GitHub issues labelled "bounty" or "help wanted" (public REST API).

No API key is needed, but unauthenticated search is rate limited by GitHub, so
this module turns rate-limit and network problems into friendly errors.
Everything except ``search_issues`` is pure and easy to unit test.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

SEARCH_URL = "https://api.github.com/search/issues"
DEFAULT_LABELS = ("bounty", "help wanted")
DEFAULT_LIMIT = 5
MAX_KEYWORDS = 5
MAX_KEYWORD_LENGTH = 30
MAX_TITLE_LENGTH = 100

_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "agent-launch-starter-kit",
}
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "or", "not", "the", "for", "in", "on", "with", "me", "my",
        "please", "find", "search", "show", "get", "some", "open", "issue", "issues",
        "bounty", "bounties", "help", "wanted",
    }
)
# Only letters, digits and a few symbols used in tech names (c++, c#, node.js).
# Colons and quotes are dropped so users cannot inject search qualifiers.
_DISALLOWED_CHARS = re.compile(r"[^A-Za-z0-9+#._-]")


class InvalidQueryError(ValueError):
    """The user's query has no usable keywords. The message is user-facing."""


class GitHubError(RuntimeError):
    """A GitHub request failed. The message is safe to show to the user."""


class RateLimitError(GitHubError):
    """GitHub's rate limit was hit."""

    def __init__(self, wait_seconds: int | None) -> None:
        if wait_seconds is None:
            message = "GitHub's rate limit was reached. Please try again in a minute."
        else:
            message = (
                "GitHub's rate limit was reached. "
                f"Please try again in about {max(wait_seconds, 1)} seconds."
            )
        super().__init__(message)
        self.wait_seconds = wait_seconds


@dataclass(frozen=True)
class IssueSummary:
    """The few fields of an issue we show to the user."""

    title: str
    url: str
    repo: str
    labels: tuple[str, ...]
    comments: int
    updated: str


@dataclass(frozen=True)
class SearchResult:
    """Issues found plus GitHub's total match count."""

    total: int
    issues: list[IssueSummary]


def parse_query(text: str) -> list[str]:
    """Turn free text such as ``find bounties for python react`` into keywords.

    Raises:
        InvalidQueryError: If nothing usable is left after cleaning.
    """
    keywords: list[str] = []
    for raw in re.split(r"[\s,;]+", text):
        token = _DISALLOWED_CHARS.sub("", raw).lstrip("-._").lower()
        token = token[:MAX_KEYWORD_LENGTH]
        if not token or token in _STOPWORDS or token in keywords:
            continue
        keywords.append(token)
    if not keywords:
        raise InvalidQueryError(
            "Please send a few keywords, for example: python react"
        )
    return keywords[:MAX_KEYWORDS]


def build_search_query(keywords: Sequence[str]) -> str:
    """Build the GitHub search ``q`` string for open, unassigned labelled issues."""
    labels = ",".join(f'"{label}"' for label in DEFAULT_LABELS)
    return " ".join(["is:issue", "is:open", "no:assignee", f"label:{labels}", *keywords])


def _repo_name(item: Mapping[str, Any]) -> str:
    """Extract ``owner/repo`` from an issue item."""
    repo_url = item.get("repository_url")
    if isinstance(repo_url, str) and "/repos/" in repo_url:
        return repo_url.split("/repos/", 1)[1]
    html_url = item.get("html_url")
    if isinstance(html_url, str):
        parts = html_url.split("/")
        if len(parts) >= 5:
            return f"{parts[3]}/{parts[4]}"
    return "unknown/unknown"


def _parse_item(item: object) -> IssueSummary | None:
    """Convert one raw search item, or return None if it is unusable."""
    if not isinstance(item, Mapping):
        return None
    title = item.get("title")
    url = item.get("html_url")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(url, str) or not url.startswith("https://github.com/"):
        return None
    title = " ".join(title.split())
    if len(title) > MAX_TITLE_LENGTH:
        title = title[: MAX_TITLE_LENGTH - 3] + "..."

    raw_labels = item.get("labels")
    labels: list[str] = []
    if isinstance(raw_labels, list):
        for label in raw_labels:
            if isinstance(label, Mapping) and isinstance(label.get("name"), str):
                labels.append(label["name"])

    comments = item.get("comments")
    updated = item.get("updated_at")
    return IssueSummary(
        title=title,
        url=url,
        repo=_repo_name(item),
        labels=tuple(labels),
        comments=comments if isinstance(comments, int) and not isinstance(comments, bool) else 0,
        updated=updated[:10] if isinstance(updated, str) else "unknown",
    )


def parse_search_response(payload: object, limit: int = DEFAULT_LIMIT) -> SearchResult:
    """Parse the JSON body of a GitHub issue search.

    Raises:
        GitHubError: If the payload does not look like a search response.
    """
    if not isinstance(payload, Mapping):
        raise GitHubError("GitHub returned an unexpected response.")
    items = payload.get("items")
    if not isinstance(items, list):
        raise GitHubError("GitHub returned an unexpected response.")

    issues: list[IssueSummary] = []
    for item in items:
        issue = _parse_item(item)
        if issue is not None:
            issues.append(issue)
        if len(issues) >= limit:
            break

    total = payload.get("total_count")
    if not isinstance(total, int) or isinstance(total, bool):
        total = len(issues)
    return SearchResult(total=max(total, len(issues)), issues=issues)


def format_issues(keywords: Sequence[str], result: SearchResult) -> str:
    """Render a search result as a chat-friendly text block."""
    query = " ".join(keywords)
    if not result.issues:
        return (
            f'No open, unassigned issues labelled "bounty" or "help wanted" matched '
            f'"{query}". Try fewer or broader keywords.'
        )
    lines = [
        f'Found {result.total} open issue(s) for "{query}". '
        f"Showing {len(result.issues)}:",
        "",
    ]
    for index, issue in enumerate(result.issues, start=1):
        labels = ", ".join(issue.labels) if issue.labels else "no labels"
        lines.append(f"{index}. {issue.repo}: {issue.title}")
        lines.append(f"   {labels} | {issue.comments} comment(s) | updated {issue.updated}")
        lines.append(f"   {issue.url}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _wait_seconds(retry_after: str | None, reset: str | None, now: float) -> int | None:
    """Work out how long to wait from GitHub's rate-limit headers."""
    if retry_after and retry_after.strip().isdigit():
        return int(retry_after.strip())
    if reset and reset.strip().isdigit():
        return max(0, int(reset.strip()) - int(now))
    return None


def check_response(response: httpx.Response, now: float | None = None) -> None:
    """Raise a ``GitHubError`` for any non-200 response.

    Args:
        response: The HTTP response from GitHub.
        now: Current epoch seconds (injectable for tests).
    """
    status = response.status_code
    if status == 200:
        return
    if status in (403, 429):
        remaining = response.headers.get("x-ratelimit-remaining")
        retry_after = response.headers.get("retry-after")
        if status == 429 or remaining == "0" or retry_after:
            current = time.time() if now is None else now
            raise RateLimitError(
                _wait_seconds(retry_after, response.headers.get("x-ratelimit-reset"), current)
            )
        raise GitHubError("GitHub refused the request (HTTP 403).")
    if status == 422:
        raise GitHubError("GitHub could not process that search. Try simpler keywords.")
    if status >= 500:
        raise GitHubError("GitHub is having trouble right now. Please try again later.")
    raise GitHubError(f"Unexpected response from GitHub (HTTP {status}).")


async def search_issues(
    keywords: Sequence[str],
    client: httpx.AsyncClient,
    limit: int = DEFAULT_LIMIT,
) -> SearchResult:
    """Search GitHub for open bounty / help-wanted issues matching ``keywords``.

    Raises:
        GitHubError: On timeouts, network problems, rate limits or bad responses.
    """
    params = {
        "q": build_search_query(keywords),
        "sort": "updated",
        "order": "desc",
        "per_page": str(limit),
    }
    try:
        response = await client.get(SEARCH_URL, params=params, headers=_HEADERS)
    except httpx.TimeoutException as exc:
        raise GitHubError("GitHub did not answer in time. Please try again in a moment.") from exc
    except httpx.HTTPError as exc:
        raise GitHubError("I couldn't reach GitHub (network problem). Please try again later.") from exc
    check_response(response)
    try:
        payload = response.json()
    except ValueError as exc:
        raise GitHubError("GitHub returned an unreadable response.") from exc
    return parse_search_response(payload, limit)
