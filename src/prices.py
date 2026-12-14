"""Async Binance client and SQLite alert store for the Price Alert agent.

API used: ``GET {base_url}/api/v3/ticker/24hr?symbol=BNBUSDT`` and
``GET {base_url}/api/v3/ticker/price?symbol=BNBUSDT`` on ``https://data-api.binance.vision``
(market data only, no API key). All the thinking lives in ``src.price_core``.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import httpx

from src.db import Database
from src.price_core import (
    DIRECTIONS,
    MAX_ALERTS_PER_OWNER,
    PRICE_PATH,
    TICKER_PATH,
    AlertRecord,
    Ticker,
    parse_price,
    parse_ticker,
    raise_for_status,
)
from src.textkit import UserError

PriceError = UserError
Alert = AlertRecord


class AlertLimitError(UserError):
    """The user already has the maximum number of alerts."""


async def _get_json(client: httpx.AsyncClient, base_url: str, path: str, symbol: str) -> object:
    """GET one Binance endpoint and return its JSON body.

    Raises:
        UserError: On timeouts, network problems, unknown symbols or unreadable answers.
    """
    url = f"{base_url.rstrip('/')}{path}"
    try:
        response = await client.get(url, params={"symbol": symbol})
    except httpx.TimeoutException as exc:
        raise UserError("The price API did not answer in time. Please try again.") from exc
    except httpx.HTTPError as exc:
        raise UserError("I couldn't reach the price API (network problem).") from exc
    raise_for_status(response.status_code, symbol)
    try:
        return response.json()
    except ValueError as exc:
        raise UserError("The price API returned an unreadable response.") from exc


async def fetch_price(symbol: str, client: httpx.AsyncClient, base_url: str) -> Decimal:
    """Fetch the latest price for a Binance spot symbol (light call used by alert checks)."""
    return parse_price(await _get_json(client, base_url, PRICE_PATH, symbol))


async def fetch_ticker(symbol: str, client: httpx.AsyncClient, base_url: str) -> Ticker:
    """Fetch the 24-hour ticker (price, change, range, volume) for a symbol."""
    return parse_ticker(await _get_json(client, base_url, TICKER_PATH, symbol), symbol)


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

    def add(self, owner: str, symbol: str, direction: str, threshold: Decimal) -> AlertRecord:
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
                f"You already have {self._max_per_owner} alerts. Remove one first (for example: remove 1)."
            )
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        result = self._db.execute(
            "INSERT INTO price_alerts (owner, symbol, direction, threshold, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (owner, symbol, direction, str(threshold), created_at),
        )
        return AlertRecord(int(result.lastrowid or 0), owner, symbol, direction, threshold)

    def list_for(self, owner: str) -> list[AlertRecord]:
        """Return a user's alerts, oldest first."""
        rows = self._db.query(
            "SELECT id, owner, symbol, direction, threshold FROM price_alerts WHERE owner = ? ORDER BY id",
            (owner,),
        )
        return [self._to_alert(row) for row in rows]

    def all_active(self) -> list[AlertRecord]:
        """Return every stored alert."""
        rows = self._db.query(
            "SELECT id, owner, symbol, direction, threshold FROM price_alerts ORDER BY id"
        )
        return [self._to_alert(row) for row in rows]

    def remove(self, owner: str, alert_id: int) -> bool:
        """Delete one of the owner's alerts. Returns False if it does not exist."""
        result = self._db.execute(
            "DELETE FROM price_alerts WHERE id = ? AND owner = ?", (alert_id, owner)
        )
        return result.rowcount > 0

    def clear(self, owner: str) -> int:
        """Delete all of the owner's alerts. Returns how many were removed."""
        result = self._db.execute("DELETE FROM price_alerts WHERE owner = ?", (owner,))
        return result.rowcount

    @staticmethod
    def _to_alert(row: sqlite3.Row) -> AlertRecord:
        """Convert a database row into an ``AlertRecord``."""
        return AlertRecord(
            id=row["id"],
            owner=row["owner"],
            symbol=row["symbol"],
            direction=row["direction"],
            threshold=Decimal(row["threshold"]),
        )
