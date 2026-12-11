# Architecture

## Overview

```
Agentverse / ASI:One chat
          |  Chat Protocol (mailbox)
          v
   uagents.Agent  <-- created by BaseChatAgent
          |
   BaseChatAgent._on_chat_message
          |   ack -> extract text -> handle_text -> reply
          v
   handle_text
     |-- built-ins: help, history, forget
     |-- load history from ConversationMemory
     |-- YourAgent.respond(sender, text, history)
     '-- store the exchange in ConversationMemory
```

## Key pieces

- **`src/base_agent.py`** creates the `uagents.Agent` (`mailbox=True`), registers the Chat Protocol
  (`ChatMessage` and `ChatAcknowledgement` handlers) and publishes the protocol manifest.
  `handle_text` holds all the logic and does not depend on the uAgents runtime, which keeps it
  easy to test. Subclasses implement only `respond()` and may override `setup()`.
- **`src/memory.py`** stores messages per `(agent name, user address)` in SQLite. Text length and
  stored messages per user are capped.
- **`src/config.py`** validates settings once at start-up. Secrets are excluded from `repr()`;
  `src/logging_setup.py` redacts them from log output as a second line of defence.
- **`src/github_issues.py`** and **`src/prices.py`** hold the API logic for the example agents.
  Parsing and decision logic are pure functions; HTTP calls take an injected `httpx.AsyncClient`,
  so tests use `httpx.MockTransport` instead of the network.
- **`agents/`** are thin agents that combine the base class with those modules.

## Identity

Each agent's seed is `f"{AGENT_SEED}:{agent name}"`, so one secret gives each agent a stable,
distinct address. The seed is not a wallet key, and the kit never asks for a wallet private key.

## Error handling

- Expected problems (bad input, rate limits, timeouts, bad API data) raise specific exceptions with
  user-safe messages, which agents turn into chat replies.
- `handle_text` is the single place that catches unexpected exceptions. It logs them with a
  traceback and replies with a generic apology, so one bad message cannot stop the agent.
- Storage failures are logged and degrade to "no memory" instead of failing the reply.

## Extending

Add a class in `agents/`, register it in `agents/__init__.py`, and give it a unique `name` and
`port_offset`. Use `setup()` for timers (`self.agent.on_interval`) or extra protocols.
