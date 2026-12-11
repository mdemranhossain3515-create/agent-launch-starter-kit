"""Bounty Finder Agent - Agentverse hosted agent (single file).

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

SUMMARY = "I find open GitHub issues labelled 'bounty' or 'help wanted' that match your keywords."
USAGE = 'Try: python react   or   find bounties for rust solana'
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


# ----- GitHub bounty search -----------------------------------------------------

GITHUB_URL = "https://api.github.com/search/issues"
LABELS = ("bounty", "help wanted")
LIMIT = 5
MAX_KEYWORDS = 5
MAX_KEYWORD_LENGTH = 30
MAX_TITLE_LENGTH = 100
CACHE_TTL_SECONDS = 120
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "agent-launch-starter-kit",
}
STOPWORDS = frozenset(
    {
        "a", "an", "and", "or", "not", "the", "for", "in", "on", "with", "me", "my",
        "please", "find", "search", "show", "get", "some", "open", "issue", "issues",
        "bounty", "bounties", "help", "wanted",
    }
)
# Colons and quotes are dropped so users cannot inject GitHub search qualifiers.
BAD_CHARS = re.compile(r"[^A-Za-z0-9+#._-]")


def parse_query(text: str) -> list:
    """Turn free text such as 'find bounties for python react' into keywords."""
    keywords = []
    for raw in re.split(r"[\s,;]+", text):
        token = BAD_CHARS.sub("", raw).lstrip("-._").lower()[:MAX_KEYWORD_LENGTH]
        if not token or token in STOPWORDS or token in keywords:
            continue
        keywords.append(token)
    if not keywords:
        raise UserError("Please send a few keywords, for example: python react")
    return keywords[:MAX_KEYWORDS]


def build_search_query(keywords: list) -> str:
    """Build the GitHub search string for open, unassigned labelled issues."""
    labels = ",".join('"' + label + '"' for label in LABELS)
    return " ".join(["is:issue", "is:open", "no:assignee", "label:" + labels] + list(keywords))


def repo_name(item: dict) -> str:
    """Extract owner/repo from an issue item."""
    repo_url = item.get("repository_url")
    if isinstance(repo_url, str) and "/repos/" in repo_url:
        return repo_url.split("/repos/", 1)[1]
    html_url = item.get("html_url")
    if isinstance(html_url, str):
        parts = html_url.split("/")
        if len(parts) >= 5:
            return parts[3] + "/" + parts[4]
    return "unknown/unknown"


def parse_item(item: object):
    """Convert one raw search item to a dict, or None if it is unusable."""
    if not isinstance(item, dict):
        return None
    title = item.get("title")
    url = item.get("html_url")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(url, str) or not url.startswith("https://github.com/"):
        return None
    title = " ".join(title.split())
    if len(title) > MAX_TITLE_LENGTH:
        title = title[: MAX_TITLE_LENGTH - 3] + "..."
    labels = []
    raw_labels = item.get("labels")
    if isinstance(raw_labels, list):
        for label in raw_labels:
            if isinstance(label, dict) and isinstance(label.get("name"), str):
                labels.append(label["name"])
    comments = item.get("comments")
    updated = item.get("updated_at")
    return {
        "title": title,
        "url": url,
        "repo": repo_name(item),
        "labels": labels,
        "comments": comments if isinstance(comments, int) and not isinstance(comments, bool) else 0,
        "updated": updated[:10] if isinstance(updated, str) else "unknown",
    }


def parse_search_response(payload: object, limit: int = LIMIT):
    """Return (total_count, issues) from a GitHub search response."""
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise UserError("GitHub returned an unexpected response.")
    issues = []
    for item in payload["items"]:
        issue = parse_item(item)
        if issue is not None:
            issues.append(issue)
        if len(issues) >= limit:
            break
    total = payload.get("total_count")
    if not isinstance(total, int) or isinstance(total, bool):
        total = len(issues)
    return max(total, len(issues)), issues


def format_issues(keywords: list, total: int, issues: list) -> str:
    """Render a search result as a chat-friendly text block."""
    query = " ".join(keywords)
    if not issues:
        return (
            'No open, unassigned issues labelled "bounty" or "help wanted" matched "'
            + query + '". Try fewer or broader keywords.'
        )
    lines = ['Found ' + str(total) + ' open issue(s) for "' + query + '". Showing ' + str(len(issues)) + ":", ""]
    for index, issue in enumerate(issues, 1):
        labels = ", ".join(issue["labels"]) if issue["labels"] else "no labels"
        lines.append(str(index) + ". " + issue["repo"] + ": " + issue["title"])
        lines.append("   " + labels + " | " + str(issue["comments"]) + " comment(s) | updated " + issue["updated"])
        lines.append("   " + issue["url"])
        lines.append("")
    return "\n".join(lines).rstrip()


def wait_seconds(retry_after, reset, current: float):
    """Work out how long to wait from GitHub's rate-limit headers."""
    if retry_after and str(retry_after).strip().isdigit():
        return int(str(retry_after).strip())
    if reset and str(reset).strip().isdigit():
        return max(0, int(str(reset).strip()) - int(current))
    return None


def check_response(response, current=None) -> None:
    """Raise a UserError for any non-200 response."""
    status = response.status_code
    if status == 200:
        return
    if status in (403, 429):
        remaining = response.headers.get("x-ratelimit-remaining")
        retry_after = response.headers.get("retry-after")
        if status == 429 or remaining == "0" or retry_after:
            wait = wait_seconds(retry_after, response.headers.get("x-ratelimit-reset"), time.time() if current is None else current)
            if wait is None:
                raise UserError("GitHub's rate limit was reached. Please try again in a minute.")
            raise UserError("GitHub's rate limit was reached. Please try again in about " + str(max(wait, 1)) + " seconds.")
        raise UserError("GitHub refused the request (HTTP 403).")
    if status == 422:
        raise UserError("GitHub could not process that search. Try simpler keywords.")
    if status >= 500:
        raise UserError("GitHub is having trouble right now. Please try again later.")
    raise UserError("Unexpected response from GitHub (HTTP " + str(status) + ").")


def search_issues(keywords: list):
    """Search GitHub; returns (total, issues)."""
    params = {"q": build_search_query(keywords), "sort": "updated", "order": "desc", "per_page": str(LIMIT)}
    try:
        response = requests.get(GITHUB_URL, params=params, headers=HEADERS, timeout=HTTP_TIMEOUT)
    except requests.Timeout:
        raise UserError("GitHub did not answer in time. Please try again in a moment.")
    except requests.RequestException:
        raise UserError("I couldn't reach GitHub (network problem). Please try again later.")
    check_response(response)
    try:
        payload = response.json()
    except ValueError:
        raise UserError("GitHub returned an unreadable response.")
    return parse_search_response(payload)


def respond(ctx: Context, sender: str, text: str, history: list) -> str:
    """Search GitHub for the keywords in the message (results cached for two minutes)."""
    keywords = parse_query(text)
    key = "cache:" + " ".join(keywords)
    try:
        cached = ctx.storage.get(key)
    except Exception:  # noqa: BLE001
        cached = None
    if isinstance(cached, dict) and time.time() - float(cached.get("t", 0)) < CACHE_TTL_SECONDS:
        return str(cached.get("reply", ""))
    total, issues = search_issues(keywords)
    reply = format_issues(keywords, total, issues)
    try:
        ctx.storage.set(key, {"t": time.time(), "reply": reply})
    except Exception:  # noqa: BLE001
        ctx.logger.warning("Could not cache the result")
    return reply


agent.include(chat_proto, publish_manifest=True)
