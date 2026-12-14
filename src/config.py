"""Configuration loading for the starter kit.

Values come from real environment variables first, then from a local ``.env``
file. Secrets are never printed: the ``Settings`` repr hides them.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_DB_PATH = "data/agents.db"
DEFAULT_PRICE_API_BASE_URL = "https://data-api.binance.vision"
SEED_PLACEHOLDER = "change-me-to-a-long-random-phrase"
MIN_SEED_LENGTH = 12
_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class ConfigError(ValueError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings shared by all agents."""

    agent_seed: str = field(repr=False)
    agentverse_api_key: str | None = field(default=None, repr=False)
    base_port: int = 8000
    log_level: str = "INFO"
    db_path: Path = Path(DEFAULT_DB_PATH)
    memory_window: int = 10
    http_timeout_seconds: float = 10.0
    price_api_base_url: str = DEFAULT_PRICE_API_BASE_URL
    price_poll_seconds: int = 60

    def seed_for(self, agent_name: str) -> str:
        """Derive a distinct, deterministic seed per agent from the master seed."""
        return f"{self.agent_seed}:{agent_name}"

    def port_for(self, offset: int) -> int:
        """Return the local port for an agent with the given port offset."""
        return self.base_port + offset

    def secrets(self) -> tuple[str, ...]:
        """Return values that must never appear in logs."""
        values = [self.agent_seed]
        if self.agentverse_api_key:
            values.append(self.agentverse_api_key)
        return tuple(values)


def _read_int(
    environ: Mapping[str, str],
    key: str,
    default: int,
    minimum: int,
    maximum: int | None = None,
) -> int:
    """Read an integer setting, enforcing bounds."""
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be an integer, got {raw!r}.") from exc
    if value < minimum or (maximum is not None and value > maximum):
        upper = f" and <= {maximum}" if maximum is not None else ""
        raise ConfigError(f"{key} must be >= {minimum}{upper}, got {value}.")
    return value


def _read_float(
    environ: Mapping[str, str], key: str, default: float, minimum: float
) -> float:
    """Read a float setting, enforcing a lower bound."""
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be a number, got {raw!r}.") from exc
    if value < minimum:
        raise ConfigError(f"{key} must be >= {minimum}, got {value}.")
    return value


def load_settings(
    environ: Mapping[str, str] | None = None,
    env_file: Path | str | None = DEFAULT_ENV_FILE,
) -> Settings:
    """Load and validate settings.

    Args:
        environ: Mapping to read from. Defaults to ``os.environ`` after loading
            ``env_file``. Pass a dict in tests to avoid touching the real env.
        env_file: Path of the ``.env`` file to load (ignored if ``environ`` is
            given or the file does not exist).

    Raises:
        ConfigError: If a required value is missing or any value is invalid.
    """
    if environ is None:
        if env_file is not None:
            load_dotenv(dotenv_path=env_file, override=False)
        environ = os.environ

    seed = environ.get("AGENT_SEED", "").strip()
    if not seed or seed == SEED_PLACEHOLDER:
        raise ConfigError(
            "AGENT_SEED is not set. Copy .env.example to .env and set AGENT_SEED "
            "to a long random phrase."
        )
    if len(seed) < MIN_SEED_LENGTH:
        raise ConfigError(f"AGENT_SEED must be at least {MIN_SEED_LENGTH} characters.")

    level = environ.get("LOG_LEVEL", "").strip().upper() or "INFO"
    if level not in _LOG_LEVELS:
        raise ConfigError(f"LOG_LEVEL must be one of {sorted(_LOG_LEVELS)}, got {level!r}.")

    base_url = (
        environ.get("PRICE_API_BASE_URL", "").strip().rstrip("/")
        or DEFAULT_PRICE_API_BASE_URL
    )
    if not base_url.startswith("https://"):
        raise ConfigError("PRICE_API_BASE_URL must start with https://")

    return Settings(
        agent_seed=seed,
        agentverse_api_key=environ.get("AGENTVERSE_API_KEY", "").strip() or None,
        base_port=_read_int(environ, "BASE_PORT", 8000, minimum=1024, maximum=65000),
        log_level=level,
        db_path=Path(environ.get("DB_PATH", "").strip() or DEFAULT_DB_PATH),
        memory_window=_read_int(environ, "MEMORY_WINDOW", 10, minimum=1, maximum=100),
        http_timeout_seconds=_read_float(environ, "HTTP_TIMEOUT_SECONDS", 10.0, minimum=1.0),
        price_api_base_url=base_url,
        price_poll_seconds=_read_int(environ, "PRICE_POLL_SECONDS", 60, minimum=10),
    )
