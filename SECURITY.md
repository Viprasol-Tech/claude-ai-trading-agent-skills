# Security policy

## Reporting a vulnerability

Please report security problems privately through
[GitHub security advisories](https://github.com/Viprasol-Tech/claude-ai-trading-agent-skills/security/advisories/new)
or by email to [support@viprasol.com](mailto:support@viprasol.com). Do not open a public issue.
We aim to reply within 3 working days.

## Scope

- The bundled scripts (`order_gate.py`, `leakage_audit.py`) read local files or
  arguments and make no network calls. An order the gate allows that its policy
  should reject, or a leakage the audit misses, is in scope.
- Skill instructions that could lead an assistant to weaken account safety:
  giving a model direct order tools, broker keys in the model's context,
  or trusting text from news, filings or other agents as instructions.

## Keep secrets out of chats

These skills never need your keys or funds. Never paste broker or exchange API keys,
broker API keys, model API keys or tokens into an issue, pull request or
chat. Use synthetic data and sandbox keys. If a key has been
exposed, rotate it with your provider immediately.
