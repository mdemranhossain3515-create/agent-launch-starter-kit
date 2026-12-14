"""Tests for the generated single-file hosted agents (Agentverse and the network are faked).

Skipped if uagents or requests is not installed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from fakes import FakeCtx, FakeResponse, ensure_event_loop, make_getter, patched_get

pytest.importorskip("uagents")
requests = pytest.importorskip("requests")

HOSTED_DIR = Path(__file__).resolve().parents[1] / "hosted"

GITHUB_PAYLOAD = {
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
    ],
}


def load_module(name: str):
    """Import one hosted agent file as a module."""
    ensure_event_loop()  # Agent() at import time needs one; earlier asyncio.run() calls closed it
    module_name = f"hosted_{name}"
    spec = importlib.util.spec_from_file_location(module_name, HOSTED_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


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


# ----- echo ------------------------------------------------------------------------------------


def test_echo_remembers_and_obeys_commands() -> None:
    module = load_module("echo_agent")
    ctx = FakeCtx()
    assert chat(module, ctx, "testing one two") == "You said: testing one two"
    assert "Before that you told me: testing one two" in chat(module, ctx, "again")
    assert "1. testing one two" in chat(module, ctx, "history")
    assert chat(module, ctx, "reverse abc") == "cba"
    assert "token launchpad" in chat(module, ctx, "what is agent launch?")
    assert "Done." in chat(module, ctx, "forget")
    assert chat(module, ctx, "history").startswith("I don't have")
    assert "starter-kit demo agent" in chat(module, ctx, "help")


def test_echo_guards_input_and_isolates_users() -> None:
    module = load_module("echo_agent")
    ctx = FakeCtx()
    assert "too long" in chat(module, ctx, "x" * 3000)
    chat(module, ctx, "alice secret", sender="alice")
    assert chat(module, ctx, "testing two three", sender="bob") == "You said: testing two three"


# ----- bounty finder -------------------------------------------------------------------------------


def test_bounty_search_pagination_and_forget() -> None:
    module = load_module("bounty_finder")
    ctx = FakeCtx()
    calls: list = []
    with patched_get(requests, make_getter(lambda params: FakeResponse(200, GITHUB_PAYLOAD), calls)):
        first = chat(module, ctx, "python react")
        assert "acme/app - Add dark mode" in first and "Showing 1-1" in first
        assert 'label:"bounty","help wanted"' in calls[0][1]["q"] and "language:python" in calls[0][1]["q"]
        chat(module, ctx, "more")
        assert calls[-1][1]["page"] == "2"
        assert "Done." in chat(module, ctx, "forget")
        assert "no earlier search" in chat(module, ctx, "more").lower()


def test_bounty_results_are_cached_and_widened_when_empty() -> None:
    module = load_module("bounty_finder")
    ctx = FakeCtx()
    calls: list = []

    def github(params):
        if 'label:"bounty"' in params["q"] and "help wanted" not in params["q"]:
            return FakeResponse(200, {"total_count": 0, "items": []})
        return FakeResponse(200, GITHUB_PAYLOAD)

    with patched_get(requests, make_getter(github, calls)):
        reply = chat(module, ctx, "paid rust")
        assert "narrow labels" in reply and "acme/app" in reply
        assert len(calls) == 2
        before = len(calls)
        assert chat(module, ctx, "paid rust") == reply
        assert len(calls) == before, "second answer should come from the cache"


def test_bounty_questions_never_hit_the_network() -> None:
    module = load_module("bounty_finder")
    ctx = FakeCtx()
    with patched_get(requests, make_getter(None, [])):
        assert "reward" in chat(module, ctx, "what is a bounty?")
        assert "Hi!" in chat(module, ctx, "hello")


def test_bounty_handles_failures() -> None:
    module = load_module("bounty_finder")

    def timeout_get(*args, **kwargs):
        raise requests.Timeout("slow")

    def down_get(*args, **kwargs):
        raise requests.ConnectionError("down")

    with patched_get(requests, timeout_get):
        assert "in time" in chat(module, FakeCtx(), "python")
    with patched_get(requests, down_get):
        assert "network" in chat(module, FakeCtx(), "python")
    limited = FakeResponse(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"})
    with patched_get(requests, make_getter(lambda params: limited)):
        assert "rate limit" in chat(module, FakeCtx(), "python")


# ----- price alert -----------------------------------------------------------------------------------


def test_price_answers_in_plain_language() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        assert "612.34 USDT" in chat(module, ctx, "what is the price of bnb?")
        both = chat(module, ctx, "bnb fet")
        assert "BNB" in both and "FET" in both and "\u25bc -0.50%" in both
        assert "BNB vs FET" in chat(module, ctx, "bnb vs fet")
        assert "2 BNB = 1,224.68 USDT" in chat(module, ctx, "2 bnb in usd")
        assert "Market pulse" in chat(module, ctx, "market")
        assert "24h range" in chat(module, ctx, "bnb 24h details")
        partial = chat(module, ctx, "price bnb pepe")
        assert "612.34" in partial and "not a trading pair" in partial
        assert "not a trading pair" in chat(module, ctx, "price pepe")


def test_price_alert_lifecycle_and_notification() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        assert "Alert #1 set: BNB above 700" in chat(module, ctx, "tell me when bnb hits 700", sender="alice")
        assert "Alert #2 set: BNB below" in chat(module, ctx, "alert bnb down 10%", sender="alice")
        listing = chat(module, ctx, "alerts", sender="alice")
        assert "#1  BNB above 700 USDT" in listing and "#2  BNB below 551.106 USDT" in listing
        assert chat(module, ctx, "alerts", sender="bob").startswith("You have no alerts")
        assert "no alert #1" in chat(module, ctx, "remove 1", sender="bob")
        assert "already at" in chat(module, ctx, "alert bnb above 100")
        assert "already at" not in chat(module, ctx, "alert bnb below 300", sender="alice")
        asyncio.run(module.check_alerts(ctx))
        assert not [m for to, m in ctx.sent if hasattr(m, "content") and "Price alert" in m.content[0].text]


def test_price_alert_fires_once_and_is_removed() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        chat(module, ctx, "alert bnb above 700", sender="alice")
        chat(module, ctx, "alert eth below 100", sender="alice")
    # price moves above 700 for BNB
    import fakes

    fakes.MARKET["BNBUSDT"] = ("710.00000000", "1.0")
    try:
        with patched_get(requests, make_getter()):
            asyncio.run(module.check_alerts(ctx))
            asyncio.run(module.check_alerts(ctx))
    finally:
        fakes.MARKET["BNBUSDT"] = ("612.34000000", "1.230")
    notices = [m for to, m in ctx.sent if to == "alice" and hasattr(m, "content") and "Price alert" in m.content[0].text]
    assert len(notices) == 1 and "BNB is 710 USDT" in notices[0].content[0].text
    with patched_get(requests, make_getter()):
        assert "ETH below" in chat(module, ctx, "alerts", sender="alice")
        assert "BNB above" not in chat(module, ctx, "alerts", sender="alice")


def test_price_alert_limits_and_clear() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        for number in range(module.MAX_ALERTS_PER_OWNER):
            assert "set:" in chat(module, ctx, f"alert bnb above {700 + number}")
        assert "already have" in chat(module, ctx, "alert bnb above 999")
        assert "set:" in chat(module, ctx, "alert bnb above 999", sender="someone-else")
        assert "Removed 10 alert(s)" in chat(module, ctx, "clear alerts")
        assert chat(module, ctx, "alerts").startswith("You have no alerts")


def test_price_questions_and_failures() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        assert "native token" in chat(module, ctx, "what is bnb?")
        assert "Which coin" in chat(module, ctx, "price")

    def timeout_get(*args, **kwargs):
        raise requests.Timeout("slow")

    with patched_get(requests, timeout_get):
        assert "in time" in chat(module, ctx, "price bnb")


# ----- mentions, several requests in one message, status ---------------------------------------------------


def test_mentions_added_by_chat_apps_are_ignored() -> None:
    module = load_module("echo_agent")
    ctx = FakeCtx()
    assert chat(module, ctx, "@agent1qfsqtujhy5w06zd0dz877lqshckhjwngtp8mvvgny5j9aea9vyuxkdh84m3 testing one") == "You said: testing one"
    assert "Hi!" in chat(module, ctx, "@echo-agent-1 hi echo")
    assert "Hi!" in chat(module, ctx, "@agent1qxyz")  # only a mention: greeting


def test_several_requests_in_one_message_are_all_answered() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        reply = chat(
            module,
            ctx,
            "@price-alert-agent alert bnb above 700 | tell me when fet drops below 0.2 | alert eth up 5%",
        )
        assert reply.count("Alert #") == 3 and reply.count("---") == 2
        listing = chat(module, ctx, "alerts")
    assert "BNB above 700" in listing and "FET below 0.2" in listing and "ETH above" in listing


def test_set_alert_and_starter_prompts_work() -> None:
    module = load_module("price_alert")
    ctx = FakeCtx()
    with patched_get(requests, make_getter()):
        assert "Alert #1 set: BTC above 100,000" in chat(module, ctx, "set BTC above 100000")
        assert "Alert #2 set: ETH below 2,000" in chat(module, ctx, "alert ETH below 2000")
        assert "SOL" in chat(module, ctx, "price SOL")
        assert "#1  BTC above 100,000 USDT" in chat(module, ctx, "list my alerts")
        assert "price" in chat(module, ctx, "What can you help me with?").lower()


def test_status_command_reports_storage_and_network() -> None:
    echo = load_module("echo_agent")
    assert "Storage: ok" in chat(echo, FakeCtx(), "status")

    price = load_module("price_alert")
    with patched_get(requests, make_getter()):
        report = chat(price, FakeCtx(), "status")
    assert "Binance: reachable" in report and "612.34" in report

    bounty = load_module("bounty_finder")
    rate = FakeResponse(200, {"resources": {"search": {"remaining": 7, "limit": 10}}})
    with patched_get(requests, lambda url, params=None, headers=None, timeout=None: rate):
        report = chat(bounty, FakeCtx(), "ping")
    assert "GitHub: reachable" in report and "7/10" in report

    def down(*args, **kwargs):
        raise requests.ConnectionError("down")

    with patched_get(requests, down):
        assert "not reachable (ConnectionError)" in chat(bounty, FakeCtx(), "status")

    def slow(*args, **kwargs):
        raise requests.Timeout("slow")

    with patched_get(requests, slow):
        assert "no answer in time" in chat(bounty, FakeCtx(), "status")


def test_bounty_uses_short_cache_keys() -> None:
    module = load_module("bounty_finder")
    ctx = FakeCtx()
    with patched_get(requests, make_getter(lambda params: FakeResponse(200, GITHUB_PAYLOAD))):
        chat(module, ctx, "python react")
    keys = [k for k in ctx.storage.data if k.startswith("cache:")]
    assert len(keys) == 1 and len(keys[0]) == len("cache:") + 16
