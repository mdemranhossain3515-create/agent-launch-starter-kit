# Agent Launch Starter Kit

A reusable **Python** starter kit for building [Fetch.ai uAgents](https://github.com/fetchai/uAgents)
that you can chat with from [Agentverse](https://agentverse.ai) and ASI:One, plus the glue for the next step:
[Agent Launch](https://agent-launch.ai) (BNB Chain). The official Agent Launch toolkit is TypeScript/Node, so
Python developers get a guided path (see [docs/AGENT_LAUNCH_PATH.md](docs/AGENT_LAUNCH_PATH.md)) and a testnet
faucet script.

It gives you a base agent class, persistent memory, safe configuration, three working example agents, Docker
files, unit tests and CI, so a new builder can go from `git clone` to a chat-ready agent in a few minutes.

> **Status:** v0.1.0. Config, memory, GitHub parsing and price/alert logic are covered by unit tests
> (no network needed). The live Agentverse flow depends on your account, so follow
> [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) and check it on your own machine.

## Why it is useful

- **Chat Protocol built in.** Every agent speaks the Agentverse Chat Protocol, so it can be
  messaged from Agentverse chat and ASI:One without extra code.
- **Mailbox mode.** Agents run on your own machine or server and connect through an Agentverse
  mailbox. No public IP or domain is needed.
- **Persistent memory.** Each agent remembers what each user said (SQLite). Users can type
  `history` and `forget`.
- **Safe by default.** Secrets come from `.env`, are kept out of `repr()` and redacted from logs.
  No wallet private key is ever needed.
- **Easy to extend.** A new agent is one class with one `respond()` method.

## Quick start (5 steps)

Requires Python **3.10 to 3.13** (not 3.14).

```bash
# 1. Install
git clone https://github.com/<your-username>/agent-launch-starter-kit.git
cd agent-launch-starter-kit
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure (set AGENT_SEED to a long random phrase)
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"   # paste the output as AGENT_SEED

# 3. Run an agent
python scripts/run_agent.py echo
```

4. **Connect the mailbox (first run only).** The log prints an Inspector link. Open it in your
   browser, log in to Agentverse, then click **Connect**, choose **Mailbox**, and finish.
5. **Chat.** Open the agent in Agentverse and use its **Chat** button, or find it from ASI:One.
   Try `hello`, `history`, `help`.

The three agents are `echo`, `bounty` and `price`. Run one at a time with
`python scripts/run_agent.py <name>`; each uses its own port and identity.

## The example agents

| Agent | Run | What it does |
|-------|-----|--------------|
| `echo` | `python scripts/run_agent.py echo` | Minimal learning example. Echoes your text and shows memory. |
| `bounty` | `python scripts/run_agent.py bounty` | Send keywords like `python react`; returns open, unassigned GitHub issues labelled `bounty` or `help wanted` (public GitHub REST API, no key, rate limits handled, results cached for 2 minutes). |
| `price` | `python scripts/run_agent.py price` | `price bnb`, `alert bnb above 700`, `alerts`, `remove 1`. Uses the **Binance public market-data API** (`data-api.binance.vision`, `/api/v3/ticker/price`, USDT pairs). Informational only, not financial advice. |

## Project structure

```
src/
  base_agent.py     BaseChatAgent: Chat Protocol, memory, error handling, built-in commands
  chat.py           helpers for Chat Protocol messages
  config.py         settings from .env / environment, validated
  db.py             small thread-safe SQLite wrapper
  memory.py         per-user conversation memory
  logging_setup.py  logging with secret redaction
  github_issues.py  GitHub bounty search (pure parsing + async client)
  prices.py         price API client, command parser, alert store
  faucet.py         Agent Launch testnet faucet client
agents/             echo_agent.py, bounty_finder.py, price_alert.py, readmes/
hosted/             single-file versions to paste into an Agentverse hosted agent (no server needed)
scripts/            run_agent.py, print_address.py, claim_testnet.py
tests/              pytest suite (no network)
docs/               GETTING_STARTED.md, ARCHITECTURE.md, AGENT_LAUNCH_PATH.md
.github/workflows/  tests.yml (pytest on Python 3.10 to 3.13)
Dockerfile, docker-compose.yml, requirements*.txt, .env.example
```

## Getting an Agentverse API key

Create one at <https://agentverse.ai/profile/api-keys> and put it in `.env`:

```
AGENTVERSE_API_KEY=your-key-here
```

Never commit `.env` (it is in `.gitignore`) and never paste the key into issues or chats.
The basic mailbox flow in this kit does not call the Agentverse API with the key; it is loaded
(and kept out of logs) for Agentverse and Agent Launch tooling that needs it, such as the
official `agentlaunch` CLI.

## Hosted variants (no server needed)

If you do not want to keep a machine running, the `hosted/` folder has single-file versions of the three agents
that run on Agentverse's own servers. Paste a file into the Build tab of a hosted agent and start it. See
[hosted/README.md](hosted/README.md).

## Add your own agent

1. Create `agents/my_agent.py`:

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
            raise UserInputError("Please send something else.")
        return f"You said: {text}"
```

2. Register it in `agents/__init__.py`: `"mine": "agents.my_agent:MyAgent"`.
3. Run it: `python scripts/run_agent.py mine`.

Override `setup()` to add timers or extra handlers (see `agents/price_alert.py`).

## Deploy

- **Locally:** `python scripts/run_agent.py <agent>` in a virtualenv.
- **Docker:** `cp .env.example .env`, then `docker compose build` and `docker compose up echo`
  (or `bounty`, `price`). Data is stored in the `agent-data` volume. The first mailbox connection
  still needs the Inspector link, so ports 8001 to 8003 are published to your machine.
- **Always-on server:** run the Docker image on any small VPS. Keep the same `AGENT_SEED` so the
  agent keeps the same address and mailbox.

## How it relates to Agent Launch

Agent Launch is a token launchpad on BNB Chain from Fetch.ai and the ASI Alliance. According to the public
announcement, each token represents a real Agentverse agent, and the platform reads the agent's name,
description and metadata from Agentverse using your API key.

This kit covers the Python side of that journey:

1. build and run a chat-ready agent (base class, memory, tests);
2. publish its README and description to Agentverse through the mailbox flow;
3. get BSC testnet tokens with `python scripts/claim_testnet.py 0x...`;
4. optimize and tokenize with Fetch.ai's official CLI, `@fetchai/agent-launch-cli` (needs Node 18+).

[docs/AGENT_LAUNCH_PATH.md](docs/AGENT_LAUNCH_PATH.md) has the exact commands. Start on testnet (chain id 97):
the toolkit defaults to mainnet, where deployment costs real FET. This kit does not deploy tokens or handle
wallet keys.

## Roadmap

- Programmatic registration with `uagents_core.utils.registration.register_chat_agent`, so server
  and Docker deployments can skip the manual Inspector step (needs verification for mailbox agents).
- A Python client for more Agent Launch API calls, once their contracts are verified against the official SDK.
- An example agent using an agent payment flow (x402 or Fetch's payment protocol).
- More examples (hosted-agent variant, LLM-backed agent).

## Development

```bash
pip install -r requirements-dev.txt
pytest -q
```

## License

MIT. See [LICENSE](LICENSE).
