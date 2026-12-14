"""Price Alert agent for BNB Chain / Agent Launch builders.

Understands plain language ("how is btc doing?", "bnb vs fet", "2 bnb in usd",
"tell me when fet drops below 0.2") as well as short commands. Data source: Binance public
market-data API (``data-api.binance.vision``). The thinking lives in ``src.price_core``.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import httpx
from uagents import Context

from agents import README_DIR
from src.base_agent import BaseChatAgent
from src.chat import make_reply
from src.db import StorageError
from src.memory import MemoryEntry
from src.price_core import (
    INTRO,
    MAX_SYMBOLS,
    USAGE,
    AlertRecord,
    Intent,
    Ticker,
    base_of,
    find_triggered,
    format_alert_list,
    format_alert_set,
    format_compare,
    format_convert,
    format_market,
    format_tickers,
    format_triggered,
    parse_intent,
    resolve_alert,
)
from src.prices import AlertStore, fetch_price, fetch_ticker
from src.textkit import UserError

MAX_SYMBOLS_PER_POLL = 25


class PriceAlertAgent(BaseChatAgent):
    """Prices, comparisons, conversions and alerts, in plain language."""

    name = "price-alert"
    summary = INTRO
    usage = USAGE
    port_offset = 3
    readme_path = README_DIR / "price-alert.md"

    def setup(self) -> None:
        """Create the alert store and schedule the periodic price check."""
        self.alerts = AlertStore(self.db)

        @self.agent.on_interval(period=float(self.settings.price_poll_seconds))
        async def check_alerts(ctx: Context) -> None:
            await self.check_alerts(ctx)

    async def respond(
        self, sender: str, text: str, history: Sequence[MemoryEntry]
    ) -> str:
        """Understand the message and answer it."""
        intent = parse_intent(text)
        if intent.kind == "reply":
            return intent.reply
        if intent.kind == "alerts":
            return format_alert_list(self.alerts.list_for(sender))
        if intent.kind == "remove":
            removed = self.alerts.remove(sender, intent.alert_id or 0)
            return (
                f"Alert #{intent.alert_id} removed."
                if removed
                else f"You have no alert #{intent.alert_id}."
            )
        if intent.kind == "clear":
            return f"Removed {self.alerts.clear(sender)} alert(s)."
        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            return await self._answer_with_prices(sender, intent, client)

    async def _answer_with_prices(
        self, sender: str, intent: Intent, client: httpx.AsyncClient
    ) -> str:
        """Handle the intents that need live prices."""
        base_url = self.settings.price_api_base_url
        if intent.kind in ("ticker", "market"):
            tickers: list[Ticker] = []
            problems: list[str] = []
            for symbol in intent.symbols[:MAX_SYMBOLS]:
                try:
                    tickers.append(await fetch_ticker(symbol, client, base_url))
                except UserError as exc:
                    problems.append(str(exc))
            if not tickers:
                raise UserError(problems[0])
            text = format_market(tickers) if intent.kind == "market" else format_tickers(tickers, intent.detail)
            return text + ("\n\n" + "\n".join(problems) if problems else "")
        if intent.kind == "compare":
            first = await fetch_ticker(intent.symbols[0], client, base_url)
            second = await fetch_ticker(intent.symbols[1], client, base_url)
            return format_compare(first, second)
        if intent.kind == "convert":
            assert intent.amount is not None and intent.target is not None
            source = await fetch_ticker(intent.symbols[0], client, base_url)
            target = None
            if intent.target != "USDT":
                target = await fetch_ticker(intent.target, client, base_url)
            return format_convert(intent.amount, source, target)

        # alert
        symbol = intent.symbols[0]
        price = await fetch_price(symbol, client, base_url)
        direction, threshold = resolve_alert(intent, symbol, price)
        alert = self.alerts.add(sender, symbol, direction, threshold)
        return format_alert_set(alert, price, self.settings.price_poll_seconds)

    async def check_alerts(self, ctx: Context) -> None:
        """Fetch prices for all active alerts and notify owners of crossed ones."""
        try:
            active = self.alerts.all_active()
        except StorageError:
            self.logger.warning("Could not read alerts", exc_info=True)
            return
        symbols = sorted({alert.symbol for alert in active})[:MAX_SYMBOLS_PER_POLL]
        if not symbols:
            return

        prices: dict[str, Decimal] = {}
        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            for symbol in symbols:
                try:
                    prices[symbol] = await fetch_price(
                        symbol, client, self.settings.price_api_base_url
                    )
                except UserError as exc:
                    self.logger.warning("Price lookup for %s failed: %s", base_of(symbol), exc)

        for alert in find_triggered(active, prices):
            await self._notify(ctx, alert, prices[alert.symbol])

    async def _notify(self, ctx: Context, alert: AlertRecord, price: Decimal) -> None:
        """Send the alert message, then delete the alert (kept if sending fails)."""
        try:
            await ctx.send(alert.owner, make_reply(format_triggered(alert, price)))
            self.alerts.remove(alert.owner, alert.id)
        except Exception:  # noqa: BLE001 - keep the alert and retry on the next poll
            self.logger.warning("Could not deliver alert #%d; will retry", alert.id, exc_info=True)
