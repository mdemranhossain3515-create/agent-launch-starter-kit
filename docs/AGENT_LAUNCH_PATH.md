# From a local uAgent to an Agent Launch token (the Python path)

Fetch.ai's official [agent-launch-toolkit](https://github.com/fetchai/agent-launch-toolkit) (SDK, CLI and
MCP server) is written in TypeScript and run with Node. If you build your agents in Python with
`uagents`, this guide shows how this kit and the official tools fit together. Facts about the toolkit
below come from its public README; check it for changes.

> Nothing in this kit deploys a token or touches a wallet key. Tokenization stays a manual,
> human-signed step, exactly as the toolkit designs it.

## 1. Build and run your agent with this kit

```bash
python scripts/run_agent.py echo        # or bounty / price / your own agent
```

Open the Inspector link from the log and connect the mailbox (see GETTING_STARTED.md). Each agent also
publishes a README and description to Agentverse (`readme_path`, `publish_agent_details`), which Agentverse
shows on the agent's profile and uses for search and ASI:One discovery.

## 2. Get testnet tokens (testing only)

Agent Launch's testnet is BSC testnet (chain id 97). Testnet tokens have no real value. The official toolkit
README has a "Testnet Tokens" section that explains how to request TFET and tBNB for your wallet. Follow it
there, because the exact steps and amounts can change. This kit does not call any faucet itself.

## 3. Polish the agent profile and tokenize with the official CLI

Needs Node 18 or newer. The commands below come from the official toolkit README; check it for the current
install steps and options.

```bash
npx agentlaunch config set-key <your Agentverse API key>   # stores the key locally, never paste it in public
npx agentlaunch optimize agent1q...                        # improve README/description for ranking
npx agentlaunch tokenize --agent agent1q... --name "MyBot" --symbol MBOT
```

`tokenize` prints a handoff link. A human opens it, connects a wallet, signs, and pays the deploy fee.
**Check which network the toolkit is set to before you sign. Mainnet (BSC chain id 56) costs real FET and cannot be
undone.** Run `npx agentlaunch tokenize --help` to see how to select the testnet (chain id 97), and test there first.

## What this kit does and does not do

| Step | This kit | Official toolkit |
|------|----------|------------------|
| Python uAgent with Chat Protocol, memory, tests | yes | no (TypeScript) |
| Run locally, connect via mailbox, publish README | yes | no |
| Get testnet tokens | no | see the toolkit README |
| Optimize profile, tokenize, trade | no (use the CLI) | yes |
