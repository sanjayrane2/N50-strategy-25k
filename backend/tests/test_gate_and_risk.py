"""Unit tests for Dual-Index Gate, position sizing, SL/Target exits, 2L lockout, and IST schedule."""
from __future__ import annotations

from datetime import datetime

from app.config import IST
from app.engine.dual_index_gate import evaluate_dual_index_gate
from app.engine.risk_manager import (
    calculate_position_size,
    evaluate_exit_signal,
    update_loss_streak,
)
from app.engine.worker import determine_market_phase


def test_dual_index_gate_ce_allowed():
    data = {
        "NIFTY": {"spot": 24305.0, "prev_close": 24250.0, "vwap": 24280.0},
        "BANKNIFTY": {"spot": 52320.0, "prev_close": 52100.0, "vwap": 52250.0},
    }
    gate = evaluate_dual_index_gate(data)
    assert gate.status == "CE"
    assert gate.nifty.meets_ce is True
    assert gate.banknifty.meets_ce is True


def test_dual_index_gate_pe_allowed():
    data = {
        "NIFTY": {"spot": 24190.0, "prev_close": 24250.0, "vwap": 24220.0},
        "BANKNIFTY": {"spot": 51880.0, "prev_close": 52100.0, "vwap": 51950.0},
    }
    gate = evaluate_dual_index_gate(data)
    assert gate.status == "PE"
    assert gate.nifty.meets_pe is True
    assert gate.banknifty.meets_pe is True


def test_dual_index_gate_no_trade_below_threshold_or_vwap_mismatch():
    # NIFTY only +49 pts (< +50)
    data_short = {
        "NIFTY": {"spot": 24299.0, "prev_close": 24250.0, "vwap": 24270.0},
        "BANKNIFTY": {"spot": 52350.0, "prev_close": 52100.0, "vwap": 52250.0},
    }
    assert evaluate_dual_index_gate(data_short).status == "NO TRADE"

    # Points met, but NIFTY is below VWAP
    data_vwap_fail = {
        "NIFTY": {"spot": 24310.0, "prev_close": 24250.0, "vwap": 24320.0},
        "BANKNIFTY": {"spot": 52350.0, "prev_close": 52100.0, "vwap": 52250.0},
    }
    assert evaluate_dual_index_gate(data_vwap_fail).status == "NO TRADE"


def test_position_sizing_within_15k_to_24500():
    # Option ₹20, lot size 500 -> 1 lot = ₹10,000, 2 lots = ₹20,000 (within ₹15,000–₹24,500)
    sizing = calculate_position_size(option_ltp=20.0, lot_size=500, free_cash=25000.0)
    assert sizing.allowed is True
    assert sizing.lots == 2
    assert sizing.quantity == 1000
    assert 15000.0 <= sizing.capital_deployed <= 24500.0
    assert sizing.stop_loss_price == 18.0       # -10%
    assert sizing.target_trail_price == 22.0    # +10%
    assert sizing.target_hard_price == 23.0     # +15%

    # Insufficient free cash (< ₹15,000)
    low_cash = calculate_position_size(option_ltp=20.0, lot_size=500, free_cash=12000.0)
    assert low_cash.allowed is False


def test_exit_signals_sl_target_and_trailing():
    # Hard SL at -10%
    reason, _, _ = evaluate_exit_signal(entry_price=20.0, current_ltp=18.0, peak_price=20.5, trailing_active=False)
    assert reason == "STOP_LOSS"

    # Hard Target at +15%
    reason, _, trailing = evaluate_exit_signal(entry_price=20.0, current_ltp=23.0, peak_price=22.5, trailing_active=True)
    assert reason == "TARGET"
    assert trailing is True

    # +10% activates trailing; pullback locks profit inside +10% to +15% zone
    reason1, peak1, trailing1 = evaluate_exit_signal(entry_price=20.0, current_ltp=22.6, peak_price=22.0, trailing_active=False)
    assert reason1 is None
    assert trailing1 is True
    assert peak1 == 22.6

    # Pullback >= 2% from peak (22.6 * 0.98 = 22.148) triggers TRAILING_TARGET above +10%
    reason2, _, _ = evaluate_exit_signal(entry_price=20.0, current_ltp=22.10, peak_price=peak1, trailing_active=trailing1)
    assert reason2 == "TRAILING_TARGET"


def test_two_consecutive_losses_lockout():
    streak, locked = update_loss_streak(0, -1500.0)
    assert streak == 1 and locked is False

    streak, locked = update_loss_streak(streak, -1200.0)
    assert streak == 2 and locked is True

    # Win resets streak
    streak, locked = update_loss_streak(1, 2100.0)
    assert streak == 0 and locked is False


def test_ist_market_schedule_phases():
    # Monday 2026-12-14
    t_pre = IST.localize(datetime(2026, 12, 14, 9, 20, 0))
    t_scan = IST.localize(datetime(2026, 12, 14, 10, 15, 0))
    t_hold = IST.localize(datetime(2026, 12, 14, 15, 2, 0))
    t_sqoff = IST.localize(datetime(2026, 12, 14, 15, 12, 0))
    t_closed = IST.localize(datetime(2026, 12, 14, 15, 35, 0))

    assert determine_market_phase(t_pre, "PAPER", False) == "PRE_MARKET"
    assert determine_market_phase(t_scan, "PAPER", False) == "SCANNING"
    assert determine_market_phase(t_hold, "PAPER", False) == "POST_SCAN_HOLD"
    assert determine_market_phase(t_sqoff, "PAPER", False) == "AUTO_SQUAREOFF"
    assert determine_market_phase(t_closed, "PAPER", False) == "MARKET_CLOSED"
    assert determine_market_phase(t_closed, "PAPER", True) == "SIM_ACTIVE"
