# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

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
