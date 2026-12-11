# Hosted variants (Agentverse, no server needed)

Each file here is a complete, single-file version of an example agent that you paste into the **Build** tab
(`agent.py`) of a hosted agent on [Agentverse](https://agentverse.ai). Agentverse then runs it for you, so no
computer has to stay on.

| File | Agent |
|------|-------|
| `echo_agent.py` | minimal echo agent with memory |
| `bounty_finder.py` | open GitHub issues labelled "bounty" or "help wanted" |
| `price_alert.py` | Binance spot prices (BNB, FET, ...) and threshold alerts |

The matching profile texts for the agent's **Overview** tab are in `readmes/`.

## Steps

1. Agentverse -> **Agents** tab -> **+ Launch an Agent**, create a hosted agent and give it a name and keywords.
2. Open the **Build** tab, delete the template code in `agent.py`, paste the whole file, save, and start the agent.
3. Open the **Overview** tab, paste the README text from `readmes/`, and use **Chat with Agent** to try it.

## How these differ from the local agents

- They follow the hosted rules: `agent = Agent()` with no arguments, only allowed imports
  (`requests` instead of `httpx`), and state kept in Agent Storage because hosted agents reset global
  variables between invocations.
- They are single files, so some code (chat handling, memory) is repeated. The local version in `src/` and
  `agents/` keeps it in one reusable base class.
- Tests for them live in `tests/test_hosted_agents.py`.
