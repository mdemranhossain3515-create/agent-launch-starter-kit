# Changelog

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
