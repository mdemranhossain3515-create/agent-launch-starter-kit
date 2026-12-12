#!/usr/bin/env python3
"""Claim testnet TFET + tBNB for a wallet from the Agent Launch faucet.

Usage:
    python scripts/claim_testnet.py 0xYourWalletAddress

This is for BSC TESTNET only (chain id 97). The tokens have no real value.
Needs AGENTVERSE_API_KEY (and AGENT_SEED) in your .env file.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


async def run(wallet: str) -> int:
    """Claim from the faucet and print a short report."""
    import httpx

    from src.config import ConfigError, load_settings
    from src.faucet import FaucetError, claim
    from src.logging_setup import configure_logging

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level, settings.secrets())

    if not settings.agentverse_api_key:
        print("AGENTVERSE_API_KEY is not set in your .env file.", file=sys.stderr)
        return 2

    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            result = await claim(wallet, settings.agentverse_api_key, client)
    except FaucetError as exc:
        print(f"Claim failed: {exc}", file=sys.stderr)
        return 1

    print(f"Claimed for {result.wallet}: {result.fet_amount} TFET and {result.bnb_amount} tBNB")
    if result.fet_tx_hash:
        print(f"  TFET transaction: {result.fet_tx_hash}")
    if result.bnb_tx_hash:
        print(f"  tBNB transaction: {result.bnb_tx_hash}")
    print("These are BSC testnet tokens (chain id 97) and have no real value.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run the claim."""
    parser = argparse.ArgumentParser(description="Claim testnet tokens from the Agent Launch faucet.")
    parser.add_argument("wallet", help="your wallet address (0x...)")
    args = parser.parse_args(argv)
    return asyncio.run(run(args.wallet))


if __name__ == "__main__":
    sys.exit(main())
