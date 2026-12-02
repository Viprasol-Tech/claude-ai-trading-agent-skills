---
name: order-gate
description: Put a deterministic, fail-closed order gate between an LLM trading agent and the broker - the model proposes an order as structured data, fixed code checks it against a policy (symbol allow-list, unknown-field rejection, whole positive quantity, client order ID format and replay, limit-price band around a fresh reference price, state snapshot age, max order quantity and notional, position caps, long-only, orders per day, daily loss limit, stop-loss required and sane, trading window in the exchange's time zone, kill switch with close-only and halt modes) and only then is anything sent. Risk-reducing orders still pass when limits are hit. Includes a tested standard-library gate. Use when building or reviewing any AI agent, LLM bot, Claude/GPT tool or MCP server that can place trades.
allowed-tools: Bash(python ${CLAUDE_SKILL_DIR}/scripts/order_gate.py *)
---

# Order gate: the model proposes, code decides

An LLM is a probabilistic text generator reading untrusted input. It must
never be the last check before money moves. Every order it proposes goes
through a gate that is plain, testable code with no model in the loop.

## Tool

```bash
python ${CLAUDE_SKILL_DIR}/scripts/order_gate.py --example-policy > policy.json
python ${CLAUDE_SKILL_DIR}/scripts/order_gate.py --policy policy.json --state state.json --order '{"symbol":"AAPL","side":"buy","qty":"10","type":"limit","limit_price":"180.50","stop_loss":"176","client_order_id":"agent-0002"}'
python ${CLAUDE_SKILL_DIR}/scripts/order_gate.py --self-test
```

Output: `ALLOW` or `REJECT` with every reason, plus the normalised order and
whether it reduces risk. Exit code 0 allow, 1 reject, 2 bad input. Import
`check(order, policy, state, now)` and `record(state, order)` to use it as a
library.

The policy's trading window is in the exchange's own time zone
(`"timezone": "America/New_York"`, `"trading_window": ["09:35", "15:55"]`), so
it follows daylight saving time. Windows Python has no time-zone database:
run `pip install tzdata` there (only `"UTC"` works without it; any other zone
fails closed).

## What the gate checks

| Check | Why |
|---|---|
| Only known fields | a model that adds `"leverage": 50` or `"account": "main"` is rejected, not obeyed |
| Symbol allow-list | prompt-injected or hallucinated tickers never reach the broker |
| Strict numbers | quantities are plain whole numbers and prices plain decimals: `"0.5"`, `"1e2"`, `"+10"`, `" 10 "`, unicode digits, `NaN` and negatives are rejected |
| Client order ID format (matched in full) and not recently used | a replayed or duplicated proposal cannot double an order |
| State snapshot no older than `max_state_age_seconds` | positions, working orders and prices are current, not a stale file |
| Limit price within a band of a **fresh** reference price | fat-finger and hallucinated prices; no price, no new risk |
| Market orders off by default | no unbounded slippage from a model's choice |
| Max quantity and notional per order | caps the damage of one bad proposal |
| Worst-case position cap including **open orders**, long-only option | caps exposure; a series of "closing" sells cannot flip a long into a short |
| Orders per day (separate cap for risk-reducing orders), daily loss limit | stops a looping or tilting agent |
| Stop-loss required for new risk, on the right side, not too far | every new position has a defined exit |
| Trading window and weekdays, in the exchange's time zone | no orders into closed or thin markets, all year round |
| Kill switch: `close_only`, `halt` | humans can stop the agent without touching its prompt |

The gate **fails closed**: a missing or malformed policy or state field, a
negative count or quantity, an unknown kill-switch value (`"Halt"`, `"on"`,
`true`), a time without a time zone or a stale state snapshot rejects the
order. Size limits, the price band and state age apply to every order;
risk limits (position cap, daily loss, stop, trading window) do not block
orders that reduce risk, so the agent can usually get flat. It still needs a
fresh price, a limit inside the band and orders within `max_order_qty`, and
`halt` blocks everything.

## State the gate needs (from the broker, not from the model)

```json
{"positions": {"AAPL": "50", "MSFT": "0", "SPY": "0"},
 "open_orders": [{"symbol": "AAPL", "side": "sell", "qty": "20"}],
 "prices": {"AAPL": "180"}, "orders_today": 3, "reducing_orders_today": 0,
 "pnl_today": "-120", "recent_client_ids": ["agent-0001"], "kill_switch": "off",
 "as_of": "2026-11-24T14:59:58Z"}
```

Every key is required. List every allow-listed symbol in `positions` (0 when
flat): an empty broker reply is treated as an error, not as "flat". Fetch
positions, working orders, prices and P&L from the broker or your own ledger
right before the check and set `as_of` to that time: a snapshot older than the
policy's `max_state_age_seconds` (or dated in the future) rejects every order.
Never let the model report its own position or P&L to the gate: it can be
wrong or manipulated.

**Run check, submit and state update under one lock** (or a single worker per
account): two proposals checked against the same snapshot can both pass.
After the broker accepts an order, save `record(state, normalised_order)`:
it adds the order to `open_orders` and `recent_client_ids` and increments the
right day counter. Then release the lock.

## Wiring it in

```text
LLM -> proposed order (JSON, schema-validated) -> order_gate.check() -> broker client
                                                   | REJECT -> log + reason back to the model
```

- Run the gate **in the process that holds the broker credentials**; the
  model's environment never holds keys.
- Log every proposal, decision and reason (see `agent-ops-audit`).
- Feed rejection reasons back to the model so it can correct, but cap retries
  (for example 3 per decision) so a stubborn model cannot loop.
- Version the policy file and review changes like code. Loosening a limit
  should need a human.
- Test the gate with hostile proposals (the self-test is a starting point):
  wrong side stops, NaN quantities, unknown fields, replayed IDs, oversized
  orders, flips from long to short.

## Limits of this gate

It checks one order at a time against simple limits. Add portfolio-level
checks (correlated exposure, sector caps, margin) when the agent trades more
than a few symbols, and keep the broker's own risk controls (max order size,
price collars) switched on as a second layer. The trading window knows
weekends but not exchange holidays or early closes, so the broker's session
checks still matter.
