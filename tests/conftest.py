"""Make the repository root importable so tests can ``import src`` and ``import agents``.

Also ensure an event loop is available for every test so that constructing
uagents.Agent (which calls asyncio.get_event_loop()) succeeds on Python 3.10+.
asyncio.run() used by the tests closes the previous loop, so we reinstall one
before each test.
"""

from __future__ import annotations

import asyncio
import sys
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_loop() -> asyncio.AbstractEventLoop:
    """Return a usable event loop for the current thread, creating one if needed."""
    policy = asyncio.get_event_loop_policy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            loop = policy.get_event_loop()
            if not loop.is_closed():
                return loop
        except RuntimeError:
            pass
    loop = policy.new_event_loop()
    policy.set_event_loop(loop)
    return loop


@pytest.fixture(autouse=True)
def _event_loop_for_uagents():
    """Install a fresh event loop before every test.

    Required because:
    - uagents.Agent.__init__ calls get_event_loop()
    - hosted agent modules instantiate Agent at import time
    - the tests call asyncio.run(), which closes the loop afterwards
    """
    yield _ensure_loop()
