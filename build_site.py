import json
import os
from datetime import datetime, timedelta, timezone

import config
from alerts import generate_signal
from analyzer import analyze_stock_multi_horizon
from data_fetcher import add_indicators, fetch_ohlcv
from news_sentiment import fetch_stock_news_sentiment

IST = timezone(timedelta(hours=5, minutes=30))
DOCS_DIR = os.path.join(config.BASE_DIR, "docs")
OUTPUT_JSON = os.path.join(DOCS_DIR, "data.json")


def build_snapshot(max_symbols: int = 25, use_news: bool = True) -> dict:
    movers = []
    signals = []
    universe = config.NIFTY_100_UNIVERSE[:max_symbols]

    for symbol in universe:
        df = fetch_ohlcv(symbol, period="3mo", interval="1d")
        if df.empty or len(df) < 2:
            continue

        last_close = float(df["Close"].iloc[-1])
        prev_close = float(df["Close"].iloc[-2])
        change_pct = ((last_close - prev_close) / prev_close) * 100.0 if prev_close else 0.0

        movers.append({
            "symbol": symbol,
            "close": round(last_close, 2),
            "change_pct": round(change_pct, 2),
        })

        df_ind = add_indicators(df)
        sent_score = 0.0
        sent_label = "NEUTRAL"
        if use_news:
            sent = fetch_stock_news_sentiment(symbol, max_items=3)
            sent_score = sent["score"]
            sent_label = sent["label"]

        sig = generate_signal(symbol, df_ind, sentiment_score=sent_score)
        if sig:
            now_stamp = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
            target_stamp = datetime.now(IST).strftime("%Y-%m-%d") + " 15:30 IST"
            entry_px = round(sig["entry"], 2)
            target_px = round(sig["target"], 2)
            est_pnl_pct = (
                ((target_px - entry_px) / entry_px) * 100.0
                if sig["side"] == "BUY"
                else ((entry_px - target_px) / entry_px) * 100.0
            ) if entry_px else 0.0
            sig["sentiment_label"] = sent_label
            sig["entry"] = entry_px
            sig["stop_loss"] = round(sig["stop_loss"], 2)
            sig["target"] = target_px
            sig["entry_time"] = now_stamp
            sig["target_time"] = target_stamp
            sig["last_close"] = round(last_close, 2)
            sig["est_pnl_pct"] = round(est_pnl_pct, 2)
            signals.append(sig)

    movers_sorted = sorted(movers, key=lambda x: x["change_pct"], reverse=True)
    top_gainers = movers_sorted[:5]
    top_losers = sorted(movers, key=lambda x: x["change_pct"])[:5]
    signals_sorted = sorted(signals, key=lambda x: x["confidence"], reverse=True)[:config.MAX_DAILY_TRADES]

    advancers = sum(1 for m in movers if m["change_pct"] > 0)
    decliners = sum(1 for m in movers if m["change_pct"] < 0)

    now_ist = datetime.now(IST)

    # Pre-compute multi-horizon forecasts for the top 8 scanned stocks for GitHub Pages
    forecast_symbols = list(dict.fromkeys(
        [s["symbol"] for s in signals_sorted[:5]] + [m["symbol"] for m in top_gainers[:3]]
    ))[:8]
    predictions = {}
    for sym in forecast_symbols:
        res = analyze_stock_multi_horizon(sym)
        if res.get("ok"):
            predictions[sym] = res

    # Fetch last close value & recorded date for 10 Indian + 5 International indices
    index_map = [
        # India (10)
        ("NIFTY 50", "^NSEI", "IST"),
        ("SENSEX", "^BSESN", "IST"),
        ("BANK NIFTY", "^NSEBANK", "IST"),
        ("NIFTY IT", "^CNXIT", "IST"),
        ("NIFTY PHARMA", "^CNXPHARMA", "IST"),
        ("NIFTY AUTO", "^CNXAUTO", "IST"),
        ("NIFTY FMCG", "^CNXFMCG", "IST"),
        ("NIFTY METAL", "^CNXMETAL", "IST"),
        ("NIFTY ENERGY", "^CNXENERGY", "IST"),
        ("INDIA VIX", "^INDIAVIX", "IST"),
        # International (5)
        ("S&P 500", "^GSPC", "US"),
        ("NASDAQ", "^IXIC", "US"),
        ("DOW JONES", "^DJI", "US"),
        ("FTSE 100", "^FTSE", "UK"),
        ("NIKKEI 225", "^N225", "JP"),
    ]
    indices_status = []
    for label, yf_sym, region in index_map:
        idf = fetch_ohlcv(yf_sym, period="5d", interval="1d")
        if not idf.empty:
            last_close = round(float(idf["Close"].iloc[-1]), 2)
            last_date = idf.index[-1].strftime("%Y-%m-%d")
            prev_close = float(idf["Close"].iloc[-2]) if len(idf) >= 2 else last_close
            chg_pct = round(((last_close - prev_close) / prev_close) * 100.0, 2) if prev_close else 0.0
            indices_status.append({
                "name": label,
                "symbol": yf_sym,
                "region": region,
                "last_close": last_close,
                "change_pct": chg_pct,
                "last_close_date": last_date,
            })

    return {
        "updated_at": now_ist.strftime("%Y-%m-%d %H:%M IST"),
        "daily_capital": config.DAILY_CAPITAL,
        "max_daily_trades": config.MAX_DAILY_TRADES,
        "market_summary": {
            "scanned": len(movers),
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": len(movers) - advancers - decliners,
        },
        "indices_status": indices_status,
        "top_gainers": top_gainers,
        "top_losers": top_losers,
        "signals": signals_sorted,
        "predictions": predictions,
    }


def main() -> None:
    os.makedirs(DOCS_DIR, exist_ok=True)
    payload = build_snapshot()
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Wrote {OUTPUT_JSON} ({payload['market_summary']['scanned']} stocks, {len(payload['signals'])} signals)")


if __name__ == "__main__":
    main()

