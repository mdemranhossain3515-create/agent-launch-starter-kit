"""Tests for the echo agent's logic."""

from __future__ import annotations

from datetime import datetime, timezone

from src.echo_core import INTRO, respond_echo

NOW = datetime(2026, 12, 11, 15, 30, 5, tzinfo=timezone.utc)


def ask(text: str, earlier=()) -> str:
    return respond_echo("agent1qtest", text, list(earlier), NOW)


def test_plain_text_is_echoed_with_memory() -> None:
    assert ask("hello world") == "You said: hello world"
    reply = ask("again", earlier=["first thing"])
    assert "Before that you told me: first thing" in reply
    assert "1 of your earlier" in reply


def test_commands_work_with_or_without_slash() -> None:
    assert ask("echo Hi There") == "You said: Hi There"
    assert ask("/reverse abc") == "cba"
    assert ask("shout hello") == "HELLO"
    assert ask("/time") == "It is 2026-12-11 15:30:05 UTC."
    assert ask("count", earlier=["a", "b"]) == "I can see 2 of your earlier message(s)."
    assert "agent1qtest" in ask("whoami")
    assert ask("about") == INTRO
    assert "Say something" in ask("echo")


def test_questions_about_the_kit_are_answered() -> None:
    assert "token launchpad" in ask("what is agent launch?")
    assert "Agentverse is" in ask("What is Agentverse")
    assert "mailbox lets" in ask("what is a mailbox?")
    assert "BaseChatAgent" in ask("how do I add an agent?")
    assert "Chat Protocol" in ask("what is the chat protocol")


def test_greetings_and_thanks() -> None:
    assert "Hi!" in ask("hello")
    assert "welcome" in ask("thanks")
