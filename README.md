# Agent Launch Starter Kit

[![tests](https://github.com/mdemranhossain3515-create/agent-launch-starter-kit/actions/workflows/tests.yml/badge.svg)](https://github.com/mdemranhossain3515-create/agent-launch-starter-kit/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python 3.10-3.13](https://img.shields.io/badge/python-3.10%20to%203.13-blue.svg)

A reusable **Python** starter kit for building [Fetch.ai uAgents](https://github.com/fetchai/uAgents) that people can
chat with from [Agentverse](https://agentverse.ai) and ASI:One, plus the glue for the next step:
[Agent Launch](https://agent-launch.ai) on BNB Chain. The official Agent Launch toolkit is TypeScript/Node, so this kit
gives Python developers a tested starting point, a testnet faucet script and a guided path
([docs/AGENT_LAUNCH_PATH.md](docs/AGENT_LAUNCH_PATH.md)).

> **Status:** v0.2.1. The logic is covered by unit tests that need no network, and CI runs them on Python 3.10 to 3.13.
> The live Agentverse flow depends on your account, so check it yourself with
> [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).

## What you get

| | |
|---|---|
| **Chat Protocol built in** | Every agent can be messaged from Agentverse chat and ASI:One with no extra code. |
| **Plain-language agents** | Three example agents that understand normal sentences as well as short commands. |
| **Two ways to run** | Locally with a mailbox (reusable `BaseChatAgent`), or as single-file **hosted** agents on Agentverse with no server. |
| **Memory** | Per-user conversation memory and state (SQLite locally, Agent Storage when hosted). |
| **Safe by default** | Secrets come from `.env`, are hidden from `repr()` and redacted from logs. No wallet key is ever needed. |
| **Tested** | Unit tests with mocked networks, and GitHub Actions on four Python versions. |

## The three example agents

| Agent | Say things like | Data |
|-------|-----------------|------|
| **Echo** (learning demo) | `echo hello`, `reverse hello`, `time`, `what is Agent Launch?`, `how do I add an agent?` | none |
| **Bounty Finder** | `python react`, `/bounty beginner rust`, `paid solidity top 10`, `newest typescript`, `more`, `how do I claim a bounty?` | GitHub public search API (no key) |
| **Price Alert** | `how is btc doing?`, `bnb vs fet`, `2 bnb in usd`, `market`, `tell me when fet drops below 0.2`, `alert eth up 5%`, `alerts`, `clear alerts` | Binance public market-data API (no key) |

### Example conversation (illustrative numbers)

```text
you     bnb vs fet
agent   ⚖ BNB vs FET
        BNB    612.34 USDT   ▲ +1.23% (24h)
        FET    0.231 USDT    ▼ -0.50% (24h)
        1 BNB = 2,650.82 FET
        Better 24h move: BNB (1.73 percentage points ahead)

you     tell me when bnb hits 700
agent   ✅ Alert #1 set: BNB above 700 USDT
        Now 612.34 USDT (▲ +14.32% away). I check every 60 seconds and message you here once,
        then the alert is removed.

you     beginner rust
agent   🔎 Bounty search: language: rust | labels: good first issue
        Found 42 issue(s). Showing 1-5:
        1. acme/dashboard - Add dark mode to the dashboard
           🏷 good first issue | 💬 3 | updated 2026-12-01
           https://github.com/<owner>/<repo>/issues/7
        ...
        Say "more" for the next page, or add words like "beginner", "rust" or "top 10" to refine.
```

## Try it without a server (hosted agents)

The files in [`hosted/`](hosted/) are single-file agents that run on Agentverse's own servers.
Paste one into the **Build** tab of a hosted agent, start it, and chat. Details: [hosted/README.md](hosted/README.md).

**Live demo agents** (hosted on Agentverse, discoverable on ASI:One): search for the handles `@echo-agent-1`,
`@bounty-finder` and `@price-alert-agent`.

## Quick start (local, 5 steps)

Requires Python **3.10 to 3.13** (not 3.14).

```bash
# 1. Install
git clone https://github.com/mdemranhossain3515-create/agent-launch-starter-kit.git
cd agent-launch-starter-kit
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure (set AGENT_SEED to a long random phrase)
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"   # paste the output as AGENT_SEED

# 3. Run an agent: echo, bounty or price
python scripts/run_agent.py echo
```

4. **Connect the mailbox (first run only).** Open the Inspector link printed in the log, log in to Agentverse,
   click **Connect**, choose **Mailbox**, and finish.
5. **Chat.** Open the agent in Agentverse and use **Chat**, or find it from ASI:One. Try `hello`, `help`, `history`.

## How it works

```mermaid
flowchart LR
    U["User on Agentverse / ASI:One"] -- "Chat Protocol" --> A["uAgent (mailbox or hosted)"]
    A --> B["BaseChatAgent: ack, memory, help / history / forget"]
    B --> C["Agent core: bounty_core / price_core / echo_core"]
    C --> D[("GitHub search API")]
    C --> E[("Binance market data")]
    B --> F[("SQLite / Agent Storage")]
```

The pure logic (understand a message, read an API answer, write the reply) lives in `src/*_core.py`. The local agents and
the generated hosted agents share it, so they behave the same. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Project structure

```text
src/
  base_agent.py     BaseChatAgent: Chat Protocol, memory, error handling, built-in commands
  textkit.py        shared text helpers: normalizing, small talk, number formatting
  bounty_core.py    Bounty Finder logic (pure)          github_issues.py   async GitHub client
  price_core.py     Price Alert logic (pure)            prices.py          async Binance client + alert store
  echo_core.py      Echo agent logic (pure)
  memory.py         per-user conversation memory        kvstore.py         per-user JSON state
  config.py         settings from .env, validated       logging_setup.py   logging with secret redaction
  chat.py, db.py    Chat Protocol helpers, SQLite wrapper         faucet.py   Agent Launch testnet faucet client
agents/             echo_agent.py, bounty_finder.py, price_alert.py, readmes/
hosted/             generated single-file agents for Agentverse (+ readmes/, profiles.md)
scripts/            run_agent.py, print_address.py, claim_testnet.py, build_hosted.py (+ hosted_templates/)
tests/              pytest suite (no network)
docs/               GETTING_STARTED.md, ARCHITECTURE.md, AGENT_LAUNCH_PATH.md
.github/workflows/  tests.yml (pytest on Python 3.10 to 3.13)
```

## Getting an Agentverse API key

In [Agentverse](https://agentverse.ai) open your profile menu, choose **API Keys** and create a key (the menu label can differ slightly). Then put it in `.env`:

```text
AGENTVERSE_API_KEY=your-key-here
```

Never commit `.env` (it is in `.gitignore`) and never paste the key into issues or chats. The mailbox and hosted flows in
this kit do not need it. It is used by `scripts/claim_testnet.py` and by Fetch.ai's official `agentlaunch` CLI.

## Add your own agent

1. Put the logic in a pure function (see `src/echo_core.py` for the smallest example) and create `agents/my_agent.py`:

```python
from collections.abc import Sequence

from src.base_agent import BaseChatAgent, UserInputError
from src.memory import MemoryEntry


class MyAgent(BaseChatAgent):
    name = "my-agent"            # unique; used for the identity, logs and memory namespace
    summary = "What my agent does, in one sentence."
    usage = "Example: ask me anything"
    port_offset = 4              # local port = BASE_PORT + port_offset (must be unique)

    async def respond(self, sender: str, text: str, history: Sequence[MemoryEntry]) -> str:
        if "bad" in text:
            raise UserInputError("Please send something else.")  # shown to the user as-is
        return f"You said: {text}"
```

2. Register it in `agents/__init__.py`: `"mine": "agents.my_agent:MyAgent"`.
3. Run it: `python scripts/run_agent.py mine`.

Override `setup()` for timers or extra handlers (see `agents/price_alert.py`) and `on_forget()` to clear extra state.

## Deploy

- **Hosted (no server):** paste a file from `hosted/` into an Agentverse hosted agent.
- **Locally:** `python scripts/run_agent.py <agent>` in a virtualenv.
- **Docker:** `cp .env.example .env`, then `docker compose build` and `docker compose up echo` (or `bounty`, `price`).
  Data is stored in the `agent-data` volume. The first mailbox connection still needs the Inspector link, so ports
  8001 to 8003 are published to your machine.
- **Always-on server:** run the Docker image on any small VPS. Keep the same `AGENT_SEED` so the agent keeps its address.

## How it relates to Agent Launch

Agent Launch is a token launchpad on BNB Chain from Fetch.ai and the ASI Alliance. According to the public announcement,
each token represents a real Agentverse agent, and the platform reads the agent's name, description and metadata from
Agentverse using your API key. This kit covers the Python side of that journey:

1. build and run a chat-ready agent (base class, memory, tests), locally or hosted;
2. publish its README and description to Agentverse;
3. get BSC testnet tokens with `python scripts/claim_testnet.py 0x...`;
4. optimize and tokenize with Fetch.ai's official CLI, `@fetchai/agent-launch-cli` (needs Node 18+).

[docs/AGENT_LAUNCH_PATH.md](docs/AGENT_LAUNCH_PATH.md) has the exact commands. Start on testnet (chain id 97): the toolkit
defaults to mainnet, where deployment costs real FET. This kit does not deploy tokens or handle wallet keys.

## Development

```bash
pip install -r requirements-dev.txt
pytest -q
python scripts/build_hosted.py --check   # hosted files must match src/
```

## Roadmap

- Optional LLM-backed replies for free-form questions.
- Programmatic registration with `uagents_core.utils.registration.register_chat_agent` for server deployments.
- An example agent using an agent payment flow (x402 or Fetch's payment protocol).
- A Python client for more Agent Launch API calls, once their contracts are verified against the official SDK.

## Contributing and license

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md). Released under the
[MIT License](LICENSE).
