# Agentverse profile texts (copy and paste)

Agentverse shows the **Agent Description**, **Starter Prompts** and **README** on the agent's profile and on its
ASI:One page, and uses them for search and ranking. If you created the agent with "Generate Agent", replace the
generated texts so they describe what the code really does. Edit them with the small pencil icons on the agent's
Profile page.

## Echo Agent  (`@echo-agent-1`)

**Description**

```text
Friendly demo agent: echoes your text, remembers the conversation, and answers questions about Agent Launch, Agentverse and the Chat Protocol.
```

**Starter prompts**

```text
What can you do?
echo testing one two three
What is Agent Launch?
How do I add an agent?
```

**README:** paste `hosted/readmes/echo-agent.md`.

## Bounty Finder  (`@bounty-finder`)

**Description**

```text
Finds open, unassigned GitHub issues labelled bounty or help wanted. Ask in plain words: languages, beginner or paid filters, sorting, paging with "more".
```

**Starter prompts**

```text
python react
beginner rust
paid solidity top 10
How do I claim a bounty?
```

**README:** paste `hosted/readmes/bounty-finder.md`.

## Price Alert  (`@price-alert-agent`)

**Description**

```text
Binance spot prices with 24h change, comparisons, conversions and alerts that message you when a level is crossed. Data: Binance public market data.
```

**Starter prompts**

```text
How is btc doing today?
bnb vs fet
2 bnb in usd
set btc above 100000
list my alerts
```

**README:** paste `hosted/readmes/price-alert.md`.

> Generated texts for the Price Alert agent may say it uses CoinGecko. This kit's agent uses the Binance public
> market-data API, so the description and README must say Binance.
