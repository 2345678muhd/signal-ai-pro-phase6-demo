"""Static public demo page for the Phase 6 recorder (GitHub Pages).

This page is public. It has no login. It shows demo-only data.
Run demo_static.py to rebuild docs/index.html and docs/data.json.
"""

from __future__ import annotations

import html
import json
import os

from . import demo_engine as engine
from . import demo_store as store
from .config import DEMO_RISK_PER_TRADE, DEMO_START_BALANCE, SYMBOLS


def esc(v):
    return html.escape("-" if v is None else str(v))


def _fmt(v, nd=2):
    if v is None:
        return "-"
    try:
        return f"{float(v):.{nd}f}"
    except (TypeError, ValueError):
        return esc(v)


def _replay_summary():
    path = os.path.join(os.path.dirname(__file__), "replay_summary.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def render_html() -> str:
    st = engine.stats()
    scans = store.latest_scans()
    signals = store.all_signals()[:80]
    waits = store.latest_waits(24)
    ov = st["overall"]
    scan_by_sym = {s["symbol"]: s for s in scans}
    css = """
    body{font-family:-apple-system,Helvetica,Arial,sans-serif;margin:0;padding:12px;background:#0f172a;color:#e2e8f0;}
    h1{font-size:19px;margin:4px 0 2px} h2{font-size:15px;margin:18px 0 6px;color:#93c5fd}
    .warn{background:#7f1d1d;color:#fff;padding:6px 8px;border-radius:6px;font-size:12px;margin:8px 0}
    .pub{background:#1e3a5f;color:#dbeafe;padding:6px 8px;border-radius:6px;font-size:12px;margin:8px 0}
    .sub{color:#94a3b8;font-size:12px}
    table{width:100%;border-collapse:collapse;font-size:11.5px;margin-top:4px}
    th,td{padding:4px 5px;border-bottom:1px solid #334155;text-align:left;white-space:nowrap}
    th{color:#94a3b8;font-weight:600;background:#111c33}
    .wrap{overflow-x:auto}
    .badge{display:inline-block;padding:1px 6px;border-radius:8px;font-size:10.5px;font-weight:700}
    .LIVE{background:#166534}.DELAYED{background:#92400e}.STALE{background:#475569}.OFFLINE{background:#7f1d1d}.UNAVAILABLE{background:#3f3f46}
    .card{background:#1e293b;border-radius:8px;padding:8px;margin:6px 0}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:6px}
    .BUY{color:#4ade80}.SELL{color:#f87171}.muted{color:#64748b}
    """
    parts = [f"<!doctype html><html><head><meta charset='utf-8'>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<meta http-equiv='refresh' content='120'><title>Phase 6 Demo Recorder</title>"
             f"<style>{css}</style></head><body>"]
    parts.append("<h1>SIGNAL AI PRO - Phase 6 Demo Recorder</h1>")
    parts.append("<div class='warn'>DEMO RESEARCH ONLY - NO ORDERS - NO EA / AUTOPILOT - USOIL SIGNAL-ONLY - "
                 "NOT PROFIT GUARANTEED - NOT PRODUCTION</div>")
    parts.append("<div class='pub'>PUBLIC DEMO PAGE - data is public and delayed. "
                 "The scanner runs on a free GitHub schedule about every 5 minutes; actual delay can be 5 to 20 minutes. "
                 "No login is used.</div>")
    parts.append(f"<div class='sub'>Arm: V3 benchmark (research rules) - Last scan: {esc(st['last_scan'])} - "
                 f"Page refresh: 120s - Assumed demo: {DEMO_START_BALANCE:.0f} USD, risk {DEMO_RISK_PER_TRADE*100:.0f}% per trade - "
                 f"Source: free Yahoo Finance proxy prices</div>")

    parts.append("<h2>Data status (truthful feed age)</h2><div class='grid'>")
    for sym in SYMBOLS:
        sc = scan_by_sym.get(sym, {})
        badge = esc(sc.get("data_status", "UNAVAILABLE"))
        parts.append(f"<div class='card'><b>{esc(sym)}</b> <span class='badge {badge}'>{badge}</span>"
                     f"<div class='sub'>last bar: {esc(engine.iso_utc(sc.get('last_bar')))}</div>"
                     f"<div class='sub'>last price: {_fmt(sc.get('last_price'), 4)}</div></div>")
    parts.append("</div>")

    parts.append("<h2>Overall performance (closed demo signals)</h2><div class='wrap'><table>"
                 "<tr><th>Signals</th><th>Filled</th><th>Open</th><th>Missed</th><th>WAIT</th><th>Win %</th>"
                 "<th>TP1 %</th><th>TP2 %</th><th>TP3 %</th><th>SL %</th><th>Net R</th><th>Avg R</th>"
                 "<th>Max DD R</th><th>DD % (1% risk)</th><th>Avg cost R</th></tr>")
    parts.append(f"<tr><td>{ov['accepted_signals']}</td><td>{ov['filled_trades']}</td><td>{ov['open_positions']}</td>"
                 f"<td>{ov['missed_entries_total']}</td><td>{st['wait_count']}</td>"
                 f"<td>{_fmt(ov['win_rate_pct'],1)}</td><td>{_fmt(ov['tp1_rate_pct'],1)}</td>"
                 f"<td>{_fmt(ov['tp2_rate_pct'],1)}</td><td>{_fmt(ov['tp3_rate_pct'],1)}</td>"
                 f"<td>{_fmt(ov['stop_loss_rate_pct'],1)}</td><td>{_fmt(ov['net_R'])}</td>"
                 f"<td>{_fmt(ov['avg_R'],3)}</td><td>{_fmt(ov['max_drawdown_R'])}</td>"
                 f"<td>{_fmt(ov['max_drawdown_pct_1pct_risk'])}</td><td>{_fmt(ov['avg_cost_R'],3)}</td></tr></table></div>")
    if ov["filled_trades"] < 20:
        parts.append("<div class='sub'>Small sample: fewer than 20 closed trades. Numbers are preliminary.</div>")

    rp = _replay_summary()
    if rp:
        parts.append("<h2>Research replay - V3 benchmark, 60-day backtest (not forward demo)</h2>")
        parts.append("<div class='wrap'><table><tr><th>Filled</th><th>Missed</th><th>Win %</th><th>TP1 %</th>"
                     "<th>TP2 %</th><th>TP3 %</th><th>SL %</th><th>Net R</th><th>Avg R</th><th>Max DD R</th></tr>")
        parts.append(f"<tr><td>{rp['filled_trades']}</td><td>{rp['missed_entries']}</td><td>{_fmt(rp['win_rate_pct'],1)}</td>"
                     f"<td>{_fmt(rp['tp1_rate_pct'],1)}</td><td>{_fmt(rp['tp2_rate_pct'],1)}</td><td>{_fmt(rp['tp3_rate_pct'],1)}</td>"
                     f"<td>{_fmt(rp['stop_loss_rate_pct'],1)}</td><td>{_fmt(rp['net_R'])}</td><td>{_fmt(rp['avg_R'],3)}</td>"
                     f"<td>{_fmt(rp['max_drawdown_R'])}</td></tr></table></div>")
        parts.append("<div class='sub'>Replay result is negative on this small sample. The filters tested in research did not improve "
                     "average R. Treat V3 as unproven until forward demo data is collected.</div>")

    parts.append("<h2>Statistics by instrument</h2><div class='wrap'><table>"
                 "<tr><th>Symbol</th><th>Filled</th><th>Win %</th><th>TP1 %</th><th>TP2 %</th><th>TP3 %</th>"
                 "<th>SL %</th><th>Net R</th><th>Avg R</th><th>Max DD R</th><th>Spread (spec)</th>"
                 "<th>Slip 2 sides (spec)</th><th>Flag</th></tr>")
    for sym in SYMBOLS:
        mm = st["per_symbol"][sym]
        parts.append(f"<tr><td>{sym}</td><td>{mm['filled_trades']}</td><td>{_fmt(mm['win_rate_pct'],1)}</td>"
                     f"<td>{_fmt(mm['tp1_rate_pct'],1)}</td><td>{_fmt(mm['tp2_rate_pct'],1)}</td>"
                     f"<td>{_fmt(mm['tp3_rate_pct'],1)}</td><td>{_fmt(mm['stop_loss_rate_pct'],1)}</td>"
                     f"<td>{_fmt(mm['net_R'])}</td><td>{_fmt(mm['avg_R'],3)}</td><td>{_fmt(mm['max_drawdown_R'])}</td>"
                     f"<td>{_fmt(mm['spec_spread'],5)}</td><td>{_fmt(mm['spec_slippage_price'],5)}</td>"
                     f"<td>{'SIGNAL-ONLY' if mm['signal_only'] else 'demo'}</td></tr>")
    parts.append("</table></div><div class='sub'>Costs use the published JustMarkets average spread plus assumed slippage per side. "
                 "Slippage is an estimate until real demo fills are recorded.</div>")

    parts.append("<h2>Recorded signals</h2><div class='wrap'><table>"
                 "<tr><th>Signal time (UTC)</th><th>Symbol</th><th>Dir</th><th>Entry</th><th>SL</th>"
                 "<th>TP1</th><th>TP2</th><th>TP3</th><th>Status</th><th>Outcome</th><th>Net R</th></tr>")
    if not signals:
        parts.append("<tr><td colspan='11' class='muted'>No signals recorded yet. Scanner runs on each new closed M15 bar while data is LIVE or DELAYED.</td></tr>")
    for s in signals:
        d = s["direction"]
        flag = " <span class='muted'>(signal-only)</span>" if s.get("signal_only") else ""
        parts.append(f"<tr><td>{esc(engine.iso_utc(s['signal_time']))}</td><td>{esc(s['symbol'])}{flag}</td>"
                     f"<td class='{esc(d)}'>{esc(d)}</td><td>{_fmt(s['entry'],4)}</td><td>{_fmt(s['stop_loss'],4)}</td>"
                     f"<td>{_fmt(s['tp1'],4)}</td><td>{_fmt(s['tp2'],4)}</td><td>{_fmt(s['tp3'],4)}</td>"
                     f"<td>{esc(s['status'])}</td><td>{esc(s['outcome'])}</td><td>{_fmt(s['net_R'],2)}</td></tr>")
    parts.append("</table></div>")

    parts.append("<h2>Latest WAIT decisions</h2><div class='wrap'><table>"
                 "<tr><th>Bar time (UTC)</th><th>Symbol</th><th>Reason</th></tr>")
    if not waits:
        parts.append("<tr><td colspan='3' class='muted'>No WAIT rows yet.</td></tr>")
    for w in waits:
        parts.append(f"<tr><td>{esc(engine.iso_utc(w['bar_time']))}</td><td>{esc(w['symbol'])}</td>"
                     f"<td>{esc(w['reason'])} <span class='muted'>{esc(w['detail'] or '')}</span></td></tr>")
    parts.append("</table></div>")
    parts.append("<p class='sub'>Research phase 6, separate experimental copy. Production files, rules, thresholds and "
                 "database were not changed. No live trading. No charge was made.</p>")
    parts.append("</body></html>")
    return "".join(parts)
