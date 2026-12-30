# Stock Market Paper Trading & Alerts (Educational)

An educational Python project for analysing Indian (NSE) stocks, generating rule-based/ML trade alerts, and logging **paper trades only** (no live orders).

## Phase 1 Setup

1. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
2. Edit `WATCHLIST` in `config.py` with your NSE symbols (append `.NS`).
3. Run a scan:
   ```powershell
   python main.py
   ```
4. Run a scan and log paper trades to `paper_trades.db`:
   ```powershell
   python main.py --log
   ```
5. View recent paper trades:
   ```powershell
   python main.py --history
   ```

## Optional Telegram Alerts

Create a `.env` file in the project root:
```env
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

## Roadmap
- **Phase 1 (Done):** Watchlist config, `yfinance` data fetcher, core technical indicators, SQLite paper-trading ledger, console + optional Telegram alerts.
- **Phase 2:** Zerodha Kite Connect adapter (optional), intraday scheduling, backtester with brokerage/STT modeling.
- **Phase 3:** News sentiment (FinBERT), company fundamentals, PDF/earnings document analysis.
- **Phase 4:** ML model training (`XGBoost` / `LightGBM` / `scikit-learn`) on combined features + Streamlit dashboard.

