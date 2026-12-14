"""Pure logic for the Price Alert agent: understand a message, read Binance's answer,
decide alerts and write the reply.

Data source: Binance public market-data API (``data-api.binance.vision``), USDT pairs.
No network and no uAgents here, so it is easy to test. The single-file hosted agent in
``hosted/price_alert.py`` is generated from this module.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from src.textkit import (
    UserError,
    clean_message,
    format_compact,
    format_number,
    format_percent,
    smalltalk,
)

TICKER_PATH = "/api/v3/ticker/24hr"
PRICE_PATH = "/api/v3/ticker/price"
QUOTE = "USDT"
MAX_ALERTS_PER_OWNER = 10
MAX_ALERTS_TOTAL = 200
MAX_SYMBOLS = 6
MAX_THRESHOLD = Decimal("1000000000")
MAX_AMOUNT = Decimal("1000000000000")
DEFAULT_MARKET = ("BTC", "ETH", "BNB", "FET", "SOL", "CAKE")
DIRECTIONS = ("above", "below")
DISCLAIMER = "Source: Binance public market data. Informational only, not financial advice."

INTRO = (
    "I show Binance spot prices (BNB, FET, BTC and more) with 24h moves, compare and convert coins, "
    "and message you when a price crosses a level. Try: price bnb fet, 2 bnb in usd, alert bnb above 700."
)
USAGE = (
    "Ask me in plain words or with commands:\n"
    "- price bnb fet  |  how is btc doing?  (price + 24h change)\n"
    "- bnb vs fet  |  compare eth and sol\n"
    "- 2 bnb in usd  |  1000 fet to bnb  (convert)\n"
    "- market  (BTC, ETH, BNB, FET, SOL, CAKE)\n"
    "- alert bnb above 700  |  tell me when fet drops below 0.2  |  alert eth up 5%\n"
    "- alerts  |  remove 2  |  clear alerts\n"
    "Any Binance USDT pair works with 'price <symbol>'."
)

COINS = {
    "bnb": "BNB", "fet": "FET", "btc": "BTC", "eth": "ETH", "sol": "SOL", "cake": "CAKE", "xrp": "XRP",
    "doge": "DOGE", "ada": "ADA", "avax": "AVAX", "ltc": "LTC", "trx": "TRX", "shib": "SHIB",
    "sui": "SUI", "arb": "ARB", "inj": "INJ", "bitcoin": "BTC", "ethereum": "ETH", "ether": "ETH",
    "solana": "SOL", "pancakeswap": "CAKE", "dogecoin": "DOGE", "cardano": "ADA", "ripple": "XRP",
    "polkadot": "DOT", "chainlink": "LINK", "avalanche": "AVAX", "litecoin": "LTC", "tron": "TRX",
    "toncoin": "TON", "fetch": "FET",
}
_PHRASES = (("binance coin", "bnb"), ("bnb chain", "bnb"), ("fetch.ai", "fet"), ("fetch ai", "fet"))
_NOT_COINS = frozenset(
    {
        "of", "the", "for", "in", "a", "an", "me", "my", "it", "now", "today", "all", "and", "vs", "to",
        "usd", "usdt", "dollar", "dollars", "market", "alerts", "alert", "check", "price", "please", "is",
        "at", "list", "history", "help", "chart", "info", "update", "updates", "data", "feed", "tracker",
        "forget", "more", "next", "convert", "compare", "this", "that", "coin", "coins", "crypto",
    }
)
_PRICE_TRIGGERS = frozenset({"price", "prices", "rate", "rates", "cost", "worth", "quote", "quotes"})

_ABOVE_STRONG = frozenset({"above", "over", "exceeds", "exceed", "greater", ">", ">="})
_BELOW_STRONG = frozenset({"below", "under", "less", "<", "<="})
_ABOVE_SOFT = frozenset({"up", "rises", "rise", "higher", "pumps", "pump", "increase", "increases", "gains", "gain", "grows"})
_BELOW_SOFT = frozenset({"down", "drops", "drop", "falls", "fall", "lower", "dumps", "dump", "decrease", "crashes", "dips", "dip"})

_ALERT_START = re.compile(r"^(?:alert|notify|tell|ping|remind|warn|message|dm)\b")
_SET_VERB = re.compile(r"^(?:set|add|create|make|new)\b")
_QUESTION_START = re.compile(r"^(?:is|are|was|does|did|what|how|why|when|who|which)\b")
_ALERT_ANYWHERE = re.compile(
    r"\b(?:alert me|notify me|let me know|tell me|ping me|remind me|message me|warn me)\b"
)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|pct\b)")
_NUMBER = re.compile(r"\$?(\d[\d,]*(?:\.\d+)?[km]?)(?![a-z0-9])")
_CONVERT = re.compile(
    r"(\d[\d,]*(?:\.\d+)?[km]?)\s*([a-z.]{2,12}(?: ?coin)?)\s+(?:to|in|into|->|=|as)\s+([a-z.]{2,12})\b"
)
_REMOVE_ONE = re.compile(r"^(?:remove|delete|cancel|stop)\s+(?:alert\s+)?#?(\d{1,9})$")
_REMOVE_ALL = re.compile(r"^(?:clear|remove|delete|cancel|stop)\s+(?:all\s+)?(?:my\s+)?(?:alerts?|all)$")
_LIST_WORDS = frozenset({"alerts", "list", "my alerts", "list alerts", "show alerts", "show my alerts", "list my alerts"})
_MARKET_WORDS = frozenset({"market", "overview", "summary", "movers", "pulse", "dashboard", "majors", "top"})
_DETAIL_WORDS = frozenset({"details", "detail", "24h", "high", "low", "volume", "stats", "range"})
_PRICE_WORDS = frozenset(
    {"price", "worth", "cost", "rate", "trading", "doing", "today", "now", "value", "change", "24h", "up", "down", "much"}
)
_USD_WORDS = frozenset({"usd", "usdt", "dollar", "dollars", "us"})


# ----- data -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Intent:
    """What the user wants. ``kind`` is one of: reply, ticker, market, compare, convert,
    alert, alerts, remove, clear."""

    kind: str
    symbols: tuple[str, ...] = ()
    reply: str = ""
    amount: Decimal | None = None
    target: str | None = None
    direction: str | None = None
    threshold: Decimal | None = None
    percent: Decimal | None = None
    alert_id: int | None = None
    detail: bool = False


@dataclass(frozen=True)
class Ticker:
    """A 24-hour ticker."""

    symbol: str
    last: Decimal
    change_pct: Decimal
    high: Decimal
    low: Decimal
    quote_volume: Decimal


@dataclass(frozen=True)
class AlertRecord:
    """A stored one-shot price alert."""

    id: int
    owner: str
    symbol: str
    direction: str
    threshold: Decimal

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form."""
        return {
            "id": self.id,
            "owner": self.owner,
            "symbol": self.symbol,
            "direction": self.direction,
            "threshold": str(self.threshold),
        }

    @staticmethod
    def from_dict(data: object) -> "AlertRecord | None":
        """Rebuild an alert from stored data; returns None if it is not valid."""
        if not isinstance(data, Mapping):
            return None
        try:
            alert_id = data["id"]
            owner = data["owner"]
            symbol = data["symbol"]
            direction = data["direction"]
            threshold = Decimal(str(data["threshold"]))
        except (KeyError, InvalidOperation):
            return None
        if not isinstance(alert_id, int) or isinstance(alert_id, bool):
            return None
        if not isinstance(owner, str) or not isinstance(symbol, str) or direction not in DIRECTIONS:
            return None
        if not threshold.is_finite() or threshold <= 0:
            return None
        return AlertRecord(alert_id, owner, symbol, direction, threshold)


# ----- numbers and symbols ----------------------------------------------------------------


def parse_amount(raw: str) -> Decimal:
    """Parse a positive number such as ``700``, ``1,250.5``, ``$0.15`` or ``70k``."""
    text = raw.strip().lower().replace(",", "").lstrip("$")
    multiplier = Decimal(1)
    if text.endswith("k"):
        multiplier, text = Decimal(1000), text[:-1]
    elif text.endswith("m"):
        multiplier, text = Decimal(1000000), text[:-1]
    try:
        value = Decimal(text) * multiplier
    except InvalidOperation as exc:
        raise UserError(f"{raw!r} is not a valid number.") from exc
    if not value.is_finite() or value <= 0 or value > MAX_AMOUNT:
        raise UserError("The number must be positive and below 1,000,000,000,000.")
    return value


def base_of(symbol: str) -> str:
    """``BNBUSDT`` -> ``BNB``."""
    return symbol[: -len(QUOTE)] if symbol.endswith(QUOTE) else symbol


def to_symbol(base: str) -> str:
    """``BNB`` -> ``BNBUSDT``."""
    return base.upper() + QUOTE


def find_bases(cleaned: str) -> list[str]:
    """Coins mentioned in a message, in order, for example ``['BNB', 'FET']``.

    Known names and symbols are found anywhere. Unknown symbols are accepted only right after a
    word such as "price" (for example ``price bnb pepe``).
    """
    text = cleaned
    for phrase, alias in _PHRASES:
        text = text.replace(phrase, alias)
    tokens = re.findall(r"[a-z0-9]+", text)
    found: list[tuple[int, str]] = []
    for index, token in enumerate(tokens):
        base = COINS.get(token)
        if base is None and token.endswith("usdt") and token[:-4] in COINS:
            base = COINS[token[:-4]]
        if base is not None:
            found.append((index, base))
        elif token in _PRICE_TRIGGERS:
            for offset, follower in enumerate(tokens[index + 1 : index + 5], start=index + 1):
                if follower in ("of", "and") or follower in COINS:
                    continue
                if follower in _NOT_COINS or not re.fullmatch(r"[a-z0-9]{2,10}", follower):
                    break
                unknown = follower[:-4] if follower.endswith("usdt") and len(follower) > 4 else follower
                found.append((offset, unknown.upper()))
    bases: list[str] = []
    for _, base in sorted(found):
        if base not in bases:
            bases.append(base)
    return bases


def _resolve_unit(word: str) -> str | None:
    """Map a word to ``USDT`` or a coin symbol, or None."""
    word = word.replace(" ", "")
    if word in _USD_WORDS:
        return QUOTE
    if word in COINS:
        return to_symbol(COINS[word])
    for phrase, alias in _PHRASES:
        if word == phrase.replace(" ", ""):
            return to_symbol(COINS[alias])
    return None


# ----- understanding the message ------------------------------------------------------------

_FAQ = (
    (re.compile(r"\bwhat(?:'s| is)\b.*\bbnb chain\b"),
     "BNB Chain (also called BSC) is a blockchain network. BNB is the token used to pay its transaction fees."),
    (re.compile(r"\bwhat(?:'s| is)\b.*\bagent launch\b"),
     "Agent Launch is Fetch.ai's AI-agent token launchpad on BNB Chain. Each token represents a real "
     "Agentverse agent."),
    (re.compile(r"\bwhat(?:'s| is)\b.*\b(?:fet|fetch)\b"),
     "FET is the token of Fetch.ai and the ASI Alliance. Agent Launch uses FET on BNB Chain, for example "
     "for token deployment fees."),
    (re.compile(r"\bwhat(?:'s| is)\b.*\bbnb\b"),
     "BNB is the native token of BNB Chain. It pays the network's transaction fees (gas)."),
    (re.compile(r"\bhow\b.*\balerts?\b.*\b(?:work|works)\b|\bwhat(?:'s| is) an? (?:price )?alert\b"),
     "Tell me a level, for example 'alert bnb above 700' or 'alert eth down 5%'. I check the price every "
     "minute and message you once when it is crossed, then remove the alert. You can have up to "
     f"{MAX_ALERTS_PER_OWNER}."),
    (re.compile(r"\b(?:which|what) (?:coins|pairs|tokens)\b|\bsupported\b"),
     "I know common names such as BNB, FET, BTC, ETH, SOL, CAKE, XRP, DOGE and ADA. Any Binance USDT pair "
     "works with 'price <symbol>'."),
)


def answer_question(cleaned: str) -> str | None:
    """Short answers to common questions (only when the message is not about a price)."""
    words = set(re.findall(r"[a-z0-9]+", cleaned))
    if words & _PRICE_WORDS:
        return None
    for pattern, answer in _FAQ:
        if pattern.search(cleaned):
            return answer
    return None


def _direction_from(cleaned: str) -> str:
    """Return ``above``, ``below`` or ``auto`` from the words in an alert request."""
    tokens = re.findall(r"[a-z]+|>=|<=|>|<", cleaned)
    for group, name in ((_ABOVE_STRONG, "above"), (_BELOW_STRONG, "below")):
        if any(token in group for token in tokens):
            return name
    for group, name in ((_ABOVE_SOFT, "above"), (_BELOW_SOFT, "below")):
        if any(token in group for token in tokens):
            return name
    return "auto"


def _parse_alert(cleaned: str) -> Intent:
    """Parse messages such as ``alert bnb above 700`` or ``tell me if fet drops 10%``."""
    bases = find_bases(cleaned)
    if not bases:
        raise UserError("Which coin? Example: alert bnb above 700")
    symbol = to_symbol(bases[0])
    direction = _direction_from(cleaned)
    percent_match = _PERCENT.search(cleaned)
    if percent_match:
        if direction == "auto":
            raise UserError("Should it go up or down? Example: alert bnb up 5%")
        percent = parse_amount(percent_match.group(1))
        if percent > 1000:
            raise UserError("Please use a percentage up to 1000.")
        return Intent("alert", symbols=(symbol,), direction=direction, percent=percent)
    numbers = _NUMBER.findall(cleaned)
    if not numbers:
        raise UserError("At which price? Example: alert bnb above 700")
    threshold = parse_amount(numbers[-1])
    if threshold > MAX_THRESHOLD:
        raise UserError("The threshold must be below 1,000,000,000.")
    return Intent("alert", symbols=(symbol,), direction=direction, threshold=threshold)


def _looks_like_alert(cleaned: str) -> bool:
    """True for alert requests such as ``set btc above 100000`` or ``bnb below 500``."""
    if _ALERT_START.match(cleaned) or _ALERT_ANYWHERE.search(cleaned):
        return True
    if _QUESTION_START.match(cleaned) or not find_bases(cleaned):
        return False
    has_level = bool(_NUMBER.search(cleaned)) and _direction_from(cleaned) != "auto"
    if _SET_VERB.match(cleaned):
        return "alert" in cleaned or has_level
    tokens = set(re.findall(r"[a-z]+|>=|<=|>|<", cleaned))
    return has_level and bool(tokens & (_ABOVE_STRONG | _BELOW_STRONG))


def parse_intent(text: str) -> Intent:
    """Understand one message.

    Raises:
        UserError: With a usage hint when the message cannot be understood.
    """
    cleaned = clean_message(text)
    if not cleaned:
        raise UserError(USAGE)

    reply = smalltalk(cleaned, "the Price Alert agent", INTRO) or answer_question(cleaned)
    if reply:
        return Intent("reply", reply=reply)

    if cleaned in {"price", "prices", "p", "quote"}:
        raise UserError("Which coin? Example: price bnb")
    if cleaned in _LIST_WORDS:
        return Intent("alerts")
    if _REMOVE_ALL.match(cleaned):
        return Intent("clear")
    match = _REMOVE_ONE.match(cleaned)
    if match:
        return Intent("remove", alert_id=int(match.group(1)))
    if _looks_like_alert(cleaned):
        return _parse_alert(cleaned)

    match = _CONVERT.search(cleaned)
    if match:
        source = _resolve_unit(match.group(2))
        target = _resolve_unit(match.group(3))
        if source and target and source != QUOTE and source != target:
            return Intent("convert", symbols=(source,), amount=parse_amount(match.group(1)), target=target)

    bases = find_bases(cleaned)
    words = set(re.findall(r"[a-z0-9]+", cleaned))
    padded = f" {cleaned} "
    wants_compare = any(marker in padded for marker in (" vs ", " versus ", " against ", " compare ", " or "))
    if len(bases) >= 2 and wants_compare:
        return Intent("compare", symbols=(to_symbol(bases[0]), to_symbol(bases[1])))
    if not bases and words & _MARKET_WORDS:
        return Intent("market", symbols=tuple(to_symbol(b) for b in DEFAULT_MARKET))
    if bases:
        return Intent(
            "ticker",
            symbols=tuple(to_symbol(b) for b in bases[:MAX_SYMBOLS]),
            detail=bool(words & _DETAIL_WORDS),
        )
    raise UserError("I couldn't tell what you want.\n\n" + USAGE)


def resolve_alert(intent: Intent, symbol: str, price: Decimal) -> tuple[str, Decimal]:
    """Work out the final direction and threshold for an alert, given the current price.

    Raises:
        UserError: If the alert would fire immediately or the numbers make no sense.
    """
    base = base_of(symbol)
    direction = intent.direction or "auto"
    if intent.percent is not None:
        sign = Decimal(1) if direction == "above" else Decimal(-1)
        factor = Decimal(1) + sign * intent.percent / Decimal(100)
        if factor <= 0:
            raise UserError("A drop of 100% or more is not possible.")
        threshold = (price * factor).quantize(Decimal("0.00000001"))
    else:
        assert intent.threshold is not None
        threshold = intent.threshold
        if direction == "auto":
            if threshold == price:
                raise UserError(f"{base} is already at {format_number(price)} USDT.")
            direction = "above" if threshold > price else "below"
    if threshold <= 0 or threshold > MAX_THRESHOLD:
        raise UserError("That level is out of range.")
    if direction == "above" and price >= threshold:
        raise UserError(
            f"{base} is already at {format_number(price)} USDT, which is above "
            f"{format_number(threshold)}. Pick a higher level."
        )
    if direction == "below" and price <= threshold:
        raise UserError(
            f"{base} is already at {format_number(price)} USDT, which is below "
            f"{format_number(threshold)}. Pick a lower level."
        )
    return direction, threshold


# ----- Binance answers -----------------------------------------------------------------------


def raise_for_status(status: int, symbol: str) -> None:
    """Turn a non-200 status from the price API into a friendly ``UserError``."""
    if status == 200:
        return
    if status == 400:
        raise UserError(
            f"{base_of(symbol)} is not a trading pair on Binance spot ({symbol}). Try BNB, FET, BTC or ETH."
        )
    if status in (418, 429):
        raise UserError("The price API is rate limiting me. Please try again in a minute.")
    raise UserError(f"The price API returned an error (HTTP {status}).")


def parse_price(payload: object) -> Decimal:
    """Read ``{"symbol": ..., "price": "612.34"}``."""
    try:
        price = Decimal(str(payload["price"]))  # type: ignore[index]
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise UserError("The price API returned an unreadable response.") from exc
    if not price.is_finite() or price <= 0:
        raise UserError("The price API returned an invalid price.")
    return price


def parse_ticker(payload: object, symbol: str) -> Ticker:
    """Read a 24hr ticker response."""
    if not isinstance(payload, Mapping):
        raise UserError("The price API returned an unreadable response.")
    try:
        last = Decimal(str(payload["lastPrice"]))
        change = Decimal(str(payload["priceChangePercent"]))
        high = Decimal(str(payload["highPrice"]))
        low = Decimal(str(payload["lowPrice"]))
        volume = Decimal(str(payload["quoteVolume"]))
    except (KeyError, InvalidOperation, ValueError) as exc:
        raise UserError("The price API returned an unreadable response.") from exc
    if not all(v.is_finite() for v in (last, change, high, low, volume)) or last <= 0:
        raise UserError("The price API returned invalid data.")
    return Ticker(symbol, last, change, high, low, volume)


# ----- alerts --------------------------------------------------------------------------------


def is_triggered(alert: AlertRecord, price: Decimal) -> bool:
    """True if ``price`` has reached the alert's threshold."""
    if alert.direction == "above":
        return price >= alert.threshold
    return price <= alert.threshold


def find_triggered(alerts: Iterable[AlertRecord], prices: Mapping[str, Decimal]) -> list[AlertRecord]:
    """The alerts whose threshold is crossed by the latest prices."""
    return [a for a in alerts if a.symbol in prices and is_triggered(a, prices[a.symbol])]


def next_alert_id(alerts: Iterable[AlertRecord]) -> int:
    """One higher than the largest existing id."""
    return max([a.id for a in alerts] + [0]) + 1


# ----- writing the reply ------------------------------------------------------------------------


def format_ticker(ticker: Ticker, detail: bool = False) -> str:
    """One ticker as one or two lines."""
    line = f"{base_of(ticker.symbol):<6} {format_number(ticker.last)} USDT   {format_percent(ticker.change_pct)} (24h)"
    if detail:
        line += (
            f"\n       24h range {format_number(ticker.low)} - {format_number(ticker.high)}"
            f" | volume {format_compact(ticker.quote_volume)} USDT"
        )
    return line


def format_tickers(tickers: Sequence[Ticker], detail: bool = False) -> str:
    """Price lines for one or more coins."""
    lines = [format_ticker(t, detail) for t in tickers]
    return "\n".join(lines) + "\n\n" + DISCLAIMER


def format_market(tickers: Sequence[Ticker]) -> str:
    """Market overview, biggest 24h gainers first."""
    ordered = sorted(tickers, key=lambda t: t.change_pct, reverse=True)
    lines = ["\U0001f4ca Market pulse (24h, USDT pairs)"]
    lines.extend(format_ticker(t) for t in ordered)
    return "\n".join(lines) + "\n\n" + DISCLAIMER


def format_compare(first: Ticker, second: Ticker) -> str:
    """Side-by-side comparison with the exchange rate between the two coins."""
    a, b = base_of(first.symbol), base_of(second.symbol)
    rate = first.last / second.last
    better = first if first.change_pct >= second.change_pct else second
    gap = abs(first.change_pct - second.change_pct).quantize(Decimal("0.01"))
    lines = [
        f"\u2696 {a} vs {b}",
        format_ticker(first),
        format_ticker(second),
        f"1 {a} = {format_number(rate)} {b}",
        f"Better 24h move: {base_of(better.symbol)} ({gap} percentage points ahead)",
    ]
    return "\n".join(lines) + "\n\n" + DISCLAIMER


def format_convert(amount: Decimal, source: Ticker, target: Ticker | None) -> str:
    """``2 BNB = 1,224.68 USDT`` style answer. ``target`` is None for USDT."""
    a = base_of(source.symbol)
    if target is None:
        result = amount * source.last
        return (
            f"\U0001f4b1 {format_number(amount)} {a} = {format_number(result)} USDT\n"
            f"(1 {a} = {format_number(source.last)} USDT)\n\n{DISCLAIMER}"
        )
    b = base_of(target.symbol)
    rate = source.last / target.last
    return (
        f"\U0001f4b1 {format_number(amount)} {a} = {format_number(amount * rate)} {b}\n"
        f"(1 {a} = {format_number(rate)} {b}, via USDT prices)\n\n{DISCLAIMER}"
    )


def format_alert_list(alerts: Sequence[AlertRecord]) -> str:
    """A user's alerts for chat."""
    if not alerts:
        return "You have no alerts. Example: alert bnb above 700, or: tell me when fet drops below 0.2"
    lines = [f"#{a.id}  {base_of(a.symbol)} {a.direction} {format_number(a.threshold)} USDT" for a in alerts]
    return "\u23f0 Your alerts:\n" + "\n".join(lines) + "\n\nRemove one with 'remove 2', or all with 'clear alerts'."


def format_alert_set(alert: AlertRecord, price: Decimal, poll_seconds: int) -> str:
    """Confirmation after creating an alert."""
    away = (alert.threshold - price) / price * Decimal(100)
    return (
        f"\u2705 Alert #{alert.id} set: {base_of(alert.symbol)} {alert.direction} "
        f"{format_number(alert.threshold)} USDT\n"
        f"Now {format_number(price)} USDT ({format_percent(away)} away). I check every {poll_seconds} seconds "
        "and message you here once, then the alert is removed."
    )


def format_triggered(alert: AlertRecord, price: Decimal) -> str:
    """Notification sent when an alert fires."""
    return (
        f"\U0001f514 Price alert #{alert.id}: {base_of(alert.symbol)} is {format_number(price)} USDT, "
        f"{alert.direction} your level of {format_number(alert.threshold)}. This alert is now removed."
    )
