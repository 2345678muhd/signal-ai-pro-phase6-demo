"""Demo-style trade simulation and metrics for Phase 6 research.

Rules are fixed before looking at results:
- limit entry at the planned zone edge, valid for ENTRY_VALID_BARS M15 bars
- stop loss checked before targets in every bar (conservative)
- TP1/TP2/TP3 each take one third of the position (TP_R_MULTIPLES)
- after TP1 the stop moves to break-even
- remainder closed at the close after MAX_HOLD_BARS
- round-turn cost = published spread + 2 x slippage ticks, subtracted in R
- no order execution; this is a recorder/simulator only
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import (
    BE_AFTER_TP1, DEMO_RISK_PER_TRADE, ENTRY_VALID_BARS, MAX_HOLD_BARS, TP_R_MULTIPLES,
)


def simulate(bars: List[Dict[str, Any]], signal: Dict[str, Any], mode: str = "backtest") -> Dict[str, Any]:
    """Simulate one accepted signal. Returns a trade record.

    mode='backtest' closes the remainder at the hold timeout.
    mode='live' leaves an unfinished trade OPEN or PENDING for the demo page.
    """
    i = signal["bar_index"]
    plan = signal["plan"]
    direction = plan["direction"]
    entry, sl = plan["entry"], plan["stop_loss"]
    tps = [plan["tp1"], plan["tp2"], plan["tp3"]]
    rrs = [plan.get("rr1", TP_R_MULTIPLES[0]), plan.get("rr2", TP_R_MULTIPLES[1]),
           plan.get("rr3", TP_R_MULTIPLES[2])]
    weights = plan.get("allocation") or [1 / 3, 1 / 3, 1 / 3]
    risk, cost_R = plan["risk"], plan["cost_R"]
    n = len(bars)
    base = {
        "bar_index": i, "time": bars[i]["open_time"], "direction": direction,
        "entry": entry, "stop_loss": sl, "tp1": tps[0], "tp2": tps[1], "tp3": tps[2],
        "risk": risk, "cost_R": cost_R, "zone_kind": plan.get("zone_kind"),
        "rr1": rrs[0], "rr2": rrs[1], "rr3": rrs[2],
        "status": "MISSED", "outcome": "MISSED", "net_R": 0.0, "gross_R": 0.0,
        "tp1_hit": False, "tp2_hit": False, "tp3_hit": False, "sl_hit": False,
        "exit_reason": None, "exit_bar": None, "exit_time": None,
    }
    # 1. Pending limit fill.
    fill_idx = None
    fill_price = None
    last_pending = min(n - 1, i + ENTRY_VALID_BARS)
    for j in range(i + 1, last_pending + 1):
        b = bars[j]
        if direction == "BUY":
            if b["open"] <= entry:
                fill_idx, fill_price = j, b["open"]
                break
            if b["low"] <= entry:
                fill_idx, fill_price = j, entry
                break
        else:
            if b["open"] >= entry:
                fill_idx, fill_price = j, b["open"]
                break
            if b["high"] >= entry:
                fill_idx, fill_price = j, entry
                break
    if fill_idx is None:
        if mode == "live" and n - 1 < last_pending:
            base["status"] = "PENDING"
            base["outcome"] = "PENDING"
            return base
        base["exit_bar"] = last_pending
        return base
    base["status"] = "FILLED"
    base["fill_time"] = bars[fill_idx]["open_time"]
    base["fill_price"] = fill_price

    # Risk is measured from the planned entry; a better fill slightly changes R.
    fill_risk = abs(fill_price - sl)
    if fill_risk <= 0:
        base["status"] = "CLOSED"
        base["outcome"] = "INVALID"
        return base
    stop = sl
    tp_hit = [False, False, False]
    exit_reason = None
    exit_idx = None
    exit_price = None
    end_idx = (n - 1) if mode == "live" else min(n - 1, fill_idx + MAX_HOLD_BARS)

    for j in range(fill_idx, end_idx + 1):
        b = bars[j]
        if direction == "BUY":
            # stop first (conservative)
            if b["open"] <= stop:
                exit_price, exit_idx, exit_reason = b["open"], j, ("SL" if stop == sl else "BE")
                break
            if b["low"] <= stop:
                exit_price, exit_idx, exit_reason = stop, j, ("SL" if stop == sl else "BE")
                break
            for k in range(3):
                if not tp_hit[k] and b["high"] >= tps[k]:
                    tp_hit[k] = True
                    if k == 0 and BE_AFTER_TP1:
                        stop = fill_price
                        if b["low"] <= fill_price:
                            exit_price, exit_idx, exit_reason = fill_price, j, "BE"
                            break
            if exit_reason:
                break
        else:
            if b["open"] >= stop:
                exit_price, exit_idx, exit_reason = b["open"], j, ("SL" if stop == sl else "BE")
                break
            if b["high"] >= stop:
                exit_price, exit_idx, exit_reason = stop, j, ("SL" if stop == sl else "BE")
                break
            for k in range(3):
                if not tp_hit[k] and b["low"] <= tps[k]:
                    tp_hit[k] = True
                    if k == 0 and BE_AFTER_TP1:
                        stop = fill_price
                        if b["high"] >= fill_price:
                            exit_price, exit_idx, exit_reason = fill_price, j, "BE"
                            break
            if exit_reason:
                break
    if exit_reason is None and mode == "live":
        # Still running: mark to market for display only.
        b = bars[end_idx]
        sign0 = 1.0 if direction == "BUY" else -1.0
        parts0 = sum(weights[k] * rrs[k] for k in range(3) if tp_hit[k])
        used0 = sum(weights[k] for k in range(3) if tp_hit[k])
        mark = (b["close"] - fill_price) * sign0 / fill_risk
        gross0 = parts0 + max(0.0, 1.0 - used0) * mark
        base.update({
            "status": "OPEN", "outcome": "OPEN", "exit_reason": None,
            "exit_bar": None, "exit_time": None, "exit_price": None,
            "tp1_hit": tp_hit[0], "tp2_hit": tp_hit[1], "tp3_hit": tp_hit[2],
            "sl_hit": False, "gross_R": round(gross0, 4),
            "net_R": round(gross0 - cost_R, 4), "fill_risk": fill_risk,
            "last_price": b["close"], "last_bar_time": b["open_time"],
        })
        return base
    if exit_reason is None:
        b = bars[end_idx]
        exit_price, exit_idx, exit_reason = b["close"], end_idx, "TIMEOUT"

    # Gross R with the 40/40/20 target allocation.
    sign = 1.0 if direction == "BUY" else -1.0
    if not any(tp_hit):
        gross = -1.0 if exit_reason == "SL" else 0.0
        gross = (exit_price - fill_price) * sign / fill_risk if exit_reason == "TIMEOUT" else gross
    else:
        parts = 0.0
        used_weight = 0.0
        for k in range(3):
            if tp_hit[k]:
                parts += weights[k] * rrs[k]
                used_weight += weights[k]
        remaining = max(0.0, 1.0 - used_weight)
        if exit_reason == "TIMEOUT":
            parts += remaining * ((exit_price - fill_price) * sign / fill_risk)
        # BE/SL after targets: remaining part is 0 (stop at entry).
        gross = parts
    net_R = gross - cost_R

    base.update({
        "status": "CLOSED", "exit_reason": exit_reason,
        "exit_bar": exit_idx, "exit_time": bars[exit_idx]["open_time"],
        "exit_price": exit_price, "tp1_hit": tp_hit[0], "tp2_hit": tp_hit[1],
        "tp3_hit": tp_hit[2], "sl_hit": exit_reason == "SL", "fill_risk": fill_risk,
        "gross_R": round(gross, 4), "net_R": round(net_R, 4),
    })
    if tp_hit[2]:
        base["outcome"] = "TP3"
    elif tp_hit[1]:
        base["outcome"] = "TP2" + ("+BE" if exit_reason == "BE" else "+SL" if exit_reason == "SL" else "+TIMEOUT")
    elif tp_hit[0]:
        base["outcome"] = "TP1+" + ("BE" if exit_reason == "BE" else exit_reason or "")
    elif exit_reason == "SL":
        base["outcome"] = "LOSS"
    elif exit_reason == "TIMEOUT":
        base["outcome"] = "WIN_TIMEOUT" if gross > 0 else "LOSS_TIMEOUT"
    else:
        base["outcome"] = exit_reason
    return base


def run_variant(bars: List[Dict[str, Any]], accepted: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Simulate accepted signals in time order with one active trade at a time."""
    accepted = sorted(accepted, key=lambda s: s["bar_index"])
    trades: List[Dict[str, Any]] = []
    skipped_overlap = 0
    busy_until = -1
    for sig in accepted:
        if sig["bar_index"] <= busy_until:
            skipped_overlap += 1
            continue
        tr = simulate(bars, sig)
        tr["signal_time"] = bars[sig["bar_index"]]["open_time"]
        trades.append(tr)
        if tr["status"] == "MISSED":
            busy_until = tr["exit_bar"]
        else:
            busy_until = tr["exit_bar"]
    return {"trades": trades, "skipped_overlap": skipped_overlap}


def compute_metrics(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    filled = [t for t in trades if t["status"] == "CLOSED"]
    missed = [t for t in trades if t["status"] == "MISSED"]
    closed = [t for t in filled if t["outcome"] != "INVALID"]
    n = len(closed)
    wins = [t for t in closed if t["net_R"] > 0]
    net_total = sum(t["net_R"] for t in closed)
    gross_win = sum(t["net_R"] for t in closed if t["net_R"] > 0)
    gross_loss = abs(sum(t["net_R"] for t in closed if t["net_R"] < 0))
    # drawdown in order of exit
    ordered = sorted(closed, key=lambda t: t["exit_bar"] if t["exit_bar"] is not None else 0)
    cum = 0.0
    peak = 0.0
    max_dd_R = 0.0
    for t in ordered:
        if t["exit_reason"] == "SL" and not t["tp1_hit"]:
            r = t["net_R"]
        else:
            r = t["net_R"]
        cum += r
        peak = max(peak, cum)
        max_dd_R = max(max_dd_R, peak - cum)
    max_dd_pct = max_dd_R * DEMO_RISK_PER_TRADE * 100.0
    return {
        "accepted_signals": len(trades),
        "filled_trades": len(closed),
        "missed_entries": len(missed),
        "win_rate_pct": round(100.0 * len(wins) / n, 1) if n else None,
        "tp1_rate_pct": round(100.0 * sum(t["tp1_hit"] for t in closed) / n, 1) if n else None,
        "tp2_rate_pct": round(100.0 * sum(t["tp2_hit"] for t in closed) / n, 1) if n else None,
        "tp3_rate_pct": round(100.0 * sum(t["tp3_hit"] for t in closed) / n, 1) if n else None,
        "stop_loss_rate_pct": round(100.0 * sum(1 for t in closed if t["sl_hit"] and not t["tp1_hit"]) / n, 1) if n else None,
        "net_R": round(net_total, 2),
        "avg_R": round(net_total / n, 3) if n else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "max_drawdown_R": round(max_dd_R, 2),
        "max_drawdown_pct_1pct_risk": round(max_dd_pct, 2),
        "avg_cost_R": round(sum(t["cost_R"] for t in closed) / n, 3) if n else None,
        "tp3_count": sum(t["tp3_hit"] for t in closed),
    }
