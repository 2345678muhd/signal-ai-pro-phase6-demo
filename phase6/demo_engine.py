"""Demo recorder engine for Phase 6.

- Scans the six instruments on each new closed M15 bar.
- Publishes V3-benchmark signals (research arm) and WAIT decisions.
- Records every signal and tracks its demo outcome from closed candles.
- Demo only: no orders, no EA, no AutoPilot. USOIL is signal-only.
"""

from __future__ import annotations

import os
import threading
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import backtest as bt
from . import data_feed as df
from . import demo_store as store
from . import signals as sg
from .config import DEMO_RISK_PER_TRADE, DEMO_START_BALANCE, SPECS, SYMBOLS

VARIANT = "V3"
SCAN_INTERVAL = int(os.environ.get("PHASE6_SCAN_INTERVAL", "60"))
# Scheduled runs can be delayed. When set, a DELAYED feed (closed bar age <= 60 min)
# may still be evaluated. Stale/offline data is never evaluated.
ALLOW_DELAYED = os.environ.get("PHASE6_ALLOW_DELAYED", "0") == "1"
_lock = threading.Lock()


def iso_utc(ts: Optional[int]) -> str:
    if ts is None:
        return "-"
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def data_status(last_bar_open: Optional[int], fetched_ok: bool, has_cache: bool, now_ts: Optional[float] = None) -> str:
    """Truthful data status from the age of the last closed M15 bar."""
    if last_bar_open is None:
        return "UNAVAILABLE" if not has_cache else "OFFLINE"
    now_ts = time.time() if now_ts is None else now_ts
    age = now_ts - (last_bar_open + 900)
    if fetched_ok and age <= 1200:
        return "LIVE"
    if fetched_ok and age <= 3600:
        return "DELAYED"
    if age <= 86400:
        return "STALE"
    return "OFFLINE"


def _load_symbol(symbol: str) -> Dict[str, Any]:
    """Return closed M15/H1/H4 data, with truthful error flags."""
    fetched_ok = True
    note = ""
    try:
        m15 = df.closed_bars(df.get_m15(symbol, max_age_seconds=SCAN_INTERVAL), 900)
        h1 = df.closed_bars(df.get_h1(symbol, max_age_seconds=max(SCAN_INTERVAL, 600)), 3600)
        h4 = df.closed_bars(df.get_h4_from_h1(h1), 14400)
    except Exception as exc:
        fetched_ok = False
        note = str(exc)[:200]
        m15, h1, h4 = [], [], []
        # Fall back to cache if present.
        for name, iv, rng in (("m15", 900, "60d"), ("h1", 3600, "730d")):
            path = df._cache_path(symbol, "15m" if name == "m15" else "1h")
            if os.path.exists(path):
                try:
                    import json
                    with open(path, "r", encoding="utf-8") as f:
                        bars = json.load(f)
                    if name == "m15":
                        m15 = df.closed_bars(bars, 900)
                    else:
                        h1 = df.closed_bars(bars, 3600)
                        h4 = df.closed_bars(df.get_h4_from_h1(h1), 14400)
                except Exception:
                    pass
    return {"m15": m15, "h1": h1, "h4": h4, "fetched_ok": fetched_ok, "note": note}


def _signal_row(symbol: str, bar_index: int, plan: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "variant": VARIANT, "symbol": symbol, "direction": plan["direction"],
        "signal_time": plan.pop("_signal_time"), "bar_index": bar_index,
        "entry": plan["entry"], "stop_loss": plan["stop_loss"],
        "tp1": plan["tp1"], "tp2": plan["tp2"], "tp3": plan["tp3"],
        "rr1": plan.get("rr1"), "rr2": plan.get("rr2"), "rr3": plan.get("rr3"),
        "risk": plan["risk"], "cost_R": plan["cost_R"],
        "zone_kind": plan.get("zone_kind"), "signal_only": SPECS[symbol].signal_only,
    }


def _sim_input(row: Dict[str, Any]) -> Dict[str, Any]:
    plan = {
        "direction": row["direction"], "entry": row["entry"], "stop_loss": row["stop_loss"],
        "tp1": row["tp1"], "tp2": row["tp2"], "tp3": row["tp3"],
        "rr1": row["rr1"], "rr2": row["rr2"], "rr3": row["rr3"],
        "allocation": [0.40, 0.40, 0.20], "risk": row["risk"], "cost_R": row["cost_R"],
        "zone_kind": row["zone_kind"],
    }
    return {"bar_index": row["bar_index"], "plan": plan}


def scan_once(verbose: bool = False) -> Dict[str, Any]:
    """One full scan of all six instruments. Safe to call repeatedly."""
    with _lock:
        store.init_db()
        summary = {"time": time.time(), "instruments": {}, "new_signals": []}
        for sym in SYMBOLS:
            try:
                loaded = _load_symbol(sym)
                m15, h1, h4 = loaded["m15"], loaded["h1"], loaded["h4"]
                has_cache = bool(m15)
                status = data_status(m15[-1]["open_time"] if m15 else None, loaded["fetched_ok"], has_cache)
                last_price = m15[-1]["close"] if m15 else None
                store.save_scan(sym, status, m15[-1]["open_time"] if m15 else None, last_price,
                                f"yahoo:{SPECS[sym].yahoo}", loaded["note"])
                summary["instruments"][sym] = {"status": status, "bars": len(m15), "note": loaded["note"]}
                if not m15:
                    continue
                data = {"m15": m15, "h1": h1, "h4": h4}
                ctx = sg.prepare(sym, data)
                i = len(m15) - 1
                bar_time = m15[i]["open_time"]
                last_eval = store.get_meta(f"eval:{sym}")
                eval_ok = status == "LIVE" or (ALLOW_DELAYED and status == "DELAYED")
                if eval_ok and (last_eval is None or int(last_eval) < bar_time):
                    res = sg.evaluate_at(ctx, i)
                    if not res["trigger"]:
                        store.insert_wait(VARIANT, sym, bar_time, i, "no_recent_structure_break",
                                          "No recent M15 BOS/CHoCH trigger")
                    else:
                        vr = res["variants"][VARIANT]
                        if vr["ok"]:
                            plan = dict(vr["plan"])
                            plan["_signal_time"] = bar_time
                            row = _signal_row(sym, i, plan)
                            row["signal_time"] = bar_time
                            inserted = store.insert_signal(row)
                            if inserted:
                                summary["new_signals"].append({k: row[k] for k in
                                                               ("symbol", "direction", "signal_time", "entry",
                                                                "stop_loss", "tp1", "tp2", "tp3")})
                        else:
                            store.insert_wait(VARIANT, sym, bar_time, i, vr["reasons"][0],
                                              "; ".join(vr["reasons"]),)
                    store.set_meta(f"eval:{sym}", str(bar_time))
                elif not eval_ok and (last_eval is None or int(last_eval) < bar_time):
                    store.insert_wait(VARIANT, sym, bar_time, i, f"data_{status.lower()}",
                                      "No new signal: market data is not LIVE")
                # Update outcomes for open signals of this symbol.
                for row in store.open_signals(sym):
                    if row["bar_index"] >= len(m15):
                        continue
                    sim = bt.simulate(m15, _sim_input(row), mode="live")
                    store.update_signal(row["id"], sim)
            except Exception as exc:  # one instrument must not stop the others
                summary["instruments"][sym] = {"status": "ERROR", "note": str(exc)[:200]}
                if verbose:
                    traceback.print_exc()
        return summary


def _trade_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "status": row["status"], "outcome": row["outcome"] or row["status"],
        "net_R": float(row["net_R"] or 0.0), "gross_R": float(row["gross_R"] or 0.0),
        "tp1_hit": bool(row["tp1_hit"]), "tp2_hit": bool(row["tp2_hit"]),
        "tp3_hit": bool(row["tp3_hit"]), "sl_hit": bool(row["sl_hit"]),
        "exit_reason": row["exit_reason"], "exit_bar": row["exit_bar"] if "exit_bar" in row.keys() else row["signal_time"],
        "signal_time": row["signal_time"], "cost_R": row["cost_R"] or 0.0,
    }


def stats() -> Dict[str, Any]:
    store.init_db()
    rows = store.all_signals()
    closed = [r for r in rows if r["status"] == "CLOSED"]
    missed = [r for r in rows if r["status"] == "MISSED"]
    open_now = [r for r in rows if r["status"] in ("PENDING", "FILLED", "OPEN")]

    def metrics(subset):
        trades = [dict(_trade_from_row(r), status="CLOSED", exit_bar=r["signal_time"]) for r in subset]
        return bt.compute_metrics(trades)

    overall = metrics(closed)
    overall["open_positions"] = len(open_now)
    overall["missed_entries_total"] = len(missed)
    per_symbol = {}
    for sym in SYMBOLS:
        sub = [r for r in closed if r["symbol"] == sym]
        mm = metrics(sub)
        mm["open_positions"] = sum(1 for r in open_now if r["symbol"] == sym)
        mm["signal_only"] = SPECS[sym].signal_only
        mm["spec_spread"] = SPECS[sym].spread_price
        mm["spec_slippage_price"] = 2 * SPECS[sym].slippage_ticks * SPECS[sym].tick_size
        per_symbol[sym] = mm
    conn = store.connect()
    wait_rows = conn.execute("SELECT COUNT(*) AS c FROM waits").fetchone()["c"]
    last_scan = conn.execute("SELECT MAX(ts) AS t FROM scans").fetchone()["t"]
    conn.close()
    return {"overall": overall, "per_symbol": per_symbol, "wait_count": wait_rows,
            "last_scan": last_scan, "signals_total": len(rows)}


_started = False


def start_background() -> None:
    global _started
    if _started:
        return
    _started = True

    def loop():
        while True:
            try:
                scan_once()
            except Exception:
                traceback.print_exc()
            time.sleep(SCAN_INTERVAL)

    t = threading.Thread(target=loop, name="phase6-scan", daemon=True)
    t.start()
