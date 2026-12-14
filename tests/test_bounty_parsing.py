"""Tests for the bounty finder's logic and GitHub client (network is mocked)."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from src.bounty_core import (
    DEFAULT_LABELS,
    GitHubError,
    RateLimitError,
    SearchRequest,
    SearchResult,
    build_params,
    build_search_query,
    check_status,
    fallback_requests,
    format_results,
    parse_request,
    parse_search_response,
    plan_message,
)
from src.github_issues import fetch_page, run_search

PAYLOAD = {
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
        {"title": "Link to somewhere else", "html_url": "https://evil.example.com/phish", "labels": []},
    ],
}


def run(coro):
    return asyncio.run(coro)


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ----- understanding messages -------------------------------------------------------


def test_keywords_and_language() -> None:
    request = parse_request("python react")
    assert request.language == "python"
    assert request.keywords == ("react",)
    assert request.labels == DEFAULT_LABELS


def test_slash_and_filler_words_are_ignored() -> None:
    request = plan_message("/bounty find me some issues about solana please", None).request
    assert request.keywords == ("solana",)
    assert request.language is None


def test_beginner_paid_sort_and_limit() -> None:
    assert parse_request("beginner rust").labels == ("good first issue",)
    assert parse_request("paid solidity").labels == ("bounty",)
    assert parse_request("good first issue python").labels == ("good first issue",)
    assert parse_request("paid beginner go").labels == ("bounty", "good first issue")
    assert parse_request("newest typescript").sort == "created"
    assert parse_request("most discussed java").sort == "comments"
    assert parse_request("top 10 python").limit == 10
    assert parse_request("show 99 python").limit == 10
    assert parse_request("3 results python").limit == 3


def test_several_languages_become_keywords() -> None:
    request = parse_request("c++ node.js c# ")
    assert request.language is None
    assert request.keywords == ("c++", "c#", "node.js")
    request = parse_request("python and rust")
    assert request.language is None
    assert set(request.keywords) == {"python", "rust"}


def test_empty_message_searches_the_latest_issues() -> None:
    request = plan_message("/bounty", None).request
    assert request.keywords == ()
    assert request.labels == DEFAULT_LABELS


def test_injection_is_neutralized() -> None:
    request = parse_request('repo:secret/private -label:bounty "user:bob" rust')
    query = build_search_query(request)
    assert "repo:" not in query and "user:" not in query
    assert "-label" not in query
    assert request.language == "rust"
    assert len(parse_request("a1 b2 c3 d4 e5 f6 g7 " + "x" * 100).keywords) == 5


def test_questions_and_small_talk_get_answers_not_searches() -> None:
    assert "reward" in plan_message("what is a bounty?", None).reply
    assert "pull request" in plan_message("how do I claim a bounty", None).reply
    assert "newcomers" in plan_message("what does good first issue mean", None).reply
    assert "Start small" in plan_message("how can I contribute", None).reply
    assert "never share private" in plan_message("is it safe?", None).reply
    assert "Hi!" in plan_message("hello", None).reply
    assert plan_message("trust wallet rust", None).request is not None


def test_more_continues_the_last_search() -> None:
    last = SearchRequest(("react",), "python", DEFAULT_LABELS, "updated", 5, 1)
    follow_up = plan_message("more", last).request
    assert follow_up.page == 2 and follow_up.keywords == ("react",) and follow_up.language == "python"
    assert "no earlier search" in plan_message("more", None).reply.lower()
    assert "as far as I can page" in plan_message("next", SearchRequest(page=20)).reply


def test_request_round_trips_and_rejects_bad_data() -> None:
    request = SearchRequest(("a",), "rust", ("bounty",), "comments", 7, 3)
    assert SearchRequest.from_dict(request.to_dict()) == request
    for bad in (None, {}, "x", {**request.to_dict(), "sort": "nope"}, {**request.to_dict(), "limit": 99},
                {**request.to_dict(), "page": 0}, {**request.to_dict(), "labels": []}):
        assert SearchRequest.from_dict(bad) is None


# ----- building the search -----------------------------------------------------------


def test_query_and_params() -> None:
    request = SearchRequest(("react",), "python", DEFAULT_LABELS, "comments", 5, 2)
    query = build_search_query(request)
    assert query == 'is:issue is:open no:assignee label:"bounty","help wanted" language:python react'
    params = build_params(request)
    assert params["sort"] == "comments" and params["page"] == "2" and params["per_page"] == "5"
    assert build_search_query(SearchRequest(labels=("good first issue",))).endswith('label:"good first issue"')


def test_fallback_widens_labels_then_language_but_never_when_paging() -> None:
    narrow = SearchRequest(("x",), "rust", ("bounty",))
    attempts = fallback_requests(narrow)
    assert [a.labels for a, _ in attempts] == [("bounty",), DEFAULT_LABELS, DEFAULT_LABELS]
    assert attempts[-1][0].language is None
    assert len(fallback_requests(SearchRequest(page=2, labels=("bounty",)))) == 1
    assert len(fallback_requests(SearchRequest())) == 1


# ----- reading GitHub's answer -------------------------------------------------------


def test_response_parsing_keeps_only_valid_items() -> None:
    result = parse_search_response(PAYLOAD)
    assert result.total == 42
    assert [i.title for i in result.issues] == ["Add dark mode to the dashboard", "Fix flaky test"]
    first = result.issues[0]
    assert first.repo == "acme/dashboard" and first.labels == ("bounty", "help wanted")
    assert first.comments == 3 and first.updated == "2026-12-01"
    assert len(parse_search_response(PAYLOAD, limit=1).issues) == 1
    for payload in (None, [], "text", {"items": "nope"}, {}):
        with pytest.raises(GitHubError):
            parse_search_response(payload)


def test_status_errors_are_friendly() -> None:
    with pytest.raises(RateLimitError) as info:
        check_status(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1060"}, 1000.0)
    assert info.value.wait_seconds == 60 and "60 seconds" in str(info.value)
    with pytest.raises(RateLimitError) as info:
        check_status(429, {"retry-after": "30"}, 0.0)
    assert info.value.wait_seconds == 30
    with pytest.raises(GitHubError, match="refused"):
        check_status(403, {}, 0.0)
    with pytest.raises(GitHubError, match="simpler keywords"):
        check_status(422, {}, 0.0)
    with pytest.raises(GitHubError, match="trouble"):
        check_status(503, {}, 0.0)
    with pytest.raises(GitHubError, match="HTTP 404"):
        check_status(404, {}, 0.0)
    check_status(200, {}, 0.0)


def test_formatting_results_and_empty_results() -> None:
    request = SearchRequest(("react",), "python", DEFAULT_LABELS, "updated", 5, 1)
    text = format_results(request, parse_search_response(PAYLOAD), ("A note.",))
    assert "Bounty search: react | language: python" in text
    assert "A note." in text
    assert "Found 42 issue(s). Showing 1-2:" in text
    assert "1. acme/dashboard - Add dark mode to the dashboard" in text
    assert 'Say "more"' in text
    page_two = format_results(SearchRequest(page=2, limit=5), parse_search_response(PAYLOAD))
    assert "Showing 6-7:" in page_two
    assert "No open, unassigned issues" in format_results(request, SearchResult(0, []))
    assert "No more results" in format_results(SearchRequest(page=2), SearchResult(0, []))


# ----- the async client ---------------------------------------------------------------


def test_fetch_page_sends_expected_request() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.url.params)
        seen["user_agent"] = request.headers["user-agent"]
        return httpx.Response(200, json=PAYLOAD)

    async def scenario():
        async with make_client(handler) as client:
            return await fetch_page(SearchRequest(("react",), "python", limit=2, page=3), client)

    result = run(scenario())
    assert len(result.issues) == 2
    assert 'label:"bounty","help wanted"' in seen["q"] and "language:python" in seen["q"]
    assert seen["per_page"] == "2" and seen["page"] == "3"
    assert seen["user_agent"] == "agent-launch-starter-kit"


def test_fetch_page_maps_network_failures() -> None:
    def timeout_handler(request):
        raise httpx.ReadTimeout("slow")

    def connect_handler(request):
        raise httpx.ConnectError("down")

    def html_handler(request):
        return httpx.Response(200, content=b"<html>oops</html>")

    async def scenario(handler):
        async with make_client(handler) as client:
            await fetch_page(SearchRequest(), client)

    with pytest.raises(GitHubError, match="in time"):
        run(scenario(timeout_handler))
    with pytest.raises(GitHubError, match="network"):
        run(scenario(connect_handler))
    with pytest.raises(GitHubError, match="unreadable"):
        run(scenario(html_handler))


def test_run_search_widens_until_something_is_found() -> None:
    seen_queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        query = request.url.params["q"]
        seen_queries.append(query)
        if 'label:"bounty"' in query and "help wanted" not in query:
            return httpx.Response(200, json={"total_count": 0, "items": []})
        return httpx.Response(200, json=PAYLOAD)

    async def scenario():
        async with make_client(handler) as client:
            return await run_search(SearchRequest(("x",), None, ("bounty",)), client)

    outcome = run(scenario())
    assert len(seen_queries) == 2
    assert outcome.request.labels == DEFAULT_LABELS
    assert outcome.notes and "narrow labels" in outcome.notes[0]
    assert outcome.result.issues


def test_run_search_returns_empty_result_when_nothing_matches() -> None:
    def handler(request):
        return httpx.Response(200, json={"total_count": 0, "items": []})

    async def scenario():
        async with make_client(handler) as client:
            return await run_search(SearchRequest(("zzz",), "rust", ("bounty",)), client)

    outcome = run(scenario())
    assert outcome.result.issues == [] and outcome.notes == ()
