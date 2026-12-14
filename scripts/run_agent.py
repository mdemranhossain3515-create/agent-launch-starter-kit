#!/usr/bin/env python3
"""Run one of the example agents.

Usage:
    python scripts/run_agent.py echo
    python scripts/run_agent.py bounty
    python scripts/run_agent.py price
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIN_PYTHON = (3, 10)
MAX_PYTHON_EXCLUSIVE = (3, 14)


def check_python_version() -> None:
    """Exit with a clear message on unsupported Python versions."""
    current = sys.version_info[:2]
    if not (MIN_PYTHON <= current < MAX_PYTHON_EXCLUSIVE):
        sys.exit(
            f"Python {current[0]}.{current[1]} is not supported. "
            "Use Python 3.10 to 3.13 (uagents does not support 3.14 yet)."
        )


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, load settings and run the chosen agent."""
    check_python_version()

    from agents import available_agents, load_agent_class
    from src.config import ConfigError, load_settings
    from src.db import StorageError
    from src.logging_setup import configure_logging

    parser = argparse.ArgumentParser(description="Run an Agent Launch Starter Kit agent.")
    parser.add_argument("agent", choices=available_agents(), help="which agent to run")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    logger = configure_logging(settings.log_level, settings.secrets())

    try:
        agent_class = load_agent_class(args.agent)
        agent = agent_class(settings)
    except ImportError as exc:
        print(
            f"Missing dependency ({exc}). Run: pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 3
    except StorageError as exc:
        print(f"Storage error: {exc}", file=sys.stderr)
        return 4

    logger.info("Agent address: %s", agent.address)
    logger.info(
        "First run: open the Inspector link printed below, then click "
        "Connect -> Mailbox to link this agent to Agentverse."
    )
    try:
        agent.run()
    except KeyboardInterrupt:
        logger.info("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
