"""SQLite store for the Phase 6 demo recorder (separate demo database).

This database lives inside the Phase 6 experiment folder only. It is not the
production database.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone

DEMO_DIR = os.path.join(os.path.dirname(__file__), "demo")
DB_PATH = os.path.join(DEMO_DIR, "demo.sqlite")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect() -> sqlite3.Connection:
    os.makedirs(DEMO_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT, symbol TEXT, data_status TEXT, last_bar INTEGER,
            last_price REAL, source TEXT, note TEXT
        );
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            variant TEXT, symbol TEXT, direction TEXT,
            signal_time INTEGER, bar_index INTEGER,
            entry REAL, stop_loss REAL, tp1 REAL, tp2 REAL, tp3 REAL,
            rr1 REAL, rr2 REAL, rr3 REAL, risk REAL, cost_R REAL,
            zone_kind TEXT, signal_only INTEGER DEFAULT 0,
            status TEXT, fill_time INTEGER, fill_price REAL,
            exit_time INTEGER, exit_price REAL, exit_reason TEXT,
            tp1_hit INTEGER DEFAULT 0, tp2_hit INTEGER DEFAULT 0, tp3_hit INTEGER DEFAULT 0,
            sl_hit INTEGER DEFAULT 0, gross_R REAL, net_R REAL,
            outcome TEXT, last_price REAL, last_bar_time INTEGER,
            created_at TEXT, updated_at TEXT,
            UNIQUE(variant, symbol, signal_time)
        );
        CREATE TABLE IF NOT EXISTS waits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            variant TEXT, symbol TEXT, bar_time INTEGER, bar_index INTEGER,
            reason TEXT, detail TEXT, created_at TEXT,
            UNIQUE(variant, symbol, bar_time)
        );
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    conn.commit()
    conn.close()


def get_meta(key: str, default: str | None = None):
    conn = connect()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_meta(key: str, value: str) -> None:
    conn = connect()
    conn.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))
    conn.commit()
    conn.close()


def save_scan(symbol: str, data_status: str, last_bar: int | None, last_price: float | None,
              source: str, note: str = "") -> None:
    conn = connect()
    conn.execute("INSERT INTO scans(ts,symbol,data_status,last_bar,last_price,source,note) VALUES(?,?,?,?,?,?,?)",
                 (_now_iso(), symbol, data_status, last_bar, last_price, source, note))
    conn.commit()
    conn.close()


def insert_wait(variant: str, symbol: str, bar_time: int, bar_index: int, reason: str, detail: str = "") -> None:
    conn = connect()
    conn.execute(
        "INSERT OR IGNORE INTO waits(variant,symbol,bar_time,bar_index,reason,detail,created_at) VALUES(?,?,?,?,?,?,?)",
        (variant, symbol, bar_time, bar_index, reason, detail, _now_iso()),
    )
    conn.commit()
    conn.close()


def insert_signal(row: dict) -> bool:
    conn = connect()
    cur = conn.execute(
        """INSERT OR IGNORE INTO signals(variant,symbol,direction,signal_time,bar_index,
           entry,stop_loss,tp1,tp2,tp3,rr1,rr2,rr3,risk,cost_R,zone_kind,signal_only,
           status,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (row["variant"], row["symbol"], row["direction"], row["signal_time"], row["bar_index"],
         row["entry"], row["stop_loss"], row["tp1"], row["tp2"], row["tp3"],
         row["rr1"], row["rr2"], row["rr3"], row["risk"], row["cost_R"],
         row.get("zone_kind"), int(row.get("signal_only", 0)), "PENDING", _now_iso(), _now_iso()),
    )
    conn.commit()
    inserted = cur.rowcount > 0
    conn.close()
    return inserted


def update_signal(signal_id: int, sim: dict) -> None:
    conn = connect()
    conn.execute(
        """UPDATE signals SET status=?, fill_time=?, fill_price=?, exit_time=?, exit_price=?,
           exit_reason=?, tp1_hit=?, tp2_hit=?, tp3_hit=?, sl_hit=?, gross_R=?, net_R=?,
           outcome=?, last_price=?, last_bar_time=?, updated_at=? WHERE id=?""",
        (sim.get("status"), sim.get("fill_time"), sim.get("fill_price"),
         sim.get("exit_time"), sim.get("exit_price"), sim.get("exit_reason"),
         int(bool(sim.get("tp1_hit"))), int(bool(sim.get("tp2_hit"))), int(bool(sim.get("tp3_hit"))),
         int(bool(sim.get("sl_hit"))), sim.get("gross_R"), sim.get("net_R"),
         sim.get("outcome"), sim.get("last_price"), sim.get("last_bar_time"),
         _now_iso(), signal_id),
    )
    conn.commit()
    conn.close()


def open_signals(symbol: str | None = None):
    conn = connect()
    if symbol:
        rows = conn.execute("SELECT * FROM signals WHERE symbol=? AND status IN ('PENDING','FILLED','OPEN') ORDER BY id",
                            (symbol,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM signals WHERE status IN ('PENDING','FILLED','OPEN') ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def all_signals():
    conn = connect()
    rows = conn.execute("SELECT * FROM signals ORDER BY signal_time DESC, id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def latest_waits(limit: int = 30):
    conn = connect()
    rows = conn.execute("SELECT * FROM waits ORDER BY bar_time DESC, id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def latest_scans():
    conn = connect()
    rows = conn.execute(
        """SELECT s.* FROM scans s JOIN (SELECT symbol, MAX(id) AS mid FROM scans GROUP BY symbol) x
           ON s.id = x.mid ORDER BY s.symbol"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
