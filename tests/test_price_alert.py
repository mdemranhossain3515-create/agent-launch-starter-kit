"""Tests for price commands, alert storage and trigger logic (network is mocked)."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import httpx
import pytest

from src.db import Database
from src.prices import (
    AlertCommand,
    AlertLimitError,
    AlertStore,
    CommandError,
    ListCommand,
    PriceCommand,
    PriceError,
    RemoveCommand,
    fetch_price,
    find_triggered,
    format_alert_list,
    format_price,
    format_triggered,
    is_triggered,
    normalize_symbol,
    parse_command,
    parse_threshold,
)

BASE_URL = "https://data-api.binance.vision"


def run(coro):
    """Run a coroutine to completion."""
    return asyncio.run(coro)


def make_client(handler) -> httpx.AsyncClient:
    """Create an async client whose requests are answered by ``handler``."""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ----- command parsing ------------------------------------------------------


def test_normalize_symbol_variants() -> None:
    assert normalize_symbol("bnb") == "BNBUSDT"
    assert normalize_symbol("FET/USDT") == "FETUSDT"
    assert normalize_symbol("fet-usdt") == "FETUSDT"
    assert normalize_symbol("BNBUSDT") == "BNBUSDT"


def test_normalize_symbol_rejects_bad_input() -> None:
    for raw in ("", "   ", "usdt", "b$b", "x" * 40):
        with pytest.raises(CommandError):
            normalize_symbol(raw)


def test_parse_price_command() -> None:
    assert parse_command("price bnb") == PriceCommand(symbol="BNBUSDT")
    assert parse_command("  PRICE   fet ") == PriceCommand(symbol="FETUSDT")
    assert parse_command("p bnb") == PriceCommand(symbol="BNBUSDT")


def test_parse_alert_command() -> None:
    command = parse_command("alert bnb above 700")
    assert command == AlertCommand("BNBUSDT", "above", Decimal("700"))
    assert parse_command("alert fet below $0.15") == AlertCommand(
        "FETUSDT", "below", Decimal("0.15")
    )
    assert parse_command("alert bnb > 1,250.5") == AlertCommand(
        "BNBUSDT", "above", Decimal("1250.5")
    )
    assert parse_command("alert bnb under 500").direction == "below"


def test_parse_list_and_remove_commands() -> None:
    assert parse_command("alerts") == ListCommand()
    assert parse_command("my alerts") == ListCommand()
    assert parse_command("remove 3") == RemoveCommand(alert_id=3)
    assert parse_command("delete #12") == RemoveCommand(alert_id=12)


def test_unknown_commands_return_usage() -> None:
    for text in ("hello", "alert bnb", "alert bnb above", "price", "remove abc"):
        with pytest.raises(CommandError, match="Commands:"):
            parse_command(text)


def test_threshold_must_be_a_sane_number() -> None:
    for raw in ("abc", "0", "-5", "nan", "infinity", "99999999999999"):
        with pytest.raises(CommandError):
            parse_threshold(raw)
    assert parse_threshold("1,000") == Decimal("1000")


def test_format_price_has_no_trailing_zeros() -> None:
    assert format_price(Decimal("612.34000000")) == "612.34"
    assert format_price(Decimal("700.00000000")) == "700"
    assert format_price(Decimal("0.16000000")) == "0.16"


# ----- price API ------------------------------------------------------------


def test_fetch_price_success_and_request_shape() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["symbol"] = request.url.params["symbol"]
        return httpx.Response(200, json={"symbol": "BNBUSDT", "price": "612.34000000"})

    async def scenario() -> Decimal:
        async with make_client(handler) as client:
            return await fetch_price("BNBUSDT", client, BASE_URL + "/")

    assert run(scenario()) == Decimal("612.34")
    assert seen == {"path": "/api/v3/ticker/price", "symbol": "BNBUSDT"}


def test_fetch_price_maps_http_errors() -> None:
    cases = {
        400: "not a trading pair",
        429: "rate limiting",
        418: "rate limiting",
        500: "HTTP 500",
    }
    for status, expected in cases.items():

        def handler(request: httpx.Request, status: int = status) -> httpx.Response:
            return httpx.Response(status, json={"code": -1121, "msg": "Invalid symbol."})

        async def scenario() -> None:
            async with make_client(handler) as client:
                await fetch_price("NOPEUSDT", client, BASE_URL)

        with pytest.raises(PriceError, match=expected):
            run(scenario())


def test_fetch_price_maps_network_failures() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async def scenario(handler) -> None:
        async with make_client(handler) as client:
            await fetch_price("BNBUSDT", client, BASE_URL)

    with pytest.raises(PriceError, match="in time"):
        run(scenario(timeout_handler))
    with pytest.raises(PriceError, match="network"):
        run(scenario(connect_handler))


def test_fetch_price_rejects_bad_payloads() -> None:
    payloads = [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json={"symbol": "BNBUSDT"}),
        httpx.Response(200, json=[1, 2, 3]),
        httpx.Response(200, json={"price": "abc"}),
        httpx.Response(200, json={"price": "-1"}),
        httpx.Response(200, json={"price": "NaN"}),
    ]
    for response in payloads:

        def handler(request: httpx.Request, response: httpx.Response = response) -> httpx.Response:
            return response

        async def scenario() -> None:
            async with make_client(handler) as client:
                await fetch_price("BNBUSDT", client, BASE_URL)

        with pytest.raises(PriceError):
            run(scenario())


# ----- alerts ---------------------------------------------------------------


def test_alert_store_add_list_remove() -> None:
    store = AlertStore(Database())
    first = store.add("alice", "BNBUSDT", "above", Decimal("700"))
    store.add("alice", "FETUSDT", "below", Decimal("0.15"))
    store.add("bob", "BNBUSDT", "below", Decimal("500"))

    alerts = store.list_for("alice")
    assert [a.symbol for a in alerts] == ["BNBUSDT", "FETUSDT"]
    assert alerts[0].threshold == Decimal("700")
    assert len(store.all_active()) == 3

    assert store.remove("bob", first.id) is False  # someone else's alert
    assert store.remove("alice", first.id) is True
    assert len(store.list_for("alice")) == 1


def test_alert_store_enforces_limit_and_validates() -> None:
    store = AlertStore(Database(), max_per_owner=2)
    store.add("alice", "BNBUSDT", "above", Decimal("1"))
    store.add("alice", "BNBUSDT", "above", Decimal("2"))
    with pytest.raises(AlertLimitError):
        store.add("alice", "BNBUSDT", "above", Decimal("3"))
    store.add("bob", "BNBUSDT", "above", Decimal("3"))  # limit is per owner
    with pytest.raises(ValueError):
        store.add("carol", "BNBUSDT", "sideways", Decimal("1"))
    with pytest.raises(ValueError):
        store.add("", "BNBUSDT", "above", Decimal("1"))


def test_is_triggered_includes_the_threshold_itself() -> None:
    store = AlertStore(Database())
    above = store.add("alice", "BNBUSDT", "above", Decimal("700"))
    below = store.add("alice", "BNBUSDT", "below", Decimal("500"))
    assert is_triggered(above, Decimal("700"))
    assert is_triggered(above, Decimal("701"))
    assert not is_triggered(above, Decimal("699.99"))
    assert is_triggered(below, Decimal("500"))
    assert not is_triggered(below, Decimal("500.01"))


def test_find_triggered_matches_symbols() -> None:
    store = AlertStore(Database())
    hit = store.add("alice", "BNBUSDT", "above", Decimal("600"))
    store.add("alice", "FETUSDT", "above", Decimal("1"))  # no price for FET
    store.add("bob", "BNBUSDT", "below", Decimal("100"))  # not crossed
    prices = {"BNBUSDT": Decimal("612.34")}
    assert find_triggered(store.all_active(), prices) == [hit]


def test_alert_messages() -> None:
    store = AlertStore(Database())
    alert = store.add("alice", "BNBUSDT", "above", Decimal("700"))
    assert format_alert_list([]).startswith("You have no alerts")
    assert f"#{alert.id}: BNBUSDT above 700" in format_alert_list([alert])
    message = format_triggered(alert, Decimal("701.50000000"))
    assert "701.5 USDT" in message
    assert "above your threshold of 700" in message
