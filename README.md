<div align="center">

<img src=".github/social-preview.png" alt="Claude AI Trading Agent Skills: Claude Code skills for LLM trading agents that cannot blow up an account." width="100%">

# Claude AI Trading Agent Skills: Order Gates and Guardrails

Claude Code skills for AI trading agents that cannot blow up an account.

**The model proposes, code decides · deterministic order gate · prompt-injection defence · training-data leakage in LLM backtests · safe broker MCP servers · audit trails**<br>
For TradingAgents-style multi-agent systems, Claude and GPT trading bots, and broker MCP servers.

[![Stars](https://img.shields.io/github/stars/Viprasol-Tech/claude-ai-trading-agent-skills?style=for-the-badge&logo=github&color=d9ae58)](https://github.com/Viprasol-Tech/claude-ai-trading-agent-skills/stargazers)
[![License: MIT](https://img.shields.io/badge/license-MIT-25342f?style=for-the-badge)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude_Code-skills_%2B_plugin-d97757?style=for-the-badge)](https://code.claude.com/docs/en/skills)
[![Skills](https://img.shields.io/badge/skills-6-765820?style=for-the-badge)](#-whats-inside)
[![CI](https://img.shields.io/github/actions/workflow/status/Viprasol-Tech/claude-ai-trading-agent-skills/ci.yml?branch=main&style=for-the-badge&label=tests)](https://github.com/Viprasol-Tech/claude-ai-trading-agent-skills/actions/workflows/ci.yml)

[Quick start](#-quick-start) · [What's inside](#-whats-inside) · [Examples](#-just-ask) · [Scripts](#-bundled-scripts) · [Questions](#-questions-people-ask) · [Changelog](CHANGELOG.md)

</div>

---

## 💬 Just ask

Install once, then talk to Claude Code normally. The right skill loads by itself.

```text
> My agent calls place_order directly. Redesign it so a bad output can't lose money.
> Add an order gate with position caps, a daily loss limit and a kill switch.
> Our agent reads news and Reddit. How could someone prompt-inject it into trading?
> Our LLM strategy made 80% in a 2023-2024 backtest. Is that real?
> Build an Alpaca MCP server for Claude with read-only and trading tools separated.
> Which Claude Code permission rules and hooks should guard a broker MCP server?
> What should we log and monitor before this agent trades real money?
```

## 📦 What's inside

| Skill | What it does |
| --- | --- |
| 🏗️ **`agent-architecture`** | Read tools separated from trade tools, structured proposals, approval tiers, least-privilege broker keys, broker state over model memory, retry/cost/time limits, multi-agent systems. |
| 🚦 **`order-gate`** | A **deterministic gate** between the model and the broker: allow-list, unknown-field rejection, replayed IDs, price band, size and position caps, long-only, daily loss, stops, trading window, kill switch. Ships the gate. |
| 🛡️ **`prompt-injection-defense`** | Indirect injection from news, social posts, filings, tool results and other agents; readers with no order tools; complete mediation; OWASP LLM and Agentic Top 10 mapping; red-team cases. |
| 🧪 **`llm-backtest-leakage`** | Why backtests before a model's training cutoff measure memory, why masking names and dates is not a fix, point-in-time models, forward tests. Ships a **leakage audit**. |
| 🔌 **`broker-mcp-servers`** | MCP server design for brokers (spec 2026-07-28): proposal tools, untrusted annotations, `outputSchema`, elicitation, OAuth without token passthrough, Claude Code deny/ask/allow rules and blocking hooks, paper endpoints. |
| 📋 **`agent-ops-audit`** | Decision audit trail, monitoring, kill switch, change management, paper-to-live promotion, incident response, and what FINRA, SEC, SEBI and the EU AI Act say today. |

Facts come from the MCP specification, Claude Code, OWASP, Anthropic and
OpenAI documentation, peer-reviewed and working papers, and regulators'
pages (checked November 2026), linked from each skill's `reference.md`.
Engineering guidance only, not investment advice.

## ⚡ Quick start

**Option A: Claude Code plugin (recommended)**

```bash
claude plugin marketplace add Viprasol-Tech/claude-ai-trading-agent-skills
claude plugin install agent-trading-guard@claude-ai-trading-agent-skills
```

Skills are then available as `/agent-trading-guard:<skill>` and load
automatically when your request matches.

Want every Viprasol plugin? Add the [Viprasol marketplace](https://github.com/Viprasol-Tech/claude-plugins) once:
`claude plugin marketplace add Viprasol-Tech/claude-plugins`, then
`claude plugin install <plugin>@viprasol`.

**Option B: the open `skills` installer** ([skills.sh](https://skills.sh), needs Node.js)

```bash
npx skills add Viprasol-Tech/claude-ai-trading-agent-skills --agent claude-code
```

Choose all skills when it asks: some of them share a script.

**Option C: installer** (copies the skills to `~/.claude/skills`)

```bash
git clone https://github.com/Viprasol-Tech/claude-ai-trading-agent-skills
cd claude-ai-trading-agent-skills
bash install.sh                                        # macOS / Linux
powershell -ExecutionPolicy Bypass -File install.ps1   # Windows
```

No API keys, no accounts, no network calls. The scripts need only Python 3.10+
(on Windows, `pip install tzdata` so `order_gate.py` can read exchange time zones).

## 🧰 Bundled scripts

**`order_gate.py`** - a model's "buy 500 now" meets the policy:

```text
$ python order_gate.py --policy policy.json --state state.json --order '{"symbol":"AAPL","side":"buy","qty":"500","type":"limit","limit_price":"181","client_order_id":"agent-0009"}'
{
  "decision": "REJECT",
  "reasons": [
    "qty 500 above max_order_qty",
    "notional 90500 above max_order_notional",
    "worst-case position 550 (incl. open orders) above limit 200",
    "new risk needs a stop_loss"
  ], ...
}
```

**`leakage_audit.py`** - did the backtest score skill or memory?

```text
$ python leakage_audit.py decisions.csv --cutoff 2026-07-01
pre-cutoff   n=120   mean=+0.6415% hit=71.7% t=5.19
post-cutoff  n=60    mean=-0.0377% hit=46.7% t=-0.21
pre better than post: t=3.08, one-sided p=0.0010
VERDICT: LEAKAGE LIKELY: pre-cutoff results are significantly better than post-cutoff
```

## ❓ Questions people ask

### Why does my LLM trading backtest look great before the model's training cutoff?

A backtest over dates before the model's training cutoff measures recall, not skill, because the model has already read what happened. Masking tickers, names and dates reduces but does not remove that leakage. Only post-cutoff results count as evidence, so forward-test the agent on paper going forward. Everything before the cutoff is at best a smoke test of the plumbing.
[More on this](plugins/agent-trading-guard/skills/llm-backtest-leakage/SKILL.md)

### How do I block a broker MCP tool call in Claude Code with a PreToolUse hook?

A PreToolUse hook blocks an MCP tool call when it exits with code 2, and its stderr goes back to the agent. A hook's allow does not override deny or ask rules. Hook matchers are regular expressions, so anchor them, for example `^mcp__broker-trade__.*$`.
[More on this](plugins/agent-trading-guard/skills/broker-mcp-servers/SKILL.md)

### Can prompt injection make an AI trading bot place bad orders?

Yes. A trading agent reads headlines, tweets and filings written by strangers, and any of them can contain instructions. As of November 2026 providers say prompt injection is not solved. Assume it will sometimes succeed: give the component that reads untrusted text no trade or transfer tools, and send every order through deterministic checks outside the model.
[More on this](plugins/agent-trading-guard/skills/prompt-injection-defense/SKILL.md)

### Is an LLM agent placing orders through a broker API algorithmic trading in India?

Yes, as of November 2026. An LLM agent placing orders through a broker API is algorithmic trading under SEBI's retail algo framework, which involves a static IP, algo IDs and a registration threshold on order rate. Whether SEBI's AI/ML guidelines for market participants have been finalised is not confirmed; press reports say not.
[More on this](plugins/agent-trading-guard/skills/agent-ops-audit/SKILL.md)

Answers come from the linked skills, checked in November and December 2026. Rules, fees and limits change, so confirm one before you rely on it.

## 🗂️ Repository layout

```text
.claude-plugin/marketplace.json          marketplace manifest
plugins/agent-trading-guard/
  .claude-plugin/plugin.json             plugin manifest
  skills/<skill>/SKILL.md                one folder per skill
  skills/<skill>/reference.md            sources and open questions
  skills/order-gate/scripts/order_gate.py
  skills/llm-backtest-leakage/scripts/leakage_audit.py
tests/validate_repo.py                   CI: manifests, frontmatter, links, scripts
```

## ⚠️ Disclaimer

This project is for **educational and engineering purposes only** and is **not
financial, investment or legal advice**. No guardrail makes an autonomous
trading agent safe on its own: start on paper accounts, keep broker-side
limits on, and keep a human able to stop it. Viprasol Tech is not affiliated
with Anthropic, OpenAI, OWASP, the MCP project, any broker or any regulator
mentioned here.

## 🤝 Contributing

Corrections with a link to the official source are the most valuable
contribution. See [CONTRIBUTING.md](CONTRIBUTING.md) and run
`python tests/validate_repo.py` before opening a PR. More free Claude Code
packs from Viprasol:
[claude-youtube-analytics-skills](https://github.com/Viprasol-Tech/claude-youtube-analytics-skills) ·
[claude-mt5-skills](https://github.com/Viprasol-Tech/claude-mt5-skills) ·
[claude-trading-risk-skills](https://github.com/Viprasol-Tech/claude-trading-risk-skills) ·
[claude-execution-tca-skills](https://github.com/Viprasol-Tech/claude-execution-tca-skills) ·
[claude-discord-bot-skills](https://github.com/Viprasol-Tech/claude-discord-bot-skills) ·
[claude-freqtrade-skills](https://github.com/Viprasol-Tech/claude-freqtrade-skills) ·
[claude-whatsapp-business-skills](https://github.com/Viprasol-Tech/claude-whatsapp-business-skills) ·
[claude-telegram-bot-skills](https://github.com/Viprasol-Tech/claude-telegram-bot-skills) ·
[claude-broker-api-skills](https://github.com/Viprasol-Tech/claude-broker-api-skills) ·
[claude-backtesting-skills](https://github.com/Viprasol-Tech/claude-backtesting-skills) ·
[claude-prediction-market-skills](https://github.com/Viprasol-Tech/claude-prediction-market-skills) ·
[claude-audio-editing-skills](https://github.com/Viprasol-Tech/claude-audio-editing-skills) ·
[claude-ml-trading-skills](https://github.com/Viprasol-Tech/claude-ml-trading-skills) ·
[claude-trading-skills](https://github.com/Viprasol-Tech/claude-trading-skills) ·
[claude-options-trading-skills](https://github.com/Viprasol-Tech/claude-options-trading-skills) ·
[claude-prop-firm-skills](https://github.com/Viprasol-Tech/claude-prop-firm-skills) ·
[claude-market-data-skills](https://github.com/Viprasol-Tech/claude-market-data-skills) ·
[claude-tradingview-automation-skills](https://github.com/Viprasol-Tech/claude-tradingview-automation-skills) ·
[claude-crypto-bot-skills](https://github.com/Viprasol-Tech/claude-crypto-bot-skills) ·
[claude-fintech-skills](https://github.com/Viprasol-Tech/claude-fintech-skills) ·
[claude-india-stack-skills](https://github.com/Viprasol-Tech/claude-india-stack-skills) ·
[claude-voice-agent-skills](https://github.com/Viprasol-Tech/claude-voice-agent-skills) ·
[claude-video-editing-skills](https://github.com/Viprasol-Tech/claude-video-editing-skills).

## 📬 Contact — Viprasol Tech Private Limited

Building an AI trading agent and want real risk controls around it? We
design and build trading systems, broker integrations and AI agents.

- 🌐 Website: [viprasol.com](https://viprasol.com)
- ✉️ Email: [support@viprasol.com](mailto:support@viprasol.com)
- 💬 Telegram: [t.me/viprasol_help](https://t.me/viprasol_help) · 📱 WhatsApp: +91 96336 52112
- 🐙 GitHub: [@Viprasol-Tech](https://github.com/Viprasol-Tech) · 💼 [LinkedIn](https://www.linkedin.com/in/viprasol/) · 𝕏 [@viprasol](https://twitter.com/viprasol)

## License

[MIT](LICENSE) © 2026 Viprasol Tech Private Limited
