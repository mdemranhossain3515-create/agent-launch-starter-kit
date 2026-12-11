"""Price lookup and threshold alerts using Binance's public market-data API.

API used: ``GET {base_url}/api/v3/ticker/price?symbol=BNBUSDT`` on
``https://data-api.binance.vision`` (market data only, no API key).
Everything except ``fetch_price`` is pure or uses an injected database, so it
can be unit tested without a network.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from src.db import Database

PRICE_PATH = "/api/v3/ticker/price"
QUOTE_ASSET = "USDT"
MAX_ALERTS_PER_OWNER = 10
MAX_THRESHOLD = Decimal("1000000000")
DIRECTIONS = ("above", "below")

USAGE = (
    "Commands:\n"
    "price bnb - current price in USDT\n"
    "alert bnb above 700 - message me when the price reaches 700 or more\n"
    "alert fet below 0.15 - message me when the price drops to 0.15 or less\n"
    "alerts - list your alerts\n"
    "remove 3 - delete alert number 3"
)

_SYMBOL_RE = re.compile(r"^[A-Z0-9]{5,20}$")
_PRICE_RE = re.compile(r"^(?:price|p)\s+(\S+)$")
_ALERT_RE = re.compile(r"^alert\s+(\S+)\s+(above|over|below|under|>|<)\s+\$?(\S+)$")
_REMOVE_RE = re.compile(r"^(?:remove|delete|cancel)\s+#?(\d{1,9})$")
_LIST_WORDS = frozenset({"alerts", "list", "my alerts", "list alerts"})


class CommandError(ValueError):
    """The user's command could not be understood. The message is user-facing."""


class PriceError(RuntimeError):
    """A price lookup failed. The message is safe to show to the user."""


class AlertLimitError(RuntimeError):
    """The user already has the maximum number of alerts."""


@dataclass(frozen=True)
class PriceCommand:
    """Ask for the current price."""

    symbol: str


@dataclass(frozen=True)
class AlertCommand:
    """Create a threshold alert."""

    symbol: str
    direction: str
    threshold: Decimal


@dataclass(frozen=True)
class ListCommand:
    """List the user's alerts."""


@dataclass(frozen=True)
class RemoveCommand:
    """Delete one alert."""

    alert_id: int


Command = PriceCommand | AlertCommand | ListCommand | RemoveCommand


def normalize_symbol(raw: str) -> str:
    """Turn ``bnb``, ``BNB/USDT`` or ``fet-usdt`` into a Binance symbol.

    Raises:
        CommandError: If the result is not a plausible symbol.
    """
    symbol = raw.strip().upper().replace("/", "").replace("-", "")
    if not symbol:
        raise CommandError("Please name a coin, for example: price bnb")
    if not symbol.endswith(QUOTE_ASSET):
        symbol += QUOTE_ASSET
    if len(symbol) <= len(QUOTE_ASSET) or not _SYMBOL_RE.fullmatch(symbol):
        raise CommandError(f"{raw!r} is not a valid coin symbol. Try: price bnb")
    return symbol


def parse_threshold(raw: str) -> Decimal:
    """Parse a positive, finite price threshold such as ``700`` or ``1,250.5``."""
    cleaned = raw.replace(",", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise CommandError(f"{raw!r} is not a valid number.") from exc
    if not value.is_finite() or value <= 0 or value > MAX_THRESHOLD:
        raise CommandError("The threshold must be a positive number below 1,000,000,000.")
    return value


def parse_command(text: str) -> Command:
    """Parse a chat message into a command.

    Raises:
        CommandError: With a usage hint if nothing matches.
    """
    cleaned = " ".join(text.strip().lower().split())
    if cleaned in _LIST_WORDS:
        return ListCommand()

    match = _REMOVE_RE.match(cleaned)
    if match:
        return RemoveCommand(alert_id=int(match.group(1)))

    match = _PRICE_RE.match(cleaned)
    if match:
        return PriceCommand(symbol=normalize_symbol(match.group(1)))

    match = _ALERT_RE.match(cleaned)
    if match:
        word = match.group(2)
        direction = "above" if word in {"above", "over", ">"} else "below"
        return AlertCommand(
            symbol=normalize_symbol(match.group(1)),
            direction=direction,
            threshold=parse_threshold(match.group(3)),
        )
    raise CommandError(USAGE)


def format_price(value: Decimal) -> str:
    """Format a price without trailing zeros or exponent notation."""
    return f"{value.normalize():f}"


async def fetch_price(symbol: str, client: httpx.AsyncClient, base_url: str) -> Decimal:
    """Fetch the latest price for a Binance spot symbol.

    Raises:
        PriceError: On timeouts, network problems, unknown symbols or bad data.
    """
    url = f"{base_url.rstrip('/')}{PRICE_PATH}"
    try:
        response = await client.get(url, params={"symbol": symbol})
    except httpx.TimeoutException as exc:
        raise PriceError("The price API did not answer in time. Please try again.") from exc
    except httpx.HTTPError as exc:
        raise PriceError("I couldn't reach the price API (network problem).") from exc

    status = response.status_code
    if status == 400:
        raise PriceError(f"{symbol} is not a trading pair on Binance spot. Try BNB or FET.")
    if status in (418, 429):
        raise PriceError("The price API is rate limiting me. Please try again in a minute.")
    if status != 200:
        raise PriceError(f"The price API returned an error (HTTP {status}).")
    try:
        price = Decimal(str(response.json()["price"]))
    except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
        raise PriceError("The price API returned an unreadable response.") from exc
    if not price.is_finite() or price <= 0:
        raise PriceError("The price API returned an invalid price.")
    return price


@dataclass(frozen=True)
class Alert:
    """A stored threshold alert."""

    id: int
    owner: str
    symbol: str
    direction: str
    threshold: Decimal
    created_at: str


_ALERT_SCHEMA = """
CREATE TABLE IF NOT EXISTS price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('above', 'below')),
    threshold TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_owner ON price_alerts (owner);
"""


class AlertStore:
    """Persist one-shot price alerts in SQLite."""

    def __init__(self, db: Database, max_per_owner: int = MAX_ALERTS_PER_OWNER) -> None:
        if max_per_owner < 1:
            raise ValueError("max_per_owner must be >= 1")
        self._db = db
        self._max_per_owner = max_per_owner
        self._db.script(_ALERT_SCHEMA)

    def add(self, owner: str, symbol: str, direction: str, threshold: Decimal) -> Alert:
        """Create an alert.

        Raises:
            ValueError: If ``direction`` is invalid or ``owner`` is empty.
            AlertLimitError: If the owner already has the maximum number of alerts.
        """
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}, got {direction!r}")
        if not owner:
            raise ValueError("owner must not be empty")
        if len(self.list_for(owner)) >= self._max_per_owner:
            raise AlertLimitError(
                f"You already have {self._max_per_owner} alerts. "
                "Remove one first (for example: remove 1)."
            )
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        result = self._db.execute(
            "INSERT INTO price_alerts (owner, symbol, direction, threshold, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (owner, symbol, direction, str(threshold), created_at),
        )
        return Alert(
            id=int(result.lastrowid or 0),
            owner=owner,
            symbol=symbol,
            direction=direction,
            threshold=threshold,
            created_at=created_at,
        )

    def list_for(self, owner: str) -> list[Alert]:
        """Return a user's alerts, oldest first."""
        rows = self._db.query(
            "SELECT id, owner, symbol, direction, threshold, created_at "
            "FROM price_alerts WHERE owner = ? ORDER BY id",
            (owner,),
        )
        return [self._to_alert(row) for row in rows]

    def all_active(self) -> list[Alert]:
        """Return every stored alert."""
        rows = self._db.query(
            "SELECT id, owner, symbol, direction, threshold, created_at "
            "FROM price_alerts ORDER BY id"
        )
        return [self._to_alert(row) for row in rows]

    def remove(self, owner: str, alert_id: int) -> bool:
        """Delete one of the owner's alerts. Returns False if it does not exist."""
        result = self._db.execute(
            "DELETE FROM price_alerts WHERE id = ? AND owner = ?", (alert_id, owner)
        )
        return result.rowcount > 0

    @staticmethod
    def _to_alert(row: sqlite3.Row) -> Alert:
        """Convert a database row into an ``Alert``."""
        return Alert(
            id=row["id"],
            owner=row["owner"],
            symbol=row["symbol"],
            direction=row["direction"],
            threshold=Decimal(row["threshold"]),
            created_at=row["created_at"],
        )


def is_triggered(alert: Alert, price: Decimal) -> bool:
    """Return True if ``price`` has reached the alert's threshold."""
    if alert.direction == "above":
        return price >= alert.threshold
    return price <= alert.threshold


def find_triggered(alerts: Iterable[Alert], prices: Mapping[str, Decimal]) -> list[Alert]:
    """Return the alerts whose threshold is crossed by the latest prices."""
    return [a for a in alerts if a.symbol in prices and is_triggered(a, prices[a.symbol])]


def format_alert_list(alerts: Iterable[Alert]) -> str:
    """Render a user's alerts for chat."""
    lines = [
        f"#{a.id}: {a.symbol} {a.direction} {format_price(a.threshold)}" for a in alerts
    ]
    if not lines:
        return "You have no alerts. Example: alert bnb above 700"
    return "Your alerts:\n" + "\n".join(lines)


def format_triggered(alert: Alert, price: Decimal) -> str:
    """Render the notification sent when an alert fires."""
    return (
        f"Price alert #{alert.id}: {alert.symbol} is {format_price(price)} USDT, "
        f"which is {alert.direction} your threshold of {format_price(alert.threshold)}. "
        "This alert is now removed."
    )
