"""Logging helpers with defensive secret redaction."""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterable

APP_LOGGER_NAME = "agent_kit"
_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
_installed_handler: logging.Handler | None = None


class RedactingFilter(logging.Filter):
    """Replace known secret values with ``***`` before a record is emitted."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s)

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact secrets in the rendered message; never drops a record."""
        if not self._secrets:
            return True
        message = record.getMessage()
        redacted = message
        for secret in self._secrets:
            redacted = redacted.replace(secret, "***")
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(level: str = "INFO", secrets: Iterable[str] = ()) -> logging.Logger:
    """Configure the kit's logger. Safe to call more than once."""
    global _installed_handler

    logger = logging.getLogger(APP_LOGGER_NAME)
    logger.setLevel(level.upper())
    logger.propagate = False

    if _installed_handler is not None:
        logger.removeHandler(_installed_handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler.addFilter(RedactingFilter(secrets))
    logger.addHandler(handler)
    _installed_handler = handler
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger of the kit's logger."""
    return logging.getLogger(f"{APP_LOGGER_NAME}.{name}")
