# Hosted variants (Agentverse, no server needed)

Each file here is a complete, single-file version of an example agent that you paste into the **Build** tab
(`agent.py`) of a hosted agent on [Agentverse](https://agentverse.ai). Agentverse then runs it for you, so no
computer has to stay on.

| File | Agent |
|------|-------|
| `echo_agent.py` | friendly demo agent with memory and questions about the kit |
| `bounty_finder.py` | open GitHub issues labelled "bounty" or "help wanted", in plain language |
| `price_alert.py` | Binance prices, comparisons, conversions and alerts, in plain language |

The profile texts for the agent's **Overview** tab are in `readmes/`.

## Steps

1. Agentverse -> **Agents** tab -> **+ Launch an Agent**, create a hosted agent with a name and keywords.
2. Open the **Build** tab, delete the template code in `agent.py`, paste the whole file, save, and start the agent.
3. Open the **Overview** tab, paste the README text from `readmes/`, and use **Chat with Agent** to try it.

## These files are generated

The files are built from the shared logic in `src/` by `scripts/build_hosted.py`, so the local agents and the
hosted agents behave the same. **Do not edit them by hand.** Change `src/*_core.py` and run:

```bash
python scripts/build_hosted.py          # rewrite the files
python scripts/build_hosted.py --check  # fail if they are out of date (the test suite does this too)
```

## How they differ from the local agents

- They follow the hosted rules: `agent = Agent()` with no arguments, only allowed imports (`requests` instead
  of `httpx`), and state kept in Agent Storage because hosted agents reset global variables between invocations.
- Each file is self-contained, so the shared logic is inlined. The local version in `agents/` keeps it in one
  reusable base class.
- Tests for them live in `tests/test_hosted_agents.py`.
