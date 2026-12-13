"""Tests for the shared text helpers."""

from __future__ import annotations

from decimal import Decimal

from src.textkit import (
    clean_message,
    split_commands,
    strip_mentions,
    format_compact,
    format_number,
    format_percent,
    shorten,
    smalltalk,
)

INTRO = "I do things."


def test_clean_message_normalizes() -> None:
    assert clean_message("  /Price   BNB \u200b ") == "price bnb"
    assert clean_message("//help") == "help"
    assert clean_message("") == ""


def test_shorten() -> None:
    assert shorten("short", 10) == "short"
    assert shorten("x" * 20, 10) == "x" * 7 + "..."


def test_smalltalk_recognizes_greetings_thanks_and_about() -> None:
    assert "Hi! I'm Bot." in smalltalk("Hello!", "Bot", INTRO)
    assert "Hi!" in smalltalk("assalamu alaikum", "Bot", INTRO)
    assert "You're welcome" in smalltalk("thanks!!", "Bot", INTRO)
    assert "Bye" in smalltalk("bye", "Bot", INTRO)
    assert INTRO in smalltalk("what can you do?", "Bot", INTRO)
    assert INTRO in smalltalk("who are you", "Bot", INTRO)


def test_smalltalk_ignores_real_questions() -> None:
    assert smalltalk("price of bnb", "Bot", INTRO) is None
    assert smalltalk("hello bnb", "Bot", INTRO) is None
    assert smalltalk("", "Bot", INTRO) is None


def test_format_number_picks_sensible_decimals() -> None:
    assert format_number(Decimal("612.34000000")) == "612.34"
    assert format_number(Decimal("97000")) == "97,000"
    assert format_number(Decimal("1224.6812")) == "1,224.68"
    assert format_number(Decimal("0.231")) == "0.231"
    assert format_number(Decimal("0.00001234567")) == "0.00001235"
    assert format_number(Decimal("0")) == "0"
    assert format_number(Decimal("700.00000000")) == "700"


def test_format_percent_and_compact() -> None:
    assert format_percent(Decimal("1.234")) == "\u25b2 +1.23%"
    assert format_percent(Decimal("-0.5")) == "\u25bc -0.50%"
    assert format_percent(Decimal("0.001")) == "\u25ac 0.00%"
    assert format_compact(Decimal("12345678.9")) == "12.3M"
    assert format_compact(Decimal("1500")) == "1.5K"
    assert format_compact(Decimal("999")) == "999"


def test_strip_mentions_and_clean_message() -> None:
    assert strip_mentions("@agent1qabc123 Hi echo") == "Hi echo"
    assert strip_mentions("hello @bob and @price-alert-agent.x there") == "hello and there"
    assert strip_mentions("mail me at a@b.com") == "mail me at a@b.com"
    assert clean_message("@agent1qabc /Price BNB") == "price bnb"


def test_split_commands() -> None:
    assert split_commands("a | b;c\nd") == ["a", "b", "c", "d"]
    assert split_commands("single") == ["single"]
    assert split_commands(" | ; ") == []
    assert len(split_commands("1|2|3|4|5|6|7")) == 5


def test_smalltalk_more_phrases() -> None:
    assert "Hi!" in smalltalk("hi echo", "Bot", INTRO)
    assert "Hi!" in smalltalk("Hello there", "Bot", INTRO)
    assert smalltalk("hello bnb", "Bot", INTRO) is None
    assert INTRO in smalltalk("What can you help me with?", "Bot", INTRO)
    assert INTRO in smalltalk("what can I ask?", "Bot", INTRO)
