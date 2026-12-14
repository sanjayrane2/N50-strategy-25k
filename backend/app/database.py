"""SQLite + SQLAlchemy database initialization and session management."""
from __future__ import annotations

import json
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()

DEFAULT_STRATEGY_NAME = "24Seven"
DEFAULT_24SEVEN_LEGS = [
    {
        "leg_no": 1,
        "action": "BUY",
        "option_type": "AUTO_GATE",
        "strike_selection": "ATM_OTM",
        "min_premium": 15.0,
        "max_premium": 35.0,
        "allocation_pct": 100.0,
    }
]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _run_sqlite_migrations()
    ensure_default_strategy()


def ensure_default_strategy() -> None:
    """Ensure the default '24Seven' strategy exists as the first strategy."""
    from app.models import StrategyConfig

    db = SessionLocal()
    try:
        existing = db.query(StrategyConfig).filter(StrategyConfig.name == DEFAULT_STRATEGY_NAME).first()
        if existing is None:
            default_strat = StrategyConfig(
                name=DEFAULT_STRATEGY_NAME,
                description="NIFTY 50 Dual-Index Gate + 1H/5m VWAP Touch & Reverse + 20-MA (₹15–₹35 ATM/OTM options)",
                is_default=True,
                scan_start_time="09:30",
                scan_end_time="14:55",
                auto_squareoff_time="15:12",
                use_dual_index_gate=True,
                nifty_min_points=50.0,
                banknifty_min_points=200.0,
                require_index_vwap=True,
                indicator_type="VWAP_TOUCH_REVERSE",
                use_vwap=True,
                vwap_touch_pct=0.25,
                vwap_close_max_pct=0.70,
                use_ma=True,
                ma_type="SMA",
                ma_period=20,
                use_htf_alignment=True,
                use_day_bias=True,
                use_rsi=False,
                rsi_period=14,
                rsi_ce_min=55.0,
                rsi_pe_max=45.0,
                fast_ema_period=9,
                slow_ema_period=21,
                use_supertrend=False,
                supertrend_period=10,
                supertrend_multiplier=3.0,
                leg_action="BUY",
                leg_direction_mode="AUTO_GATE",
                strike_selection="ATM_OTM",
                option_min_premium=15.0,
                option_max_premium=35.0,
                legs_json=json.dumps(DEFAULT_24SEVEN_LEGS),
                min_capital=15000.0,
                max_capital=24500.0,
                stop_loss_pct=10.0,
                target_trail_pct=10.0,
                target_hard_pct=15.0,
                max_consecutive_losses=2,
            )
            db.add(default_strat)
            db.commit()
    finally:
        db.close()


def _run_sqlite_migrations() -> None:
    """Safely add new columns to existing SQLite databases without losing data."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    inspector = inspect(engine)
    migrations = {
        "system_config": {
            "active_broker": "VARCHAR(20) NOT NULL DEFAULT 'DHAN'",
            "active_strategy_id": "INTEGER NOT NULL DEFAULT 1",
            "angel_api_key": "VARCHAR(256) DEFAULT ''",
            "angel_client_id": "VARCHAR(64) DEFAULT ''",
            "angel_pin": "VARCHAR(64) DEFAULT ''",
            "angel_totp_secret": "VARCHAR(256) DEFAULT ''",
        },
        "trades": {
            "broker_symbol": "VARCHAR(80)",
            "broker_name": "VARCHAR(20) NOT NULL DEFAULT 'DHAN'",
            "strategy_name": "VARCHAR(80) NOT NULL DEFAULT '24Seven'",
        },
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for col_name, col_ddl in cols.items():
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))
