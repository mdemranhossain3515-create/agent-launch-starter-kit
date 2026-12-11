"""Tests for the single-file Agentverse hosted agents (network and Agentverse are faked).

Skipped if uagents or requests is not installed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

pytest.importorskip("uagents")
requests = pytest.importorskip("requests")

HOSTED_DIR = Path(__file__).resolve().parents[1] / "hosted"


def load_module(name: str):
    """Import one hosted agent file as a module."""
    spec = importlib.util.spec_from_file_location(f"hosted_{name}", HOSTED_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeStorage:
    """Dict-backed stand-in for Agentverse Agent Storage."""

    def __init__(self) -> None:
        self.data: dict = {}

    def get(self, key: str):
        return self.data.get(key)

    def set(self, key: str, value) -> None:
        self.data[key] = value


class FakeCtx:
    """Stand-in for the uAgents Context."""

    def __init__(self) -> None:
        self.storage = FakeStorage()
        self.logger = logging.getLogger("hosted-test")
        self.sent: list = []

    async def send(self, destination: str, message) -> None:
        self.sent.append((destination, message))


class FakeResponse:
    """Stand-in for a requests.Response."""

    def __init__(self, status: int = 200, payload=None, headers=None, bad_json: bool = False) -> None:
        self.status_code = status
        self.headers = headers or {}
        self._payload = payload
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._payload


class patched_get:
    """Temporarily replace requests.get."""

    def __init__(self, handler) -> None:
        self.handler = handler

    def __enter__(self):
        self.original = requests.get
        requests.get = self.handler
        return self

    def __exit__(self, *exc) -> None:
        requests.get = self.original


def chat(module, ctx: FakeCtx, text: str, sender: str = "user-1") -> str:
    """Send one chat message through the real handler and return the reply text."""
    msg = module.ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[module.TextContent(type="text", text=text)],
    )
    before = len(ctx.sent)
    asyncio.run(module.on_chat_message(ctx, sender, msg))
    new = ctx.sent[before:]
    assert len(new) == 2, "expected an acknowledgement and a reply"
    assert isinstance(new[0][1], module.ChatAcknowledgement)
    return new[1][1].content[0].text


# ----- echo -----------------------------------------------------------------


def test_echo_agent_remembers_and_obeys_commands() -> None:
    module = load_module("echo_agent")
    ctx = FakeCtx()
    assert chat(module, ctx, "hello") == "You said: hello"
    second = chat(module, ctx, "again")
    assert "Before that you told me: hello" in second
    assert "1. hello" in chat(module, ctx, "history")
    assert "Done." in chat(module, ctx, "forget")
    assert chat(module, ctx, "history").startswith("I don't have")
    assert "minimal example agent" in chat(module, ctx, "help")


def test_echo_agent_rejects_overlong_input_and_isolates_users() -> None:
    module = load_module("echo_agent")
    ctx = FakeCtx()
    assert "too long" in chat(module, ctx, "x" * 3000)
    chat(module, ctx, "alice secret", sender="alice")
    assert chat(module, ctx, "hi", sender="bob") == "You said: hi"


# ----- bounty finder ----------------------------------------------------------

PAYLOAD = {
    "total_count": 12,
    "items": [
        {
            "title": "Add dark   mode",
            "html_url": "https://github.com/acme/app/issues/7",
            "repository_url": "https://api.github.com/repos/acme/app",
            "labels": [{"name": "bounty"}],
            "comments": 2,
            "updated_at": "2026-12-01T10:00:00Z",
        },
        {"title": "bad link", "html_url": "https://evil.example.com/x"},
        "junk",
    ],
}


def test_bounty_query_parsing_blocks_injection() -> None:
    module = load_module("bounty_finder")
    assert module.parse_query("Find me bounties for Python, python and React") == ["python", "react"]
    keywords = module.parse_query('repo:secret/private -label:bounty "user:bob" rust')
    assert all(":" not in k and not k.startswith("-") for k in keywords)
    with pytest.raises(module.UserError):
        module.parse_query("find bounties please")
    assert 'label:"bounty","help wanted"' in module.build_search_query(["python"])


def test_bounty_response_parsing_and_formatting() -> None:
    module = load_module("bounty_finder")
    total, issues = module.parse_search_response(PAYLOAD)
    assert total == 12
    assert [i["title"] for i in issues] == ["Add dark mode"]
    text = module.format_issues(["python"], total, issues)
    assert "1. acme/app: Add dark mode" in text
    assert "No open, unassigned issues" in module.format_issues(["zzz"], 0, [])
    for bad in (None, [], {"items": "x"}):
        with pytest.raises(module.UserError):
            module.parse_search_response(bad)


def test_bounty_rate_limit_and_errors_are_friendly() -> None:
    module = load_module("bounty_finder")
    limited = FakeResponse(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1060"})
    with pytest.raises(module.UserError, match="60 seconds"):
        module.check_response(limited, current=1000.0)
    with pytest.raises(module.UserError, match="trouble"):
        module.check_response(FakeResponse(503))
    module.check_response(FakeResponse(200))


def test_bounty_agent_end_to_end_with_cache() -> None:
    module = load_module("bounty_finder")
    ctx = FakeCtx()
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(params["q"])
        return FakeResponse(200, PAYLOAD)

    with patched_get(fake_get):
        first = chat(module, ctx, "python react")
        second = chat(module, ctx, "python react")
    assert "acme/app" in first and first == second
    assert len(calls) == 1, "second answer should come from the cache"


def test_bounty_agent_handles_network_failures() -> None:
    module = load_module("bounty_finder")

    def timeout_get(*args, **kwargs):
        raise requests.Timeout("slow")

    def down_get(*args, **kwargs):
        raise requests.ConnectionError("down")

    with patched_get(timeout_get):
        assert "in time" in chat(module, FakeCtx(), "python")
    with patched_get(down_get):
        assert "network" in chat(module, FakeCtx(), "python")


# ----- price alert ------------------------------------------------------------


def test_price_command_parsing() -> None:
    module = load_module("price_alert")
    assert module.parse_command("price bnb") == ("price", "BNBUSDT")
    assert module.parse_command("alert fet below $0.15") == ("alert", "FETUSDT", "below", Decimal("0.15"))
    assert module.parse_command("alert bnb > 1,250.5") == ("alert", "BNBUSDT", "above", Decimal("1250.5"))
    assert module.parse_command("remove #3") == ("remove", 3)
    assert module.parse_command("my alerts") == ("list",)
    for bad in ("hello", "alert bnb", "price", "alert bnb above nan", "alert bnb above 0"):
        with pytest.raises(module.UserError):
            module.parse_command(bad)
    assert module.format_price(Decimal("700.00000000")) == "700"


def test_price_fetch_maps_errors() -> None:
    module = load_module("price_alert")
    with patched_get(lambda *a, **k: FakeResponse(200, {"price": "612.34000000"})):
        assert module.fetch_price("BNBUSDT") == Decimal("612.34")
    cases = {400: "not a trading pair", 429: "rate limiting", 500: "HTTP 500"}
    for status, expected in cases.items():
        with patched_get(lambda *a, status=status, **k: FakeResponse(status, {})):
            with pytest.raises(module.UserError, match=expected):
                module.fetch_price("BNBUSDT")
    for payload in ({"x": 1}, [1], {"price": "abc"}, {"price": "-1"}):
        with patched_get(lambda *a, payload=payload, **k: FakeResponse(200, payload)):
            with pytest.raises(module.UserError):
                module.fetch_price("BNBUSDT")


def test_price_alert_lifecycle_and_notification() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(lambda *a, **k: FakeResponse(200, {"price": "612.34000000"})):
        assert "612.34 USDT" in chat(module, ctx, "price bnb")
        assert "Alert #1 set" in chat(module, ctx, "alert bnb above 600", sender="alice")
        assert "Alert #2 set" in chat(module, ctx, "alert bnb below 100", sender="alice")
        assert "#1: BNBUSDT above 600" in chat(module, ctx, "alerts", sender="alice")
        assert chat(module, ctx, "alerts", sender="bob").startswith("You have no alerts")
        assert "no alert #1" in chat(module, ctx, "remove 1", sender="bob")
        asyncio.run(module.check_alerts(ctx))
    notifications = [
        m
        for to, m in ctx.sent
        if to == "alice" and hasattr(m, "content") and "Price alert #1" in m.content[0].text
    ]
    assert len(notifications) == 1
    remaining = ctx.storage.get("alerts")
    assert [a["id"] for a in remaining] == [2], "only the crossed alert is removed"


def test_price_alert_limits_per_owner() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(lambda *a, **k: FakeResponse(200, {"price": "10"})):
        for number in range(module.MAX_ALERTS_PER_OWNER):
            assert "set" in chat(module, ctx, f"alert bnb above {number + 100}")
        assert "already have" in chat(module, ctx, "alert bnb above 999")
        assert "set" in chat(module, ctx, "alert bnb above 999", sender="someone-else")
