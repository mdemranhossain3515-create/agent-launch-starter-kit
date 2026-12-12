# From a local uAgent to an Agent Launch token (the Python path)

Fetch.ai's official [agent-launch-toolkit](https://github.com/fetchai/agent-launch-toolkit) (SDK, CLI and
MCP server) is written in TypeScript and run with Node. If you build your agents in Python with
`uagents`, this guide shows how this kit and the official tools fit together. Facts about the toolkit
below come from its public README at the time of writing; check it for changes.

> Nothing in this kit deploys a token or touches a wallet key. Tokenization stays a manual,
> human-signed step, exactly as the toolkit designs it.

## 1. Build and run your agent with this kit

```bash
python scripts/run_agent.py echo        # or bounty / price / your own agent
```

Open the Inspector link from the log and connect the mailbox (see GETTING_STARTED.md). Each agent also
publishes a README and description to Agentverse (`readme_path`, `publish_agent_details`), which the
toolkit calls the first items of its "Setup Checklist" for ranking and ASI:One discovery.

## 2. Get testnet tokens (testing only)

Agent Launch's testnet is BSC testnet (chain id 97). Tokens have no real value. Three ways:

```bash
python scripts/claim_testnet.py 0xYourWalletAddress   # this kit, uses AGENTVERSE_API_KEY from .env
npx agentlaunch claim 0xYourWalletAddress             # official CLI
```

or chat with the `@gift` agent on Agentverse and send `claim 0xYourWalletAddress`.
Per the toolkit README, a claim gives 200 TFET and 0.005 tBNB, and a wallet can claim up to 3 times.

## 3. Polish the agent profile and tokenize with the official CLI

Needs Node 18 or newer.

```bash
npm install -g @fetchai/agent-launch-cli
agentlaunch config set-key <your Agentverse API key>   # stores the key locally, never paste it in public
agentlaunch optimize agent1q...                        # improve README/description for ranking
agentlaunch tokenize --agent agent1q... --name "MyBot" --symbol MBOT
```

`tokenize` prints a handoff link. A human opens it, connects a wallet, signs, and pays the
deploy fee (120 FET per the README). **The toolkit defaults to BSC mainnet (chain id 56), where this
costs real FET and cannot be undone.** Run `agentlaunch tokenize --help` to see how to select the
testnet, and test there first.

## What this kit does and does not do

| Step | This kit | Official toolkit |
|------|----------|------------------|
| Python uAgent with Chat Protocol, memory, tests | yes | no (TypeScript) |
| Run locally, connect via mailbox, publish README | yes | no |
| Claim testnet tokens | `scripts/claim_testnet.py` | `agentlaunch claim` |
| Optimize profile, tokenize, trade | no (use the CLI) | yes |
