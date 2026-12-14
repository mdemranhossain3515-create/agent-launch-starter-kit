"""Text helpers shared by all example agents.

Pure Python: no network, no uAgents. The single-file hosted agents in ``hosted/``
are generated from this module, so keep it free of third-party imports.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal


class UserError(Exception):
    """A problem with the user's input or an outside service. The message is safe to show."""


def shorten(text: str, width: int = 80) -> str:
    """Trim text to ``width`` characters, ending with ``...`` when it was cut."""
    return text if len(text) <= width else text[: width - 3] + "..."


_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"))
_MENTION = re.compile(r"(?<!\S)@[\w.\-]+")
MAX_PARTS = 5


def strip_mentions(text: str) -> str:
    """Remove ``@agent1q...`` and ``@handle`` mentions that chat apps such as ASI:One add to messages."""
    return " ".join(_MENTION.sub(" ", text).split())


def split_commands(text: str, limit: int = MAX_PARTS) -> list[str]:
    """Split one message into several requests on new lines, ``|`` or ``;`` (at most ``limit``)."""
    parts = [part.strip() for part in re.split(r"[\n|;]+", text)]
    return [part for part in parts if part][:limit]


def clean_message(text: str) -> str:
    """Lower-case a message, drop mentions, invisible characters and a leading slash, collapse spaces."""
    text = strip_mentions(text.translate(_ZERO_WIDTH)).strip().lower().lstrip("/").strip()
    return " ".join(text.split())


# ----- friendly small talk ------------------------------------------------------------

_GREETINGS = frozenset(
    {
        "hi", "hii", "hiii", "hello", "hey", "hola", "yo", "hi there", "hello there", "hey there",
        "salam", "assalamu alaikum", "assalamualaikum", "as-salamu alaikum", "good morning",
        "good afternoon", "good evening", "namaste", "\u09b9\u09be\u0987", "\u09b9\u09cd\u09af\u09be\u09b2\u09cb",
        "\u09b8\u09be\u09b2\u09be\u09ae", "\u0986\u09b8\u09b8\u09be\u09b2\u09be\u09ae\u09c1 \u0986\u09b2\u09be\u0987\u0995\u09c1\u09ae",
    }
)
_THANKS = frozenset(
    {
        "thanks", "thank you", "thx", "ty", "thanks a lot", "thank you so much", "great", "nice", "cool",
        "awesome", "perfect", "ok", "okay", "got it", "\u09a7\u09a8\u09cd\u09af\u09ac\u09be\u09a6",
    }
)
_GOODBYES = frozenset({"bye", "goodbye", "see you", "cya", "good night", "bye bye"})
_GREETING_WORDS = frozenset({"hi", "hii", "hello", "hey", "hola", "yo", "salam"})
_GREETING_FILLER = frozenset(
    {"there", "agent", "bot", "echo", "friend", "everyone", "all", "team", "buddy", "sir", "bounty",
     "finder", "price", "alert"}
)
_ABOUT = re.compile(
    r"^(?:who|what) (?:are|is) (?:you|this)(?: bot| agent)?$"
    r"|^what can you do(?: for me)?$|^what do you do$|^how do (?:you|i) (?:work|use you|use this)$"
    r"|^what are your (?:commands|features)$|^(?:can you )?help me$|^can you help$"
    r"|^what can you (?:help me with|help with)$|^how can you help(?: me)?$|^what can i (?:ask|say)(?: you)?$"
    r"|^what do you offer$|^tell me about yourself$"
)


def smalltalk(text: str, name: str, intro: str) -> str | None:
    """Answer greetings, thanks and "what can you do" questions, or return None."""
    cleaned = clean_message(text).strip(" !?.,")
    if not cleaned:
        return None
    words = cleaned.split()
    greeting_with_name = (
        len(words) > 1 and words[0] in _GREETING_WORDS and all(w in _GREETING_FILLER for w in words[1:])
    )
    if cleaned in _GREETINGS or greeting_with_name:
        return f"Hi! I'm {name}. {intro}\nType 'help' for everything I can do."
    if cleaned in _THANKS:
        return "You're welcome! Ask me anything else, or type 'help' to see what I can do."
    if cleaned in _GOODBYES:
        return "Bye! Come back any time."
    if _ABOUT.match(cleaned):
        return f"I'm {name}. {intro}\nType 'help' for everything I can do."
    return None


# ----- number formatting --------------------------------------------------------------


def format_number(value: Decimal) -> str:
    """Readable number: thousands separators for big values, more decimals for small ones."""
    if value == 0:
        return "0"
    absolute = abs(value)
    if absolute >= 1000:
        places = 2
    elif absolute >= 1:
        places = 4
    elif absolute >= Decimal("0.01"):
        places = 6
    else:
        places = 8
    quantized = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = f"{quantized:,f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def format_percent(value: Decimal) -> str:
    """Signed percentage with an arrow, for example ``▲ +1.23%``."""
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized > 0:
        return f"\u25b2 +{quantized}%"
    if quantized < 0:
        return f"\u25bc {quantized}%"
    return "\u25ac 0.00%"


def format_compact(value: Decimal) -> str:
    """Short form for big numbers: 12.3K, 4.5M, 1.2B."""
    absolute = abs(value)
    for limit, suffix in ((Decimal("1e9"), "B"), (Decimal("1e6"), "M"), (Decimal("1e3"), "K")):
        if absolute >= limit:
            return f"{(value / limit).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}{suffix}"
    return format_number(value)
