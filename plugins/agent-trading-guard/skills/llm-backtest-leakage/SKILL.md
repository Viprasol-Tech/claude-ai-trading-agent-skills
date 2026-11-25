---
name: llm-backtest-leakage
description: Stop LLM trading backtests from scoring the model's memory instead of its judgement - training-data cutoffs (a backtest before the cutoff is contaminated), why masking tickers, names and dates does not remove the leak, post-cutoff evaluation, point-in-time (chronologically consistent) models, lookahead propensity tests, paper-trading forward tests, and a tested audit that compares pre- and post-cutoff results and scans prompts for leaked names and dates. Use when evaluating a TradingAgents-style or GPT/Claude trading strategy, reviewing a paper or demo that reports LLM trading returns, or designing an LLM backtest.
allowed-tools: Bash(python ${CLAUDE_SKILL_DIR}/scripts/leakage_audit.py *)
---

# Training-data leakage in LLM backtests

An LLM trained on text up to its cutoff has read what happened afterwards for
every date before the cutoff: earnings surprises, crashes, which stocks
doubled. Ask it about Nvidia in January 2023 and it can "predict" the rally
it already read about. A backtest over that period measures recall, not
skill. Facts checked November 2026; sources in `reference.md`.

## Tool

```bash
python ${CLAUDE_SKILL_DIR}/scripts/leakage_audit.py decisions.csv --cutoff 2026-07-01
python ${CLAUDE_SKILL_DIR}/scripts/leakage_audit.py decisions.csv --cutoff 2026-07-01 --names NVDA,Nvidia,"Jensen Huang" --scan-prompts
```

`decisions.csv`: `date,return[,prompt]`, one row per decision with its
realised return. The audit reports performance before and after the cutoff,
a Welch test of "pre-cutoff is better", the share of decisions before the
cutoff, and (with `--scan-prompts`) prompts that still contain the names,
dates or years you meant to remove. Verdicts:

- **NO EVIDENCE**: every decision predates the cutoff.
- **LEAKAGE LIKELY**: pre-cutoff results significantly beat post-cutoff.
- **WEAK**: fewer than 30 decisions on either side of the cutoff.
- otherwise: judge the strategy on the post-cutoff period only.

Exit code 1 for NO EVIDENCE, LEAKAGE LIKELY, WEAK or any prompt leak.
`--cutoff` is the first day the model cannot know: providers give cutoffs by
month, so for a "June 2026" cutoff pass `2026-07-01` (or later, as a buffer).

## Rules

1. **Know the cutoff** of the exact model version you test, from the
   provider's model page (Anthropic lists a "reliable knowledge cutoff" and a
   "training data cutoff" per model; OpenAI lists a knowledge cutoff). Use
   the later date, and the first day after that month. Re-check when the
   model version changes.
2. **Only post-cutoff results count as evidence.** Everything before is at
   best a smoke test of the plumbing.
3. **Masking is not a fix.** Replacing tickers, company names and dates with
   placeholders reduces but does not remove leakage: research finds models
   reconstruct entities and dates from little context, and that instructions
   to "ignore what you know after date X" fail. Masked prompts can also
   behave differently for other reasons (one study found anonymised headlines
   performed *better*). Treat masking as hygiene, not as proof.
4. **Forward-test**: run the agent on paper (or tiny size) going forward
   from today. That is the only period no current model has read.
5. **Point-in-time models** trained only on text before each date
   (chronologically consistent LLMs, monthly checkpoint families) let you
   backtest earlier periods honestly; they are research models, weaker than
   frontier models, but the comparison is fair.
6. **Look for the signature of memory**: performance that collapses at the
   cutoff, unusual accuracy on famous events, and explanations that cite
   facts not in the prompt are all warnings.
7. **Everything else from normal backtesting still applies**: point-in-time
   data, realistic fills and costs, counting all prompt and parameter
   variants tried (deflated Sharpe in claude-trading-skills).

## Reporting an LLM trading result honestly

State: model and version, its cutoff, the test window, how many decisions
fall after the cutoff, prompt variants tried, costs and fills, and the
post-cutoff numbers on their own. A chart that spans the cutoff without
marking it is misleading.
