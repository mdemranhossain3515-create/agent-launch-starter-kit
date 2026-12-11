"""Price Alert Agent - Agentverse hosted agent (single file).

Paste this whole file into the Build tab (agent.py) of a hosted agent on Agentverse.
Part of the open-source Agent Launch Starter Kit (MIT license).
"""

import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4

import requests
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)

agent = Agent()
chat_proto = Protocol(spec=chat_protocol_spec)

SUMMARY = 'I report BNB, FET and other Binance spot prices in USDT, and message you when a price crosses a threshold you set. Data: Binance public market-data API.'
USAGE = 'Commands:\nprice bnb - current price in USDT\nalert bnb above 700 - message me when the price reaches 700 or more\nalert fet below 0.15 - message me when the price drops to 0.15 or less\nalerts - list your alerts\nremove 3 - delete alert number 3'
MAX_INPUT_CHARS = 2000
MAX_REPLY_CHARS = 4000
HISTORY_KEEP = 20
HTTP_TIMEOUT = 10


class UserError(Exception):
    """Problem with the user's input or a service; the message is shown to the user."""


def now() -> datetime:
    """Current UTC time."""
    return datetime.now(timezone.utc)


def make_reply(text: str) -> ChatMessage:
    """Build a plain-text chat reply, truncated to a safe length."""
    if len(text) > MAX_REPLY_CHARS:
        text = text[: MAX_REPLY_CHARS - 3] + "..."
    return ChatMessage(
        timestamp=now(),
        msg_id=uuid4(),
        content=[TextContent(type="text", text=text)],
    )


def extract_text(msg: ChatMessage) -> str:
    """Join all text parts of a chat message."""
    parts = [item.text for item in msg.content if isinstance(item, TextContent)]
    return "\n".join(parts).strip()


def has_start_session(msg: ChatMessage) -> bool:
    """True if the message opens a new chat session."""
    return any(isinstance(item, StartSessionContent) for item in msg.content)


def help_text() -> str:
    """Text for the help command."""
    return (
        SUMMARY + "\n\n" + USAGE + "\n\n"
        "General commands: help, history (your recent messages), "
        "forget (delete what I remember about you)."
    )


def greeting() -> str:
    """Text sent when a session starts without any message text."""
    return "Hi! " + SUMMARY + "\nType 'help' to see what I can do."


# ----- memory: Agent Storage keeps data between invocations -------------------


def load_history(ctx: Context, sender: str) -> list:
    """Read this user's remembered messages (oldest first)."""
    try:
        data = ctx.storage.get("hist:" + sender)
    except Exception:  # noqa: BLE001 - memory must never break a reply
        ctx.logger.warning("Could not read memory")
        return []
    return data if isinstance(data, list) else []


def remember(ctx: Context, sender: str, user_text: str, reply: str) -> None:
    """Store the exchange, keeping only the latest messages."""
    history = load_history(ctx, sender)
    history.append({"r": "user", "t": user_text[:300]})
    history.append({"r": "agent", "t": reply[:300]})
    try:
        ctx.storage.set("hist:" + sender, history[-HISTORY_KEEP:])
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not write memory")


def format_history(ctx: Context, sender: str) -> str:
    """Render the user's recent messages."""
    mine = [e["t"] for e in load_history(ctx, sender) if e.get("r") == "user"]
    if not mine:
        return "I don't have any earlier messages from you yet."
    lines = [str(i) + ". " + (t if len(t) <= 80 else t[:77] + "...") for i, t in enumerate(mine[-10:], 1)]
    return "Your recent messages:\n" + "\n".join(lines)


def forget(ctx: Context, sender: str) -> str:
    """Delete this user's remembered messages."""
    count = len(load_history(ctx, sender))
    try:
        ctx.storage.set("hist:" + sender, [])
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not clear memory")
        return "Sorry, I couldn't clear my memory right now."
    return "Done. I deleted " + str(count) + " stored message(s) from our conversation."


# ----- message handling ---------------------------------------------------------


def handle_text(ctx: Context, sender: str, text: str) -> str:
    """Turn one user message into one reply."""
    text = text.strip()
    if not text:
        return greeting()
    if len(text) > MAX_INPUT_CHARS:
        return "That message is too long. Please keep it under " + str(MAX_INPUT_CHARS) + " characters."
    command = text.lower().lstrip("/")
    if command in ("help", "?"):
        return help_text()
    if command == "history":
        return format_history(ctx, sender)
    if command == "forget":
        return forget(ctx, sender)

    history = load_history(ctx, sender)
    try:
        reply = respond(ctx, sender, text, history)
    except UserError as exc:
        reply = str(exc)
    except Exception:  # noqa: BLE001 - keep the agent alive; details go to the log
        ctx.logger.exception("Unhandled error while handling a message")
        reply = "Sorry, something went wrong on my side. Please try again in a moment."
    if not reply.strip():
        reply = "I don't have anything to say to that. Type 'help' to see what I can do."
    remember(ctx, sender, text, reply)
    return reply


@chat_proto.on_message(ChatMessage)
async def on_chat_message(ctx: Context, sender: str, msg: ChatMessage):
    """Acknowledge, handle and answer one incoming chat message."""
    await ctx.send(sender, ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id))
    text = extract_text(msg)
    if not text:
        if has_start_session(msg):
            await ctx.send(sender, make_reply(greeting()))
        return
    await ctx.send(sender, make_reply(handle_text(ctx, sender, text)))


@chat_proto.on_message(ChatAcknowledgement)
async def on_chat_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    """Acknowledgements need no action."""
    ctx.logger.debug("Acknowledgement received")


# ----- Binance public market-data prices and alerts ----------------------------------
# API: GET https://data-api.binance.vision/api/v3/ticker/price?symbol=BNBUSDT (no key needed)

PRICE_URL = "https://data-api.binance.vision/api/v3/ticker/price"
QUOTE_ASSET = "USDT"
MAX_ALERTS_PER_OWNER = 10
MAX_ALERTS_TOTAL = 200
MAX_SYMBOLS_PER_POLL = 25
MAX_THRESHOLD = Decimal("1000000000")
POLL_SECONDS = 60.0

SYMBOL_RE = re.compile(r"^[A-Z0-9]{5,20}$")
PRICE_RE = re.compile(r"^(?:price|p)\s+(\S+)$")
ALERT_RE = re.compile(r"^alert\s+(\S+)\s+(above|over|below|under|>|<)\s+\$?(\S+)$")
REMOVE_RE = re.compile(r"^(?:remove|delete|cancel)\s+#?(\d{1,9})$")
LIST_WORDS = frozenset({"alerts", "list", "my alerts", "list alerts"})


def normalize_symbol(raw: str) -> str:
    """Turn bnb, BNB/USDT or fet-usdt into a Binance symbol."""
    symbol = raw.strip().upper().replace("/", "").replace("-", "")
    if not symbol:
        raise UserError("Please name a coin, for example: price bnb")
    if not symbol.endswith(QUOTE_ASSET):
        symbol += QUOTE_ASSET
    if len(symbol) <= len(QUOTE_ASSET) or not SYMBOL_RE.fullmatch(symbol):
        raise UserError(repr(raw) + " is not a valid coin symbol. Try: price bnb")
    return symbol


def parse_threshold(raw: str) -> Decimal:
    """Parse a positive, finite price threshold such as 700 or 1,250.5."""
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        raise UserError(repr(raw) + " is not a valid number.")
    if not value.is_finite() or value <= 0 or value > MAX_THRESHOLD:
        raise UserError("The threshold must be a positive number below 1,000,000,000.")
    return value


def parse_command(text: str):
    """Parse a message into a command tuple, e.g. ('price', 'BNBUSDT')."""
    cleaned = " ".join(text.strip().lower().split())
    if cleaned in LIST_WORDS:
        return ("list",)
    match = REMOVE_RE.match(cleaned)
    if match:
        return ("remove", int(match.group(1)))
    match = PRICE_RE.match(cleaned)
    if match:
        return ("price", normalize_symbol(match.group(1)))
    match = ALERT_RE.match(cleaned)
    if match:
        direction = "above" if match.group(2) in ("above", "over", ">") else "below"
        return ("alert", normalize_symbol(match.group(1)), direction, parse_threshold(match.group(3)))
    raise UserError(USAGE)


def format_price(value: Decimal) -> str:
    """Format a price without trailing zeros or exponent notation."""
    return format(value.normalize(), "f")


def fetch_price(symbol: str) -> Decimal:
    """Fetch the latest price for a Binance spot symbol."""
    try:
        response = requests.get(PRICE_URL, params={"symbol": symbol}, timeout=HTTP_TIMEOUT)
    except requests.Timeout:
        raise UserError("The price API did not answer in time. Please try again.")
    except requests.RequestException:
        raise UserError("I couldn't reach the price API (network problem).")
    status = response.status_code
    if status == 400:
        raise UserError(symbol + " is not a trading pair on Binance spot. Try BNB or FET.")
    if status in (418, 429):
        raise UserError("The price API is rate limiting me. Please try again in a minute.")
    if status != 200:
        raise UserError("The price API returned an error (HTTP " + str(status) + ").")
    try:
        price = Decimal(str(response.json()["price"]))
    except (ValueError, KeyError, TypeError, InvalidOperation):
        raise UserError("The price API returned an unreadable response.")
    if not price.is_finite() or price <= 0:
        raise UserError("The price API returned an invalid price.")
    return price


def load_alerts(ctx: Context) -> list:
    """Read all stored alerts."""
    try:
        data = ctx.storage.get("alerts")
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not read alerts")
        return []
    return data if isinstance(data, list) else []


def save_alerts(ctx: Context, alerts: list) -> None:
    """Write all alerts."""
    ctx.storage.set("alerts", alerts)


def next_alert_id(alerts: list) -> int:
    """Pick an id one higher than the largest existing id."""
    return max([a.get("id", 0) for a in alerts] + [0]) + 1


def is_triggered(alert: dict, price: Decimal) -> bool:
    """True if the price has reached the alert's threshold."""
    threshold = Decimal(alert["threshold"])
    if alert["direction"] == "above":
        return price >= threshold
    return price <= threshold


def format_alert_list(alerts: list) -> str:
    """Render a user's alerts for chat."""
    if not alerts:
        return "You have no alerts. Example: alert bnb above 700"
    lines = ["#" + str(a["id"]) + ": " + a["symbol"] + " " + a["direction"] + " " + format_price(Decimal(a["threshold"])) for a in alerts]
    return "Your alerts:\n" + "\n".join(lines)


def format_triggered(alert: dict, price: Decimal) -> str:
    """Render the notification sent when an alert fires."""
    return (
        "Price alert #" + str(alert["id"]) + ": " + alert["symbol"] + " is " + format_price(price)
        + " USDT, which is " + alert["direction"] + " your threshold of "
        + format_price(Decimal(alert["threshold"])) + ". This alert is now removed."
    )


def respond(ctx: Context, sender: str, text: str, history: list) -> str:
    """Handle price, alert, alerts and remove commands."""
    command = parse_command(text)
    alerts = load_alerts(ctx)
    mine = [a for a in alerts if a.get("owner") == sender]

    if command[0] == "list":
        return format_alert_list(mine)
    if command[0] == "remove":
        target = [a for a in mine if a["id"] == command[1]]
        if not target:
            return "You have no alert #" + str(command[1]) + "."
        save_alerts(ctx, [a for a in alerts if a is not target[0]])
        return "Alert #" + str(command[1]) + " removed."

    symbol = command[1]
    price = fetch_price(symbol)
    if command[0] == "price":
        return symbol + ": " + format_price(price) + " USDT\n(Source: Binance public market-data API)"

    _, _, direction, threshold = command
    if len(mine) >= MAX_ALERTS_PER_OWNER:
        return "You already have " + str(MAX_ALERTS_PER_OWNER) + " alerts. Remove one first (for example: remove 1)."
    if len(alerts) >= MAX_ALERTS_TOTAL:
        return "I have reached my alert limit. Please try again later."
    alert = {
        "id": next_alert_id(alerts),
        "owner": sender,
        "symbol": symbol,
        "direction": direction,
        "threshold": str(threshold),
    }
    save_alerts(ctx, alerts + [alert])
    return (
        "Alert #" + str(alert["id"]) + " set: " + symbol + " " + direction + " " + format_price(threshold)
        + ". The price is now " + format_price(price) + " USDT. I check every "
        + str(int(POLL_SECONDS)) + " seconds."
    )


@agent.on_interval(period=POLL_SECONDS)
async def check_alerts(ctx: Context):
    """Fetch prices for all alerts and notify owners of crossed ones."""
    alerts = load_alerts(ctx)
    if not alerts:
        return
    symbols = sorted({a["symbol"] for a in alerts})[:MAX_SYMBOLS_PER_POLL]
    prices = {}
    for symbol in symbols:
        try:
            prices[symbol] = fetch_price(symbol)
        except UserError as exc:
            ctx.logger.warning("Price lookup for " + symbol + " failed: " + str(exc))
    remaining = []
    changed = False
    for alert in alerts:
        price = prices.get(alert["symbol"])
        if price is not None and is_triggered(alert, price):
            try:
                await ctx.send(alert["owner"], make_reply(format_triggered(alert, price)))
                changed = True
                continue
            except Exception:  # noqa: BLE001 - keep the alert and retry on the next poll
                ctx.logger.warning("Could not deliver alert #" + str(alert["id"]) + "; will retry")
        remaining.append(alert)
    if changed:
        save_alerts(ctx, remaining)


agent.include(chat_proto, publish_manifest=True)
