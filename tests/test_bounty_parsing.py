"""Tests for GitHub bounty search parsing and error handling (network is mocked)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from src.github_issues import (
    GitHubError,
    InvalidQueryError,
    RateLimitError,
    SearchResult,
    build_search_query,
    check_response,
    format_issues,
    parse_query,
    parse_search_response,
    search_issues,
)

SAMPLE_PAYLOAD = {
    "total_count": 42,
    "items": [
        {
            "title": "Add dark mode   to the dashboard",
            "html_url": "https://github.com/acme/dashboard/issues/7",
            "repository_url": "https://api.github.com/repos/acme/dashboard",
            "labels": [{"name": "bounty"}, {"name": "help wanted"}],
            "comments": 3,
            "updated_at": "2026-12-01T10:20:30Z",
        },
        {"title": "No url here", "labels": []},
        "not even a dict",
        {
            "title": "Fix flaky test",
            "html_url": "https://github.com/acme/api/issues/9",
            "repository_url": "https://api.github.com/repos/acme/api",
            "labels": [],
            "comments": 0,
            "updated_at": "2026-11-30T08:00:00Z",
        },
        {
            "title": "Link to somewhere else",
            "html_url": "https://evil.example.com/phish",
            "labels": [],
        },
    ],
}


def run(coro):
    """Run a coroutine to completion."""
    return asyncio.run(coro)


def make_client(handler) -> httpx.AsyncClient:
    """Create an async client whose requests are answered by ``handler``."""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ----- query parsing --------------------------------------------------------


def test_parse_query_extracts_keywords() -> None:
    assert parse_query("python react") == ["python", "react"]


def test_parse_query_drops_filler_words_and_duplicates() -> None:
    assert parse_query("Find me bounties for Python, python and React please") == [
        "python",
        "react",
    ]


def test_parse_query_keeps_tech_names() -> None:
    assert parse_query("c++ c# node.js") == ["c++", "c#", "node.js"]


def test_parse_query_blocks_qualifier_injection() -> None:
    keywords = parse_query('repo:secret/private -label:bounty "user:bob" rust')
    assert all(":" not in word and '"' not in word for word in keywords)
    assert not any(word.startswith("-") for word in keywords)
    assert "rust" in keywords


def test_parse_query_limits_keyword_count_and_length() -> None:
    keywords = parse_query("a1 b2 c3 d4 e5 f6 g7 " + "x" * 100)
    assert len(keywords) == 5
    assert parse_query("x" * 100) == ["x" * 30]


def test_parse_query_rejects_empty_input() -> None:
    for text in ("", "   ", "find bounties for me please", ":::"):
        with pytest.raises(InvalidQueryError):
            parse_query(text)


def test_build_search_query() -> None:
    query = build_search_query(["python", "react"])
    assert query.startswith("is:issue is:open no:assignee")
    assert 'label:"bounty","help wanted"' in query
    assert query.endswith("python react")


# ----- response parsing -----------------------------------------------------


def test_parse_search_response_keeps_only_valid_items() -> None:
    result = parse_search_response(SAMPLE_PAYLOAD)
    assert result.total == 42
    assert [issue.title for issue in result.issues] == [
        "Add dark mode to the dashboard",
        "Fix flaky test",
    ]
    first = result.issues[0]
    assert first.repo == "acme/dashboard"
    assert first.labels == ("bounty", "help wanted")
    assert first.comments == 3
    assert first.updated == "2026-12-01"


def test_parse_search_response_respects_limit() -> None:
    result = parse_search_response(SAMPLE_PAYLOAD, limit=1)
    assert len(result.issues) == 1


def test_parse_search_response_rejects_garbage() -> None:
    for payload in (None, [], "text", {"items": "nope"}, {}):
        with pytest.raises(GitHubError):
            parse_search_response(payload)


def test_long_titles_are_shortened() -> None:
    payload = {
        "items": [
            {
                "title": "T" * 300,
                "html_url": "https://github.com/a/b/issues/1",
                "repository_url": "https://api.github.com/repos/a/b",
            }
        ]
    }
    title = parse_search_response(payload).issues[0].title
    assert len(title) == 100
    assert title.endswith("...")


def test_format_issues_lists_results() -> None:
    text = format_issues(["python"], parse_search_response(SAMPLE_PAYLOAD))
    assert 'Found 42 open issue(s) for "python"' in text
    assert "1. acme/dashboard: Add dark mode to the dashboard" in text
    assert "https://github.com/acme/api/issues/9" in text


def test_format_issues_handles_no_results() -> None:
    text = format_issues(["zzz"], SearchResult(total=0, issues=[]))
    assert "No open, unassigned issues" in text


# ----- HTTP error handling --------------------------------------------------


def test_rate_limit_is_detected_from_headers() -> None:
    response = httpx.Response(
        403,
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1060"},
    )
    with pytest.raises(RateLimitError) as info:
        check_response(response, now=1000.0)
    assert info.value.wait_seconds == 60
    assert "60 seconds" in str(info.value)


def test_retry_after_header_wins() -> None:
    response = httpx.Response(429, headers={"retry-after": "30"})
    with pytest.raises(RateLimitError) as info:
        check_response(response, now=0.0)
    assert info.value.wait_seconds == 30


def test_other_statuses_become_friendly_errors() -> None:
    with pytest.raises(GitHubError, match="refused"):
        check_response(httpx.Response(403))
    with pytest.raises(GitHubError, match="simpler keywords"):
        check_response(httpx.Response(422))
    with pytest.raises(GitHubError, match="trouble"):
        check_response(httpx.Response(503))
    with pytest.raises(GitHubError, match="HTTP 404"):
        check_response(httpx.Response(404))
    check_response(httpx.Response(200))


def test_search_issues_success_sends_expected_request() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["q"] = request.url.params["q"]
        seen["per_page"] = request.url.params["per_page"]
        seen["user_agent"] = request.headers["user-agent"]
        return httpx.Response(200, json=SAMPLE_PAYLOAD)

    async def scenario() -> SearchResult:
        async with make_client(handler) as client:
            return await search_issues(["python"], client, limit=2)

    result = run(scenario())
    assert len(result.issues) == 2
    assert 'label:"bounty","help wanted"' in seen["q"]
    assert seen["per_page"] == "2"
    assert seen["user_agent"] == "agent-launch-starter-kit"


def test_search_issues_maps_network_failures() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async def scenario(handler) -> None:
        async with make_client(handler) as client:
            await search_issues(["python"], client)

    with pytest.raises(GitHubError, match="in time"):
        run(scenario(timeout_handler))
    with pytest.raises(GitHubError, match="network"):
        run(scenario(connect_handler))


def test_search_issues_rejects_non_json_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>oops</html>")

    async def scenario() -> None:
        async with make_client(handler) as client:
            await search_issues(["python"], client)

    with pytest.raises(GitHubError, match="unreadable"):
        run(scenario())
