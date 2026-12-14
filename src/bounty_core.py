"""Pure logic for the Bounty Finder: understand a message, build the GitHub search,
read the answer and write the reply.

No network and no uAgents here, so it is easy to test. The single-file hosted agent in
``hosted/bounty_finder.py`` is generated from this module.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from src.textkit import UserError, clean_message, smalltalk

SEARCH_URL = "https://api.github.com/search/issues"
DEFAULT_LABELS = ("bounty", "help wanted")
BEGINNER_LABEL = "good first issue"
DEFAULT_LIMIT = 5
MAX_LIMIT = 10
MAX_KEYWORDS = 5
MAX_KEYWORD_LENGTH = 30
MAX_TITLE_LENGTH = 100
MAX_PAGE = 20
SORTS = ("updated", "created", "comments")

INTRO = (
    "I find open GitHub issues labelled 'bounty' or 'help wanted'. "
    "Try: python react, beginner rust, paid solidity, top 10 typescript."
)
USAGE = (
    "Ask me in plain words or with /bounty:\n"
    "- python react  (keywords)\n"
    "- beginner rust  (good first issues)\n"
    "- paid solidity  (issues labelled bounty only)\n"
    "- newest typescript | most discussed go  (sorting)\n"
    "- top 10 python  (how many results, up to 10)\n"
    "- more  (next page of the last search)\n"
    "Questions work too: what is a bounty? how do I claim one?"
)

HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "agent-launch-starter-kit",
}

# alias -> GitHub language name
LANGUAGES = {
    "python": "python", "py": "python", "javascript": "javascript", "js": "javascript",
    "typescript": "typescript", "ts": "typescript", "rust": "rust", "golang": "go",
    "java": "java", "kotlin": "kotlin", "swift": "swift", "cpp": "c++", "c++": "c++",
    "c#": "c#", "csharp": "c#", "php": "php", "ruby": "ruby", "solidity": "solidity",
    "scala": "scala", "dart": "dart",
}
BEGINNER_WORDS = frozenset(
    {"beginner", "beginners", "easy", "starter", "newbie", "newbies", "newcomer", "simple", "firsttimer"}
)
PAID_WORDS = frozenset({"paid", "reward", "rewards", "earn", "money", "cash", "prize", "prizes", "payout"})
SORT_WORDS = {
    "newest": "created", "latest": "created", "recent": "updated",
    "popular": "comments", "discussed": "comments", "active": "comments", "hot": "comments",
    "commented": "comments",
}
STOPWORDS = frozenset(
    {
        "a", "an", "and", "or", "not", "the", "for", "in", "on", "with", "me", "my", "i", "to", "of",
        "about", "some", "any", "all", "that", "are", "is", "there", "please", "plz", "pls", "can",
        "could", "you", "want", "need", "looking", "look", "find", "search", "show", "get", "give",
        "list", "open", "issue", "issues", "bounty", "bounties", "help", "wanted", "task", "tasks",
        "work", "project", "projects", "results", "result", "ones", "one", "only", "most", "top",
        "first", "good", "what", "which", "where", "how", "do", "does", "we", "us", "it", "of",
    }
)
# Colons and quotes are dropped so users cannot inject GitHub search qualifiers.
_BAD_CHARS = re.compile(r"[^a-z0-9+#._-]")
_LIMIT_RE = re.compile(
    r"\b(?:top|first|show|give me|limit|list)\s+(\d{1,2})\b|\b(\d{1,2})\s+(?:results|issues|items|bounties|ones)\b"
)
_MORE_WORDS = frozenset({"more", "next", "next page", "show more", "more please", "more results", "again"})


class GitHubError(UserError):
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
class SearchRequest:
    """What the user is looking for."""

    keywords: tuple[str, ...] = ()
    language: str | None = None
    labels: tuple[str, ...] = DEFAULT_LABELS
    sort: str = "updated"
    limit: int = DEFAULT_LIMIT
    page: int = 1

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form, used to remember the last search."""
        return {
            "keywords": list(self.keywords),
            "language": self.language,
            "labels": list(self.labels),
            "sort": self.sort,
            "limit": self.limit,
            "page": self.page,
        }

    @staticmethod
    def from_dict(data: object) -> "SearchRequest | None":
        """Rebuild a request from stored data; returns None if it is not valid."""
        if not isinstance(data, Mapping):
            return None
        keywords = data.get("keywords")
        labels = data.get("labels")
        language = data.get("language")
        sort = data.get("sort")
        limit = data.get("limit")
        page = data.get("page")
        if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
            return None
        if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):
            return None
        if language is not None and not isinstance(language, str):
            return None
        if sort not in SORTS:
            return None
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIMIT:
            return None
        if not isinstance(page, int) or isinstance(page, bool) or not 1 <= page <= MAX_PAGE:
            return None
        return SearchRequest(tuple(keywords[:MAX_KEYWORDS]), language, tuple(labels), sort, limit, page)


@dataclass(frozen=True)
class Plan:
    """What to do with a message: answer now, or run a search."""

    reply: str | None = None
    request: SearchRequest | None = None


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


# ----- understanding the message ------------------------------------------------------

_FAQ = (
    (
        re.compile(r"\b(?:what(?:'s| is| are)|explain|define)\b.*\bbount(?:y|ies)\b"),
        "A bounty is a reward a project offers for finishing an issue. On GitHub, maintainers often mark "
        "such issues with a 'bounty' label, and the payment terms are written in the issue or the project's "
        "contributing guide. I only search labels, so I can't promise that an issue pays.",
    ),
    (
        re.compile(r"\bhow\b.*\b(?:claim|get paid|collect|apply|take)\b|\bhow does (?:it|this) work\b"),
        "To take an issue: 1) read the issue and CONTRIBUTING.md, 2) comment that you want to work on it and "
        "wait for the maintainer to agree, 3) open a pull request that mentions the issue, 4) the project "
        "arranges any payment. Never pay a fee to receive a reward.",
    ),
    (
        re.compile(r"\b(?:good first issue|help wanted)\b.*\b(?:mean|means|is)\b|\bwhat (?:is|does) (?:a )?(?:good first issue|help wanted)\b"),
        "'help wanted' means maintainers welcome outside contributors. 'good first issue' marks tasks meant "
        "for newcomers. Say 'beginner python' and I will search for them.",
    ),
    (
        re.compile(r"\b(?:where|how)\b.*\b(?:start|begin|contribute)\b|\bhow (?:can|do) i contribute\b"),
        "Start small: pick a language you know, say 'beginner <language>', read the project's README and "
        "CONTRIBUTING.md, and ask in the issue before you start. Small, finished pull requests build trust.",
    ),
    (
        re.compile(r"^(?:is|are|can i|should i|do i)\b.*\b(?:safe|scam|scams|legit|trustworthy)\b"),
        "Be careful with any reward: check who funds it, read the terms in the issue, and never share private "
        "keys or pay fees to claim something. I only list public GitHub issues and cannot vouch for any of them.",
    ),
)


def answer_question(cleaned: str) -> str | None:
    """Short answers to common questions about bounties and contributing."""
    for pattern, answer in _FAQ:
        if pattern.search(cleaned):
            return answer
    return None


def parse_request(text: str) -> SearchRequest:
    """Turn free text such as ``find beginner rust issues, top 10`` into a search request."""
    cleaned = clean_message(text)
    limit = DEFAULT_LIMIT
    match = _LIMIT_RE.search(cleaned)
    if match:
        limit = min(max(int(match.group(1) or match.group(2)), 1), MAX_LIMIT)
        cleaned = cleaned.replace(match.group(0), " ")
    beginner = "good first issue" in cleaned
    cleaned = cleaned.replace("good first issue", " ").replace("help wanted", " ")

    paid = False
    sort = "updated"
    languages: list[str] = []
    keywords: list[str] = []
    for raw in re.split(r"[\s,;]+", cleaned):
        token = _BAD_CHARS.sub("", raw).lstrip("-._")[:MAX_KEYWORD_LENGTH]
        token = token.rstrip(".")
        if not token or token.isdigit():
            continue
        if token in BEGINNER_WORDS:
            beginner = True
        elif token in PAID_WORDS:
            paid = True
        elif token in SORT_WORDS:
            sort = SORT_WORDS[token]
        elif token in LANGUAGES:
            if LANGUAGES[token] not in languages:
                languages.append(LANGUAGES[token])
        elif token not in STOPWORDS and token not in keywords:
            keywords.append(token)

    language = languages[0] if len(languages) == 1 else None
    if len(languages) > 1:
        keywords = languages + keywords
    if paid and beginner:
        labels: tuple[str, ...] = ("bounty", BEGINNER_LABEL)
    elif paid:
        labels = ("bounty",)
    elif beginner:
        labels = (BEGINNER_LABEL,)
    else:
        labels = DEFAULT_LABELS
    return SearchRequest(
        keywords=tuple(keywords[:MAX_KEYWORDS]), language=language, labels=labels, sort=sort, limit=limit
    )


def plan_message(text: str, last: SearchRequest | None) -> Plan:
    """Decide what to do with one message.

    Args:
        text: The user's message (a leading slash and a ``bounty`` command word are fine).
        last: The user's previous search, if any (used for "more").
    """
    cleaned = clean_message(text)
    for command in ("bounty ", "bounties "):
        if cleaned.startswith(command):
            cleaned = cleaned[len(command):]
            break
    reply = smalltalk(cleaned, "the Bounty Finder", INTRO) or answer_question(cleaned)
    if reply:
        return Plan(reply=reply)
    if cleaned in _MORE_WORDS:
        if last is None:
            return Plan(reply="There is no earlier search to continue. Try: python react")
        if last.page >= MAX_PAGE:
            return Plan(reply="That is as far as I can page. Try a more specific search.")
        return Plan(request=replace(last, page=last.page + 1))
    return Plan(request=parse_request(cleaned))


# ----- building the search --------------------------------------------------------------


def build_search_query(request: SearchRequest) -> str:
    """Build the GitHub search ``q`` string for open, unassigned labelled issues."""
    labels = ",".join(f'"{label}"' for label in request.labels)
    parts = ["is:issue", "is:open", "no:assignee", f"label:{labels}"]
    if request.language:
        parts.append(f"language:{request.language}")
    parts.extend(request.keywords)
    return " ".join(parts)


def build_params(request: SearchRequest) -> dict[str, str]:
    """Query-string parameters for the GitHub search endpoint."""
    return {
        "q": build_search_query(request),
        "sort": request.sort,
        "order": "desc",
        "per_page": str(request.limit),
        "page": str(request.page),
    }


def fallback_requests(request: SearchRequest) -> list[tuple[SearchRequest, str]]:
    """The search to try first, then wider ones if it finds nothing (never when paging)."""
    attempts: list[tuple[SearchRequest, str]] = [(request, "")]
    if request.page > 1:
        return attempts
    widened = request
    if request.labels != DEFAULT_LABELS:
        widened = replace(widened, labels=DEFAULT_LABELS)
        attempts.append((widened, "Nothing matched the narrow labels, so I searched 'bounty' and 'help wanted'."))
    if request.language:
        attempts.append(
            (
                replace(widened, language=None),
                f"Nothing found in {request.language}, so I searched all languages.",
            )
        )
    return attempts


# ----- reading GitHub's answer --------------------------------------------------------------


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


def _wait_seconds(retry_after: str | None, reset: str | None, now: float) -> int | None:
    """Work out how long to wait from GitHub's rate-limit headers."""
    if retry_after and str(retry_after).strip().isdigit():
        return int(str(retry_after).strip())
    if reset and str(reset).strip().isdigit():
        return max(0, int(str(reset).strip()) - int(now))
    return None


def check_status(status: int, headers: Mapping[str, str], now: float) -> None:
    """Raise a ``GitHubError`` for any status other than 200.

    Args:
        status: HTTP status code.
        headers: Response headers (lower-case lookups are used).
        now: Current epoch seconds, for rate-limit reset times.
    """
    if status == 200:
        return
    if status in (403, 429):
        remaining = headers.get("x-ratelimit-remaining")
        retry_after = headers.get("retry-after")
        if status == 429 or remaining == "0" or retry_after:
            raise RateLimitError(_wait_seconds(retry_after, headers.get("x-ratelimit-reset"), now))
        raise GitHubError("GitHub refused the request (HTTP 403).")
    if status == 422:
        raise GitHubError("GitHub could not process that search. Try simpler keywords.")
    if status >= 500:
        raise GitHubError("GitHub is having trouble right now. Please try again later.")
    raise GitHubError(f"Unexpected response from GitHub (HTTP {status}).")


# ----- writing the reply ----------------------------------------------------------------------


def describe_request(request: SearchRequest) -> str:
    """One line that says how the message was understood."""
    parts = list(request.keywords)
    if request.language:
        parts.append(f"language: {request.language}")
    parts.append("labels: " + " / ".join(request.labels))
    if request.sort != "updated":
        parts.append("sorted by " + ("newest" if request.sort == "created" else "most comments"))
    return " | ".join(parts)


def format_results(
    request: SearchRequest, result: SearchResult, notes: Sequence[str] = ()
) -> str:
    """Render a search result as a chat-friendly text block."""
    header = f"\U0001f50e Bounty search: {describe_request(request)}"
    lines = [header]
    lines.extend(notes)
    if not result.issues:
        if request.page > 1:
            lines.append("No more results for this search.")
        else:
            lines.append(
                "No open, unassigned issues matched. Try fewer words, a different language, "
                "or 'beginner <language>'."
            )
        return "\n".join(lines)
    first = (request.page - 1) * request.limit + 1
    last = first + len(result.issues) - 1
    lines.append(f"Found {result.total} issue(s). Showing {first}-{last}:")
    lines.append("")
    for index, issue in enumerate(result.issues, start=first):
        labels = ", ".join(issue.labels) if issue.labels else "no labels"
        lines.append(f"{index}. {issue.repo} - {issue.title}")
        lines.append(f"   \U0001f3f7 {labels} | \U0001f4ac {issue.comments} | updated {issue.updated}")
        lines.append(f"   {issue.url}")
        lines.append("")
    if first + len(result.issues) <= result.total:
        lines.append('Say "more" for the next page, or add words like "beginner", "rust" or "top 10" to refine.')
    else:
        lines.append('That is everything for this search. Add words like "beginner" or a language to refine.')
    return "\n".join(lines)
