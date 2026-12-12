"""
RUTE Forward-Test Trade Journal Engine

Records every setup the scanner lists and follows it against live prices until it
hits the tested target (TP1), the stop (SL), or expires. Results are stored in R
(1R = entry-to-stop distance) after trading costs.

The extra columns (strategy_id, avg_r, backtest_trades, mtf_score, vix, hour, ...)
are the training data for the Phase 7 "brain".
"""

import os
import json
import time
import sqlite3
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from rute_config import DATA_DIR, JOURNAL_MAX_HOLD_HOURS, cost_pct_for

logger = logging.getLogger("trade_journal")
DB_PATH = os.path.join(DATA_DIR, "trade_journal.db")

CLOSED_STATUSES = ("HIT_TP1", "HIT_TP2", "HIT_SL", "EXPIRED")
WIN_STATUSES = ("HIT_TP1", "HIT_TP2")

# Columns added after the first version. Existing databases are upgraded in place.
_EXTRA_COLUMNS = {
    "strategy_id": "TEXT",
    "interval": "TEXT",
    "risk": "REAL",
    "backtest_trades": "INTEGER",
    "avg_r": "REAL",
    "proven": "INTEGER",
    "mtf_score": "INTEGER",
    "vix": "REAL",
    "hour_utc": "INTEGER",
    "weekday": "INTEGER",
    "bars_since_signal": "INTEGER",
    "cost_pct": "REAL",
    "r_result": "REAL",
    "max_favorable_r": "REAL",
    "max_adverse_r": "REAL",
    "features_json": "TEXT",
}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Creates the table and adds any missing columns."""
    conn = _connect()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS journal_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER NOT NULL,
            datetime_str TEXT NOT NULL,
            symbol TEXT NOT NULL,
            name TEXT NOT NULL,
            market_type TEXT NOT NULL,
            action TEXT NOT NULL,
            strategy TEXT NOT NULL,
            entry_price REAL NOT NULL,
            sl REAL NOT NULL,
            tp1 REAL NOT NULL,
            tp2 REAL NOT NULL,
            rr REAL NOT NULL,
            win_rate REAL NOT NULL,
            profit_factor REAL NOT NULL,
            confluence_score INTEGER NOT NULL,
            status TEXT DEFAULT 'ACTIVE',
            current_price REAL,
            current_pnl_pct REAL DEFAULT 0.0,
            exit_price REAL,
            closed_at TEXT
        )
    """)
    existing = {row[1] for row in cursor.execute("PRAGMA table_info(journal_trades)").fetchall()}
    for col, col_type in _EXTRA_COLUMNS.items():
        if col not in existing:
            cursor.execute(f"ALTER TABLE journal_trades ADD COLUMN {col} {col_type}")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_journal_status ON journal_trades(status)")
    conn.commit()
    conn.close()


init_db()


def r_multiple(action: str, entry: float, sl: float, price: float, cost_pct: float = 0.0) -> float:
    """Result in R at `price`, after round-trip costs."""
    risk = abs(entry - sl)
    if risk <= 0 or entry <= 0:
        return 0.0
    move = (price - entry) if action == "BUY" else (entry - price)
    move -= entry * (cost_pct / 100.0)
    return round(move / risk, 3)


class TradeJournal:
    @staticmethod
    def log_setup(setup: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> Optional[int]:
        """
        Logs a setup unless the same symbol + direction + strategy is already active
        from the last 3 hours. `context` adds market conditions (vix, mtf_score).
        """
        symbol = setup.get("symbol")
        action = setup.get("action")
        if not symbol or action not in ("BUY", "SELL"):
            return None
        entry = float(setup.get("entry") or 0.0)
        sl = float(setup.get("sl") or 0.0)
        if entry <= 0 or sl <= 0 or entry == sl:
            return None
        context = context or {}
        strategy_name = setup.get("strategy", "Unknown Strategy")

        conn = _connect()
        cursor = conn.cursor()
        three_hours_ago = int(time.time()) - (3 * 3600)
        cursor.execute("""
            SELECT id FROM journal_trades
            WHERE symbol = ? AND action = ? AND strategy = ? AND timestamp > ? AND status = 'ACTIVE'
        """, (symbol, action, strategy_name, three_hours_ago))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return existing[0]

        now = int(time.time())
        now_utc = datetime.now(timezone.utc)
        market_type = setup.get("type", "unknown")
        cost = setup.get("cost_pct")
        if cost is None:
            cost = cost_pct_for(market_type)
        features = {
            "edge": setup.get("edge"),
            "opportunity_score": setup.get("opportunity_score"),
            "max_drawdown_r": setup.get("max_drawdown_r"),
            "total_r": setup.get("total_r"),
        }

        cursor.execute("""
            INSERT INTO journal_trades (
                timestamp, datetime_str, symbol, name, market_type, action,
                strategy, entry_price, sl, tp1, tp2, rr, win_rate,
                profit_factor, confluence_score, status, current_price,
                strategy_id, interval, risk, backtest_trades, avg_r, proven,
                mtf_score, vix, hour_utc, weekday, bars_since_signal, cost_pct,
                max_favorable_r, max_adverse_r, features_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?,
                      ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
        """, (
            now,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
            symbol,
            setup.get("name", symbol),
            market_type,
            action,
            strategy_name,
            entry,
            sl,
            float(setup.get("tp1") or 0.0),
            float(setup.get("tp2") or 0.0),
            float(setup.get("rr") or 1.5),
            float(setup.get("win_rate") or 0.0),
            float(setup.get("profit_factor") or 1.0),
            int(setup.get("confluence_score") or 0),
            entry,
            setup.get("strategy_id"),
            setup.get("interval", "1h"),
            abs(entry - sl),
            int(setup.get("total_trades") or 0),
            float(setup.get("avg_r") or 0.0),
            1 if setup.get("proven") else 0,
            context.get("mtf_score"),
            context.get("vix"),
            now_utc.hour,
            now_utc.weekday(),
            setup.get("bars_since_signal"),
            float(cost),
            json.dumps(features),
        ))
        trade_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return trade_id

    @staticmethod
    def update_prices(price_map: Dict[str, float], now_ts: Optional[float] = None) -> List[Dict[str, Any]]:
        """
        Checks active setups against live prices: TP1 (tested target) = win,
        SL = loss, older than JOURNAL_MAX_HOLD_HOURS = EXPIRED at market price.
        """
        now_ts = time.time() if now_ts is None else now_ts
        conn = _connect()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM journal_trades WHERE status = 'ACTIVE'")
        active_trades = cursor.fetchall()

        updated_events = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        max_age = JOURNAL_MAX_HOLD_HOURS * 3600

        for row in active_trades:
            t_id = row["id"]
            symbol = row["symbol"]
            curr_price = price_map.get(symbol)
            if curr_price is None or curr_price <= 0:
                continue

            action = row["action"]
            entry = row["entry_price"]
            if entry <= 0:
                continue
            sl, tp1, tp2 = row["sl"], row["tp1"], row["tp2"]
            cost = row["cost_pct"] if row["cost_pct"] is not None else 0.0

            if action == "BUY":
                pnl_pct = ((curr_price - entry) / entry) * 100
                if curr_price <= sl:
                    new_status, exit_p = "HIT_SL", sl
                elif curr_price >= tp2 > 0:
                    new_status, exit_p = "HIT_TP2", tp2
                elif curr_price >= tp1:
                    new_status, exit_p = "HIT_TP1", tp1
                else:
                    new_status, exit_p = "ACTIVE", None
            else:  # SELL
                pnl_pct = ((entry - curr_price) / entry) * 100
                if curr_price >= sl:
                    new_status, exit_p = "HIT_SL", sl
                elif 0 < curr_price <= tp2:
                    new_status, exit_p = "HIT_TP2", tp2
                elif curr_price <= tp1:
                    new_status, exit_p = "HIT_TP1", tp1
                else:
                    new_status, exit_p = "ACTIVE", None

            if new_status == "ACTIVE" and now_ts - row["timestamp"] > max_age:
                new_status, exit_p = "EXPIRED", curr_price

            r_now = r_multiple(action, entry, sl, curr_price, cost)
            mfe = max(row["max_favorable_r"] or 0.0, r_now)
            mae = min(row["max_adverse_r"] or 0.0, r_now)
            pnl_pct = round(pnl_pct, 3)

            if new_status != "ACTIVE":
                r_res = r_multiple(action, entry, sl, exit_p, cost)
                cursor.execute("""
                    UPDATE journal_trades
                    SET status = ?, current_price = ?, current_pnl_pct = ?, exit_price = ?, closed_at = ?,
                        r_result = ?, max_favorable_r = ?, max_adverse_r = ?
                    WHERE id = ?
                """, (new_status, curr_price, pnl_pct, exit_p, now_str, r_res, mfe, mae, t_id))
                updated_events.append({
                    "id": t_id, "symbol": symbol, "status": new_status, "pnl_pct": pnl_pct, "r": r_res
                })
            else:
                cursor.execute("""
                    UPDATE journal_trades
                    SET current_price = ?, current_pnl_pct = ?, max_favorable_r = ?, max_adverse_r = ?
                    WHERE id = ?
                """, (curr_price, pnl_pct, mfe, mae, t_id))

        conn.commit()
        conn.close()
        return updated_events

    @staticmethod
    def get_journal(limit: int = 50) -> Dict[str, Any]:
        """Recent setups plus forward-test statistics (overall and per strategy)."""
        conn = _connect()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM journal_trades ORDER BY id DESC LIMIT ?", (int(limit),))
        rows = [dict(r) for r in cursor.fetchall()]
        for r in rows:
            r.pop("features_json", None)

        total = cursor.execute("SELECT COUNT(*) FROM journal_trades").fetchone()[0]
        active = cursor.execute("SELECT COUNT(*) FROM journal_trades WHERE status = 'ACTIVE'").fetchone()[0]
        wins = cursor.execute(
            f"SELECT COUNT(*) FROM journal_trades WHERE status IN ({','.join('?' * len(WIN_STATUSES))})",
            WIN_STATUSES).fetchone()[0]
        losses = cursor.execute("SELECT COUNT(*) FROM journal_trades WHERE status = 'HIT_SL'").fetchone()[0]
        expired = cursor.execute("SELECT COUNT(*) FROM journal_trades WHERE status = 'EXPIRED'").fetchone()[0]

        q_closed = f"status IN ({','.join('?' * len(CLOSED_STATUSES))}) AND r_result IS NOT NULL"
        avg_r_row = cursor.execute(
            f"SELECT AVG(r_result), SUM(r_result), COUNT(*) FROM journal_trades WHERE {q_closed}",
            CLOSED_STATUSES).fetchone()

        by_strategy = [dict(r) for r in cursor.execute(f"""
            SELECT strategy, COUNT(*) AS closed, ROUND(AVG(r_result), 3) AS avg_r, ROUND(SUM(r_result), 2) AS total_r
            FROM journal_trades WHERE {q_closed}
            GROUP BY strategy ORDER BY avg_r DESC
        """, CLOSED_STATUSES).fetchall()]

        closed_total = wins + losses + expired
        forward_win_rate = round((wins / closed_total) * 100, 1) if closed_total > 0 else 0.0

        conn.close()
        return {
            "total_logged": total,
            "active_trades": active,
            "closed_trades": closed_total,
            "forward_wins": wins,
            "forward_losses": losses,
            "forward_expired": expired,
            "forward_win_rate": forward_win_rate,
            "forward_avg_r": round(avg_r_row[0], 3) if avg_r_row[0] is not None else None,
            "forward_total_r": round(avg_r_row[1], 2) if avg_r_row[1] is not None else None,
            "by_strategy": by_strategy,
            "trades": rows
        }

    @staticmethod
    def closed_rows() -> List[Dict[str, Any]]:
        """All closed setups with a result in R (training data for the brain)."""
        conn = _connect()
        rows = [dict(r) for r in conn.execute(
            f"SELECT * FROM journal_trades WHERE status IN ({','.join('?' * len(CLOSED_STATUSES))}) "
            "AND r_result IS NOT NULL ORDER BY timestamp ASC", CLOSED_STATUSES).fetchall()]
        conn.close()
        return rows
