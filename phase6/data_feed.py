"""Free market data feed for Phase 6 research and demo (read-only).

Historical OHLC comes from the public Yahoo Finance chart endpoint. The
baseline repo uses biquote for live prices; biquote OHLC history is too short
for a multi-week study (about 3 days on M15), so Yahoo is used for history.
Live quotes in the demo come from biquote when reachable, with Yahoo as the
fallback. Every bar keeps its source and open time (UTC).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List

from .config import SPECS, SYMBOLS

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
UA = "Mozilla/5.0 (Phase6Research)"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval={iv}&range={rng}"


def _ensure_dir() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)


def fetch_yahoo(yahoo_symbol: str, interval: str, range_: str, timeout: int = 30) -> List[Dict[str, Any]]:
    url = YAHOO.format(sym=urllib.parse.quote(yahoo_symbol), iv=interval, rng=range_)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    result = payload["chart"]["result"][0]
    ts = result.get("timestamp") or []
    q = (result.get("indicators", {}).get("quote") or [{}])[0]
    out: List[Dict[str, Any]] = []
    for i, t in enumerate(ts):
        o = (q.get("open") or [None])[i]
        h = (q.get("high") or [None])[i]
        l = (q.get("low") or [None])[i]
        c = (q.get("close") or [None])[i]
        if None in (o, h, l, c):
            continue
        out.append({
            "open_time": int(t),
            "open": float(o), "high": float(h), "low": float(l), "close": float(c),
        })
    out.sort(key=lambda b: b["open_time"])
    return out


def _cache_path(symbol: str, interval: str) -> str:
    return os.path.join(DATA_DIR, f"{symbol}_{interval}.json")


def get_history(symbol: str, interval: str, range_: str, max_age_seconds: int = 6 * 3600) -> List[Dict[str, Any]]:
    """Return cached or fresh bars for a research symbol.

    interval is '15m', '1h' or '1d'. The bars are oldest first with open_time
    as a UTC epoch second.
    """
    _ensure_dir()
    path = _cache_path(symbol, interval)
    if os.path.exists(path) and max_age_seconds > 0:
        age = time.time() - os.path.getmtime(path)
        if age < max_age_seconds:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    bars = fetch_yahoo(SPECS[symbol].yahoo, interval, range_)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(bars, f)
    return bars


def get_m15(symbol: str, max_age_seconds: int = 6 * 3600) -> List[Dict[str, Any]]:
    return get_history(symbol, "15m", "60d", max_age_seconds=max_age_seconds)


def get_h1(symbol: str, max_age_seconds: int = 12 * 3600) -> List[Dict[str, Any]]:
    return get_history(symbol, "1h", "730d", max_age_seconds=max_age_seconds)


def resample(bars: List[Dict[str, Any]], seconds: int) -> List[Dict[str, Any]]:
    """Resample OHLC bars to fixed UTC buckets. Bucket time is the open time."""
    buckets: Dict[int, Dict[str, Any]] = {}
    for b in bars:
        start = (b["open_time"] // seconds) * seconds
        cur = buckets.get(start)
        if cur is None:
            buckets[start] = {
                "open_time": start, "open": b["open"], "high": b["high"],
                "low": b["low"], "close": b["close"],
            }
        else:
            cur["high"] = max(cur["high"], b["high"])
            cur["low"] = min(cur["low"], b["low"])
            cur["close"] = b["close"]
    return [buckets[k] for k in sorted(buckets)]


def get_h4_from_h1(h1: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return resample(h1, 14400)


def closed_bars(bars: List[Dict[str, Any]], interval_seconds: int, now_ts: float | None = None) -> List[Dict[str, Any]]:
    """Drop bars whose close time is after now (forming or future bars)."""
    now_ts = time.time() if now_ts is None else now_ts
    out = []
    for b in bars:
        if b["open_time"] + interval_seconds <= now_ts:
            out.append(b)
    return out


def iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_research_dataset() -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """Load closed M15 (60d), H1 (2y) and H4 (resampled from H1) for six symbols."""
    dataset: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    now_ts = time.time()
    for sym in SYMBOLS:
        m15 = closed_bars(get_m15(sym), 900, now_ts)
        h1 = closed_bars(get_h1(sym), 3600, now_ts)
        h4 = closed_bars(get_h4_from_h1(h1), 14400, now_ts)
        dataset[sym] = {"m15": m15, "h1": h1, "h4": h4}
    return dataset


def biquote_quote(symbol: str, timeout: int = 8) -> Dict[str, Any] | None:
    """Latest biquote tick (same provider as the production app). Optional."""
    try:
        req = urllib.request.Request(f"https://biquote.io/api/{symbol}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        return {
            "bid": d.get("bid"), "ask": d.get("ask"), "mid": d.get("mid"),
            "timestamp": d.get("timestamp"), "stale": d.get("stale"),
            "market_state": d.get("marketState"), "source": "biquote",
        }
    except Exception:
        return None


import urllib.parse  # noqa: E402  (used by fetch_yahoo)
