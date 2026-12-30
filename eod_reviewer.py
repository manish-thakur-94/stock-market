import sqlite3
from typing import Dict

import config
from data_fetcher import fetch_ohlcv
from paper_trader import close_paper_trade, init_db, today_ist


def _latest_bar_stats(symbol: str) -> Dict:
    df = fetch_ohlcv(symbol, period="5d", interval="1d")
    if df.empty:
        return {}
    last = df.iloc[-1]
    return {
        "high": float(last["High"]),
        "low": float(last["Low"]),
        "close": float(last["Close"]),
    }


def run_eod_review(db_path: str = config.DB_PATH) -> Dict:
    """Close open paper trades, label missed opportunities, and write daily_summary."""
    init_db(db_path)
    date_str = today_ist()
    closed_count = 0
    reviewed_missed = 0

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        open_trades = conn.execute(
            "SELECT * FROM paper_trades WHERE status = 'OPEN' AND trade_date = ?",
            (date_str,),
        ).fetchall()

        pending_missed = conn.execute(
            "SELECT * FROM missed_opportunities WHERE outcome = 'PENDING_REVIEW' AND trade_date = ?",
            (date_str,),
        ).fetchall()

    # 1. Close open trades based on today's high/low/close
    for t in open_trades:
        stats = _latest_bar_stats(t["symbol"])
        if not stats:
            continue
        if t["side"] == "BUY":
            if stats["low"] <= t["stop_loss"]:
                exit_px = float(t["stop_loss"])
            elif stats["high"] >= t["target_price"]:
                exit_px = float(t["target_price"])
            else:
                exit_px = stats["close"]
        else:
            if stats["high"] >= t["stop_loss"]:
                exit_px = float(t["stop_loss"])
            elif stats["low"] <= t["target_price"]:
                exit_px = float(t["target_price"])
            else:
                exit_px = stats["close"]

        close_paper_trade(t["id"], exit_px, db_path=db_path)
        closed_count += 1

    # 2. Evaluate missed opportunities
    with sqlite3.connect(db_path) as conn:
        for m in pending_missed:
            stats = _latest_bar_stats(m["symbol"])
            if not stats:
                continue
            outcome = "NEUTRAL"
            if m["side"] == "BUY":
                hit_tgt = stats["high"] >= m["target_price"]
                hit_sl = stats["low"] <= m["stop_loss"]
                if hit_tgt and not hit_sl:
                    outcome = "MISSED_WIN"
                elif hit_sl and not hit_tgt:
                    outcome = "GOOD_SKIP"
                elif stats["close"] > m["signal_price"]:
                    outcome = "MISSED_WIN"
                elif stats["close"] < m["signal_price"]:
                    outcome = "GOOD_SKIP"
            else:
                hit_tgt = stats["low"] <= m["target_price"]
                hit_sl = stats["high"] >= m["stop_loss"]
                if hit_tgt and not hit_sl:
                    outcome = "MISSED_WIN"
                elif hit_sl and not hit_tgt:
                    outcome = "GOOD_SKIP"
                elif stats["close"] < m["signal_price"]:
                    outcome = "MISSED_WIN"
                elif stats["close"] > m["signal_price"]:
                    outcome = "GOOD_SKIP"

            conn.execute(
                "UPDATE missed_opportunities SET eod_price = ?, outcome = ? WHERE id = ?",
                (round(stats["close"], 2), outcome, m["id"]),
            )
            reviewed_missed += 1

        # 3. Compute daily summary
        conn.row_factory = sqlite3.Row
        today_trades = conn.execute(
            "SELECT * FROM paper_trades WHERE trade_date = ?", (date_str,)
        ).fetchall()
        today_missed = conn.execute(
            "SELECT outcome FROM missed_opportunities WHERE trade_date = ?", (date_str,)
        ).fetchall()

        trades_taken = len(today_trades)
        wins = sum(1 for r in today_trades if (r["net_pnl"] or 0) > 0)
        losses = sum(1 for r in today_trades if (r["net_pnl"] or 0) < 0)
        gross_pnl = round(sum((r["pnl"] or 0) for r in today_trades), 2)
        brokerage_est = round(sum((r["brokerage_est"] or 0) for r in today_trades), 2)
        net_pnl = round(sum((r["net_pnl"] or 0) for r in today_trades), 2)
        missed_wins = sum(1 for r in today_missed if r["outcome"] == "MISSED_WIN")
        good_skips = sum(1 for r in today_missed if r["outcome"] == "GOOD_SKIP")

        conn.execute(
            """
            INSERT INTO daily_summary
            (trade_date, trades_taken, wins, losses, gross_pnl, brokerage_est, net_pnl, missed_wins, good_skips)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(trade_date) DO UPDATE SET
                trades_taken=excluded.trades_taken,
                wins=excluded.wins,
                losses=excluded.losses,
                gross_pnl=excluded.gross_pnl,
                brokerage_est=excluded.brokerage_est,
                net_pnl=excluded.net_pnl,
                missed_wins=excluded.missed_wins,
                good_skips=excluded.good_skips
            """,
            (date_str, trades_taken, wins, losses, gross_pnl, brokerage_est, net_pnl, missed_wins, good_skips),
        )
        conn.commit()

    return {
        "trade_date": date_str,
        "closed_trades": closed_count,
        "reviewed_missed": reviewed_missed,
        "trades_taken": trades_taken,
        "wins": wins,
        "losses": losses,
        "net_pnl": net_pnl,
        "missed_wins": missed_wins,
        "good_skips": good_skips,
    }

