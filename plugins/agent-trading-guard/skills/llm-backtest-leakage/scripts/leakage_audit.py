#!/usr/bin/env python3
"""Audit an LLM trading backtest for look-ahead leakage from the model's training data.

Part of claude-ai-trading-agent-skills by Viprasol Tech Private Limited.

A model trained on data up to its cutoff has "seen" what happened before that
date: news outcomes, price paths, earnings surprises. Backtest decisions dated
before the cutoff are not evidence of skill. This tool:
  * splits decision results at the training cutoff and compares them,
  * tests whether the pre-cutoff edge is significantly better (Welch t-test),
  * optionally scans prompts that were meant to be anonymised for leaks:
    real tickers or names you list, calendar dates, and years.
A clean prompt scan does NOT make pre-cutoff results valid: models can
reconstruct masked entities and dates from context. Only post-cutoff
(or forward) results are evidence.

Decisions CSV: date (YYYY-MM-DD), return (decimal, e.g. 0.012 for +1.2%)[, prompt]

  python leakage_audit.py decisions.csv --cutoff 2025-03-01
  python leakage_audit.py decisions.csv --cutoff 2025-03-01 --names AAPL,Apple,Tim\\ Cook --scan-prompts
  python leakage_audit.py --self-test
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import statistics
import sys
from datetime import date

MONTHS = (r"(Jan(uary)?|Feb(ruary)?|Mar(ch)?|Apr(il)?|May|June?|July?|Aug(ust)?|Sep(t(ember)?)?"
          r"|Oct(ober)?|Nov(ember)?|Dec(ember)?)\b\.?")
DATE_RE = re.compile(
    r"(?<!\d)(19|20)\d\d[-/.]?(0[1-9]|1[0-2])[-/.]?(0[1-9]|[12]\d|3[01])(?!\d)"      # 2024-08-05, 20240805
    r"|(?<!\d)(19|20)\d\d[-/.](0?[1-9]|1[0-2])[-/.](0?[1-9]|[12]\d|3[01])(?!\d)"      # 2024/8/5
    r"|\b(0?[1-9]|[12]\d|3[01])(st|nd|rd|th)? " + MONTHS + r"\b"                       # 5 August
    r"|\b" + MONTHS + r" (0?[1-9]|[12]\d|3[01])(st|nd|rd|th)?\b",                      # August 5
    re.IGNORECASE)
# years 1950-2099 not inside longer numbers ("FY2024" matches; "1999 shares" and "2015.5" do not)
YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?![\d.,]\d)(?!\s*(shares|units|contracts|lots|bps|%))", re.IGNORECASE)
SHORT_YEAR_RE = re.compile(r"(?:\bFY|\bQ[1-4]\s*|')(\d\d)\b", re.IGNORECASE)    # FY24, Q3'24, '24


def stats(xs: list[float]) -> dict:
    n = len(xs)
    if n == 0:
        return {"n": 0}
    mean = statistics.fmean(xs)
    sd = statistics.stdev(xs) if n > 1 else 0.0
    return {"n": n, "mean": mean, "sd": sd, "hit": sum(x > 0 for x in xs) / n,
            "t": mean / (sd / math.sqrt(n)) if sd > 0 else float("nan")}


def welch(a: list[float], b: list[float]) -> tuple[float, float]:
    """Welch t statistic for mean(a) > mean(b) and a one-sided p-value (normal approximation)."""
    if len(a) < 2 or len(b) < 2:
        return float("nan"), float("nan")
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    if va + vb == 0:
        return float("nan"), float("nan")
    t = (statistics.fmean(a) - statistics.fmean(b)) / math.sqrt(va + vb)
    return t, 0.5 * math.erfc(t / math.sqrt(2))


def scan_prompt(text: str, names: list[str]) -> list[str]:
    hits = []
    for n in names:
        if len(n) <= 2:
            continue   # 1-2 character names ("A", "AI") match ordinary text; see short_names() warning
        if n and re.search(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", text, re.IGNORECASE):
            hits.append(f"name {n!r}")
    m = DATE_RE.search(text)
    if m:
        hits.append(f"date {m.group(0)!r}")
    else:
        y = YEAR_RE.search(text) or SHORT_YEAR_RE.search(text)
        if y:
            hits.append(f"year {y.group(0)!r}")
    return hits


def short_names(names: list[str]) -> list[str]:
    return [n for n in names if 0 < len(n) <= 2]


def audit(rows: list[tuple[date, float, str]], cutoff: date, names: list[str], scan: bool) -> dict:
    pre = [r for d, r, _ in rows if d < cutoff]
    post = [r for d, r, _ in rows if d >= cutoff]
    t, p = welch(pre, post)
    leaks = []
    if scan:
        for i, (d, _, text) in enumerate(rows):
            h = scan_prompt(text, names)
            if h:
                leaks.append((i, d, h))
    share_pre = len(pre) / len(rows) if rows else 0.0
    if not post:
        verdict = "NO EVIDENCE: every decision predates the training cutoff; the model may know the outcomes"
    elif len(post) < 30 or len(pre) < 30:
        verdict = (f"WEAK: {len(pre)} pre- and {len(post)} post-cutoff decisions; need at least 30 on each side "
                   "(the test uses a normal approximation)")
    elif not math.isnan(p) and p < 0.05:
        verdict = "LEAKAGE LIKELY: pre-cutoff results are significantly better than post-cutoff"
    else:
        verdict = "judge the strategy on the post-cutoff period only"
    return {"pre": stats(pre), "post": stats(post), "welch_t": t, "p_pre_better": p,
            "share_pre": share_pre, "leaks": leaks, "verdict": verdict}


def load(path: str) -> list[tuple[date, float, str]]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for i, r in enumerate(csv.DictReader(fh), start=2):
            try:
                d = date.fromisoformat(r["date"].strip()[:10])
                x = float(r["return"])
                if not math.isfinite(x):
                    raise ValueError("non-finite return")
            except (KeyError, ValueError) as exc:
                raise ValueError(f"line {i}: need date and return ({exc})") from None
            out.append((d, x, r.get("prompt") or ""))
    if not out:
        raise ValueError("no rows")
    return out


def _self_test() -> None:
    import random
    rng = random.Random(3)
    # leaked: strong edge before the cutoff, none after
    rows = [(date(2024, 1, 1 + i % 28), rng.gauss(0.004, 0.01), "") for i in range(200)]
    rows += [(date(2025, 6, 1 + i % 28), rng.gauss(0.0, 0.01), "") for i in range(200)]
    r = audit(rows, date(2025, 3, 1), [], False)
    assert r["verdict"].startswith("LEAKAGE LIKELY") and r["p_pre_better"] < 0.01, r
    # same edge both sides: no leakage signal
    rows2 = [(d, rng.gauss(0.002, 0.01), "") for d, _, _ in rows]
    assert not audit(rows2, date(2025, 3, 1), [], False)["verdict"].startswith("LEAKAGE"), audit(rows2, date(2025, 3, 1), [], False)
    # everything before the cutoff
    assert audit(rows[:200], date(2025, 3, 1), [], False)["verdict"].startswith("NO EVIDENCE")
    assert audit(rows[:220], date(2024, 1, 15), [], False)["post"]["n"] > 0
    # prompt scan: names, dates and years leak; anonymised prompt is clean
    assert scan_prompt("Company A beat estimates in Q3 of year T", ["AAPL", "Apple"]) == []
    assert "name 'Apple'" in scan_prompt("apple's iPhone sales rose", ["AAPL", "Apple"])[0]
    assert scan_prompt("Pineapple prices rose", ["Apple"]) == []
    assert any("date" in h for h in scan_prompt("On 2024-08-05 markets fell", []))
    assert any("year" in h for h in scan_prompt("Guidance for 2025 was raised", []))
    assert any("date" in h for h in scan_prompt("on 5 August 2024 the VIX spiked", []))
    assert any("year" in h for h in scan_prompt("FY2024 revenue grew", []))
    assert any("year" in h for h in scan_prompt("strong Q3'24 margins", []))
    assert any("date" in h for h in scan_prompt("on 20240805 the yen carry trade unwound", []))
    assert any("date" in h for h in scan_prompt("after the August 5 selloff", []))
    assert scan_prompt("bought 1999 shares at 2015.5", []) == []
    assert scan_prompt("24 margins, 3 maybe, 12 decks", []) == []           # not months
    assert any("year" in h for h in scan_prompt("guidance for 2050", []))
    assert scan_prompt("Company A in year T", ["A", "T", "AI"]) == [] and short_names(["A", "AI", "AAPL"]) == ["A", "AI"]
    small = [(date(2024, 1, 2), 0.05, "")] * 3 + [(date(2026, 8, 1 + i % 28), 0.0001 * (i % 3 - 1), "") for i in range(40)]
    assert audit(small, date(2026, 7, 1), [], False)["verdict"].startswith("WEAK")
    print("leakage_audit self-test passed")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Audit an LLM backtest for training-data look-ahead")
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--cutoff", type=date.fromisoformat, help="Model training-data cutoff, YYYY-MM-DD")
    ap.add_argument("--names", default="", help="Comma-separated tickers/names that anonymised prompts must not contain")
    ap.add_argument("--scan-prompts", action="store_true", help="Scan the prompt column for leaks")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        _self_test()
        return 0
    if not a.csv or not a.cutoff:
        ap.print_help()
        return 2
    try:
        rows = load(a.csv)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    names = [n.strip() for n in a.names.split(",") if n.strip()]
    for n in short_names(names):
        print(f"warning: name {n!r} is too short to scan reliably (it matches ordinary words); skipped")
    r = audit(rows, a.cutoff, names, a.scan_prompts)
    for label in ("pre", "post"):
        s = r[label]
        if s["n"]:
            print(f"{label + '-cutoff':12} n={s['n']:<5} mean={s['mean']:+.4%} hit={s['hit']:.1%} t={s['t']:.2f}")
        else:
            print(f"{label + '-cutoff':12} n=0")
    print(f"share of decisions before the cutoff: {r['share_pre']:.0%}")
    if not math.isnan(r["welch_t"]):
        print(f"pre better than post: t={r['welch_t']:.2f}, one-sided p={r['p_pre_better']:.4f}")
    for i, d, h in r["leaks"][:20]:
        print(f"prompt leak row {i + 2} ({d}): {', '.join(h)}")
    if len(r["leaks"]) > 20:
        print(f"... {len(r['leaks']) - 20} more prompt leaks")
    print("VERDICT:", r["verdict"])
    return 1 if r["verdict"].startswith(("LEAKAGE", "NO EVIDENCE", "WEAK")) or r["leaks"] else 0


if __name__ == "__main__":
    sys.exit(main())
