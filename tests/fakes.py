"""Shared fakes for tests: Agent Storage, a context, HTTP responses and Binance data."""

from __future__ import annotations

import asyncio
import logging
import warnings
from decimal import Decimal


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
        self.logger = logging.getLogger("fake-ctx")
        self.sent: list = []

    async def send(self, destination: str, message) -> None:
        self.sent.append((destination, message))


class FakeResponse:
    """Stand-in for a requests.Response (headers use lower-case keys)."""

    def __init__(self, status: int = 200, payload=None, headers=None, bad_json: bool = False) -> None:
        self.status_code = status
        self.headers = headers or {}
        self._payload = payload
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._payload


# symbol -> (last, 24h change %)
MARKET = {
    "BNBUSDT": ("612.34000000", "1.230"),
    "FETUSDT": ("0.23100000", "-0.500"),
    "BTCUSDT": ("97000.00000000", "2.000"),
    "ETHUSDT": ("3500.00000000", "-1.000"),
    "SOLUSDT": ("210.50000000", "0.000"),
    "CAKEUSDT": ("2.45000000", "5.000"),
}


def ticker_payload(symbol: str) -> dict:
    """A 24hr ticker response for a known symbol."""
    last, change = MARKET[symbol]
    value = Decimal(last)
    return {
        "symbol": symbol,
        "lastPrice": last,
        "priceChangePercent": change,
        "highPrice": str(value * Decimal("1.02")),
        "lowPrice": str(value * Decimal("0.97")),
        "quoteVolume": "12345678.9",
    }


def binance_status_and_payload(path: str, symbol: str):
    """What Binance would answer for a path and symbol."""
    if symbol not in MARKET:
        return 400, {"code": -1121, "msg": "Invalid symbol."}
    if path.endswith("/ticker/24hr"):
        return 200, ticker_payload(symbol)
    return 200, {"symbol": symbol, "price": MARKET[symbol][0]}


def make_getter(github=None, calls=None):
    """Build a fake ``requests.get`` that answers GitHub and Binance URLs.

    Args:
        github: Optional function ``(params) -> FakeResponse`` for GitHub searches.
        calls: Optional list that receives ``(url, params)`` for every call.
    """

    def fake_get(url, params=None, headers=None, timeout=None):
        params = dict(params or {})
        if calls is not None:
            calls.append((url, params))
        if "api.github.com" in url:
            if github is None:
                raise AssertionError("unexpected GitHub call")
            return github(params)
        status, payload = binance_status_and_payload(url, params["symbol"])
        return FakeResponse(status, payload)

    return fake_get


class patched_get:
    """Temporarily replace ``requests.get``."""

    def __init__(self, requests_module, handler) -> None:
        self.requests = requests_module
        self.handler = handler

    def __enter__(self):
        self.original = self.requests.get
        self.requests.get = self.handler
        return self

    def __exit__(self, *exc) -> None:
        self.requests.get = self.original


def ensure_event_loop() -> None:
    """Make sure the current thread has an open event loop.

    ``uagents.Agent()`` asks for one, and ``asyncio.run()`` (used by the tests) closes it,
    so a test that loads several agent modules must call this before each load.
    """
    policy = asyncio.get_event_loop_policy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            if not policy.get_event_loop().is_closed():
                return
        except RuntimeError:
            pass
    policy.set_event_loop(policy.new_event_loop())
