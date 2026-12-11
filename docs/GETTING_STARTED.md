# Getting started

This walks you from an empty machine to an agent you can chat with.

## 1. Requirements

- Python 3.10, 3.11, 3.12 or 3.13 (3.14 is not supported by `uagents`)
- An Agentverse account (<https://agentverse.ai>)
- Optional: Docker

## 2. Install

```bash
git clone https://github.com/<your-username>/agent-launch-starter-kit.git
cd agent-launch-starter-kit
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

The tests need no network and no account. If they pass, the core logic works on your machine.

## 3. Configure

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Put the printed value in `.env` as `AGENT_SEED`. This phrase derives your agents' identities, so
keep it secret and keep it stable: changing it gives every agent a new address.

Optionally set `AGENTVERSE_API_KEY` (create one at <https://agentverse.ai/profile/api-keys>).

Check the addresses without starting anything:

```bash
python scripts/print_address.py
```

## 4. Run an agent and connect the mailbox

```bash
python scripts/run_agent.py echo
```

On the first run, open the Inspector link printed in the log, log in to Agentverse, click
**Connect**, choose **Mailbox**, and finish. Later runs reconnect automatically.

## 5. Chat

Open your agent in Agentverse and use **Chat**. Try:

- `hello` (the echo agent repeats it)
- `history` (your recent messages)
- `forget` (deletes what the agent stored about you)

For the other agents: `python react` (bounty) and `price bnb`, `alert bnb above 700` (price).

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `AGENT_SEED is not set` | Copy `.env.example` to `.env` and set a real value. |
| `Python 3.14 is not supported` | Create the virtualenv with Python 3.10 to 3.13. |
| Port already in use | Change `BASE_PORT` in `.env` (agents use `BASE_PORT + 1`, `+ 2`, `+ 3`). |
| GitHub rate limit message | Wait a minute. Unauthenticated GitHub search allows only a few requests per minute. |
| Price lookup fails | Check `PRICE_API_BASE_URL`; Binance endpoints can be blocked in some regions. |
