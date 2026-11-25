# Contributing

Thanks for helping developers build AI trading agents that cannot blow up an account. Fixes, new skills, better
checklists and corrections are all welcome.

## Ways to help

- **Fix a fact.** MCP, model providers, brokers and regulators change often (specs, permissions, cutoffs, rules). If a rule, limit
  or header is out of date, open a PR with a link to the official source.
- **Improve a skill.** Each skill is a folder in `plugins/agent-trading-guard/skills/`
  with a `SKILL.md` (YAML frontmatter `name` + `description`, then instructions).
- **Add a skill.** Same layout. Keep `SKILL.md` under 500 lines; put long
  reference material in a separate file linked from it.
- **Improve the scripts** in `order-gate/scripts` and `llm-backtest-leakage/scripts`.
  They must stay standard-library only and keep their `--self-test` passing.

## Before you open a PR

```bash
python tests/validate_repo.py
python plugins/agent-trading-guard/skills/order-gate/scripts/order_gate.py --self-test
python plugins/agent-trading-guard/skills/llm-backtest-leakage/scripts/leakage_audit.py --self-test
```

Code samples must run as written and use sandbox or paper accounts only; never
real API keys, access tokens, webhook secrets or client IDs.

## Ground rules

- Accuracy over volume: cite official docs for platform facts.
- Regulatory content is engineering guidance, not legal or tax advice; cite the spec, vendor or regulator's own page and the date you checked it.
- Never include real API keys, account numbers or personal data.
