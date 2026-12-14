"""Pure logic for the Echo agent: a friendly demo that also explains the starter kit.

No network and no uAgents here. The single-file hosted agent in ``hosted/echo_agent.py``
is generated from this module.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime

from src.textkit import clean_message, shorten, smalltalk

INTRO = (
    "I'm the starter-kit demo agent: I echo your words, remember our chat, and answer questions "
    "about the kit and Agent Launch."
)
USAGE = (
    "Try:\n"
    "- echo hello  |  reverse hello  |  shout hello\n"
    "- time  |  count  |  whoami\n"
    "- what is Agent Launch? | what is Agentverse? | how do I add an agent?\n"
    "- history  |  forget\n"
    "Any other text is simply echoed back."
)

_FAQ = (
    (re.compile(r"\bagent launch\b"),
     "Agent Launch is Fetch.ai's AI-agent token launchpad on BNB Chain. Each token represents a real "
     "Agentverse agent, so a working, well-described agent is the first step."),
    (re.compile(r"\bagentverse\b"),
     "Agentverse is Fetch.ai's platform where agents are hosted, or connected through a mailbox, and can "
     "be chatted with, for example from ASI:One."),
    (re.compile(r"\bchat protocol\b"),
     "The Chat Protocol is the standard message format that lets Agentverse and ASI:One talk to an agent. "
     "This kit's agents speak it out of the box."),
    (re.compile(r"\bmailbox\b"),
     "A mailbox lets an agent running on your own computer receive messages through Agentverse, without "
     "a public address. You connect it once from the Inspector link."),
    (re.compile(r"\b(?:uagents?|u-agents?)\b"),
     "uAgents is Fetch.ai's Python framework for building agents that exchange typed messages and speak "
     "the Chat Protocol."),
    (re.compile(r"\bmemory\b|\bremember\b"),
     "I store your recent messages (in SQLite when running locally, in Agent Storage when hosted). "
     "Type 'history' to see them and 'forget' to delete them."),
    (re.compile(r"\bhow\b.*\b(?:add|make|create|build)\b.*\bagent\b"),
     "In this kit: create a class that extends BaseChatAgent, implement respond(), and register it in "
     "agents/__init__.py. The README has a complete example."),
)


def respond_echo(sender: str, text: str, earlier: Sequence[str], now: datetime) -> str:
    """Answer one message.

    Args:
        sender: The user's address.
        text: The message.
        earlier: This user's earlier messages (oldest first, not including ``text``).
        now: Current time (UTC), passed in so it can be tested.
    """
    raw = text.strip().lstrip("/").strip()
    word, _, remainder = raw.partition(" ")
    command = word.lower()
    remainder = remainder.strip()

    if command == "echo":
        return "You said: " + remainder if remainder else "Say something after echo, for example: echo hello"
    if command == "reverse":
        return remainder[::-1] if remainder else "Say something after reverse, for example: reverse hello"
    if command in ("shout", "upper"):
        return remainder.upper() if remainder else "Say something after shout, for example: shout hello"
    if command == "time":
        return "It is " + now.strftime("%Y-%m-%d %H:%M:%S") + " UTC."
    if command == "count":
        return f"I can see {len(earlier)} of your earlier message(s)."
    if command == "whoami":
        return f"Your address is {sender}."
    if command == "about":
        return INTRO

    cleaned = clean_message(text)
    reply = smalltalk(cleaned, "the Echo agent", INTRO)
    if reply:
        return reply
    if cleaned.startswith(("what", "how", "who", "explain", "tell me")):
        for pattern, answer in _FAQ:
            if pattern.search(cleaned):
                return answer

    reply = "You said: " + text.strip()
    if earlier:
        reply += "\nBefore that you told me: " + shorten(earlier[-1], 120)
        reply += f"\n(I can see {len(earlier)} of your earlier message(s). Type 'help' for more things to try.)"
    return reply
