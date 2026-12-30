import pandas as pd
import yfinance as yf


def fetch_ohlcv(symbol: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame:
    """Fetch OHLCV data for a stock symbol via yfinance.

    Structured so Zerodha Kite Connect can be swapped in later.
    """
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=period, interval=interval, auto_adjust=True)
    if df.empty:
        return df
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.dropna(inplace=True)
    return df


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute core technical indicators using pure pandas/numpy."""
    if df.empty:
        return df

    out = df.copy()
    close = out["Close"]

    # Moving Averages
    out["EMA_9"] = close.ewm(span=9, adjust=False).mean()
    out["EMA_21"] = close.ewm(span=21, adjust=False).mean()
    out["SMA_50"] = close.rolling(window=50).mean()

    # RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    out["RSI_14"] = 100 - (100 / (1 + rs))

    # MACD (12, 26, 9)
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    out["MACD"] = ema_12 - ema_26
    out["MACD_Signal"] = out["MACD"].ewm(span=9, adjust=False).mean()

    # Bollinger Bands (20, 2)
    bb_mid = close.rolling(window=20).mean()
    bb_std = close.rolling(window=20).std()
    out["BB_Mid"] = bb_mid
    out["BB_Upper"] = bb_mid + 2 * bb_std
    out["BB_Lower"] = bb_mid - 2 * bb_std

    # Average True Range (ATR 14)
    high_low = out["High"] - out["Low"]
    high_close = (out["High"] - close.shift()).abs()
    low_close = (out["Low"] - close.shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    out["ATR_14"] = tr.rolling(window=14).mean()

    # Volume Spike Ratio
    out["Vol_SMA_20"] = out["Volume"].rolling(window=20).mean()
    out["Vol_Ratio"] = out["Volume"] / out["Vol_SMA_20"].replace(0, float("nan"))

    return out

