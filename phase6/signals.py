"""Signal filters for Phase 6 research.

Variants (all evaluated on the same triggers, plans, costs and exits):
- V3: reference Balanced Fresh Pullback V3 filter (from the private
  experimental repo), using the decoded rules in fresh_pullback_v3_exp.py and
  fresh_pullback_v2_exp.py. One V3 sub-gate (psl.entry_timing_check) could not
  be read in full; this is noted as a limitation.
- C1: V3 pullback/confirmation/chase gates + strict H4=H1=M15 alignment +
  unmitigated FVG entry zone + HTF premium/discount filter.
- C2: C1 + liquidity sweep required in the last 16 M15 bars.

No production code is imported. No variant is tuned on the test data.
"""

from __future__ import annotations

from bisect import bisect_right
from typing import Any, Dict, List, Optional

from . import smc_phase6 as smc
from .config import (
    ATR_PERIOD, DISPLACEMENT_BODY_ATR, FVG_MAX_AGE_BARS, OB_MAX_AGE_BARS,
    RECENT_BREAK_BARS, SPECS, TP_R_MULTIPLES, V3,
)

VARIANTS = ("V3", "V3_ALIGN", "V3_FVG", "V3_PD", "V3_SWEEP", "C1")
STRICT = ("V3_ALIGN", "V3_FVG", "V3_PD", "V3_SWEEP", "C1")


def prepare(symbol: str, data: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    m15, h1, h4 = data["m15"], data["h1"], data["h4"]
    m15_s = smc.detect_structure(m15)
    h1_s = smc.detect_structure(h1)
    h4_s = smc.detect_structure(h4)
    fvgs = smc.detect_fvgs(m15)
    obs = smc.detect_order_blocks(m15, m15_s["events"])
    # Mark displacement on each M15 structure event (body >= 0.5 ATR at break bar).
    for ev in m15_s["events"]:
        j = ev["index"]
        body = abs(m15[j]["close"] - m15[j]["open"])
        a = smc.atr(m15, j, ATR_PERIOD)
        ev["displacement"] = bool(a > 0 and body >= DISPLACEMENT_BODY_ATR * a)
    return {
        "symbol": symbol, "data": data,
        "m15": m15, "h1": h1, "h4": h4,
        "m15_s": m15_s, "h1_s": h1_s, "h4_s": h4_s,
        "fvgs": fvgs, "obs": obs,
        "h1_times": [b["open_time"] for b in h1],
        "h4_times": [b["open_time"] for b in h4],
        "m15_event_indices": [e["index"] for e in m15_s["events"]],
    }


def _latest_event(ctx: Dict[str, Any], i: int) -> Optional[Dict[str, Any]]:
    events = ctx["m15_s"]["events"]
    idx = bisect_right(ctx["m15_event_indices"], i) - 1
    if idx < 0:
        return None
    ev = events[idx]
    if i - ev["index"] >= RECENT_BREAK_BARS:
        return None
    return ev


def _pick_zone(ctx: Dict[str, Any], i: int, direction: str, require_fvg: bool) -> Optional[Dict[str, Any]]:
    m15 = ctx["m15"]
    want = "bullish" if direction == "bullish" else "bearish"
    best = None
    for f in ctx["fvgs"]:
        if f["direction"] != want or f["confirm_index"] > i:
            continue
        if i - f["confirm_index"] > FVG_MAX_AGE_BARS:
            continue
        if not smc.unmitigated_fvg(m15, f, i):
            continue
        if best is None or f["confirm_index"] >= best["confirm_index"]:
            best = {"zone_low": f["zone_low"], "zone_high": f["zone_high"],
                    "entry": f["zone_high"] if direction == "bullish" else f["zone_low"],
                    "confirm_index": f["confirm_index"], "kind": "FVG"}
    if best is not None or require_fvg:
        return best
    for ob in ctx["obs"]:
        if ob["direction"] != want or ob["confirm_index"] > i:
            continue
        if i - ob["confirm_index"] > OB_MAX_AGE_BARS:
            continue
        if not smc.unbroken_order_block(m15, ob, i):
            continue
        if best is None or ob["confirm_index"] >= best["confirm_index"]:
            best = {"zone_low": ob["zone_low"], "zone_high": ob["zone_high"],
                    "entry": ob["zone_high"] if direction == "bullish" else ob["zone_low"],
                    "confirm_index": ob["confirm_index"], "kind": "OB"}
    return best


def _tested_zone(last: Dict[str, Any], direction: str, zone: Dict[str, Any], a: float) -> bool:
    zl, zh = zone["zone_low"], zone["zone_high"]
    if direction == "bullish":
        return last["low"] <= zh + 0.25 * a and last["low"] >= zl - 0.50 * a
    return last["high"] >= zl - 0.25 * a and last["high"] <= zh + 0.50 * a


def _renewed_confirmation(bars: List[Dict[str, Any]], i: int, direction: str,
                          zone: Dict[str, Any], a: float) -> bool:
    last, prev = bars[i], bars[i - 1]
    o, h, l, c = last["open"], last["high"], last["low"], last["close"]
    rng = h - l
    body_ratio = abs(c - o) / rng if rng > 0 else 0.0
    close_pos = (c - l) / rng if rng > 0 else 0.0
    zl, zh = zone["zone_low"], zone["zone_high"]
    if direction == "bullish":
        close_dir = c > o
        strong = close_pos >= V3["close_position_min"]
        fresh = prev["close"] > zh + V3["fresh_threshold_atr"] * a
    else:
        close_dir = c < o
        strong = close_pos <= (1.0 - V3["close_position_min"])
        fresh = prev["close"] < zl - V3["fresh_threshold_atr"] * a
    return bool(close_dir and body_ratio >= V3["body_ratio_min"] and strong and fresh
                and _tested_zone(last, direction, zone, a))


def _pullback(bars: List[Dict[str, Any]], i: int, direction: str, zone: Dict[str, Any],
              a: float, break_close: Optional[float]) -> bool:
    last = bars[i]
    if break_close is None:
        return False
    zl, zh = zone["zone_low"], zone["zone_high"]
    if direction == "bullish":
        depth = (break_close - last["low"]) / a
        tested = last["low"] <= zh + 0.25 * a and last["low"] >= zl - 0.50 * a
    else:
        depth = (last["high"] - break_close) / a
        tested = last["high"] >= zl - 0.25 * a and last["high"] <= zh + 0.50 * a
    return bool(tested and V3["min_pullback_depth"] <= depth <= V3["max_pullback_depth"])


def _no_chase(bars: List[Dict[str, Any]], i: int, zone: Dict[str, Any], a: float) -> bool:
    return abs(bars[i]["close"] - zone["entry"]) / a <= V3["max_chase_atr"]


def _digits(tick: float) -> int:
    d = 0
    while tick < 1 and d < 10:
        tick *= 10
        d += 1
    return d


def build_plan(ctx: Dict[str, Any], direction: str, zone: Dict[str, Any], a: float,
               price: float, i: int) -> Dict[str, Any]:
    """Shared plan builder for every variant, following repo targets.py.

    Entry = zone midpoint. Stop = beyond the zone by the spec ATR buffer.
    Targets = nearest confirmed swing levels beyond entry, each at or above
    the minimum gross R:R, first three levels. Allocation 40/40/20.
    """
    symbol = ctx["symbol"]
    spec = SPECS[symbol]
    digits = _digits(spec.tick_size)
    zl, zh = sorted((zone["zone_low"], zone["zone_high"]))
    if zl == zh:
        return {"ok": False, "reason": "zero_width_zone"}
    entry = (zl + zh) / 2.0
    buf = spec.atr_stop_buffer * a
    if direction == "bullish":
        sl = zl - buf
        risk = entry - sl
    else:
        sl = zh + buf
        risk = sl - entry
    if risk <= 0:
        return {"ok": False, "reason": "invalid_stop"}
    cost_price = spec.spread_price + 2.0 * spec.slippage_ticks * spec.tick_size
    # Candidate levels: confirmed M15 swing highs/lows known at bar i.
    cands = set()
    for key in ("swing_highs", "swing_lows"):
        for sw in ctx["m15_s"][key]:
            if sw["confirm_index"] <= i:
                cands.add(round(sw["price"], digits))
    ordered = sorted(cands, key=lambda p: abs(p - entry))
    used = []
    for p in ordered:
        if direction == "bullish" and not (p > entry):
            continue
        if direction == "bearish" and not (p < entry):
            continue
        rr = abs(p - entry) / risk
        if rr >= spec.min_gross_rr:
            used.append((p, rr))
        if len(used) == 3:
            break
    if len(used) < 3:
        return {"ok": False, "reason": "insufficient_tp_targets"}
    entry_r = round(entry, digits)
    sl_r = round(sl, digits)
    risk_r = round(abs(entry_r - sl_r), digits)
    if risk_r <= 0:
        return {"ok": False, "reason": "invalid_stop"}
    tps, rrs = [], []
    for p, _ in used:
        tp = round(p, digits)
        rr = round(abs(tp - entry_r) / risk_r, 4)
        if rr < spec.min_gross_rr:
            return {"ok": False, "reason": "weak_entry_net_rr"}
        tps.append(tp)
        rrs.append(rr)
    blended = (rrs[0] * 0.40 + rrs[1] * 0.40 + rrs[2] * 0.20)
    if blended < spec.min_gross_rr:
        return {"ok": False, "reason": "blended_rr_below_minimum"}
    net_rr_tp1 = (rrs[0] * risk_r - cost_price) / (risk_r + cost_price)
    if net_rr_tp1 < spec.min_net_rr:
        return {"ok": False, "reason": "weak_entry_net_rr", "net_rr_tp1": round(net_rr_tp1, 3)}
    return {
        "ok": True, "entry": entry_r, "stop_loss": sl_r,
        "tp1": tps[0], "tp2": tps[1], "tp3": tps[2],
        "rr1": rrs[0], "rr2": rrs[1], "rr3": rrs[2],
        "allocation": [0.40, 0.40, 0.20],
        "risk": risk_r, "cost_price": cost_price, "cost_R": cost_price / risk_r,
        "net_rr_tp1": round(net_rr_tp1, 3), "zone_kind": zone["kind"],
        "zone_low": zl, "zone_high": zh, "price": price,
    }


def evaluate_at(ctx: Dict[str, Any], i: int) -> Dict[str, Any]:
    """Evaluate bar i for every variant. No look-ahead."""
    symbol = ctx["symbol"]
    m15 = ctx["m15"]
    if i < 1 or i >= len(m15):
        return {"trigger": False, "variants": {}}
    t_close = m15[i]["open_time"] + 900
    h1_idx = bisect_right(ctx["h1_times"], t_close - 3600) - 1
    h4_idx = bisect_right(ctx["h4_times"], t_close - 14400) - 1
    if h1_idx < 60 or h4_idx < 40:
        return {"trigger": False, "variants": {}}
    ev = _latest_event(ctx, i)
    if ev is None:
        return {"trigger": False, "variants": {}}
    direction = "bullish" if ev["direction"] == "up" else "bearish"
    label = "BULLISH" if direction == "bullish" else "BEARISH"
    a = smc.atr(m15, i, ATR_PERIOD)
    h4_trend = ctx["h4_s"]["trend_series"][h4_idx]
    h1_trend = ctx["h1_s"]["trend_series"][h1_idx]
    m15_trend = ctx["m15_s"]["trend_series"][i]
    states = {
        "h4": "BULLISH" if h4_trend == "up" else "BEARISH" if h4_trend == "down" else "NEUTRAL",
        "h1": "BULLISH" if h1_trend == "up" else "BEARISH" if h1_trend == "down" else "NEUTRAL",
        "m15": "BULLISH" if m15_trend == "up" else "BEARISH" if m15_trend == "down" else "NEUTRAL",
    }
    out: Dict[str, Any] = {"trigger": True, "bar_index": i, "time": m15[i]["open_time"],
                           "direction": direction, "states": states, "variants": {}}
    if a <= 0:
        for v in VARIANTS:
            out["variants"][v] = {"ok": False, "reasons": ["atr_unavailable"]}
        return out

    # Shared inputs for the V3-style gates.
    ev_size = abs(m15[ev["index"]]["close"] - m15[ev["index"]]["open"])
    displacement = bool(ev.get("displacement"))
    recent_break = bool(ev["direction"] == ev["direction"] and ev["index"] >= i - 7)
    zone_v3 = _pick_zone(ctx, i, direction, require_fvg=False)
    zone_fvg = _pick_zone(ctx, i, direction, require_fvg=True)
    break_close = m15[ev["index"]]["close"]

    for variant in VARIANTS:
        reasons: List[str] = []
        matches = sum(1 for s in states.values() if s == label)
        require_fvg = variant in ("V3_FVG", "C1")
        zone = zone_fvg if require_fvg else zone_v3
        if zone is None:
            reasons.append("no_valid_entry_zone")
        # Base V3 gates apply to every variant.
        if matches < V3["min_components"]:
            reasons.append("insufficient_htf_context")
        if not (recent_break and displacement):
            reasons.append("no_confirmed_structure")
        if variant in ("V3_ALIGN", "C1"):
            if not (states["h4"] == label and states["h1"] == label and states["m15"] == label):
                reasons.append("strict_htf_alignment_failed")
        if zone is not None:
            if not _pullback(m15, i, direction, zone, a, break_close):
                reasons.append("no_genuine_pullback")
            if not _renewed_confirmation(m15, i, direction, zone, a):
                reasons.append("no_renewed_confirmation")
            if not _no_chase(m15, i, zone, a):
                reasons.append("chasing_extended_move")
            if variant in ("V3_PD", "C1"):
                pd = smc.premium_discount_from_swings(ctx["h1_s"], ctx["h1"], h1_idx)
                if pd is None:
                    reasons.append("premium_discount_unavailable")
                else:
                    in_discount = zone["entry"] <= pd["mid"]
                    in_premium = zone["entry"] >= pd["mid"]
                    if (direction == "bullish" and not in_discount) or \
                       (direction == "bearish" and not in_premium):
                        reasons.append("wrong_premium_discount_side")
            if variant in ("V3_SWEEP", "C1"):
                if not smc.recent_sweep(m15, ctx["m15_s"], i, direction, 16):
                    reasons.append("no_liquidity_sweep")
        if reasons:
            out["variants"][variant] = {"ok": False, "reasons": reasons}
            continue
        plan = build_plan(ctx, direction, zone, a, m15[i]["close"], i)
        if not plan["ok"]:
            out["variants"][variant] = {"ok": False, "reasons": [plan["reason"]]}
            continue
        plan["direction"] = "BUY" if direction == "bullish" else "SELL"
        plan["variant"] = variant
        out["variants"][variant] = {"ok": True, "reasons": [], "plan": plan}
    return out
