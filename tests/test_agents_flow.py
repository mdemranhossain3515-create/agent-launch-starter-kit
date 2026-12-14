"""End-to-end tests of the local agents through ``handle_text`` (network is mocked).

Skipped if uagents is not installed. Constructing an agent does not start it.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest import mock

import httpx
import pytest
from fakes import FakeCtx, binance_status_and_payload

pytest.importorskip("uagents")

from agents.bounty_finder import BountyFinderAgent  # noqa: E402
from agents.echo_agent import EchoAgent  # noqa: E402
from agents.price_alert import PriceAlertAgent  # noqa: E402
from src.config import Settings  # noqa: E402
from src.db import Database  # noqa: E402

PAYLOAD = {
    "total_count": 12,
    "items": [
        {
            "title": "Add dark mode",
            "html_url": "https://github.com/acme/app/issues/7",
            "repository_url": "https://api.github.com/repos/acme/app",
            "labels": [{"name": "bounty"}],
            "comments": 2,
            "updated_at": "2026-12-01T10:00:00Z",
        }
    ],
}


def settings() -> Settings:
    return Settings(agent_seed="unit-test-seed-phrase", db_path=Path(":memory:"))


def ask(agent, text: str, sender: str = "user-1") -> str:
    return asyncio.run(agent.handle_text(sender, text))


def mocked_client(handler):
    """Make every ``httpx.AsyncClient(...)`` in the agent modules use ``handler``."""
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        return real(transport=httpx.MockTransport(handler))

    return mock.patch("httpx.AsyncClient", factory)


def test_echo_agent_flow() -> None:
    agent = EchoAgent(settings(), db=Database())
    assert ask(agent, "testing one two") == "You said: testing one two"
    assert "Before that you told me: testing one two" in ask(agent, "again")
    assert "token launchpad" in ask(agent, "what is agent launch")
    assert "Done." in ask(agent, "forget")


def test_bounty_agent_flow_with_more_and_forget() -> None:
    agent = BountyFinderAgent(settings(), db=Database())
    queries: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        queries.append(dict(request.url.params))
        return httpx.Response(200, json=PAYLOAD)

    with mocked_client(handler):
        assert "acme/app - Add dark mode" in ask(agent, "beginner python")
        assert 'label:"good first issue"' in queries[0]["q"] and "language:python" in queries[0]["q"]
        ask(agent, "more")
        assert queries[-1]["page"] == "2"
        assert "Hi!" in ask(agent, "hello")
        assert "Done." in ask(agent, "forget")
        assert "no earlier search" in ask(agent, "more").lower()


def test_bounty_agent_reports_rate_limits_politely() -> None:
    agent = BountyFinderAgent(settings(), db=Database())

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"})

    with mocked_client(handler):
        assert "rate limit" in ask(agent, "python")


def binance_handler(request: httpx.Request) -> httpx.Response:
    status, payload = binance_status_and_payload(request.url.path, request.url.params["symbol"])
    return httpx.Response(status, json=payload)


def test_price_agent_flow() -> None:
    agent = PriceAlertAgent(settings(), db=Database())
    with mocked_client(binance_handler):
        assert "612.34 USDT" in ask(agent, "how much is bnb")
        assert "BNB vs FET" in ask(agent, "bnb vs fet")
        assert "2 BNB = 1,224.68 USDT" in ask(agent, "2 bnb in usd")
        assert "Market pulse" in ask(agent, "market")
        assert "Alert #1 set: BNB above 700" in ask(agent, "tell me when bnb hits 700")
        assert "#1  BNB above 700 USDT" in ask(agent, "alerts")
        assert "already at" in ask(agent, "alert bnb above 100")
        assert "not a trading pair" in ask(agent, "price pepe")
        assert "Removed 1 alert(s)" in ask(agent, "clear alerts")


def test_price_agent_notifies_once() -> None:
    import fakes

    agent = PriceAlertAgent(settings(), db=Database())
    ctx = FakeCtx()
    with mocked_client(binance_handler):
        ask(agent, "alert bnb above 700", sender="alice")
    fakes.MARKET["BNBUSDT"] = ("710.00000000", "1.0")
    try:
        with mocked_client(binance_handler):
            asyncio.run(agent.check_alerts(ctx))
            asyncio.run(agent.check_alerts(ctx))
    finally:
        fakes.MARKET["BNBUSDT"] = ("612.34000000", "1.230")
    notices = [m for to, m in ctx.sent if to == "alice"]
    assert len(notices) == 1 and "BNB is 710 USDT" in notices[0].content[0].text
    assert agent.alerts.all_active() == []


def test_local_agents_ignore_mentions_and_answer_several_requests() -> None:
    agent = PriceAlertAgent(settings(), db=Database())
    with mocked_client(binance_handler):
        reply = ask(agent, "@price-alert-agent alert bnb above 700 | alert fet below 0.2")
        assert reply.count("Alert #") == 2
        assert "Hi!" in ask(agent, "@agent1qabc hello")
    echo = EchoAgent(settings(), db=Database())
    assert ask(echo, "@agent1qfsq testing one") == "You said: testing one"
