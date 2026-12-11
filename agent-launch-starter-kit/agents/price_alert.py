"""Price Alert agent for BNB Chain / Agent Launch builders.

Data source: Binance public market-data API (``data-api.binance.vision``,
``/api/v3/ticker/price``). Prices are spot prices quoted in USDT.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import httpx
from uagents import Context

from agents import README_DIR
from src.base_agent import BaseChatAgent, UserInputError
from src.chat import make_reply
from src.db import StorageError
from src.memory import MemoryEntry
from src.prices import (
    USAGE,
    Alert,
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
    parse_command,
)

MAX_SYMBOLS_PER_POLL = 25


class PriceAlertAgent(BaseChatAgent):
    """Reports prices and messages users when a threshold is crossed."""

    name = "price-alert"
    summary = (
        "I report BNB, FET and other Binance spot prices in USDT, and message you "
        "when a price crosses a threshold you set. Data: Binance public market-data API."
    )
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
        """Handle ``price``, ``alert``, ``alerts`` and ``remove`` commands."""
        try:
            command = parse_command(text)
        except CommandError as exc:
            raise UserInputError(str(exc)) from exc

        if isinstance(command, ListCommand):
            return format_alert_list(self.alerts.list_for(sender))
        if isinstance(command, RemoveCommand):
            removed = self.alerts.remove(sender, command.alert_id)
            return (
                f"Alert #{command.alert_id} removed."
                if removed
                else f"You have no alert #{command.alert_id}."
            )

        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            try:
                price = await fetch_price(
                    command.symbol, client, self.settings.price_api_base_url
                )
            except PriceError as exc:
                return str(exc)

        if isinstance(command, PriceCommand):
            return (
                f"{command.symbol}: {format_price(price)} USDT\n"
                "(Source: Binance public market-data API)"
            )

        assert isinstance(command, AlertCommand)
        try:
            alert = self.alerts.add(
                sender, command.symbol, command.direction, command.threshold
            )
        except AlertLimitError as exc:
            return str(exc)
        return (
            f"Alert #{alert.id} set: {alert.symbol} {alert.direction} "
            f"{format_price(alert.threshold)}. The price is now {format_price(price)} USDT. "
            f"I check every {self.settings.price_poll_seconds} seconds."
        )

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
                except PriceError as exc:
                    self.logger.warning("Price lookup for %s failed: %s", symbol, exc)

        for alert in find_triggered(active, prices):
            await self._notify(ctx, alert, prices[alert.symbol])

    async def _notify(self, ctx: Context, alert: Alert, price: Decimal) -> None:
        """Send the alert message, then delete the alert (kept if sending fails)."""
        try:
            await ctx.send(alert.owner, make_reply(format_triggered(alert, price)))
            self.alerts.remove(alert.owner, alert.id)
        except Exception:  # noqa: BLE001 - keep the alert and retry on the next poll
            self.logger.warning("Could not deliver alert #%d; will retry", alert.id, exc_info=True)
