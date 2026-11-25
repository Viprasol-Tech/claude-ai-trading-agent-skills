---
name: agent-ops-audit
description: Run an LLM trading agent like a production trading system - decision audit trail (inputs, model and prompt versions, tool calls, proposals, gate decisions, orders, fills), replay, monitoring and alerts, kill switch and deployment controls, cost and token budgets, model or prompt change management, paper-to-live promotion criteria, incident response, and what regulators already expect (FINRA supervision rules apply to GenAI, SEBI's retail algo framework covers API orders, SEC predictive analytics rule withdrawn, EU AI Act not high-risk by default). Use when taking an AI trading agent beyond a demo, setting up its logging and monitoring, or preparing for a client, compliance or post-incident review.
---

# Operating an AI trading agent

The model is the least predictable part of the system, so everything around
it must be observable, reversible and boring. Engineering guidance, not
legal advice; facts checked November 2026 (sources in `reference.md`).

## Audit trail: one record per decision

| Field | Why |
|---|---|
| decision id, timestamps (UTC) | join everything else |
| model name and version, temperature, prompt template version | reproduce and compare |
| inputs: data snapshot ids, news item ids, positions and prices given | what the model saw |
| tool calls and results | how it got there |
| proposal (structured), gate decision and reasons | what it wanted and why it was allowed or not |
| approval (auto / which human) | accountability |
| broker order ids, fills, fees | what actually happened |
| tokens and cost | budget control |

Store it append-only (write-once storage or a database table without
updates), keep raw inputs long enough to replay a decision, and redact
secrets and personal data before logging.

## Monitoring and alerts

- Orders and rejections per hour; a spike in gate rejections often means a
  confused or injected model.
- P&L against the daily limit; positions against caps; open orders older
  than expected.
- Model and data latency, error rates, token spend per decision and per day.
- Heartbeat: alert when the agent goes silent during market hours.
- Drift: daily comparison of decisions with a frozen baseline prompt on the
  same inputs.

## Controls

- **Kill switch** outside the model (close-only and halt), tested monthly.
- **Change management**: a new model version, prompt, tool or policy is a
  deployment: review, paper-test, then promote. Knight Capital lost over $460
  million in 2012 from a bad deployment that revived old order code; the SEC
  charged it under the market access rule. The lesson applies to prompts and
  models too.
- **Promotion criteria** from paper to live, written in advance: minimum
  post-cutoff/forward period, no gate breaches, costs and slippage measured,
  drawdown within plan. Start live at a fraction of the planned size.
- **Budgets**: token and money caps enforced by the harness; when exceeded,
  the agent stops and alerts.

## Incident response

1. Halt (kill switch), cancel open orders, confirm positions at the broker.
2. Preserve logs and the exact model, prompt and policy versions.
3. Replay the decisions that led to the incident.
4. Fix the control that should have stopped it (gate rule, tool permission,
   alert), not only the prompt.
5. Paper-test the fix before resuming.

## Regulation (November 2026)

- **US**: the SEC withdrew its proposed predictive data analytics rule in
  June 2025. FINRA Regulatory Notice 24-09 says its rules are technology
  neutral and apply to generative AI (supervision, communications,
  recordkeeping), without new requirements. Broker-dealers giving algorithms
  market access also fall under the SEC market access rule (15c3-5).
- **India**: an LLM agent placing orders through a broker API is algorithmic
  trading under SEBI's retail algo framework (static IP, algo IDs, a
  registration threshold on order rate; see claude-tradingview-automation-skills).
  SEBI consulted on AI/ML guidelines for market participants in 2025; check
  whether they have been finalised.
- **EU**: the AI Act's high-risk list (Annex III) covers credit scoring and
  insurance pricing, not trading, so a trading agent is not high-risk by
  default; MiFID II algorithmic trading rules still apply to investment firms.

## Checklist before live money

- [ ] Every decision reproducible from the audit trail.
- [ ] Alerts on rejections, P&L, silence, cost; owners on call.
- [ ] Kill switch tested; broker-side limits on.
- [ ] Change process for model, prompt, tools and policy.
- [ ] Forward/paper results after the model's training cutoff
      (`llm-backtest-leakage`).
- [ ] Applicable rules for your jurisdiction and account type checked.
