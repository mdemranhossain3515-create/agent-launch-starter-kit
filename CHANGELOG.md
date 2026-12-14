# Changelog

## 0.2.2

- New built-in `status` (or `ping`) command for the local agents, matching the hosted agents.
- Removed the testnet faucet script and client: the endpoint it called could not be verified against Fetch.ai's
  official documentation. The Agent Launch guide now points to the official toolkit README instead.
- All user-facing text is English only (removed a few non-English greeting words from the small-talk list).
- Docker Compose: each agent now uses its own SQLite file.
- Version number in `src/__init__.py` now matches the release.

## 0.2.1

- Chat apps such as ASI:One add `@agent1q...` or `@handle` mentions to messages; agents now ignore them.
- Several requests in one message (separated by `|`, `;` or new lines) are all answered.
- Price Alert understands more ways to ask for an alert (`set btc above 100000`, `bnb below 400`).
- Greetings such as "hi echo" and questions such as "what can you help me with?" are recognized.
- Hosted agents: new `status` command (checks storage and whether GitHub / Binance can be reached), short network
  timeouts, a time budget for the Bounty Finder, short storage keys, and a profile-texts guide (`hosted/profiles.md`).
- The generator's code templates moved to `scripts/hosted_templates/`.

## 0.2.0

- Agents now understand plain language as well as short commands (`/bounty beginner rust`,
  `tell me when fet drops below 0.2`).
- Bounty Finder: languages, beginner / paid filters, sorting, result counts, paging with "more",
  automatic widening of empty searches, and answers to common bounty questions.
- Price Alert: 24h change, comparisons, conversions, market overview, percent alerts, automatic
  above/below detection, "clear alerts", and answers to common questions.
- Echo agent: extra commands and answers about the kit and Agent Launch.
- Single-file hosted agents for Agentverse, generated from the shared cores
  (`scripts/build_hosted.py`).
- New key-value store for per-user state; shared text helpers.
- Fix: create an event loop before constructing a uAgents `Agent` (needed on newer Python versions).

## 0.1.0

- First release: base agent class, memory, config, three example agents, Docker files, tests and CI,
  Agent Launch testnet faucet script and Python-path guide.
