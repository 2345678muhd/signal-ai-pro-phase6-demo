"""Phase 6 research configuration (separate experimental copy).

No production file is imported or modified by this package.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    symbol: str
    name: str
    tick_size: float
    spread_price: float
    slippage_ticks: int
    atr_stop_buffer: float
    min_gross_rr: float
    min_net_rr: float
    signal_only: bool
    yahoo: str


# Values copied from instrument_specs.py in the private experimental repo
# (JustMarkets public pages, Standard account, checked 2026-12-15).
# Yahoo symbols are research proxies because the free OHLC feed is limited to
# about 60 days on M15. They are futures / index / FX / crypto mirrors.
SPECS = {
    "XAUUSD": Spec("XAUUSD", "Gold vs US Dollar", 0.01, 0.18, 2, 0.5, 1.5, 1.2, False, "GC=F"),
    "EURUSD": Spec("EURUSD", "Euro vs US Dollar", 0.00001, 0.00006, 2, 0.5, 1.5, 1.2, False, "EURUSD=X"),
    "BTCUSD": Spec("BTCUSD", "Bitcoin vs US Dollar", 0.01, 51.0, 500, 0.5, 1.5, 1.2, False, "BTC-USD"),
    "US30": Spec("US30", "Dow Jones 30 Index", 0.1, 1.5, 5, 0.5, 1.5, 1.2, False, "YM=F"),
    "XAGUSD": Spec("XAGUSD", "Silver vs US Dollar", 0.001, 0.019, 5, 0.5, 1.5, 1.2, False, "SI=F"),
    "USOIL": Spec("USOIL", "US Oil (WTI)", 0.01, 0.03, 3, 0.5, 1.5, 1.2, True, "CL=F"),
}

SYMBOLS = ["XAUUSD", "EURUSD", "BTCUSD", "US30", "XAGUSD", "USOIL"]

# Research plan / execution constants. Same for every variant.
TP_R_MULTIPLES = (1.5, 2.5, 4.0)   # TP1, TP2, TP3 gross R at plan time
ENTRY_VALID_BARS = 16               # pending limit order valid for 16 M15 bars
MAX_HOLD_BARS = 96                  # close remainder after 98 M15 bars (24h)
BE_AFTER_TP1 = True
SWING_LOOKBACK = 5
ATR_PERIOD = 14
DISPLACEMENT_BODY_ATR = 0.5         # displacement gate: body >= 0.5 ATR
RECENT_BREAK_BARS = 8               # M15 structure break must be recent
FVG_MIN_ATR = 0.25                  # same as repo smc.py FVG_ATR_MULTIPLIER
OB_MAX_AGE_BARS = 12
FVG_MAX_AGE_BARS = 24

# V3 reference thresholds (from fresh_pullback_v3_exp.py).
V3 = dict(
    min_components=2,
    min_pullback_depth=0.15,
    max_pullback_depth=3.0,
    body_ratio_min=0.25,
    close_position_min=0.40,
    fresh_threshold_atr=0.05,
    max_chase_atr=2.5,
)

DEMO_START_BALANCE = 10000.0
DEMO_RISK_PER_TRADE = 0.01  # 1 percent of balance as 1R for drawdown percent
