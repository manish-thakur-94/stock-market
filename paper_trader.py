import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import config

IST = timezone(timedelta(hours=5, minutes=30))


def today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def init_db(db_path: str = config.DB_PATH) -> None:
    """Create SQLite tables for paper trades, missed opportunities, and daily summaries."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                entry_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                target_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                confidence REAL DEFAULT 50.0,
                sentiment_score REAL DEFAULT 0.0,
                reason TEXT,
                status TEXT NOT NULL DEFAULT 'OPEN',
                exit_price REAL,
                exit_time TEXT,
                pnl REAL,
                brokerage_est REAL DEFAULT 0.0,
                net_pnl REAL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS missed_opportunities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                signal_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                target_price REAL NOT NULL,
                confidence REAL DEFAULT 50.0,
                sentiment_score REAL DEFAULT 0.0,
                reason TEXT,
                skip_reason TEXT,
                eod_price REAL,
                outcome TEXT DEFAULT 'PENDING_REVIEW'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_summary (
                trade_date TEXT PRIMARY KEY,
                trades_taken INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                gross_pnl REAL DEFAULT 0.0,
                brokerage_est REAL DEFAULT 0.0,
                net_pnl REAL DEFAULT 0.0,
                missed_wins INTEGER DEFAULT 0,
                good_skips INTEGER DEFAULT 0
            )
            """
        )
        conn.commit()


def count_trades_today(db_path: str = config.DB_PATH) -> int:
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM paper_trades WHERE trade_date = ?", (today_ist(),)
        ).fetchone()
    return int(row[0]) if row else 0


def record_paper_trade(
    symbol: str,
    side: str,
    entry_price: float,
    stop_loss: float,
    target_price: float,
    quantity: int,
    reason: str = "",
    confidence: float = 50.0,
    sentiment_score: float = 0.0,
    db_path: str = config.DB_PATH,
) -> int:
    now = datetime.now(IST)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO paper_trades
            (timestamp, trade_date, symbol, side, entry_price, stop_loss, target_price, quantity, confidence, sentiment_score, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now.isoformat(),
                now.strftime("%Y-%m-%d"),
                symbol,
                side,
                round(entry_price, 2),
                round(stop_loss, 2),
                round(target_price, 2),
                quantity,
                round(confidence, 1),
                round(sentiment_score, 3),
                reason,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def close_paper_trade(
    trade_id: int,
    exit_price: float,
    db_path: str = config.DB_PATH,
) -> Optional[float]:
    now = datetime.now(IST)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT side, entry_price, quantity FROM paper_trades WHERE id = ?",
            (trade_id,),
        ).fetchone()
        if not row:
            return None
        side, entry_price, qty = row
        gross_pnl = (exit_price - entry_price) * qty if side == "BUY" else (entry_price - exit_price) * qty
        turnover = (entry_price + exit_price) * qty
        brokerage_est = round(turnover * config.EST_ROUND_TRIP_COST_PCT / 2.0, 2)
        net_pnl = round(gross_pnl - brokerage_est, 2)
        conn.execute(
            """
            UPDATE paper_trades
            SET status = 'CLOSED', exit_price = ?, exit_time = ?, pnl = ?, brokerage_est = ?, net_pnl = ?
            WHERE id = ?
            """,
            (round(exit_price, 2), now.isoformat(), round(gross_pnl, 2), brokerage_est, net_pnl, trade_id),
        )
        conn.commit()
        return net_pnl


def record_missed_opportunity(
    symbol: str,
    side: str,
    signal_price: float,
    stop_loss: float,
    target_price: float,
    reason: str = "",
    skip_reason: str = "Daily limit or lower confidence",
    confidence: float = 50.0,
    sentiment_score: float = 0.0,
    db_path: str = config.DB_PATH,
) -> int:
    now = datetime.now(IST)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO missed_opportunities
            (timestamp, trade_date, symbol, side, signal_price, stop_loss, target_price, confidence, sentiment_score, reason, skip_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now.isoformat(),
                now.strftime("%Y-%m-%d"),
                symbol,
                side,
                round(signal_price, 2),
                round(stop_loss, 2),
                round(target_price, 2),
                round(confidence, 1),
                round(sentiment_score, 3),
                reason,
                skip_reason,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_trades_today(db_path: str = config.DB_PATH) -> List[Dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM paper_trades WHERE trade_date = ? ORDER BY id DESC",
            (today_ist(),),
        ).fetchall()
    return [dict(r) for r in rows]


def list_recent_trades(limit: int = 50, db_path: str = config.DB_PATH) -> List[Dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM paper_trades ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def list_missed_opportunities(limit: int = 100, db_path: str = config.DB_PATH) -> List[Dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM missed_opportunities ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def list_daily_summaries(limit: int = 30, db_path: str = config.DB_PATH) -> List[Dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM daily_summary ORDER BY trade_date DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
