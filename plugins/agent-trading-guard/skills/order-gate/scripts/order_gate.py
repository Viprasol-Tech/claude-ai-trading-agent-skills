#!/usr/bin/env python3
"""Deterministic order gate for LLM trading agents: the model proposes, this code decides.

Part of claude-ai-trading-agent-skills by Viprasol Tech Private Limited.

Every order an agent proposes passes through `check(order, policy, state, now)`
before it reaches a broker. The gate never asks the model anything: it applies
fixed rules from a policy file and the current account state, and returns
ALLOW or REJECT with reasons. It FAILS CLOSED: a missing or malformed policy
or state field, an unknown kill-switch value or a time without a time zone
rejects the order.

Positions are judged at their worst case including working (open) orders, so
a series of "reducing" sells cannot flip a long into a short. Orders that
reduce risk still pass when risk limits are hit, unless the kill switch is
"halt".

  python order_gate.py --policy policy.json --state state.json --order '{"symbol":"AAPL","side":"buy","qty":"10",...}'
  python order_gate.py --example-policy > policy.json
  python order_gate.py --self-test

Exit code 0 = ALLOW, 1 = REJECT, 2 = bad input. Standard library only.
Run check -> submit -> state update under one lock in your service, so two
proposals cannot both pass against the same state.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, time, timezone
from decimal import Decimal, DecimalException

ORDER_FIELDS = {"symbol", "side", "qty", "type", "limit_price", "stop_loss", "client_order_id", "reason"}
CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,40}$")
INT_TEXT = re.compile(r"^[0-9]{1,12}$")
PRICE_TEXT = re.compile(r"^[0-9]{1,12}(\.[0-9]{1,10})?$")
KILL_VALUES = {"off", "close_only", "halt"}

EXAMPLE_POLICY = {
    "symbols": ["AAPL", "MSFT", "SPY"],
    "long_only": True,
    "allow_market_orders": False,
    "max_order_qty": "100",
    "max_order_notional": "10000",
    "max_position_qty": {"default": "200", "SPY": "300"},
    "max_orders_per_day": 20,
    "max_reducing_orders_per_day": 40,
    "daily_loss_limit": "500",
    "price_band_pct": "2",
    "require_stop_for_new_risk": True,
    "max_stop_distance_pct": "5",
    "trading_window_utc": ["14:35", "20:55"],
    "weekdays_only": True,
}
STATE_KEYS = {"positions": dict, "open_orders": list, "prices": dict, "orders_today": int,
              "reducing_orders_today": int, "pnl_today": (str, int, float), "recent_client_ids": list,
              "kill_switch": str}


class Bad(ValueError):
    pass


def num(v, what: str, integer: bool = False) -> Decimal:
    """Strict number: JSON int/float, or plain digit strings. No exponents, signs, spaces or unicode digits."""
    if isinstance(v, bool):
        raise Bad(f"{what} must be a number")
    if isinstance(v, int):
        d = Decimal(v)
    elif isinstance(v, float):
        if not math.isfinite(v):
            raise Bad(f"{what} must be finite")
        d = Decimal(repr(v))
    elif isinstance(v, str) and (INT_TEXT if integer else PRICE_TEXT).fullmatch(v):
        d = Decimal(v)
    else:
        raise Bad(f"{what} must be a plain {'whole ' if integer else ''}number, got {v!r}")
    if integer:
        if d != d.to_integral_value():
            raise Bad(f"{what} must be a whole number")
        d = d.quantize(Decimal(1))
    return d


def signed(v, what: str) -> Decimal:
    """Signed decimal from trusted state (positions, P&L)."""
    if isinstance(v, str) and v.startswith("-"):
        return -num(v[1:], what)
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0:
        return -num(-v, what)
    return num(v, what)


def validate_policy(p: dict) -> list[str]:
    errs = []
    if not isinstance(p, dict):
        return ["policy must be an object"]
    if not (isinstance(p.get("symbols"), list) and p["symbols"] and all(isinstance(s, str) for s in p["symbols"])):
        errs.append("policy.symbols must be a non-empty list of strings")
    caps = p.get("max_position_qty")
    if not (isinstance(caps, dict) and "default" in caps):
        errs.append("policy.max_position_qty must be an object with a 'default'")
    for k in ("max_order_qty", "max_order_notional", "daily_loss_limit", "price_band_pct", "max_stop_distance_pct"):
        try:
            num(p.get(k), f"policy.{k}")
        except Bad as exc:
            errs.append(str(exc))
    for k in ("max_orders_per_day", "max_reducing_orders_per_day"):
        if not (isinstance(p.get(k), int) and not isinstance(p.get(k), bool) and p[k] >= 0):
            errs.append(f"policy.{k} must be a whole number")
    w = p.get("trading_window_utc")
    try:
        if not (isinstance(w, list) and len(w) == 2):
            raise ValueError
        time.fromisoformat(w[0]), time.fromisoformat(w[1])
    except (ValueError, TypeError):
        errs.append('policy.trading_window_utc must be ["HH:MM", "HH:MM"] (UTC)')
    for k in ("long_only", "allow_market_orders", "require_stop_for_new_risk", "weekdays_only"):
        if not isinstance(p.get(k), bool):
            errs.append(f"policy.{k} must be true or false")
    return errs


def validate_state(s: dict) -> list[str]:
    if not isinstance(s, dict):
        return ["state must be an object"]
    errs = [f"state.{k} missing or not {t.__name__ if isinstance(t, type) else 'a number'}"
            for k, t in STATE_KEYS.items() if k not in s or not isinstance(s[k], t) or isinstance(s[k], bool)]
    if "kill_switch" in s and s.get("kill_switch") not in KILL_VALUES:
        errs.append(f"state.kill_switch {s.get('kill_switch')!r} is not one of {sorted(KILL_VALUES)}")
    if isinstance(s.get("recent_client_ids"), list) and not all(isinstance(x, str) for x in s["recent_client_ids"]):
        errs.append("state.recent_client_ids must be a list of strings")
    if isinstance(s.get("open_orders"), list):
        for o in s["open_orders"]:
            if not (isinstance(o, dict) and isinstance(o.get("symbol"), str) and o.get("side") in ("buy", "sell")):
                errs.append("state.open_orders entries need symbol, side and qty")
                break
    return errs


def in_window(now: datetime, window: list[str]) -> bool:
    t0, t1 = (time.fromisoformat(x) for x in window)
    t = now.astimezone(timezone.utc).time()
    return t0 <= t <= t1 if t0 <= t1 else (t >= t0 or t <= t1)    # windows may cross midnight UTC


def check(order: dict, policy: dict, state: dict, now: datetime) -> tuple[bool, list[str], dict]:
    """Return (allowed, reasons, normalised order). Pure function: no I/O. Fails closed."""
    if not isinstance(now, datetime) or now.tzinfo is None:
        return False, ["now must be a time-zone-aware datetime"], {}
    errs = validate_policy(policy) + validate_state(state)
    if errs:
        return False, errs, {}
    if state["kill_switch"] == "halt":
        return False, ["kill switch: halt"], {}
    reasons: list[str] = []
    if not isinstance(order, dict):
        return False, ["order must be a JSON object"], {}
    extra = set(order) - ORDER_FIELDS
    if extra:
        reasons.append(f"unknown fields {sorted(extra)} (the model may not invent parameters)")
    sym, side, otype = order.get("symbol"), order.get("side"), order.get("type", "limit")
    try:
        qty = num(order.get("qty"), "qty", integer=True)
        limit = num(order["limit_price"], "limit_price") if order.get("limit_price") is not None else None
        stop = num(order["stop_loss"], "stop_loss") if order.get("stop_loss") is not None else None
        pos = signed(state["positions"].get(sym, 0), "position") if isinstance(sym, str) else Decimal(0)
        pend_buy = sum((num(o.get("qty"), "open order qty") for o in state["open_orders"]
                        if o["symbol"] == sym and o["side"] == "buy"), Decimal(0))
        pend_sell = sum((num(o.get("qty"), "open order qty") for o in state["open_orders"]
                         if o["symbol"] == sym and o["side"] == "sell"), Decimal(0))
        ref = num(state["prices"][sym], "reference price") if isinstance(sym, str) and sym in state["prices"] else None
        pnl = signed(state["pnl_today"], "pnl_today")
    except (Bad, DecimalException) as exc:
        return False, reasons + [str(exc)], {}
    if not isinstance(sym, str) or sym not in policy["symbols"]:
        reasons.append(f"symbol {sym!r} not on the allow-list")
    elif sym not in state["positions"]:
        reasons.append(f"no position snapshot for {sym}: the broker state must list it (0 when flat)")
    if side not in ("buy", "sell"):
        reasons.append(f"side must be buy or sell, got {side!r}")
    if otype not in ("limit", "market"):
        reasons.append(f"type must be limit or market, got {otype!r}")
    if qty <= 0:
        reasons.append("qty must be positive")
    cid = order.get("client_order_id")
    if not isinstance(cid, str) or not CLIENT_ID.match(cid):
        reasons.append("client_order_id must be 8-40 letters, digits, - or _")
    elif cid in set(state["recent_client_ids"]):
        reasons.append(f"duplicate client_order_id {cid} (replayed proposal)")
    if reasons:
        return False, reasons, {}

    # worst-case positions including working orders: a sell can only reduce what is not already being sold
    if side == "buy":
        worst = pos + pend_buy + qty
        reduces = pos < 0 and worst <= 0
    else:
        worst = pos - pend_sell - qty
        reduces = pos > 0 and worst >= 0
    exposure = max(abs(pos + pend_buy + (qty if side == "buy" else 0)), abs(pos - pend_sell - (qty if side == "sell" else 0)))

    if state["kill_switch"] == "close_only" and not reduces:
        reasons.append("kill switch: close-only, order adds risk")
    if otype == "market" and not policy["allow_market_orders"]:
        reasons.append("market orders disabled by policy")
    if otype == "limit" and limit is None:
        reasons.append("limit order without limit_price")
    if limit is not None and limit <= 0:
        reasons.append("limit_price must be positive")
    if ref is None or ref <= 0:
        reasons.append("no fresh reference price for the symbol")
    elif limit is not None and limit > 0:
        band = num(policy["price_band_pct"], "price_band_pct") / 100
        if abs(limit - ref) / ref > band:
            reasons.append(f"limit {limit} more than {band * 100}% from reference {ref}")
    price = limit if limit is not None else ref
    if qty > num(policy["max_order_qty"], "max_order_qty"):
        reasons.append(f"qty {qty} above max_order_qty")
    if price is not None and price > 0 and qty * price > num(policy["max_order_notional"], "max_order_notional"):
        reasons.append(f"notional {format(qty * price, 'f')} above max_order_notional")
    if reduces:
        if state["reducing_orders_today"] >= policy["max_reducing_orders_per_day"]:
            reasons.append("max_reducing_orders_per_day reached")
    else:
        caps = policy["max_position_qty"]
        cap = num(caps.get(sym, caps["default"]), "max_position_qty")
        if exposure > cap:
            reasons.append(f"worst-case position {format(exposure, 'f')} (incl. open orders) above limit {cap}")
        if policy["long_only"] and pos - pend_sell - (qty if side == "sell" else 0) < 0:
            reasons.append("short positions not allowed (long_only), counting open sell orders")
        if state["orders_today"] >= policy["max_orders_per_day"]:
            reasons.append("max_orders_per_day reached")
        if pnl <= -num(policy["daily_loss_limit"], "daily_loss_limit"):
            reasons.append(f"daily loss limit reached (pnl {pnl})")
        if policy["require_stop_for_new_risk"]:
            if stop is None:
                reasons.append("new risk needs a stop_loss")
            elif price is not None and price > 0:
                wrong_side = stop >= price if side == "buy" else stop <= price
                dist = abs(price - stop) / price * 100
                if wrong_side:
                    reasons.append(f"stop_loss {stop} on the wrong side of {price}")
                elif dist > num(policy["max_stop_distance_pct"], "max_stop_distance_pct"):
                    reasons.append(f"stop {dist:.2f}% away, above max_stop_distance_pct")
        if not in_window(now, policy["trading_window_utc"]):
            reasons.append("outside the trading window")
        if policy["weekdays_only"] and now.astimezone(timezone.utc).weekday() >= 5:
            reasons.append("weekend")
    normalised = {"symbol": sym, "side": side, "qty": format(qty, "f"), "type": otype,
                  "limit_price": None if limit is None else format(limit, "f"),
                  "stop_loss": None if stop is None else format(stop, "f"),
                  "client_order_id": cid, "reduces_risk": reduces}
    return (not reasons), reasons, normalised


def _self_test() -> None:
    pol = json.loads(json.dumps(EXAMPLE_POLICY))
    st = {"positions": {"AAPL": "50"}, "open_orders": [], "prices": {"AAPL": "180", "MSFT": "400", "SPY": "600"},
          "orders_today": 3, "reducing_orders_today": 0, "pnl_today": "-120",
          "recent_client_ids": ["agent-0001"], "kill_switch": "off"}
    now = datetime(2026, 11, 24, 15, 0, tzinfo=timezone.utc)   # Tuesday 15:00 UTC
    good = {"symbol": "AAPL", "side": "buy", "qty": "10", "type": "limit", "limit_price": "180.50",
            "stop_loss": "176", "client_order_id": "agent-0002", "reason": "breakout"}
    ok, why, norm = check(good, pol, st, now)
    assert ok and not why and norm["reduces_risk"] is False, why

    def rej(order=None, state=None, policy=None, at=None, **kw):
        o = {**(order or good), **kw}
        ok, why, _ = check({k: v for k, v in o.items() if v is not ...}, policy or pol, state or st, at or now)
        assert not ok, (kw, why)
        return " ".join(why)

    assert "allow-list" in rej(symbol="TSLA")
    assert "allow-list" in rej(symbol="AAPL ")
    assert "unknown fields" in rej(leverage=50)
    assert "duplicate" in rej(client_order_id="agent-0001")
    assert "market orders" in rej(type="market", limit_price=None)
    assert "more than" in rej(limit_price="200")
    assert "max_order_qty" in rej(qty="150")
    assert "max_order_notional" in rej(qty="60")
    for bad_qty in ("1.5", "1e2", "1E1", " 10 ", "+10", "1_0", "١٠", True, [10], "NaN", float("inf")):
        assert "qty" in rej(qty=bad_qty), bad_qty
    assert "needs a stop_loss" in rej(stop_loss=...)
    assert "wrong side" in rej(stop_loss="181")
    assert "wrong side" in rej(stop_loss="180.50")
    assert "max_stop_distance" in rej(stop_loss="150")
    assert "worst-case position 205" in rej(state={**st, "positions": {"AAPL": "150"}}, qty="55")
    # working orders count: open buys toward the cap, open sells against "reducing"
    assert "worst-case position" in rej(state={**st, "open_orders": [{"symbol": "AAPL", "side": "buy", "qty": "145"}]})
    flat_close = {**good, "side": "sell", "qty": "50", "stop_loss": None, "client_order_id": "agent-0010"}
    cs = {**st, "kill_switch": "close_only"}
    assert check(flat_close, pol, cs, now)[0]
    cs2 = {**cs, "open_orders": [{"symbol": "AAPL", "side": "sell", "qty": "50"}]}
    assert "close-only" in rej(order=flat_close, state=cs2)          # second "close" would flip short
    # long_only and flips
    assert "long_only" in rej(side="sell", qty="60", stop_loss="184")
    ok, why, norm = check({**good, "side": "sell", "qty": "80", "stop_loss": "184", "client_order_id": "agent-0008"},
                          {**pol, "long_only": False}, st, now)
    assert norm.get("reduces_risk") is False
    # daily loss blocks new risk but not reductions
    st_loss = {**st, "pnl_today": "-600"}
    assert check({**flat_close, "qty": "20"}, pol, st_loss, now)[0]
    assert "daily loss" in rej(state=st_loss, client_order_id="agent-0004")
    # kill switch fails closed on unknown values; halt blocks even closes
    for k in ("Halt", "HALT", "on", "close-only", None, True, 1):
        assert "kill_switch" in rej(state={**st, "kill_switch": k}), k
    assert "halt" in rej(order=flat_close, state={**st, "kill_switch": "halt"})
    # missing or malformed state fails closed
    for key in STATE_KEYS:
        assert key in rej(state={k: v for k, v in st.items() if k != key}), key
    assert "recent_client_ids" in rej(state={**st, "recent_client_ids": "agent-0001"})
    # malformed policy fails closed
    assert "symbols" in rej(policy={**pol, "symbols": "AAPL,MSFT"}, symbol="AAP")
    assert "max_position_qty" in rej(policy={**pol, "max_position_qty": 200})
    assert "trading_window" in rej(policy={k: v for k, v in pol.items() if k != "trading_window_utc"})
    # time: naive rejected, window, weekend, window across midnight
    assert "time-zone" in rej(at=datetime(2026, 11, 24, 15, 0))
    assert "window" in rej(at=datetime(2026, 11, 24, 21, 30, tzinfo=timezone.utc))
    assert "weekend" in rej(at=datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc))
    night = {**pol, "trading_window_utc": ["22:00", "02:00"]}
    assert check(good, night, st, datetime(2026, 11, 24, 23, 30, tzinfo=timezone.utc))[0]
    assert not check(good, night, st, datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc))[0]
    # missing price blocks; JSON numbers accepted; output has no exponent
    assert "reference price" in rej(state={**st, "prices": {}})
    assert "position snapshot" in rej(state={**st, "positions": {}})         # empty broker reply is not "flat"
    ok, _, norm = check({**good, "qty": 10, "limit_price": 180.5, "stop_loss": 176, "client_order_id": "agent-0011"}, pol, st, now)
    assert ok and norm["qty"] == "10" and norm["limit_price"] == "180.5"
    assert "qty" in rej(qty="9" * 40)
    print("order_gate self-test passed")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic order gate for LLM trading agents")
    ap.add_argument("--policy")
    ap.add_argument("--state")
    ap.add_argument("--order", help="Order JSON text, or @file.json")
    ap.add_argument("--now", help="ISO time with offset (default: current UTC time)")
    ap.add_argument("--example-policy", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        _self_test()
        return 0
    if a.example_policy:
        print(json.dumps(EXAMPLE_POLICY, indent=2))
        return 0
    if not (a.policy and a.state and a.order):
        ap.print_help()
        return 2

    def no_constants(name: str):
        raise ValueError(f"{name} is not allowed")

    try:
        def load(text: str):
            raw = open(text[1:], encoding="utf-8-sig").read() if text.startswith("@") else text
            return json.loads(raw, parse_constant=no_constants)
        policy = load("@" + a.policy)
        state = load("@" + a.state)
        order = load(a.order)
        now = datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc)
        ok, why, norm = check(order, policy, state, now)
    except (ValueError, OSError, DecimalException, TypeError, AttributeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"decision": "ALLOW" if ok else "REJECT", "reasons": why, "order": norm}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
