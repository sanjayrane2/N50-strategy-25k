"""Risk management, ₹15k–₹24.5k position sizing, -10% SL, +10% to +15% target, and 2L lockout."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from app.config import (
    MAX_CONSECUTIVE_LOSSES,
    MAX_TRADE_CAPITAL,
    MIN_TRADE_CAPITAL,
    STOP_LOSS_PCT,
    TARGET_HARD_EXIT_PCT,
    TARGET_TRAIL_TRIGGER_PCT,
    TRAILING_PULLBACK_PCT,
)


@dataclass
class PositionSizeResult:
    allowed: bool
    lots: int
    lot_size: int
    quantity: int
    capital_deployed: float
    stop_loss_price: float
    target_trail_price: float
    target_hard_price: float
    reason: str


def calculate_position_size(
    option_ltp: float,
    lot_size: int,
    free_cash: float,
    min_capital: float = MIN_TRADE_CAPITAL,
    max_capital: float = MAX_TRADE_CAPITAL,
    stop_loss_pct: float = abs(STOP_LOSS_PCT) * 100.0,
    target_trail_pct: float = TARGET_TRAIL_TRIGGER_PCT * 100.0,
    target_hard_pct: float = TARGET_HARD_EXIT_PCT * 100.0,
) -> PositionSizeResult:
    """Compute integer lot sizing allocating min_capital to max_capital bounded by free cash."""
    if option_ltp <= 0 or lot_size <= 0:
        return PositionSizeResult(False, 0, lot_size, 0, 0.0, 0.0, 0.0, 0.0, "Invalid price or lot size")

    per_lot_cost = option_ltp * lot_size
    budget_cap = min(free_cash, max_capital)

    if budget_cap < min_capital:
        return PositionSizeResult(
            False, 0, lot_size, 0, 0.0, 0.0, 0.0, 0.0,
            f"Insufficient free cash (₹{free_cash:,.0f} < ₹{min_capital:,.0f} minimum)",
        )

    max_lots = int(budget_cap // per_lot_cost)
    if max_lots < 1:
        return PositionSizeResult(
            False, 0, lot_size, 0, 0.0, 0.0, 0.0, 0.0,
            f"Single lot cost (₹{per_lot_cost:,.0f}) exceeds ₹{budget_cap:,.0f} cap",
        )

    # Pick highest lot count within [min_capital, budget_cap]
    chosen_lots = 0
    for lots in range(max_lots, 0, -1):
        cost = lots * per_lot_cost
        if min_capital <= cost <= budget_cap:
            chosen_lots = lots
            break

    if chosen_lots == 0:
        return PositionSizeResult(
            False, 0, lot_size, 0, 0.0, 0.0, 0.0, 0.0,
            f"No lot multiple of ₹{per_lot_cost:,.0f} fits within ₹{min_capital:,.0f}–₹{budget_cap:,.0f}",
        )

    sl_frac = -abs(stop_loss_pct) / 100.0
    trail_frac = abs(target_trail_pct) / 100.0
    hard_frac = abs(target_hard_pct) / 100.0

    quantity = chosen_lots * lot_size
    capital_deployed = round(quantity * option_ltp, 2)
    stop_loss_price = round(option_ltp * (1.0 + sl_frac), 2)
    target_trail_price = round(option_ltp * (1.0 + trail_frac), 2)
    target_hard_price = round(option_ltp * (1.0 + hard_frac), 2)

    return PositionSizeResult(
        allowed=True,
        lots=chosen_lots,
        lot_size=lot_size,
        quantity=quantity,
        capital_deployed=capital_deployed,
        stop_loss_price=stop_loss_price,
        target_trail_price=target_trail_price,
        target_hard_price=target_hard_price,
        reason=f"Position sized within ₹{min_capital:,.0f}–₹{max_capital:,.0f} band",
    )


def evaluate_exit_signal(
    entry_price: float,
    current_ltp: float,
    peak_price: float,
    trailing_active: bool,
    stop_loss_pct: float = abs(STOP_LOSS_PCT) * 100.0,
    target_trail_pct: float = TARGET_TRAIL_TRIGGER_PCT * 100.0,
    target_hard_pct: float = TARGET_HARD_EXIT_PCT * 100.0,
) -> Tuple[Optional[str], float, bool]:
    """Evaluate Stop-Loss and Target rules based on active strategy percentages."""
    new_peak = max(peak_price, current_ltp)
    pnl_pct = (current_ltp - entry_price) / entry_price if entry_price > 0 else 0.0

    sl_frac = -abs(stop_loss_pct) / 100.0
    trail_frac = abs(target_trail_pct) / 100.0
    hard_frac = abs(target_hard_pct) / 100.0

    # 1. Hard Stop-Loss
    if pnl_pct <= sl_frac:
        return "STOP_LOSS", new_peak, trailing_active

    # 2. Hard Target exit
    if pnl_pct >= hard_frac:
        return "TARGET", new_peak, True

    # 3. Trailing Target Lock once trail_frac is reached
    is_trailing = trailing_active or (pnl_pct >= trail_frac)
    if is_trailing:
        floor_price = max(
            entry_price * (1.0 + trail_frac),
            new_peak * (1.0 - TRAILING_PULLBACK_PCT),
        )
        if current_ltp <= floor_price and new_peak > entry_price * (1.0 + trail_frac + 0.005):
            return "TRAILING_TARGET", new_peak, True

    return None, new_peak, is_trailing


def update_loss_streak(
    consecutive_losses: int,
    net_pnl: float,
    max_consecutive_losses: int = MAX_CONSECUTIVE_LOSSES,
) -> Tuple[int, bool]:
    """Update consecutive loss streak and determine if daily lockout is triggered."""
    if net_pnl < 0:
        new_streak = consecutive_losses + 1
    else:
        new_streak = 0
    return new_streak, (new_streak >= max_consecutive_losses)
