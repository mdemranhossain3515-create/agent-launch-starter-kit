# Hosted variants (Agentverse, no server needed)

Each file here is a complete, single-file version of an example agent that you paste into the **Build** tab
(`agent.py`) of a hosted agent on [Agentverse](https://agentverse.ai). Agentverse then runs it for you, so no
computer has to stay on.

| File | Agent |
|------|-------|
| `echo_agent.py` | friendly demo agent with memory and questions about the kit |
| `bounty_finder.py` | open GitHub issues labelled "bounty" or "help wanted", in plain language |
| `price_alert.py` | Binance prices, comparisons, conversions and alerts, in plain language |

## Steps

1. Agentverse -> **Agents** -> **Launch an Agent** -> **Generate Agent** (or create a blank hosted agent). Give it a name.
2. Open the **Build** tab. In `agent.py`, delete everything and paste the whole file from this folder. Other generated
   files (`config.py`, `protocols.py`, ...) can stay; they are not used. Save, then make sure the agent is started.
3. Open the **Profile** tab and replace the generated Description, Starter Prompts and README with the texts in
   [profiles.md](profiles.md) so they match what the agent really does.
4. Click **Chat with Agent** and send `status`. It reports whether storage works and whether the agent can reach
   GitHub or Binance from the hosting network.

## If an agent does not answer

1. Send `status` from **Chat with Agent** on the agent's own page (not from a mention in another chat).
2. Open the **Build** tab and read the **Logs** at the bottom. After you save you should see "Successfully started
   agent". Any red/Error line tells you what is wrong; copy it into an issue.
3. Messages from ASI:One begin with `@agent1q...` or `@handle`. The agents ignore these mentions.
4. The Bounty Finder uses GitHub's public search, which is rate limited per IP address, and hosted agents share IPs.
   `status` shows how many searches are left. If it says 0, wait a minute.

## These files are generated

The files are built from the shared logic in `src/` and the glue in `scripts/hosted_templates/` by
`scripts/build_hosted.py`, so the local agents and the hosted agents behave the same. **Do not edit them by hand.**
Change `src/*_core.py` or the templates, then run:

```bash
python scripts/build_hosted.py          # rewrite the files
python scripts/build_hosted.py --check  # fail if they are out of date (the test suite does this too)
```

## How they differ from the local agents

- They follow the hosted rules: `agent = Agent()` with no arguments, only allowed imports (`requests` instead of
  `httpx`), short network timeouts, and state kept in Agent Storage because hosted agents reset global variables
  between invocations.
- Each file is self-contained, so the shared logic is inlined. The local version in `agents/` keeps it in one
  reusable base class.
- Tests for them live in `tests/test_hosted_agents.py`.
