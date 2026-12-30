import os
from dotenv import load_dotenv

load_dotenv()

# Daily paper-trading rules (educational only — equity cash, no F&O)
DAILY_CAPITAL = 50_000.0  # INR at the start of each day
MAX_DAILY_TRADES = 8      # Max full trades (buy + sell) per day
STOP_LOSS_PCT = 0.015     # 1.5%
TARGET_PCT = 0.025        # 2.5%

# Realistic equity-cash cost estimate (round-trip brokerage + STT/charges as % of turnover)
EST_ROUND_TRIP_COST_PCT = 0.0012  # ~0.12%

# Signal confidence threshold (0-100)
MIN_CONFIDENCE_FOR_TRADE = 60.0

# NSE market hours (IST)
MARKET_OPEN_TIME = "09:15"
MARKET_CLOSE_TIME = "15:30"

# Nifty 50 + Nifty Next 50 (Nifty 100) liquid universe for yfinance (.NS)
NIFTY_100_UNIVERSE = [
    # Nifty 50
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "BHARTIARTL.NS", "SBIN.NS", "ITC.NS", "LT.NS", "HINDUNILVR.NS",
    "KOTAKBANK.NS", "AXISBANK.NS", "BAJFINANCE.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "ASIANPAINT.NS", "NTPC.NS", "POWERGRID.NS", "ULTRACEMCO.NS",
    "TATASTEEL.NS", "M&M.NS", "ONGC.NS", "WIPRO.NS", "HCLTECH.NS",
    "TECHM.NS", "ADANIPORTS.NS", "JSWSTEEL.NS", "COALINDIA.NS", "NESTLEIND.NS",
    "GRASIM.NS", "CIPLA.NS", "DRREDDY.NS", "EICHERMOT.NS", "HEROMOTOCO.NS",
    "BRITANNIA.NS", "BAJAJFINSV.NS", "INDUSINDBK.NS", "APOLLOHOSP.NS", "TRENT.NS",
    # Nifty Next 50 (liquid representative set)
    "HAL.NS", "BEL.NS", "SIEMENS.NS", "ABB.NS", "DLF.NS",
    "GODREJCP.NS", "PIDILITIND.NS", "HAVELLS.NS", "BANKBARODA.NS", "PNB.NS",
    "CANBK.NS", "GAIL.NS", "IOC.NS", "BPCL.NS", "VEDL.NS",
    "AMBUJACEM.NS", "ICICIPRULI.NS", "CHOLAFIN.NS", "DABUR.NS", "COLPAL.NS",
]

# Default scan settings
DEFAULT_PERIOD = "3mo"
DEFAULT_INTERVAL = "1d"
INTRADAY_PERIOD = "5d"
INTRADAY_INTERVAL = "5m"

# Local storage
BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "paper_trades.db")
MODEL_DIR = os.path.join(BASE_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "signal_model.joblib")

# Optional Telegram alerts (unused when using local Streamlit)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Google Apps Script Web App URL for daily email summaries
GAS_WEBAPP_URL = os.getenv(
    "GAS_WEBAPP_URL",
    "https://script.google.com/macros/s/AKfycbwYRlHoE2oCYGIlp3GqiMpHWlR-Wruj3sfdJtexHoUk1i8FJodCjaSfUexS5RwAqY2y/exec",
)
