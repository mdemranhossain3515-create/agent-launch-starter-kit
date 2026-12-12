# Questbook application text (fill the [brackets], keep every line true)

> Rules for yourself:
> - Submit only after: repo is public, GitHub Actions is green, the three agents answered in Agentverse chat.
> - Replace every [bracket] with a real link or fact. If something is not true yet, delete that line.
> - The accepted $3,000 proposal listed concrete execution proof and tied every dollar to a deliverable. Do the same.
> - Your wallet address goes only in the Questbook payout field.

---

**Title**
Agent Launch Python Starter Kit: tested uAgents template with Chat Protocol, memory and testnet tooling

**Domain**
Infrastructure & Tooling

**Funding ask / milestones**
$1,000 / 1 milestone, 7-10 days after approval

**tl;dr**
An open-source Python template that takes a new builder from `git clone` to a chat-ready Agentverse agent, plus a testnet faucet script and a guide to the next step on Agent Launch, because the official toolkit is TypeScript/Node only.

**Details**

WHAT I AM BUILDING
An MIT-licensed Python repository for building Fetch.ai uAgents that can be chatted with from Agentverse and ASI:One. It has a reusable base agent class (Chat Protocol over a mailbox, validated `.env` config, secret-redacted logging, SQLite memory), three working example agents (echo; a GitHub "bounty / help wanted" issue finder; a BNB/FET price-alert agent using Binance's public market-data API), Docker files, a pytest suite that needs no network, and GitHub Actions CI on Python 3.10 to 3.13.

WHY THIS MATTERS FOR AGENT LAUNCH
Agent Launch tokens represent real Agentverse agents. The official Agent Launch toolkit (SDK, CLI, MCP) is written in TypeScript, but many uAgents builders work in Python. This kit gives them a tested Python starting point and a documented path: run an agent locally, publish its README and description to Agentverse, claim testnet tokens with `scripts/claim_testnet.py`, then optimize and tokenize with the official CLI. It does not deploy tokens or handle wallet keys.

HOW IT DIFFERS FROM OTHER KITS
Other starter kits in this program focus on hosted multi-agent fleets or on a launch-readiness example agent. This one focuses on single local agents using the mailbox flow, with real public-API examples, tests and CI, and Agent Launch testnet tooling for Python developers.

WHAT SHIPS
1. Base agent module and three example agents.
2. `scripts/claim_testnet.py` (Agent Launch testnet faucet) and `scripts/print_address.py`.
3. Dockerfile and docker-compose.yml.
4. Unit tests and CI on Python 3.10, 3.11, 3.12 and 3.13.
5. README, GETTING_STARTED, ARCHITECTURE and a "Python path to Agent Launch" guide.
6. [Short demo video showing the three agents answering in Agentverse chat] (delete if not recorded).
7. Tagged release v0.1.0.

RECENT EXECUTION PROOF (fill with real links only)
- Public repo: [GitHub repo URL], MIT license.
- CI run on Python 3.10-3.13: [link to a green GitHub Actions run].
- Live agents reachable in Agentverse chat: echo [agent address], bounty [agent address], price [agent address].
- Demo: [video link].
Work for the milestone starts from this working public code, which keeps delivery risk low.

TIMELINE
7-10 days from approval. Target date: [pick a real date, 7-10 days after you submit].

USE OF FUNDS ($1,000)
- $450: finish and verify the base kit, three example agents and the testnet tooling (development and bug fixing)
- $200: test suite, CI on four Python versions, Docker verification
- $150: README, GETTING_STARTED and the Python-path guide
- $100: demo video and example transcripts
- $100: keeping the three demo agents online for 60 days, plus testnet/mainnet test fees
No part is unspecified operating cash. I will report what was actually spent.

SUCCESS EVIDENCE / KPIs
- Tagged public release v0.1.0 with green CI on Python 3.10-3.13
- Three example agents answering in Agentverse chat (addresses in the README)
- Clone-to-chat guide that works from a clean environment
- At least 3 developers other than me invited to try the template; I will report real numbers (stars, forks, issues), including if they fall short
- Issues and pull requests answered for 60 days after release

MEMBER DETAILS
MD Emran Hossain, solo developer. Software engineer with a Master's in Software Engineering, based in Dohar, Dhaka, Bangladesh. Python, JavaScript, PHP, React, Kotlin.
GitHub: [your GitHub username] | X: [your X handle]

---

**Milestone 01 (form field)**
Title: Publish and verify Agent Launch Python Starter Kit v0.1.0
Amount: 1000 USD
Description: Deliver a public MIT repository with a reusable Python base agent (Chat Protocol, memory), three working example agents, Agent Launch testnet faucet script, Docker files, tests with CI on Python 3.10-3.13, and documentation including the Python path to Agent Launch. Completion is verified through the public repository, the green CI run, the three agent addresses answering in Agentverse chat, and [the demo video].
Target date: [real date]

Optional honesty line (your choice, never claim anything untrue): "I used AI assistants for research and drafting, and I reviewed, tested and take responsibility for everything in the repo."
