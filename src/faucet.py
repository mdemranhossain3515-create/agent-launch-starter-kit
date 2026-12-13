"""Claim testnet TFET and tBNB from the Agent Launch faucet (BSC testnet only).

Endpoint, taken from the official agent-launch-toolkit README (re-check it if a
claim fails, because the service may change):

    POST https://agent-launch.ai/api/faucet/claim
    headers: Content-Type: application/json, X-API-Key: <Agentverse API key>
    body:    {"wallet": "0x..."}

Each wallet can claim a limited number of times. Testnet tokens have no real
value. The API key is sent as a header and is never logged or returned in errors.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

FAUCET_URL = "https://agent-launch.ai/api/faucet/claim"
MAX_ERROR_TEXT = 200
_WALLET_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class FaucetError(RuntimeError):
    """A faucet request failed. The message is safe to show to the user."""


@dataclass(frozen=True)
class ClaimResult:
    """What the faucet reported after a successful claim."""

    wallet: str
    fet_amount: str
    bnb_amount: str
    fet_tx_hash: str | None
    bnb_tx_hash: str | None


def validate_wallet(address: str) -> str:
    """Return the trimmed address if it looks like an EVM address.

    This checks the format only (0x plus 40 hex characters). It does not verify
    the EIP-55 checksum.

    Raises:
        FaucetError: If the format is wrong.
    """
    cleaned = address.strip()
    if not _WALLET_RE.fullmatch(cleaned):
        raise FaucetError("The wallet must look like 0x followed by 40 hex characters.")
    return cleaned


def _clean_text(value: object, secrets: tuple[str, ...] = ()) -> str:
    """Make a server-provided message safe to show: no control chars, secrets or long text."""
    text = _CONTROL_CHARS.sub(" ", str(value)).strip()
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text[:MAX_ERROR_TEXT]


def _optional_str(value: object) -> str | None:
    """Return a short string for transaction hashes, or None."""
    return _clean_text(value) if isinstance(value, str) and value else None


def parse_claim_response(
    payload: object, secrets: tuple[str, ...] = ()
) -> ClaimResult:
    """Parse the faucet's JSON reply.

    Raises:
        FaucetError: If the reply is malformed or reports a failure.
    """
    if not isinstance(payload, Mapping):
        raise FaucetError("The faucet returned an unexpected response.")
    if payload.get("success") is not True:
        reason = payload.get("error") or payload.get("message") or "no reason given"
        raise FaucetError(f"The faucet did not approve the claim: {_clean_text(reason, secrets)}")
    return ClaimResult(
        wallet=_clean_text(payload.get("wallet", "")),
        fet_amount=_clean_text(payload.get("fetAmount", "?")),
        bnb_amount=_clean_text(payload.get("bnbAmount", "?")),
        fet_tx_hash=_optional_str(payload.get("fetTxHash")),
        bnb_tx_hash=_optional_str(payload.get("bnbTxHash")),
    )


async def claim(wallet: str, api_key: str, client: httpx.AsyncClient) -> ClaimResult:
    """Ask the faucet for testnet tokens.

    Raises:
        FaucetError: On a bad wallet, network trouble, rate limits or a refusal.
    """
    address = validate_wallet(wallet)
    if not api_key:
        raise FaucetError("AGENTVERSE_API_KEY is not set in your .env file.")
    headers = {"Content-Type": "application/json", "X-API-Key": api_key}
    try:
        response = await client.post(FAUCET_URL, json={"wallet": address}, headers=headers)
    except httpx.TimeoutException as exc:
        raise FaucetError("The faucet did not answer in time. Please try again.") from exc
    except httpx.HTTPError as exc:
        raise FaucetError("I couldn't reach the faucet (network problem).") from exc

    status = response.status_code
    if status in (401, 403):
        raise FaucetError(
            "The faucet rejected the API key. Check that AGENTVERSE_API_KEY is correct."
        )
    if status == 429:
        raise FaucetError(
            "Too many requests, or this wallet has used all its claims. Try again later."
        )
    if status >= 500:
        raise FaucetError("The faucet is having trouble right now. Please try again later.")

    try:
        payload: Any = response.json()
    except ValueError as exc:
        raise FaucetError("The faucet returned an unreadable response.") from exc
    if status != 200 and not isinstance(payload, Mapping):
        raise FaucetError(f"Unexpected response from the faucet (HTTP {status}).")
    return parse_claim_response(payload, secrets=(api_key,))
