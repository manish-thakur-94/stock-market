import os
from typing import Dict, Optional

import joblib
import pandas as pd
import requests

import config

_MODEL_CACHE = None


def _load_model():
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE
    if os.path.exists(config.MODEL_PATH):
        try:
            _MODEL_CACHE = joblib.load(config.MODEL_PATH)
        except Exception:
            _MODEL_CACHE = None
    return _MODEL_CACHE


def _ml_buy_probability(latest: pd.Series) -> Optional[float]:
    bundle = _load_model()
    if not bundle:
        return None
    try:
        model = bundle["model"]
        features = bundle["features"]
        row = [[float(latest.get(f, 0.0) if pd.notna(latest.get(f, 0.0)) else 0.0) for f in features]]
        prob = model.predict_proba(row)[0][1]
        return float(prob)
    except Exception:
        return None


def generate_signal(
    symbol: str,
    df: pd.DataFrame,
    sentiment_score: float = 0.0,
) -> Optional[Dict]:
    """Generate a BUY/SELL signal with a composite confidence score (0-100)."""
    if df.empty or len(df) < 30:
        return None

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    close = float(latest["Close"])
    rsi = float(latest["RSI_14"]) if pd.notna(latest["RSI_14"]) else 50.0
    ema9 = float(latest["EMA_9"])
    ema21 = float(latest["EMA_21"])
    prev_ema9 = float(prev["EMA_9"])
    prev_ema21 = float(prev["EMA_21"])
    macd = float(latest["MACD"])
    macd_sig = float(latest["MACD_Signal"])
    vol_ratio = float(latest["Vol_Ratio"]) if pd.notna(latest.get("Vol_Ratio")) else 1.0

    bullish_cross = prev_ema9 <= prev_ema21 and ema9 > ema21
    bearish_cross = prev_ema9 >= prev_ema21 and ema9 < ema21

    side = None
    reasons = []
    tech_score = 50.0

    if (bullish_cross or (ema9 > ema21 and macd > macd_sig)) and rsi < 72:
        side = "BUY"
        tech_score += 12 if bullish_cross else 6
        if macd > macd_sig:
            tech_score += 6
        if 40 <= rsi <= 65:
            tech_score += 6
        if vol_ratio >= 1.2:
            tech_score += 5
            reasons.append(f"Vol {vol_ratio:.1f}x")
        reasons.insert(0, "EMA9>EMA21 & MACD bullish" + (" (fresh cross)" if bullish_cross else ""))
    elif (bearish_cross or (ema9 < ema21 and macd < macd_sig)) and rsi > 28:
        side = "SELL"
        tech_score += 12 if bearish_cross else 6
        if macd < macd_sig:
            tech_score += 6
        if 35 <= rsi <= 60:
            tech_score += 6
        if vol_ratio >= 1.2:
            tech_score += 5
            reasons.append(f"Vol {vol_ratio:.1f}x")
        reasons.insert(0, "EMA9<EMA21 & MACD bearish" + (" (fresh cross)" if bearish_cross else ""))

    if not side:
        return None

    # Blend news sentiment (-1..+1 -> up to +/-10 points)
    sentiment_adj = (sentiment_score * 10.0) if side == "BUY" else (-sentiment_score * 10.0)
    confidence = tech_score + sentiment_adj

    # Blend ML probability if trained model exists
    ml_prob = _ml_buy_probability(latest)
    if ml_prob is not None:
        side_prob = ml_prob if side == "BUY" else (1.0 - ml_prob)
        confidence = 0.65 * confidence + 0.35 * (side_prob * 100.0)
        reasons.append(f"ML {side_prob * 100:.0f}%")

    confidence = max(0.0, min(99.0, round(confidence, 1)))

    sl = close * (1 - config.STOP_LOSS_PCT) if side == "BUY" else close * (1 + config.STOP_LOSS_PCT)
    tgt = close * (1 + config.TARGET_PCT) if side == "BUY" else close * (1 - config.TARGET_PCT)

    return {
        "symbol": symbol,
        "side": side,
        "entry": close,
        "stop_loss": sl,
        "target": tgt,
        "rsi": round(rsi, 2),
        "confidence": confidence,
        "sentiment_score": round(sentiment_score, 3),
        "reason": " | ".join(reasons),
    }


def format_alert(signal: Dict) -> str:
    return (
        f"[PAPER ALERT | {signal.get('confidence', 0):.0f}%] {signal['side']} {signal['symbol']}\n"
        f"  Entry : ₹{signal['entry']:.2f}\n"
        f"  SL    : ₹{signal['stop_loss']:.2f}\n"
        f"  Target: ₹{signal['target']:.2f}\n"
        f"  RSI   : {signal['rsi']} | Sentiment: {signal.get('sentiment_score', 0):+.2f}\n"
        f"  Reason: {signal['reason']}"
    )


def send_telegram_alert(message: str) -> bool:
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": config.TELEGRAM_CHAT_ID, "text": message},
            timeout=10,
        )
        return resp.ok
    except requests.RequestException:
        return False
