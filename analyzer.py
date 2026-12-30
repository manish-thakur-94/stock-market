import math
from typing import Dict, List

import numpy as np
import pandas as pd
import yfinance as yf

from data_fetcher import add_indicators
from news_sentiment import fetch_stock_news_sentiment

HORIZONS = [
    ("Today (Intraday)", 1),
    ("This Week (5d)", 5),
    ("7 Days", 7),
    ("15 Days", 15),
    ("30 Days", 30),
    ("60 Days", 60),
    ("90 Days", 90),
    ("180 Days", 180),
    ("365 Days (1 Yr)", 365),
    ("2 Years", 730),
    ("3 Years", 1095),
    ("5 Years", 1825),
]


def resolve_symbol(query: str) -> str:
    """Resolve an NSE ticker, company name, or ISIN-like string to a yfinance symbol."""
    q = query.strip().upper()
    if q.endswith(".NS") or q.endswith(".BO"):
        return q
    # Try yfinance search if available, otherwise assume NSE equity suffix
    try:
        search = yf.Search(q, max_results=3)
        if getattr(search, "quotes", None):
            for item in search.quotes:
                sym = item.get("symbol", "")
                if sym.endswith(".NS") or sym.endswith(".BO"):
                    return sym
            return search.quotes[0].get("symbol", f"{q}.NS")
    except Exception:
        pass
    return f"{q}.NS"


def _safe_float(val, default=None):
    try:
        if val is None:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def analyze_stock_multi_horizon(query: str) -> Dict:
    """Analyze any stock/ISIN with ratios, news sentiment, verdict, and multi-horizon forecasts.

    NOTE: Educational statistical projections only — not financial advice.
    """
    symbol = resolve_symbol(query)
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period="5y", interval="1d", auto_adjust=True)
    if hist.empty or len(hist) < 30:
        return {"ok": False, "error": f"No sufficient market data found for '{query}' (resolved to '{symbol}')."}

    hist = add_indicators(hist[["Open", "High", "Low", "Close", "Volume"]].dropna())
    close_series = hist["Close"]
    current_price = float(close_series.iloc[-1])
    latest = hist.iloc[-1]

    # Daily log returns for drift & volatility estimation
    log_rets = np.log(close_series / close_series.shift(1)).dropna()
    daily_mu = float(log_rets.mean())
    daily_sigma = float(log_rets.std())
    # Cap extreme historical annualized drift for conservative educational estimates
    daily_mu = max(-0.0015, min(0.0015, daily_mu))

    # Sentiment & technical adjustments
    news = fetch_stock_news_sentiment(symbol, max_items=5)
    sent_score = news["score"]
    rsi = float(latest["RSI_14"]) if pd.notna(latest["RSI_14"]) else 50.0
    ema9 = float(latest["EMA_9"])
    ema21 = float(latest["EMA_21"])
    atr = float(latest["ATR_14"]) if pd.notna(latest["ATR_14"]) else current_price * 0.015

    trend_bias = 1 if ema9 > ema21 else -1
    score = 50.0 + (trend_bias * 10.0) + (sent_score * 15.0)
    if rsi < 35:
        score += 10.0
    elif rsi > 70:
        score -= 10.0
    score = max(0.0, min(100.0, round(score, 1)))

    if score >= 70:
        verdict = "STRONG BUY"
    elif score >= 58:
        verdict = "BUY"
    elif score <= 30:
        verdict = "STRONG SELL"
    elif score <= 42:
        verdict = "SELL"
    else:
        verdict = "HOLD"

    # Fundamentals & ratios
    info = {}
    try:
        info = ticker.info or {}
    except Exception:
        info = {}

    ratios = {
        "name": info.get("longName") or info.get("shortName") or symbol,
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "market_cap": info.get("marketCap"),
        "pe_ratio": _safe_float(info.get("trailingPE")),
        "forward_pe": _safe_float(info.get("forwardPE")),
        "pb_ratio": _safe_float(info.get("priceToBook")),
        "eps": _safe_float(info.get("trailingEps")),
        "dividend_yield": _safe_float(info.get("dividendYield")),
        "debt_to_equity": _safe_float(info.get("debtToEquity")),
        "fifty_two_week_high": _safe_float(info.get("fiftyTwoWeekHigh")),
        "fifty_two_week_low": _safe_float(info.get("fiftyTwoWeekLow")),
    }

    # Multi-horizon projections
    buy_entry = round(max(0.05, current_price - 0.25 * atr), 2)
    forecasts: List[Dict] = []
    for label, cal_days in HORIZONS:
        trading_days = max(1, int(round(cal_days * (252 / 365))))
        # Mild short-term sentiment tilt decays for long horizons
        sent_tilt = (sent_score * 0.015) if cal_days <= 30 else (sent_score * 0.005)
        expected_ret = math.exp((daily_mu * trading_days) + sent_tilt) - 1.0
        vol_band = daily_sigma * math.sqrt(trading_days)

        base_px = current_price * (1.0 + expected_ret)
        bull_px = current_price * math.exp((daily_mu * trading_days) + 0.75 * vol_band + sent_tilt)
        bear_px = current_price * math.exp((daily_mu * trading_days) - 0.75 * vol_band + sent_tilt)
        est_pct = ((base_px - current_price) / current_price) * 100.0

        forecasts.append({
            "horizon": label,
            "days": cal_days,
            "suggested_buy": buy_entry,
            "predicted_sell_base": round(base_px, 2),
            "bull_case": round(bull_px, 2),
            "bear_case": round(bear_px, 2),
            "est_return_pct": round(est_pct, 2),
        })

    return {
        "ok": True,
        "symbol": symbol,
        "current_price": round(current_price, 2),
        "verdict": verdict,
        "verdict_score": score,
        "rsi": round(rsi, 2),
        "sentiment": news,
        "ratios": ratios,
        "forecasts": forecasts,
        "note": "Educational statistical projection based on historical drift, volatility, technicals, and RSS sentiment. Not financial advice.",
    }

