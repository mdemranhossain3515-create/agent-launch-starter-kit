"""Tests for configuration loading (no real environment or files are touched)."""

from __future__ import annotations

import pytest

from src.config import SEED_PLACEHOLDER, ConfigError, load_settings

SEED = "a-long-random-test-seed-123"


def env(**overrides: str) -> dict[str, str]:
    """Build a minimal valid environment, then apply overrides."""
    values = {"AGENT_SEED": SEED}
    values.update(overrides)
    return values


def test_defaults_are_applied() -> None:
    settings = load_settings(environ=env())
    assert settings.base_port == 8000
    assert settings.memory_window == 10
    assert settings.price_api_base_url == "https://data-api.binance.vision"
    assert settings.agentverse_api_key is None


def test_missing_seed_is_rejected() -> None:
    with pytest.raises(ConfigError, match="AGENT_SEED"):
        load_settings(environ={})


def test_placeholder_and_short_seeds_are_rejected() -> None:
    with pytest.raises(ConfigError):
        load_settings(environ=env(AGENT_SEED=SEED_PLACEHOLDER))
    with pytest.raises(ConfigError, match="at least"):
        load_settings(environ=env(AGENT_SEED="short"))


def test_numbers_are_validated() -> None:
    with pytest.raises(ConfigError, match="BASE_PORT"):
        load_settings(environ=env(BASE_PORT="abc"))
    with pytest.raises(ConfigError, match="BASE_PORT"):
        load_settings(environ=env(BASE_PORT="80"))
    with pytest.raises(ConfigError, match="PRICE_POLL_SECONDS"):
        load_settings(environ=env(PRICE_POLL_SECONDS="1"))
    assert load_settings(environ=env(BASE_PORT="9000")).base_port == 9000


def test_price_api_must_use_https() -> None:
    with pytest.raises(ConfigError, match="https"):
        load_settings(environ=env(PRICE_API_BASE_URL="http://example.com"))
    settings = load_settings(environ=env(PRICE_API_BASE_URL="https://example.com/"))
    assert settings.price_api_base_url == "https://example.com"


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        load_settings(environ=env(LOG_LEVEL="LOUD"))
    assert load_settings(environ=env(LOG_LEVEL="debug")).log_level == "DEBUG"


def test_secrets_are_hidden_from_repr_and_listed_for_redaction() -> None:
    settings = load_settings(environ=env(AGENTVERSE_API_KEY="av-secret-key-value"))
    text = repr(settings)
    assert SEED not in text
    assert "av-secret-key-value" not in text
    assert set(settings.secrets()) == {SEED, "av-secret-key-value"}


def test_each_agent_gets_its_own_seed_and_port() -> None:
    settings = load_settings(environ=env())
    assert settings.seed_for("a") != settings.seed_for("b")
    assert settings.port_for(2) == settings.base_port + 2
