import os
from datetime import datetime, timedelta, timezone

import joblib
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from alerts import generate_signal
from data_fetcher import add_indicators, fetch_ohlcv
from eod_reviewer import run_eod_review
from news_sentiment import fetch_stock_news_sentiment
from paper_trader import (
    close_paper_trade,
    count_trades_today,
    init_db,
    list_daily_summaries,
    list_missed_opportunities,
    list_recent_trades,
    list_trades_today,
    record_missed_opportunity,
    record_paper_trade,
)
from trainer import train_model

IST = timezone(timedelta(hours=5, minutes=30))

st.set_page_config(page_title="Nifty 100 Paper Trader (Educational)", layout="wide")
init_db()


def is_market_open() -> bool:
    now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    t = now.strftime("%H:%M")
    return config.MARKET_OPEN_TIME <= t <= config.MARKET_CLOSE_TIME


st.title("Nifty 100 Paper Trading Alerts (Educational)")
st.caption("100% Local & Open Source | Equity Cash Only (No F&O) | ₹50,000/day | Max 8 Full Trades/Day")

with st.sidebar:
    st.header("Session Controls")
    market_status = "OPEN (IST)" if is_market_open() else "CLOSED (IST)"
    st.metric("NSE Market Status", market_status, datetime.now(IST).strftime("%H:%M IST"))
    scan_count = st.slider(
        "Stocks to scan (from Nifty 100)",
        min_value=5,
        max_value=len(config.NIFTY_100_UNIVERSE),
        value=15,
        step=5,
    )
    interval = st.selectbox("Candle Interval", ["5m", "15m", "1d"], index=2)
    period = "5d" if interval in ("5m", "15m") else "3mo"
    use_news = st.checkbox("Include News Sentiment (RSS + VADER)", value=True)
    auto_log = st.checkbox("Auto-log top signals (up to 8/day)", value=False)
    st.divider()
    st.write("Starting Daily Capital: **₹50,000**")
    st.write("Max Trades/Day: **8**")
    st.write("Mode: **Paper Trading Only**")

trades_today = list_trades_today()
missed_all = list_missed_opportunities(limit=100)
realized_pnl = sum((t.get("net_pnl") or 0.0) for t in trades_today if t["status"] == "CLOSED")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Daily Capital", f"₹{config.DAILY_CAPITAL:,.0f}")
c2.metric("Trades Today", f"{len(trades_today)} / {config.MAX_DAILY_TRADES}")
c3.metric("Net PnL (Today)", f"₹{realized_pnl:,.2f}")
c4.metric("Missed Opportunities", len(missed_all))

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Live Scanner & Alerts",
    "Today's Trades (Max 8)",
    "Missed Opportunities & EOD Review",
    "Charts & Indicators",
    "30-Day Learning Lab",
])

with tab1:
    st.subheader("Scan Nifty 100 Universe")
    if st.button("Scan Now", type="primary"):
        signals = []
        progress = st.progress(0)
        universe = config.NIFTY_100_UNIVERSE[:scan_count]
        for idx, symbol in enumerate(universe):
            df = fetch_ohlcv(symbol, period=period, interval=interval)
            if not df.empty:
                df = add_indicators(df)
                sent_info = fetch_stock_news_sentiment(symbol) if use_news else {"score": 0.0, "label": "NEUTRAL", "headlines": []}
                sig = generate_signal(symbol, df, sentiment_score=sent_info["score"])
                if sig:
                    sig["sentiment_label"] = sent_info["label"]
                    sig["headlines"] = sent_info["headlines"]
                    signals.append(sig)
            progress.progress((idx + 1) / len(universe))
        progress.empty()
        signals.sort(key=lambda s: s["confidence"], reverse=True)
        st.session_state["last_signals"] = signals

        if auto_log and signals:
            trades_used = count_trades_today()
            per_trade_budget = config.DAILY_CAPITAL / config.MAX_DAILY_TRADES
            for sig in signals:
                qty = max(1, int(per_trade_budget // sig["entry"]))
                if trades_used < config.MAX_DAILY_TRADES and sig["confidence"] >= config.MIN_CONFIDENCE_FOR_TRADE:
                    record_paper_trade(
                        symbol=sig["symbol"],
                        side=sig["side"],
                        entry_price=sig["entry"],
                        stop_loss=sig["stop_loss"],
                        target_price=sig["target"],
                        quantity=qty,
                        reason=sig["reason"],
                        confidence=sig["confidence"],
                        sentiment_score=sig["sentiment_score"],
                    )
                    trades_used += 1
                else:
                    record_missed_opportunity(
                        symbol=sig["symbol"],
                        side=sig["side"],
                        signal_price=sig["entry"],
                        stop_loss=sig["stop_loss"],
                        target_price=sig["target"],
                        reason=sig["reason"],
                        skip_reason="Auto-skipped (daily limit or below confidence threshold)",
                        confidence=sig["confidence"],
                        sentiment_score=sig["sentiment_score"],
                    )
            st.success("Auto-logging completed for scanned signals.")
            st.rerun()

    signals = st.session_state.get("last_signals", [])
    if not signals:
        st.info("Click **Scan Now** to scan Nifty 100 stocks for ranked BUY/SELL setups.")
    else:
        st.write(f"Found **{len(signals)}** active setups (sorted by confidence):")
        trades_used = count_trades_today()
        per_trade_budget = config.DAILY_CAPITAL / config.MAX_DAILY_TRADES

        for sig in signals:
            qty = max(1, int(per_trade_budget // sig["entry"]))
            col_a, col_b, col_c = st.columns([5, 1.5, 1.5])
            with col_a:
                badge = "🟢 BUY" if sig["side"] == "BUY" else "🔴 SELL"
                st.markdown(
                    f"**{badge} {sig['symbol']}** (Conf: **{sig['confidence']:.0f}%**) — "
                    f"Entry: ₹{sig['entry']:.2f} | SL: ₹{sig['stop_loss']:.2f} | Target: ₹{sig['target']:.2f} | "
                    f"RSI: {sig['rsi']} | Sentiment: {sig.get('sentiment_label', 'NEUTRAL')} ({sig['sentiment_score']:+.2f}) | Qty: {qty}"
                )
                st.caption(sig["reason"])
            with col_b:
                if st.button("Take Trade", key=f"take_{sig['symbol']}_{sig['side']}"):
                    if trades_used >= config.MAX_DAILY_TRADES:
                        st.warning("Daily limit of 8 trades reached.")
                    else:
                        record_paper_trade(
                            symbol=sig["symbol"],
                            side=sig["side"],
                            entry_price=sig["entry"],
                            stop_loss=sig["stop_loss"],
                            target_price=sig["target"],
                            quantity=qty,
                            reason=sig["reason"],
                            confidence=sig["confidence"],
                            sentiment_score=sig["sentiment_score"],
                        )
                        st.success(f"Logged {sig['symbol']}!")
                        st.rerun()
            with col_c:
                if st.button("Log Missed", key=f"miss_{sig['symbol']}_{sig['side']}"):
                    record_missed_opportunity(
                        symbol=sig["symbol"],
                        side=sig["side"],
                        signal_price=sig["entry"],
                        stop_loss=sig["stop_loss"],
                        target_price=sig["target"],
                        reason=sig["reason"],
                        skip_reason="Manually skipped for EOD review",
                        confidence=sig["confidence"],
                        sentiment_score=sig["sentiment_score"],
                    )
                    st.info(f"Saved {sig['symbol']} as missed.")
                    st.rerun()

with tab2:
    st.subheader("Today's Executed Paper Trades")
    if not trades_today:
        st.info("No paper trades taken today yet.")
    else:
        df_today = pd.DataFrame(trades_today)
        cols = ["id", "symbol", "side", "entry_price", "stop_loss", "target_price", "quantity", "confidence", "status", "exit_price", "net_pnl"]
        st.dataframe(df_today[[c for c in cols if c in df_today.columns]], use_container_width=True)

        open_trades = [t for t in trades_today if t["status"] == "OPEN"]
        if open_trades:
            st.markdown("### Close an Open Paper Trade (Manual)")
            selected_id = st.selectbox(
                "Select Trade ID",
                [t["id"] for t in open_trades],
                format_func=lambda tid: next(f"#{t['id']} {t['side']} {t['symbol']} @ ₹{t['entry_price']}" for t in open_trades if t["id"] == tid),
            )
            exit_px = st.number_input("Exit Price (₹)", min_value=0.05, value=100.0, step=0.5)
            if st.button("Close Trade"):
                net_pnl = close_paper_trade(selected_id, exit_px)
                st.success(f"Closed trade #{selected_id} | Net PnL: ₹{net_pnl}")
                st.rerun()

    st.divider()
    st.subheader("Recent Trade History")
    recent = list_recent_trades(limit=50)
    if recent:
        st.dataframe(pd.DataFrame(recent), use_container_width=True)

with tab3:
    st.subheader("Missed Opportunities & End-of-Day Review")
    if st.button("Run EOD Review Now", type="primary"):
        summary = run_eod_review()
        st.success(
            f"EOD Review complete ({summary['trade_date']}): "
            f"Closed {summary['closed_trades']} trades | Reviewed {summary['reviewed_missed']} missed | "
            f"Net PnL: ₹{summary['net_pnl']}"
        )
        st.rerun()

    if not missed_all:
        st.info("No missed opportunities logged yet.")
    else:
        st.dataframe(pd.DataFrame(missed_all), use_container_width=True)

with tab4:
    st.subheader("Stock Chart & Technical Indicators")
    selected_stock = st.selectbox("Select Nifty 100 Stock", config.NIFTY_100_UNIVERSE, index=0)
    df_chart = fetch_ohlcv(selected_stock, period=period, interval=interval)
    if df_chart.empty:
        st.warning("Could not load chart data.")
    else:
        df_chart = add_indicators(df_chart)
        fig = go.Figure()
        fig.add_trace(go.Candlestick(
            x=df_chart.index,
            open=df_chart["Open"],
            high=df_chart["High"],
            low=df_chart["Low"],
            close=df_chart["Close"],
            name="Price",
        ))
        fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart["EMA_9"], mode="lines", name="EMA 9"))
        fig.add_trace(go.Scatter(x=df_chart.index, y=df_chart["EMA_21"], mode="lines", name="EMA 21"))
        fig.update_layout(height=500, xaxis_rangeslider_visible=False, title=f"{selected_stock} ({interval})")
        st.plotly_chart(fig, use_container_width=True)

        if use_news:
            st.markdown("### Latest Headlines")
            news = fetch_stock_news_sentiment(selected_stock)
            st.write(f"Sentiment: **{news['label']}** ({news['score']:+.2f})")
            for h in news["headlines"]:
                st.write(f"- {h}")

with tab5:
    st.subheader("30-Day Learning Lab")
    st.caption("Track daily progress and retrain your local scikit-learn model on Nifty 100 data.")

    if os.path.exists(config.MODEL_PATH):
        bundle = joblib.load(config.MODEL_PATH)
        m1, m2, m3 = st.columns(3)
        m1.metric("Model Samples", bundle.get("samples", 0))
        m2.metric("Validation Accuracy", f"{bundle.get('accuracy', 0) * 100:.1f}%")
        m3.metric("ROC-AUC", f"{bundle.get('roc_auc', 0):.3f}")
    else:
        st.info("No trained ML model yet. Click **Retrain Model** below to build your baseline model.")

    if st.button("Retrain Model (Nifty 100 Baseline)", type="primary"):
        with st.spinner("Training GradientBoosting model on historical Nifty 100 data..."):
            res = train_model(max_symbols=12, period="6mo")
        if res.get("ok"):
            st.success(f"Model trained! Accuracy: {res['accuracy']*100:.1f}% | ROC-AUC: {res['roc_auc']:.3f}")
            st.bar_chart(pd.Series(res["feature_importances"], name="Importance"))
        else:
            st.error(res.get("error", "Training failed."))

    st.divider()
    st.subheader("Daily Summaries (30-Day Log)")
    summaries = list_daily_summaries(limit=30)
    if summaries:
        df_sum = pd.DataFrame(summaries)
        st.dataframe(df_sum, use_container_width=True)
    else:
        st.info("No daily summaries yet. Run **EOD Review** after trading to build your 30-day history.")
