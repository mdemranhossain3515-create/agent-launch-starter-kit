"""Example agents built on ``src.base_agent.BaseChatAgent``.

To make your own agent runnable with ``scripts/run_agent.py``, add one line to
``REGISTRY`` below. Agents are imported lazily so ``--help`` works without
the heavy dependencies loaded.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.base_agent import BaseChatAgent

README_DIR = Path(__file__).resolve().parent / "readmes"

# short name -> "module:ClassName"
REGISTRY: dict[str, str] = {
    "echo": "agents.echo_agent:EchoAgent",
    "bounty": "agents.bounty_finder:BountyFinderAgent",
    "price": "agents.price_alert:PriceAlertAgent",
}


def available_agents() -> list[str]:
    """Return the short names of all registered agents."""
    return sorted(REGISTRY)


def load_agent_class(key: str) -> type[BaseChatAgent]:
    """Import and return the agent class registered under ``key``.

    Raises:
        KeyError: If ``key`` is not registered.
        ImportError: If the agent module (or one of its dependencies) is missing.
    """
    try:
        target = REGISTRY[key]
    except KeyError as exc:
        raise KeyError(
            f"Unknown agent {key!r}. Available: {', '.join(available_agents())}"
        ) from exc
    module_name, _, class_name = target.partition(":")
    module = import_module(module_name)
    return getattr(module, class_name)
