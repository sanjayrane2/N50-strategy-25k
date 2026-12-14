"""SQLAlchemy ORM models for trades, strategy config, and daily risk stats."""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text

from app.config import (
    BANKNIFTY_MIN_POINTS,
    INITIAL_PAPER_WALLET,
    MA_PERIOD,
    MAX_CONSECUTIVE_LOSSES,
    MAX_TRADE_CAPITAL,
    MIN_TRADE_CAPITAL,
    NIFTY_MIN_POINTS,
    OPTION_MAX_PREMIUM,
    OPTION_MIN_PREMIUM,
)
from app.database import Base


class SystemConfig(Base):
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, default=1)
    mode = Column(String(10), nullable=False, default="PAPER")          # PAPER | LIVE
    active_broker = Column(String(20), nullable=False, default="DHAN")  # DHAN | ANGELONE
    active_strategy_id = Column(Integer, nullable=False, default=1)
    dhan_client_id = Column(String(64), nullable=True, default="")
    dhan_access_token = Column(String(2048), nullable=True, default="")
    angel_api_key = Column(String(256), nullable=True, default="")
    angel_client_id = Column(String(64), nullable=True, default="")
    angel_pin = Column(String(64), nullable=True, default="")
    angel_totp_secret = Column(String(256), nullable=True, default="")
    paper_wallet_balance = Column(Float, nullable=False, default=INITIAL_PAPER_WALLET)
    scanner_enabled = Column(Boolean, nullable=False, default=True)
    paper_sim_override = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StrategyConfig(Base):
    __tablename__ = "strategies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(80), nullable=False, unique=True, index=True)
    description = Column(String(256), nullable=True, default="")
    is_default = Column(Boolean, nullable=False, default=False)

    # Schedule & Dual-Index Gate
    scan_start_time = Column(String(8), nullable=False, default="09:30")
    scan_end_time = Column(String(8), nullable=False, default="14:55")
    auto_squareoff_time = Column(String(8), nullable=False, default="15:12")
    use_dual_index_gate = Column(Boolean, nullable=False, default=True)
    nifty_min_points = Column(Float, nullable=False, default=NIFTY_MIN_POINTS)
    banknifty_min_points = Column(Float, nullable=False, default=BANKNIFTY_MIN_POINTS)
    require_index_vwap = Column(Boolean, nullable=False, default=True)

    # Indicator Selection & Parameters
    indicator_type = Column(String(32), nullable=False, default="VWAP_TOUCH_REVERSE")
    use_vwap = Column(Boolean, nullable=False, default=True)
    vwap_touch_pct = Column(Float, nullable=False, default=0.25)        # 0.25%
    vwap_close_max_pct = Column(Float, nullable=False, default=0.70)    # 0.70%
    use_ma = Column(Boolean, nullable=False, default=True)
    ma_type = Column(String(8), nullable=False, default="SMA")          # SMA | EMA
    ma_period = Column(Integer, nullable=False, default=MA_PERIOD)
    use_htf_alignment = Column(Boolean, nullable=False, default=True)   # 1H + 5m alignment
    use_day_bias = Column(Boolean, nullable=False, default=True)        # Green/Red day match
    use_rsi = Column(Boolean, nullable=False, default=False)
    rsi_period = Column(Integer, nullable=False, default=14)
    rsi_ce_min = Column(Float, nullable=False, default=55.0)
    rsi_pe_max = Column(Float, nullable=False, default=45.0)
    fast_ema_period = Column(Integer, nullable=False, default=9)
    slow_ema_period = Column(Integer, nullable=False, default=21)
    use_supertrend = Column(Boolean, nullable=False, default=False)
    supertrend_period = Column(Integer, nullable=False, default=10)
    supertrend_multiplier = Column(Float, nullable=False, default=3.0)

    # Option Leg Configuration
    leg_action = Column(String(8), nullable=False, default="BUY")               # BUY | SELL
    leg_direction_mode = Column(String(16), nullable=False, default="AUTO_GATE")  # AUTO_GATE | CE_ONLY | PE_ONLY
    strike_selection = Column(String(16), nullable=False, default="ATM_OTM")    # ATM_OTM | ATM | OTM_1 | OTM_2 | ITM_1
    option_min_premium = Column(Float, nullable=False, default=OPTION_MIN_PREMIUM)
    option_max_premium = Column(Float, nullable=False, default=OPTION_MAX_PREMIUM)
    legs_json = Column(Text, nullable=False, default="[]")

    # Risk & Capital Parameters
    min_capital = Column(Float, nullable=False, default=MIN_TRADE_CAPITAL)
    max_capital = Column(Float, nullable=False, default=MAX_TRADE_CAPITAL)
    stop_loss_pct = Column(Float, nullable=False, default=10.0)          # 10% -> -10% SL
    target_trail_pct = Column(Float, nullable=False, default=10.0)       # +10% trail start
    target_hard_pct = Column(Float, nullable=False, default=15.0)        # +15% hard exit
    max_consecutive_losses = Column(Integer, nullable=False, default=MAX_CONSECUTIVE_LOSSES)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Trade(Base):
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD (IST)
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=True)

    mode = Column(String(10), nullable=False, index=True)        # PAPER | LIVE
    status = Column(String(16), nullable=False, index=True)      # OPEN | CLOSED

    underlying = Column(String(32), nullable=False)              # e.g. RELIANCE
    option_symbol = Column(String(64), nullable=False)           # e.g. RELIANCE 2950 CE
    option_type = Column(String(4), nullable=False)              # CE | PE
    strike = Column(Float, nullable=False)
    expiry = Column(String(16), nullable=False)
    security_id = Column(String(32), nullable=False)
    broker_symbol = Column(String(80), nullable=True)
    broker_name = Column(String(20), nullable=False, default="DHAN")
    strategy_name = Column(String(80), nullable=False, default="24Seven")

    lots = Column(Integer, nullable=False)
    lot_size = Column(Integer, nullable=False)
    quantity = Column(Integer, nullable=False)
    capital_deployed = Column(Float, nullable=False)

    entry_price = Column(Float, nullable=False)
    current_ltp = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    peak_price = Column(Float, nullable=False)

    stop_loss_price = Column(Float, nullable=False)
    target_trail_price = Column(Float, nullable=False)           # +10% trigger
    target_hard_price = Column(Float, nullable=False)            # +15% hard target
    trailing_active = Column(Boolean, nullable=False, default=False)

    net_pnl = Column(Float, nullable=False, default=0.0)
    net_pnl_pct = Column(Float, nullable=False, default=0.0)
    exit_reason = Column(String(32), nullable=True)              # TARGET | TRAILING_TARGET | STOP_LOSS | AUTO_SQUAREOFF_1512 | MANUAL_SQUAREOFF
    broker_order_id = Column(String(64), nullable=True)
    setup_notes = Column(String(256), nullable=True)


class DailyStats(Base):
    __tablename__ = "daily_stats"

    trade_date = Column(String(10), primary_key=True)            # YYYY-MM-DD (IST)
    wins = Column(Integer, nullable=False, default=0)
    losses = Column(Integer, nullable=False, default=0)
    consecutive_losses = Column(Integer, nullable=False, default=0)
    realized_pnl = Column(Float, nullable=False, default=0.0)
    is_locked_2l = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
