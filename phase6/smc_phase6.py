"""Pure SMC detection on closed OHLC bars (Phase 6 research copy).

Rules follow the repo design in backend/app/services/smc.py:
- confirmed swings with a 5-bar left/right lookback
- BOS / CHoCH on a candle close beyond a confirmed swing
- FVG with an ATR minimum size (0.25 ATR, floor 0.05 percent of price)
- order block: last opposite candle before the structure break
- liquidity sweep: wick beyond a confirmed swing and close back inside

No database, no side effects, no look-ahead: every function only uses bars up
to the index given by the caller.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .config import ATR_PERIOD, FVG_MIN_ATR, SWING_LOOKBACK


def atr(bars: List[Dict[str, Any]], i: int, period: int = ATR_PERIOD) -> float:
    """Average true range ending at bar i (inclusive), no look-ahead."""
    if i < 1:
        return 0.0
    trs = []
    start = max(1, i - period + 1)
    for j in range(start, i + 1):
        hi, lo, pc = bars[j]["high"], bars[j]["low"], bars[j - 1]["close"]
        trs.append(max(hi - lo, abs(hi - pc), abs(lo - pc)))
    return sum(trs) / len(trs) if trs else 0.0


def detect_swings(bars: List[Dict[str, Any]], lookback: int = SWING_LOOKBACK,
                  last_index: Optional[int] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    highs: List[Dict[str, Any]] = []
    lows: List[Dict[str, Any]] = []
    n = len(bars) if last_index is None else min(len(bars), last_index + 1)
    for i in range(lookback, n - lookback):
        h, l = bars[i]["high"], bars[i]["low"]
        if h > max(bars[j]["high"] for j in range(i - lookback, i)) and \
           h > max(bars[j]["high"] for j in range(i + 1, i + lookback + 1)):
            highs.append({"index": i, "price": h, "confirm_index": i + lookback})
        if l < min(bars[j]["low"] for j in range(i - lookback, i)) and \
           l < min(bars[j]["low"] for j in range(i + 1, i + lookback + 1)):
            lows.append({"index": i, "price": l, "confirm_index": i + lookback})
    return highs, lows


def detect_structure(bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Return structure events and the trend after each bar index."""
    highs, lows = detect_swings(bars)
    swings = [dict(sw, type="high") for sw in highs] + [dict(sw, type="low") for sw in lows]
    swings.sort(key=lambda s: s["confirm_index"])

    events: List[Dict[str, Any]] = []
    trend_series: List[Optional[str]] = [None] * len(bars)
    trend: Optional[str] = None
    active_high = None
    active_low = None
    high_broken = False
    low_broken = False
    p = 0
    for j in range(len(bars)):
        while p < len(swings) and swings[p]["confirm_index"] <= j:
            sw = swings[p]
            if sw["type"] == "high":
                active_high, high_broken = sw, False
            else:
                active_low, low_broken = sw, False
            p += 1
        c = bars[j]["close"]
        if active_high is not None and not high_broken and c > active_high["price"]:
            kind = "CHoCH" if trend == "down" else "BOS"
            events.append({
                "type": kind, "direction": "up", "price": active_high["price"],
                "bar_time": bars[j]["open_time"], "index": j,
                "swing_index": active_high["index"],
            })
            trend, high_broken = "up", True
        if active_low is not None and not low_broken and c < active_low["price"]:
            kind = "CHoCH" if trend == "up" else "BOS"
            events.append({
                "type": kind, "direction": "down", "price": active_low["price"],
                "bar_time": bars[j]["open_time"], "index": j,
                "swing_index": active_low["index"],
            })
            trend, low_broken = "down", True
        trend_series[j] = trend
    return {"events": events, "trend_series": trend_series, "swing_highs": highs, "swing_lows": lows}


def detect_fvgs(bars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Three-candle FVG. confirm_index is the bar where the gap is known."""
    out = []
    for i in range(1, len(bars) - 1):
        a, c = bars[i - 1], bars[i + 1]
        mid_close = bars[i]["close"]
        atr_i = atr(bars, i + 1)
        floor = 0.0005 * abs(mid_close)
        threshold = max(FVG_MIN_ATR * atr_i, floor)
        if c["low"] > a["high"]:
            gap = c["low"] - a["high"]
            if gap >= threshold:
                out.append({"direction": "bullish", "zone_low": a["high"], "zone_high": c["low"],
                            "confirm_index": i + 1, "gap_size": gap, "atr_threshold": threshold})
        if c["high"] < a["low"]:
            gap = a["low"] - c["high"]
            if gap >= threshold:
                out.append({"direction": "bearish", "zone_low": c["high"], "zone_high": a["low"],
                            "confirm_index": i + 1, "gap_size": gap, "atr_threshold": threshold})
    return out


def unmitigated_fvg(bars: List[Dict[str, Any]], fvg: Dict[str, Any], through_index: int) -> bool:
    """True if no bar after the FVG confirm bar closed beyond the far edge."""
    start = fvg["confirm_index"] + 1
    for j in range(start, through_index + 1):
        if fvg["direction"] == "bullish" and bars[j]["close"] < fvg["zone_low"]:
            return False
        if fvg["direction"] == "bearish" and bars[j]["close"] > fvg["zone_high"]:
            return False
    return True


def detect_order_blocks(bars: List[Dict[str, Any]], events: List[Dict[str, Any]],
                        search_window: int = 10) -> List[Dict[str, Any]]:
    obs = []
    for ev in events:
        idx = ev["index"]
        start = max(0, idx - search_window)
        for j in range(idx - 1, start - 1, -1):
            o, c = bars[j]["open"], bars[j]["close"]
            if ev["direction"] == "up" and c < o:
                obs.append({"direction": "bullish", "zone_low": bars[j]["low"], "zone_high": bars[j]["high"],
                            "confirm_index": idx, "candle_index": j, "type": "order_block"})
                break
            if ev["direction"] == "down" and c > o:
                obs.append({"direction": "bearish", "zone_low": bars[j]["low"], "zone_high": bars[j]["high"],
                            "confirm_index": idx, "candle_index": j, "type": "order_block"})
                break
    return obs


def unbroken_order_block(bars: List[Dict[str, Any]], ob: Dict[str, Any], through_index: int) -> bool:
    start = ob["candle_index"] + 1
    for j in range(start, through_index + 1):
        if ob["direction"] == "bullish" and bars[j]["close"] < ob["zone_low"]:
            return False
        if ob["direction"] == "bearish" and bars[j]["close"] > ob["zone_high"]:
            return False
    return True


def recent_sweep(bars: List[Dict[str, Any]], structure: Dict[str, Any], i: int,
                 direction: str, lookback: int = 16) -> bool:
    """Liquidity sweep in the last `lookback` bars ending at i.

    bullish: wick below a confirmed swing low and close back above it.
    bearish: wick above a confirmed swing high and close back below it.
    """
    swings = structure["swing_lows"] if direction == "bullish" else structure["swing_highs"]
    for j in range(max(0, i - lookback + 1), i + 1):
        bar = bars[j]
        for sw in swings:
            if sw["confirm_index"] >= j:
                continue
            if direction == "bullish" and bar["low"] < sw["price"] < bar["close"]:
                return True
            if direction == "bearish" and bar["high"] > sw["price"] > bar["close"]:
                return True
    return False


def premium_discount_from_swings(structure: Dict[str, Any], htf_bars: List[Dict[str, Any]],
                                 through_index: int) -> Optional[Dict[str, float]]:
    """Dealing range from the latest confirmed HTF swing high and low."""
    highs = [s for s in structure["swing_highs"] if s["confirm_index"] <= through_index]
    lows = [s for s in structure["swing_lows"] if s["confirm_index"] <= through_index]
    if not highs or not lows:
        return None
    hi = max(s["price"] for s in highs[-3:])
    lo = min(s["price"] for s in lows[-3:])
    if hi <= lo:
        return None
    mid = (hi + lo) / 2.0
    return {"high": hi, "low": lo, "mid": mid}
