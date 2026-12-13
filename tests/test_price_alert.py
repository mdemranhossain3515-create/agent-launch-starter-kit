"""Tests for the price agent's logic, alert store and Binance client (network is mocked)."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import httpx
import pytest

from src.db import Database
from src.price_core import (
    AlertRecord,
    Intent,
    Ticker,
    find_bases,
    find_triggered,
    format_alert_list,
    format_alert_set,
    format_compare,
    format_convert,
    format_market,
    format_tickers,
    format_triggered,
    is_triggered,
    parse_amount,
    parse_intent,
    parse_price,
    parse_ticker,
    raise_for_status,
    resolve_alert,
)
from src.prices import AlertLimitError, AlertStore, fetch_price, fetch_ticker
from src.textkit import UserError

BASE_URL = "https://data-api.binance.vision"
TICKER_JSON = {
    "symbol": "BNBUSDT", "lastPrice": "612.34000000", "priceChangePercent": "1.230",
    "highPrice": "620.10", "lowPrice": "598.40", "quoteVolume": "12345678.9",
}


def run(coro):
    return asyncio.run(coro)


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def ticker(symbol: str, last: str, change: str = "0") -> Ticker:
    return Ticker(symbol, Decimal(last), Decimal(change), Decimal(last), Decimal(last), Decimal("1000000"))


# ----- understanding messages --------------------------------------------------------------


def test_find_bases_handles_names_pairs_and_unknown_symbols() -> None:
    assert find_bases("price of bnb and fet") == ["BNB", "FET"]
    assert find_bases("how is bitcoin doing") == ["BTC"]
    assert find_bases("fetch.ai price") == ["FET"]
    assert find_bases("bnb/usdt") == ["BNB"]
    assert find_bases("price pepe") == ["PEPE"]
    assert find_bases("what is the link") == []


def test_price_questions_in_many_phrasings() -> None:
    for text in ("price bnb", "bnb", "BNB?", "what is the price of bnb", "how much is bnb", "/price bnb", "bnb price today"):
        intent = parse_intent(text)
        assert intent.kind == "ticker" and intent.symbols == ("BNBUSDT",), text
    assert parse_intent("price bnb fet eth").symbols == ("BNBUSDT", "FETUSDT", "ETHUSDT")
    assert parse_intent("bnb 24h high low").detail is True
    assert parse_intent("hello bnb").kind == "ticker"


def test_compare_convert_market() -> None:
    assert parse_intent("bnb vs fet") == Intent("compare", symbols=("BNBUSDT", "FETUSDT"))
    assert parse_intent("compare eth and sol").kind == "compare"
    convert = parse_intent("2 bnb in usd")
    assert convert.kind == "convert" and convert.amount == Decimal(2) and convert.target == "USDT"
    convert = parse_intent("1,000 fet to bnb")
    assert convert.amount == Decimal(1000) and convert.target == "BNBUSDT" and convert.symbols == ("FETUSDT",)
    assert parse_intent("how much is 0.5 bitcoin in usdt").symbols == ("BTCUSDT",)
    market = parse_intent("market overview")
    assert market.kind == "market" and len(market.symbols) == 6


def test_alert_requests_in_plain_language() -> None:
    intent = parse_intent("alert bnb above 700")
    assert (intent.kind, intent.symbols, intent.direction, intent.threshold) == ("alert", ("BNBUSDT",), "above", Decimal(700))
    assert parse_intent("alert fet below $0.15").threshold == Decimal("0.15")
    assert parse_intent("tell me when fet drops below 0.2").direction == "below"
    assert parse_intent("tell me when bnb hits 700").direction == "auto"
    assert parse_intent("notify me when btc > 100k").threshold == Decimal(100000)
    percent = parse_intent("alert eth up 5%")
    assert percent.percent == Decimal(5) and percent.direction == "above" and percent.threshold is None
    assert parse_intent("let me know if fet drops 10 percent").direction == "below"


def test_alert_requests_that_are_incomplete() -> None:
    for text in ("alert me", "alert bnb", "alert bnb 5%", "alert above 700"):
        with pytest.raises(UserError):
            parse_intent(text)


def test_alert_management_commands() -> None:
    for text in ("alerts", "my alerts", "show alerts", "/alerts"):
        assert parse_intent(text).kind == "alerts"
    assert parse_intent("remove 3").alert_id == 3
    assert parse_intent("delete alert #12").alert_id == 12
    assert parse_intent("clear alerts").kind == "clear"
    assert parse_intent("remove all").kind == "clear"


def test_questions_and_small_talk() -> None:
    assert "native token" in parse_intent("what is bnb?").reply
    assert "ASI Alliance" in parse_intent("what is fet").reply
    assert "launchpad" in parse_intent("what is agent launch").reply
    assert "check the price every" in parse_intent("how do alerts work?").reply
    assert parse_intent("hi").kind == "reply"
    assert parse_intent("what is the price of bnb").kind == "ticker"


def test_unclear_messages_get_usage() -> None:
    with pytest.raises(UserError, match="Which coin"):
        parse_intent("price")
    for text in ("", "price list", "what is the weather"):
        with pytest.raises(UserError, match="Ask me in plain words"):
            parse_intent(text)


def test_amounts() -> None:
    assert parse_amount("1,250.5") == Decimal("1250.5")
    assert parse_amount("70k") == Decimal(70000)
    assert parse_amount("$0.15") == Decimal("0.15")
    for bad in ("abc", "0", "-5", "nan", "infinity", "99999999999999999"):
        with pytest.raises(UserError):
            parse_amount(bad)


# ----- alert rules ----------------------------------------------------------------------------


def test_resolve_alert_auto_direction_and_percent() -> None:
    price = Decimal("600")
    assert resolve_alert(parse_intent("tell me when bnb hits 700"), "BNBUSDT", price) == ("above", Decimal(700))
    assert resolve_alert(parse_intent("tell me when bnb hits 500"), "BNBUSDT", price) == ("below", Decimal(500))
    assert resolve_alert(parse_intent("alert bnb up 5%"), "BNBUSDT", price) == ("above", Decimal("630.00000000"))
    assert resolve_alert(parse_intent("alert bnb down 10%"), "BNBUSDT", price) == ("below", Decimal("540.00000000"))


def test_resolve_alert_rejects_pointless_alerts() -> None:
    price = Decimal("600")
    with pytest.raises(UserError, match="already at"):
        resolve_alert(parse_intent("alert bnb above 500"), "BNBUSDT", price)
    with pytest.raises(UserError, match="already at"):
        resolve_alert(parse_intent("alert bnb below 700"), "BNBUSDT", price)
    with pytest.raises(UserError, match="already at"):
        resolve_alert(parse_intent("tell me when bnb hits 600"), "BNBUSDT", price)
    with pytest.raises(UserError, match="not possible"):
        resolve_alert(parse_intent("alert bnb down 100%"), "BNBUSDT", price)


def test_alert_records_round_trip() -> None:
    alert = AlertRecord(3, "alice", "BNBUSDT", "above", Decimal("700.5"))
    assert AlertRecord.from_dict(alert.to_dict()) == alert
    for bad in (None, {}, {**alert.to_dict(), "direction": "sideways"}, {**alert.to_dict(), "threshold": "abc"},
                {**alert.to_dict(), "id": "3"}, {**alert.to_dict(), "threshold": "-1"}):
        assert AlertRecord.from_dict(bad) is None


def test_triggering_includes_the_threshold_itself() -> None:
    above = AlertRecord(1, "a", "BNBUSDT", "above", Decimal(700))
    below = AlertRecord(2, "a", "BNBUSDT", "below", Decimal(500))
    assert is_triggered(above, Decimal(700)) and is_triggered(above, Decimal(701))
    assert not is_triggered(above, Decimal("699.99"))
    assert is_triggered(below, Decimal(500)) and not is_triggered(below, Decimal("500.01"))
    prices = {"BNBUSDT": Decimal(710)}
    other = AlertRecord(3, "a", "FETUSDT", "above", Decimal(1))
    assert find_triggered([above, below, other], prices) == [above]


# ----- Binance answers ------------------------------------------------------------------------------


def test_parsers_reject_bad_data() -> None:
    assert parse_price({"price": "612.34000000"}) == Decimal("612.34")
    for payload in ({"x": 1}, [1], {"price": "abc"}, {"price": "-1"}, {"price": "NaN"}, None):
        with pytest.raises(UserError):
            parse_price(payload)
    assert parse_ticker(TICKER_JSON, "BNBUSDT").change_pct == Decimal("1.230")
    for payload in (None, [], {}, {**TICKER_JSON, "lastPrice": "abc"}, {**TICKER_JSON, "lastPrice": "0"}):
        with pytest.raises(UserError):
            parse_ticker(payload, "BNBUSDT")


def test_status_mapping() -> None:
    raise_for_status(200, "BNBUSDT")
    with pytest.raises(UserError, match="not a trading pair"):
        raise_for_status(400, "PEPEUSDT")
    with pytest.raises(UserError, match="rate limiting"):
        raise_for_status(429, "BNBUSDT")
    with pytest.raises(UserError, match="HTTP 500"):
        raise_for_status(500, "BNBUSDT")


def test_clients_send_the_right_requests_and_map_failures() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.url.params["symbol"]))
        if request.url.path.endswith("/ticker/24hr"):
            return httpx.Response(200, json=TICKER_JSON)
        return httpx.Response(200, json={"symbol": "BNBUSDT", "price": "612.34000000"})

    async def scenario():
        async with make_client(handler) as client:
            return await fetch_price("BNBUSDT", client, BASE_URL + "/"), await fetch_ticker("BNBUSDT", client, BASE_URL)

    price, tick = run(scenario())
    assert price == Decimal("612.34") and tick.last == Decimal("612.34")
    assert seen == [("/api/v3/ticker/price", "BNBUSDT"), ("/api/v3/ticker/24hr", "BNBUSDT")]

    def timeout_handler(request):
        raise httpx.ReadTimeout("slow")

    def connect_handler(request):
        raise httpx.ConnectError("down")

    def bad_handler(request):
        return httpx.Response(200, content=b"nope")

    async def failing(handler):
        async with make_client(handler) as client:
            await fetch_price("BNBUSDT", client, BASE_URL)

    with pytest.raises(UserError, match="in time"):
        run(failing(timeout_handler))
    with pytest.raises(UserError, match="network"):
        run(failing(connect_handler))
    with pytest.raises(UserError, match="unreadable"):
        run(failing(bad_handler))


# ----- alert store ----------------------------------------------------------------------------------


def test_alert_store_add_list_remove_clear() -> None:
    store = AlertStore(Database())
    first = store.add("alice", "BNBUSDT", "above", Decimal("700"))
    store.add("alice", "FETUSDT", "below", Decimal("0.15"))
    store.add("bob", "BNBUSDT", "below", Decimal("500"))
    alerts = store.list_for("alice")
    assert [a.symbol for a in alerts] == ["BNBUSDT", "FETUSDT"] and alerts[0].threshold == Decimal(700)
    assert len(store.all_active()) == 3
    assert store.remove("bob", first.id) is False
    assert store.remove("alice", first.id) is True
    assert store.clear("alice") == 1
    assert store.list_for("alice") == [] and len(store.all_active()) == 1


def test_alert_store_limits_and_validation() -> None:
    store = AlertStore(Database(), max_per_owner=2)
    store.add("alice", "BNBUSDT", "above", Decimal(1))
    store.add("alice", "BNBUSDT", "above", Decimal(2))
    with pytest.raises(AlertLimitError):
        store.add("alice", "BNBUSDT", "above", Decimal(3))
    store.add("bob", "BNBUSDT", "above", Decimal(3))
    with pytest.raises(ValueError):
        store.add("carol", "BNBUSDT", "sideways", Decimal(1))
    with pytest.raises(ValueError):
        store.add("", "BNBUSDT", "above", Decimal(1))


# ----- replies ------------------------------------------------------------------------------------------


def test_reply_formatting() -> None:
    bnb = ticker("BNBUSDT", "612.34", "1.23")
    fet = ticker("FETUSDT", "0.231", "-0.5")
    text = format_tickers([bnb, fet])
    assert "BNB" in text and "612.34 USDT" in text and "\u25b2 +1.23%" in text and "\u25bc -0.50%" in text
    assert "not financial advice" in text
    assert "24h range" in format_tickers([bnb], detail=True)
    compare = format_compare(bnb, fet)
    assert "BNB vs FET" in compare and "1 BNB = 2,650.82 FET" in compare and "Better 24h move: BNB" in compare
    assert "2 BNB = 1,224.68 USDT" in format_convert(Decimal(2), bnb, None)
    assert "1,000 FET = 0.377241 BNB" in format_convert(Decimal(1000), fet, bnb)
    market = format_market([fet, bnb])
    assert market.index("BNB") < market.index("FET"), "biggest gainer first"
    alert = AlertRecord(4, "alice", "BNBUSDT", "above", Decimal(700))
    assert "#4  BNB above 700 USDT" in format_alert_list([alert])
    assert format_alert_list([]).startswith("You have no alerts")
    assert "Alert #4 set" in format_alert_set(alert, Decimal(612), 60)
    assert "Price alert #4" in format_triggered(alert, Decimal(701))


def test_more_ways_to_ask_for_an_alert() -> None:
    for text, symbol, direction in (
        ("set BTC above 100000", "BTCUSDT", "above"),
        ("alert ETH below 2000", "ETHUSDT", "below"),
        ("bnb above 700", "BNBUSDT", "above"),
        ("bnb below 400", "BNBUSDT", "below"),
        ("set a price alert for fet below 0.2", "FETUSDT", "below"),
    ):
        intent = parse_intent(text)
        assert (intent.kind, intent.symbols, intent.direction) == ("alert", (symbol,), direction), text
    assert parse_intent("is bnb above 700?").kind == "ticker"
    assert parse_intent("make a comparison bnb vs fet").kind == "compare"
