"""Core configuration and strategy parameters for NIFTY 50 Strategy 25K."""
from __future__ import annotations

import os
from datetime import time
from pathlib import Path
import pytz

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "nifty50_strategy_25k.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")

IST = pytz.timezone("Asia/Kolkata")

# --- Market Schedule (IST) ---
SCAN_START_TIME = time(9, 30, 0)       # 09:30 AM IST
SCAN_END_TIME = time(14, 55, 0)        # 02:55 PM IST
AUTO_SQUAREOFF_TIME = time(15, 12, 0)  # 03:12 PM IST
MARKET_OPEN_TIME = time(9, 15, 0)
MARKET_CLOSE_TIME = time(15, 30, 0)

# --- Dual-Index Gate Thresholds ---
NIFTY_MIN_POINTS = 50.0
BANKNIFTY_MIN_POINTS = 200.0

# DhanHQ Index Security IDs (IDX_I segment)
NIFTY_SECURITY_ID = "13"
BANKNIFTY_SECURITY_ID = "25"

# Angel One SmartAPI Index Tokens (NSE segment) & ScripMaster Cache
ANGEL_NIFTY_TOKEN = "99926000"
ANGEL_NIFTY_SYMBOL = "Nifty 50"
ANGEL_BANKNIFTY_TOKEN = "99926009"
ANGEL_BANKNIFTY_SYMBOL = "Nifty Bank"
ANGEL_SCRIP_MASTER_URL = (
    "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
)
ANGEL_SCRIP_MASTER_CACHE = BASE_DIR / "angelone_scrip_master_cache.json"

# --- VWAP Touch & Reverse Setup Parameters ---
VWAP_TOUCH_TOLERANCE_PCT = 0.0025   # 0.25% max distance for touch
VWAP_CLOSE_MAX_PCT = 0.0070         # <= 0.70% max distance for reversal close
MA_PERIOD = 20                      # 20-period Moving Average on 1H & 5m

# --- Option Selection Parameters ---
OPTION_MIN_PREMIUM = 15.0           # ₹15
OPTION_MAX_PREMIUM = 35.0           # ₹35

# --- Risk & Position Sizing Parameters ---
INITIAL_PAPER_WALLET = 25000.0      # ₹25,000 default paper wallet
MIN_TRADE_CAPITAL = 15000.0         # ₹15,000 minimum capital per trade
MAX_TRADE_CAPITAL = 24500.0         # ₹24,500 maximum capital per trade
MAX_ACTIVE_TRADES = 1               # Maximum 1 active trade at a time
STOP_LOSS_PCT = -0.10               # -10% hard Stop-Loss
TARGET_TRAIL_TRIGGER_PCT = 0.10     # +10% target zone start (locks in profit / trailing floor)
TARGET_HARD_EXIT_PCT = 0.15         # +15% hard Target exit
TRAILING_PULLBACK_PCT = 0.02        # 2% trailing pullback from peak once >= +10% reached
MAX_CONSECUTIVE_LOSSES = 2          # 2L daily circuit breaker

# --- Background Worker Intervals ---
PRICE_TICK_INTERVAL_SEC = 2.0       # Monitor active trade & index gate every 2 seconds
SCAN_INTERVAL_SEC = 10.0            # Full 50-stock scan interval when hunting setups
