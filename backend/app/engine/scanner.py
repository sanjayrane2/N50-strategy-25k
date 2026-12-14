"""50-stock NIFTY 50 VWAP Touch & Reverse scanner and ₹15–₹35 ATM/OTM option selector."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from app.broker.dhan_client import DhanBrokerService
from app.broker.market_sim import PaperMarketSimulator
from app.config import OPTION_MAX_PREMIUM, OPTION_MIN_PREMIUM
from app.data.nifty50_stocks import NIFTY_50_STOCKS
from app.engine.indicators import SetupEvaluation, evaluate_strategy_setup
from app.engine.risk_manager import PositionSizeResult, calculate_position_size
from app.schemas import ScanCandidateSchema


@dataclass
class SelectedTradeSetup:
    candidate: ScanCandidateSchema
    option_contract: Dict[str, Any]
    sizing: PositionSizeResult
    setup_notes: str


class Nifty50Scanner:
    """Scans all 50 NIFTY 50 stocks and selects an eligible option trade per active strategy rules."""

    def __init__(self, broker: Any, sim: PaperMarketSimulator) -> None:
        self.broker = broker
        self.sim = sim

    def scan_universe(
        self,
        gate_direction: str,  # CE | PE
        free_cash: float,
        use_live_data: bool,
        broker: Any = None,
        strategy: Any = None,
    ) -> Tuple[int, List[ScanCandidateSchema], Optional[SelectedTradeSetup]]:
        """Scan all 50 NIFTY 50 stocks and return (scanned_count, candidates, best_trade_setup)."""
        if gate_direction not in ("CE", "PE"):
            return 0, [], None

        active_broker = broker or self.broker
        min_prem = float(getattr(strategy, "option_min_premium", OPTION_MIN_PREMIUM)) if strategy else OPTION_MIN_PREMIUM
        max_prem = float(getattr(strategy, "option_max_premium", OPTION_MAX_PREMIUM)) if strategy else OPTION_MAX_PREMIUM
        min_cap = float(getattr(strategy, "min_capital", 15000.0)) if strategy else 15000.0
        max_cap = float(getattr(strategy, "max_capital", 24500.0)) if strategy else 24500.0
        sl_pct = float(getattr(strategy, "stop_loss_pct", 10.0)) if strategy else 10.0
        trail_pct = float(getattr(strategy, "target_trail_pct", 10.0)) if strategy else 10.0
        hard_pct = float(getattr(strategy, "target_hard_pct", 15.0)) if strategy else 15.0
        strat_name = str(getattr(strategy, "name", "24Seven")) if strategy else "24Seven"

        candidates: List[ScanCandidateSchema] = []
        best_setup: Optional[SelectedTradeSetup] = None
        best_score = float("inf")
        scanned = 0

        for stock in NIFTY_50_STOCKS:
            scanned += 1
            candle_bundle = None
            if use_live_data:
                candle_bundle = active_broker.fetch_stock_candles(stock)

            if candle_bundle is None:
                if use_live_data:
                    # In strict LIVE mode, do not fabricate signals if live candles fail
                    continue
                candle_bundle = self.sim.generate_stock_candles(stock, gate_direction)

            df_5m, df_1h, prev_close = candle_bundle
            eval_res: Optional[SetupEvaluation] = evaluate_strategy_setup(
                df_5m=df_5m,
                df_1h=df_1h,
                prev_close=prev_close,
                direction=gate_direction,
                strategy=strategy,
            )
            if eval_res is None or not eval_res.qualified:
                continue

            # Qualified stock — find option matching configured leg & premium band
            option_contract = None
            if use_live_data:
                option_contract = active_broker.find_option_contract(stock, eval_res.ltp, gate_direction)
            else:
                option_contract = self.sim.select_simulated_option(stock, eval_res.ltp, gate_direction)

            cand_schema = ScanCandidateSchema(
                symbol=stock.symbol,
                ltp=eval_res.ltp,
                day_change_pct=eval_res.day_change_pct,
                vwap_5m=eval_res.vwap_5m,
                ma20_5m=eval_res.ma20_5m,
                vwap_1h=eval_res.vwap_1h,
                ma20_1h=eval_res.ma20_1h,
                touch_dist_pct=eval_res.touch_dist_pct,
                close_dist_pct=eval_res.close_dist_pct,
                signal=gate_direction,
                selected_option=option_contract["option_symbol"] if option_contract else None,
                option_ltp=option_contract["ltp"] if option_contract else None,
            )
            candidates.append(cand_schema)

            if option_contract is None:
                continue

            opt_ltp = float(option_contract["ltp"])
            if not (min_prem <= opt_ltp <= max_prem):
                continue

            sizing = calculate_position_size(
                option_ltp=opt_ltp,
                lot_size=int(option_contract["lot_size"]),
                free_cash=free_cash,
                min_capital=min_cap,
                max_capital=max_cap,
                stop_loss_pct=sl_pct,
                target_trail_pct=trail_pct,
                target_hard_pct=hard_pct,
            )
            if not sizing.allowed:
                continue

            # Rank best candidate by tightest VWAP touch + healthy reversal distance
            score = eval_res.touch_dist_pct + abs(eval_res.close_dist_pct - 0.35)
            if score < best_score:
                best_score = score
                notes = f"[{strat_name}] {stock.symbol} {gate_direction} | {eval_res.reason}"
                best_setup = SelectedTradeSetup(
                    candidate=cand_schema,
                    option_contract=option_contract,
                    sizing=sizing,
                    setup_notes=notes,
                )

        # Keep top 8 candidates for clean UI display
        candidates.sort(key=lambda c: c.touch_dist_pct)
        return scanned, candidates[:8], best_setup
