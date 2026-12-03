# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- `order_gate.py`: negative JSON numbers in the state (an open order with
  `qty: -50`, `orders_today: -100`) were accepted and loosened the limits.
  Numbers must now be non-negative; positions and P&L stay signed.
- `order_gate.py`: the trading window and weekday were judged in UTC, so a
  US-market window drifted an hour with daylight saving time. They are now
  judged in the exchange's time zone (`timezone` in the policy).
- `order_gate.py`: a client order ID with a trailing newline (`"agent-0001
"`)
  passed the format and replay checks. IDs are now matched in full.
- `order_gate.py`: a malformed `max_position_qty` value or a window time with a
  UTC offset (`"14:35Z"`) raised an exception instead of returning REJECT.
- `order_gate.py`: nothing checked that the "fresh" reference price was fresh.
  The state now carries `as_of`, and snapshots older than the policy's
  `max_state_age_seconds` (or dated in the future) reject every order.

### Added
- `record(state, order)` in `order_gate.py`: returns the state with a just-sent
  order added to `open_orders`, `recent_client_ids` and the right day counter.

### Changed (breaking for 1.0.0 policy and state files)
- Policy: `trading_window_utc` is replaced by `trading_window` (exchange time)
  plus `timezone`, and `max_state_age_seconds` is required. State: `as_of` is
  required. Old files fail closed with a message naming the change.
- On Windows, install `tzdata` for any zone other than `"UTC"`; CI does.

## [1.0.0] - 2026-11-25

### Added
- `agent-trading-guard` Claude Code plugin with 6 skills: `agent-architecture`,
  `order-gate`, `prompt-injection-defense`, `llm-backtest-leakage`,
  `broker-mcp-servers`, `agent-ops-audit`.
- `order_gate.py`: deterministic gate for model-proposed orders (allow-list,
  unknown fields, replay, price band, sizes, positions, daily loss, stops,
  trading window, kill switch).
- `leakage_audit.py`: pre- vs. post-training-cutoff comparison with a Welch
  test, and a prompt scan for names, dates and years.
