# Uncertain / please verify

I could not run the real `uagents` or `httpx` libraries (no network in my sandbox). The 64 tests
pass against small stand-ins I wrote, so the kit's own logic is checked, but the following depend on
the real libraries or services and need your confirmation.

## uagents API assumptions

1. `Agent(name=, seed=, port=, mailbox=True, readme_path=, publish_agent_details=True)`:
   the last two parameters come from the Fetch mailbox docs but I have not run them.
   If `Agent(...)` rejects them, delete the `agent_options` block in `src/base_agent.py`.
2. `agent.include(protocol, publish_manifest=True)`, `Protocol(spec=chat_protocol_spec)`,
   `ChatMessage`, `ChatAcknowledgement`, `TextContent`, `StartSessionContent` imports from
   `uagents_core.contrib.protocols.chat`: confirmed in Fetch docs, not run.
3. `TextContent(type="text", text=...)` and `ChatAcknowledgement(timestamp=, acknowledged_msg_id=)`:
   taken from the docs examples.
4. `ctx.send(...)` return value and delivery are not checked. Proactive alert messages from the
   price agent may not reach an ASI:One chat session that has ended. Test it.
5. `@agent.on_interval(period=float)` and `@agent.on_event("startup")`: standard, not run.
6. `Identity.from_seed(seed, 0).address` (scripts/print_address.py) should equal the agent address.
   Compare with the startup log. If they differ, replace that script with one that builds
   `Agent(name=, seed=)` and prints `agent.address`.
7. Whether `Agent(...)` needs network at construction time (it should not). `tests/test_base_agent.py`
   builds an agent offline; if it fails, tell me.
8. `uagents>=0.25.5,<1.0`: the newest release I saw on PyPI was 0.26.1 (Python 3.10-3.13).
   The kit was written against the documented API, not tested on 0.26.1.

## External services

9. GitHub search syntax: `label:"bounty","help wanted"` (comma = OR) and `no:assignee`. Check that
   results look right. Unauthenticated search is limited to a few requests per minute.
10. Binance market-data endpoint `https://data-api.binance.vision/api/v3/ticker/price` and the
    `FETUSDT` pair: documented as public market-data-only, but check from your network. If it is
    blocked, set `PRICE_API_BASE_URL=https://api.binance.com`.
11. Docker: `python:3.12-slim` may lack build tools if a dependency has no wheel. If `pip install`
    fails in the image, switch the base image to `python:3.12`. The Inspector link needs the published
    ports (8001-8003) reachable from your browser.

## Things I deliberately left out

12. `AGENTVERSE_API_KEY` is loaded but not used by the mailbox flow. `register_chat_agent` exists in
    `uagents_core.utils.registration` (signature seen in PyPI docs) but I could not verify how it
    behaves for mailbox agents, so it is only on the roadmap.
13. The only Agent Launch endpoint used is the testnet faucet, `POST https://agent-launch.ai/api/faucet/claim`
    with header `X-API-Key` and body `{"wallet": "0x..."}`. It comes from the official toolkit README
    (a stored copy from September 2026). If a claim fails, re-read that README: the endpoint, the
    response fields or the claim limits may have changed.
14. Tokenization is documented as a separate step with the official CLI `@fetchai/agent-launch-cli`
    (`agentlaunch optimize`, `agentlaunch tokenize --agent ... --name ... --symbol ...`, taken from the
    README). I do not know how that CLI selects testnet; `docs/AGENT_LAUNCH_PATH.md` tells readers to check
    `--help`. The toolkit defaults to mainnet, so be careful.
15. `.github/workflows/tests.yml` uses `actions/checkout@v4` and `actions/setup-python@v5`. They work
    today; newer major versions may exist.

## Program details I could not verify

16. The Domain B criteria, the 3-5 day decision time, deadlines and FET/BSC payout terms come from the
    document you pasted. Re-read the live Questbook page before submitting.

## Hosted agents (hosted/ folder), added in v3

17. Agentverse docs say hosted agents reset global variables after each call, so the hosted files keep all state
    in `ctx.storage` (`get` and `set`, used synchronously as in the official examples). If storage calls turn out
    to be async in your runtime, the logs will show "Could not read memory" warnings; tell me.
18. `requests` and the standard library are allowed in hosted agents (per the Allowed Imports page). Whether
    outbound calls to `api.github.com` and `data-api.binance.vision` are allowed from the hosted runtime is not
    something I could verify. Test each agent once after starting it.
19. `@agent.on_interval(period=60.0)` for price alerts in a hosted agent, and proactive messages from it to a
    chat session, are standard uAgents features but I could not confirm they reach ASI:One users.
20. One Fetch tutorial says an agent reached through ASI:One is limited to 6 requests per hour. A reviewer may hit
    that when testing; the Agentverse chat page ("Chat with Agent") may behave differently.
21. Exact button names in the Agentverse web UI (for example "+ Launch an Agent", "Build", "Overview") come from
    the public docs and may differ slightly on your screen. The docs describe a Blank template and Generate Agent
    option in different versions of the page.

## Added in v4 (plain-language agents, generated hosted files)

22. The hosted files no longer use `from __future__ import annotations` (the platform might add code before
    the file). They need Python 3.10 or newer, which uagents itself requires.
23. Binance `GET /api/v3/ticker/24hr?symbol=...` on data-api.binance.vision (fields lastPrice,
    priceChangePercent, highPrice, lowPrice, quoteVolume) is used for prices, comparisons and conversions.
    It is a standard market-data endpoint, but I could not call it from my sandbox.
24. GitHub search `language:` qualifier and `sort=comments|created|updated`, `page=` are standard but untested
    against the live API from my sandbox. Unauthenticated search is limited to a few requests per minute, and
    the agent may make up to three requests when it widens an empty search.
25. The plain-language understanding is rule-based (keywords and patterns), not an AI model. Unusual phrasing
    can still get the usage help. Tell me examples that fail and I will add rules.
26. Hosted agents: state (history, last search, alerts) lives in Agent Storage via `ctx.storage.get/set`.
