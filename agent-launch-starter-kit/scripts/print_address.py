#!/usr/bin/env python3
"""Print the address of each example agent without starting anything.

Addresses are derived from AGENT_SEED, so they stay the same on every run and
on every machine that uses the same seed. The seed itself is never printed.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    """Print ``name -> address`` for every registered agent."""
    from uagents_core.identity import Identity

    from agents import available_agents, load_agent_class
    from src.config import ConfigError, load_settings

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    for key in available_agents():
        agent_class = load_agent_class(key)
        identity = Identity.from_seed(settings.seed_for(agent_class.name), 0)
        print(f"{key:<8} {agent_class.name:<15} {identity.address}")
    print("\nCompare with the address in the agent's startup log to be sure they match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
