# SIGNAL AI PRO — Phase 6 Demo Recorder (public demo)

Public demo page: **https://2345678muhd.github.io/signal-ai-pro-phase6-demo/**

This is a **separate demo-only** copy of the Phase 6 experimental recorder.
It is not the production system. Nothing here is connected to the production
files, rules, thresholds, database or services.

- DEMO RESEARCH ONLY. No orders, no EA, no AutoPilot.
- USOIL is signal-only.
- Not profit guaranteed. The 60-day research replay was negative on a small sample.
- No live trading. No paid hosting. No card. No charge.

## How it runs with zero cost

- **GitHub Actions** (free for public repositories) runs `phase6.demo_static`
  about every 5 minutes on the schedule in `.github/workflows/phase6-demo.yml`.
- The job scans the six instruments, records V3-benchmark signals and WAIT
  decisions in `phase6/demo/demo.sqlite`, and updates the demo database in this
  repository so state survives between runs.
- It writes the static page to `docs/index.html` and `docs/data.json`.
- **GitHub Pages** (free for public repositories) serves `docs/` over HTTPS.
  Open the URL above in Safari on an iPhone.

The public page has **no login**. All data on it is public. The page also has
no order buttons and no live price stream; it refreshes every 120 seconds.

## Limits (honest)

- GitHub schedules are best-effort. Runs can be delayed 5 to 20 minutes and are
  not guaranteed every 5 minutes. A delayed feed is evaluated only when the last
  closed M15 bar is no more than 60 minutes old. A missed M15 bar can be skipped.
- Prices come from free Yahoo Finance proxies (GC=F, SI=F, CL=F, YM=F, EURUSD=X,
  BTC-USD), not broker CFD prices.
- Data status is shown truthfully: LIVE, DELAYED, STALE, OFFLINE.
- GitHub may disable a scheduled workflow after 60 days without repository
  activity. Bot commits keep it active, but check the Actions tab for 3–7 day use.

## Files

- `phase6/config.py` — instruments, specs, V3 thresholds.
- `phase6/data_feed.py` — Yahoo OHLC fetch and cache.
- `phase6/smc_phase6.py` — SMC detection.
- `phase6/signals.py` — V3 benchmark filter.
- `phase6/backtest.py` — entry/exit simulator.
- `phase6/demo_store.py`, `demo_engine.py` — SQLite store and scanner.
- `phase6/demo_page.py`, `demo_static.py` — static page builder.
- `phase6/replay_summary.json` — 60-day research replay summary shown on the page.
- `phase6/demo/demo.sqlite` — forward demo database (demo only).
- `.github/workflows/phase6-demo.yml` — scheduled workflow.
- `docs/` — GitHub Pages output.

Do not use this repository for live trading or real money.
