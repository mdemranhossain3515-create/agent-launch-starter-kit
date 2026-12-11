"""Tests for the testnet faucet client (network is mocked)."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from src.faucet import (
    FAUCET_URL,
    FaucetError,
    claim,
    parse_claim_response,
    validate_wallet,
)

WALLET = "0x" + "ab12" * 10
API_KEY = "av-test-key-value-123"
SUCCESS = {
    "success": True,
    "wallet": WALLET,
    "fetAmount": 200,
    "bnbAmount": 0.005,
    "fetTxHash": "0xfeed",
    "bnbTxHash": "0xbeef",
}


def run(coro):
    """Run a coroutine to completion."""
    return asyncio.run(coro)


def make_client(handler) -> httpx.AsyncClient:
    """Create an async client whose requests are answered by ``handler``."""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def claim_with(handler, wallet: str = WALLET, api_key: str = API_KEY):
    """Run ``claim`` against a mock server."""

    async def scenario():
        async with make_client(handler) as client:
            return await claim(wallet, api_key, client)

    return run(scenario())


def test_validate_wallet_accepts_only_evm_addresses() -> None:
    assert validate_wallet(f"  {WALLET}  ") == WALLET
    for bad in ("", "0x123", "ab" * 21, "0x" + "g" * 40, "0x" + "a" * 41):
        with pytest.raises(FaucetError):
            validate_wallet(bad)


def test_parse_success_response() -> None:
    result = parse_claim_response(SUCCESS)
    assert result.fet_amount == "200"
    assert result.bnb_amount == "0.005"
    assert result.fet_tx_hash == "0xfeed"


def test_parse_failure_and_garbage() -> None:
    with pytest.raises(FaucetError, match="limit reached"):
        parse_claim_response({"success": False, "error": "limit reached"})
    for payload in (None, [], "text"):
        with pytest.raises(FaucetError):
            parse_claim_response(payload)


def test_error_text_hides_the_api_key_and_control_characters() -> None:
    payload = {"success": False, "error": f"bad key {API_KEY}\nnext line"}
    with pytest.raises(FaucetError) as info:
        parse_claim_response(payload, secrets=(API_KEY,))
    assert API_KEY not in str(info.value)
    assert "\n" not in str(info.value)


def test_claim_sends_key_header_and_wallet_body() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers["x-api-key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=SUCCESS)

    result = claim_with(handler)
    assert result.wallet == WALLET
    assert seen["key"] == API_KEY
    assert seen["body"] == {"wallet": WALLET}
    assert FAUCET_URL.startswith("https://")


def test_claim_maps_http_errors() -> None:
    cases = {401: "rejected the API key", 403: "rejected the API key", 429: "Too many", 503: "trouble"}
    for status, expected in cases.items():

        def handler(request: httpx.Request, status: int = status) -> httpx.Response:
            return httpx.Response(status, json={"error": "x"})

        with pytest.raises(FaucetError, match=expected):
            claim_with(handler)


def test_claim_maps_network_failures_and_bad_bodies() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    def html_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>no</html>")

    with pytest.raises(FaucetError, match="in time"):
        claim_with(timeout_handler)
    with pytest.raises(FaucetError, match="network"):
        claim_with(connect_handler)
    with pytest.raises(FaucetError, match="unreadable"):
        claim_with(html_handler)


def test_claim_requires_wallet_and_key_before_any_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request should be sent")

    with pytest.raises(FaucetError):
        claim_with(handler, wallet="nope")
    with pytest.raises(FaucetError, match="AGENTVERSE_API_KEY"):
        claim_with(handler, api_key="")
