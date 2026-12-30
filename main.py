import argparse

import config
from alerts import format_alert, generate_signal, send_telegram_alert
from data_fetcher import add_indicators, fetch_ohlcv
from paper_trader import count_trades_today, init_db, list_recent_trades, record_paper_trade


def run_scan(log_trades: bool = False) -> None:
    init_db()
    trades_today = count_trades_today()
    print(f"Scanning {len(config.WATCHLIST)} stocks | Paper trades today: {trades_today}/{config.MAX_DAILY_TRADES}\n")

    for symbol in config.WATCHLIST:
        df = fetch_ohlcv(symbol, period=config.DEFAULT_PERIOD, interval=config.DEFAULT_INTERVAL)
        if df.empty:
            print(f"[SKIP] No data returned for {symbol}")
            continue

        df = add_indicators(df)
        signal = generate_signal(symbol, df)
        if not signal:
            print(f"[HOLD] {symbol} | Close: ₹{df.iloc[-1]['Close']:.2f} | RSI: {df.iloc[-1]['RSI_14']:.1f}")
            continue

        msg = format_alert(signal)
        print(msg)
        send_telegram_alert(msg)

        if log_trades:
            if trades_today >= config.MAX_DAILY_TRADES:
                print("  -> Daily paper trade limit reached, not logging.\n")
                continue
            qty = max(1, int((config.INITIAL_CAPITAL * 0.10) // signal["entry"]))
            trade_id = record_paper_trade(
                symbol=signal["symbol"],
                side=signal["side"],
                entry_price=signal["entry"],
                stop_loss=signal["stop_loss"],
                target_price=signal["target"],
                quantity=qty,
                reason=signal["reason"],
            )
            trades_today += 1
            print(f"  -> Logged paper trade #{trade_id} (qty={qty})\n")
        else:
            print()


def show_history() -> None:
    init_db()
    trades = list_recent_trades(limit=15)
    if not trades:
        print("No paper trades logged yet.")
        return
    print("Recent Paper Trades:")
    for t in trades:
        print(
            f"#{t['id']} {t['trade_date']} | {t['side']} {t['symbol']} x{t['quantity']} "
            f"@ ₹{t['entry_price']} | SL ₹{t['stop_loss']} | Tgt ₹{t['target_price']} | {t['status']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Educational Stock Market Paper Trading Scanner")
    parser.add_argument("--log", action="store_true", help="Log generated signals as paper trades in SQLite")
    parser.add_argument("--history", action="store_true", help="Show recent paper trades")
    args = parser.parse_args()

    if args.history:
        show_history()
    else:
        run_scan(log_trades=args.log)


if __name__ == "__main__":
    main()

