---
name: agent-architecture
description: Design an LLM trading agent so that a wrong or manipulated model output cannot lose money - separate read tools from trade tools, structured proposals instead of free-text orders, a deterministic order gate, least-privilege broker keys, paper trading first, human approval tiers, state from the broker not the model's memory, idempotent order placement, retry and loop limits, cost limits, and clean separation between research agents (multi-agent debate, analysts) and execution. Use when designing or reviewing a TradingAgents-style multi-agent system, a Claude or GPT trading bot, an MCP server for a broker, or any AI system that can place orders.
---

# Architecture for LLM trading agents

Most AI trading demos let the model call `place_order` directly. That is
fine for a demo and dangerous with money: a hallucinated ticker, a prompt
injected through a news headline, or a loop that retries forever all become
real orders. This skill is engineering guidance, not investment advice.

## The shape that works

```text
data tools (read-only)  ->  LLM reasoning  ->  proposal (JSON schema)
                                                   |
                         deterministic order gate (order-gate) <- broker state
                                                   |
                         approval tier (auto / human) -> broker client (keys live here only)
                                                   |
                         audit log + monitoring (agent-ops-audit)
```

1. **Read and write are different tools, in different processes.** Research
   tools (prices, news, filings, positions) are read-only. The only write
   path is "submit proposal", and the gate decides.
2. **Proposals are structured data**, validated against a schema with no
   extra fields, never free text parsed with regular expressions.
3. **The gate is code, not a model** (see `order-gate`): allow-list, sizes,
   price band, position caps, daily loss, kill switch.
4. **State comes from the broker**: positions, cash, open orders and P&L are
   fetched fresh before every decision; the model's memory of them is
   context, not truth.
5. **Credentials never enter the model's context or sandbox.** The broker
   client holds the keys; the model sees only tool results.

## Approval tiers

| Tier | Example rule | Who approves |
|---|---|---|
| Auto | within all limits AND (paper account or tiny live size) | the gate |
| Notify | within limits but unusual (new symbol on the allow-list, size near cap) | gate approves, human is alerted |
| Human | above a size, first trade of the day, any short, any options | a person approves in a UI or chat, with the gate's reasons shown |
| Never | withdrawals, transfers, API key changes, margin settings | no tool exists for it |

## Least privilege at the broker

- API keys with **trade permission only**: no withdrawals or transfers, IP
  restricted to the server running the broker client.
- Sub-account or separate account with only the capital the agent may risk.
- Broker-side limits switched on (max order value, price collars) as a
  second layer.
- **Paper trading first**, for weeks, with the same code path as live:
  only the base URL and keys change.

## Multi-agent systems (analysts, debaters, a "trader" agent)

- Research agents can be as creative as you like; only one component
  produces proposals, and it has no broker tools.
- Keep each agent's inputs labelled by source (`news`, `filing`, `analyst
  agent`): text written by one model is untrusted input to the next.
- Cap rounds of debate and tokens per decision; a stuck debate should end in
  "no trade", never in a default trade.

## Failure handling

- **Idempotency**: deterministic client order IDs from the decision ID;
  on timeout, query by ID before any resend.
- **Retry caps**: on gate rejection, at most a few revised proposals, then
  stop for this decision.
- **Timeouts**: if the model or a data source is slow or down, the decision
  is "no trade".
- **Cost limits**: a token budget per decision and per day; an agent that
  loops on tool calls is stopped by the harness, not by the model.
- **Kill switch** outside the model: a flag the gate reads (close-only or
  halt), changeable by a human in seconds.

## Review checklist

- [ ] No tool lets the model place an order without the gate.
- [ ] Gate policy versioned; loosening needs human review.
- [ ] Broker keys trade-only, IP-restricted, never in the model's context.
- [ ] Positions, prices and P&L come from the broker before each decision.
- [ ] Paper account with the same code path; live switch is a config change.
- [ ] Retry, token and time limits enforced by the harness.
- [ ] Every proposal, decision and order logged with the model input that
      produced it (`agent-ops-audit`).
- [ ] Backtests of the agent checked for training-data leakage
      (`llm-backtest-leakage`).
