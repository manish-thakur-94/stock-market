import argparse
import os
from typing import Dict, List

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split

import config
from data_fetcher import add_indicators, fetch_ohlcv

FEATURES = ["EMA_9", "EMA_21", "SMA_50", "RSI_14", "MACD", "MACD_Signal", "ATR_14", "Vol_Ratio"]


def _build_training_frame(symbols: List[str], period: str = "6mo") -> pd.DataFrame:
    frames = []
    for sym in symbols:
        df = fetch_ohlcv(sym, period=period, interval="1d")
        if df.empty or len(df) < 60:
            continue
        df = add_indicators(df)
        # Label: 1 if next-day close > today's close, else 0
        df["target"] = (df["Close"].shift(-1) > df["Close"]).astype(int)
        df = df.dropna(subset=FEATURES + ["target"]).copy()
        frames.append(df[FEATURES + ["target"]])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def train_model(max_symbols: int = 12, period: str = "6mo") -> Dict:
    """Train a local scikit-learn GradientBoosting model on Nifty 100 historical data."""
    symbols = config.NIFTY_100_UNIVERSE[:max_symbols]
    data = _build_training_frame(symbols, period=period)
    if data.empty or len(data) < 100:
        return {"ok": False, "error": "Insufficient historical data to train model."}

    X = data[FEATURES].replace([np.inf, -np.inf], np.nan).fillna(0.0)
    y = data["target"].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = GradientBoostingClassifier(random_state=42, n_estimators=100, max_depth=3)
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)[:, 1]
    acc = float(accuracy_score(y_test, preds))
    auc = float(roc_auc_score(y_test, probs)) if len(set(y_test)) > 1 else 0.5

    os.makedirs(config.MODEL_DIR, exist_ok=True)
    bundle = {
        "model": model,
        "features": FEATURES,
        "accuracy": round(acc, 4),
        "roc_auc": round(auc, 4),
        "samples": len(data),
    }
    joblib.dump(bundle, config.MODEL_PATH)

    importances = dict(zip(FEATURES, [round(float(v), 4) for v in model.feature_importances_]))
    return {
        "ok": True,
        "samples": len(data),
        "accuracy": round(acc, 4),
        "roc_auc": round(auc, 4),
        "feature_importances": importances,
        "model_path": config.MODEL_PATH,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train baseline ML signal model on Nifty 100 data")
    parser.add_argument("--dry-run", action="store_true", help="Verify imports and config without downloading data")
    parser.add_argument("--symbols", type=int, default=12, help="Number of Nifty 100 symbols to train on")
    args = parser.parse_args()

    if args.dry_run:
        print(f"Trainer OK | Features: {FEATURES} | Model path: {config.MODEL_PATH}")
        return

    res = train_model(max_symbols=args.symbols)
    print(res)


if __name__ == "__main__":
    main()

