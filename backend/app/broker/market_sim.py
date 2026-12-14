"""Realistic market simulator for PAPER trading when DhanHQ is disconnected or testing outside IST market hours."""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from app.config import IST, OPTION_MAX_PREMIUM, OPTION_MIN_PREMIUM
from app.data.nifty50_stocks import NIFTY_50_STOCKS, StockInstrument


class PaperMarketSimulator:
    """Generates coherent live ticks for NIFTY 50, BANKNIFTY, all 50 constituents, and option premiums."""

    def __init__(self) -> None:
        self._rng = random.Random()
        self.nifty_prev_close = 24250.0
        self.bnf_prev_close = 52100.0

        # Regime cycles smoothly between bullish (CE), bearish (PE), and neutral (NO TRADE)
        self._tick_count = 0
        self._regime = "BULLISH"  # BULLISH | BEARISH | NEUTRAL
        self._regime_ticks_left = 45

        self.nifty_spot = 24332.0
        self.nifty_vwap = 24298.0
        self.bnf_spot = 52385.0
        self.bnf_vwap = 52260.0

        # Active simulated option prices keyed by security_id
        self._option_ltps: Dict[str, float] = {}
        self._option_biases: Dict[str, float] = {}
        self._stock_spots: Dict[str, float] = {s.symbol: s.ref_price for s in NIFTY_50_STOCKS}

    def step(self) -> None:
        """Advance simulated index and active option prices by 1 tick."""
        self._tick_count += 1
        self._regime_ticks_left -= 1
        if self._regime_ticks_left <= 0:
            self._regime = self._rng.choices(
                ["BULLISH", "BEARISH", "NEUTRAL"], weights=[0.42, 0.36, 0.22], k=1
            )[0]
            self._regime_ticks_left = self._rng.randint(35, 70)

        if self._regime == "BULLISH":
            target_n = self.nifty_prev_close + self._rng.uniform(65.0, 145.0)
            target_b = self.bnf_prev_close + self._rng.uniform(240.0, 460.0)
        elif self._regime == "BEARISH":
            target_n = self.nifty_prev_close - self._rng.uniform(65.0, 145.0)
            target_b = self.bnf_prev_close - self._rng.uniform(240.0, 460.0)
        else:
            target_n = self.nifty_prev_close + self._rng.uniform(-35.0, 35.0)
            target_b = self.bnf_prev_close + self._rng.uniform(-140.0, 140.0)

        # Mean-revert smoothly toward regime target with realistic tick jitter
        self.nifty_spot += (target_n - self.nifty_spot) * 0.14 + self._rng.uniform(-6.5, 6.5)
        self.bnf_spot += (target_b - self.bnf_spot) * 0.14 + self._rng.uniform(-22.0, 22.0)

        # VWAP lags behind spot so trends stay above/below VWAP naturally
        self.nifty_vwap += (self.nifty_spot - self.nifty_vwap) * 0.04
        self.bnf_vwap += (self.bnf_spot - self.bnf_vwap) * 0.04

        # Nudge active option premiums
        for sec_id, cur in list(self._option_ltps.items()):
            drift = self._option_biases.get(sec_id, 0.004)
            pct_move = self._rng.gauss(drift, 0.014)
            new_val = max(1.0, cur * (1.0 + pct_move))
            self._option_ltps[sec_id] = round(new_val, 2)

    def get_index_snapshots(self) -> Dict[str, Dict[str, float]]:
        return {
            "NIFTY": {
                "spot": round(self.nifty_spot, 2),
                "prev_close": round(self.nifty_prev_close, 2),
                "vwap": round(self.nifty_vwap, 2),
            },
            "BANKNIFTY": {
                "spot": round(self.bnf_spot, 2),
                "prev_close": round(self.bnf_prev_close, 2),
                "vwap": round(self.bnf_vwap, 2),
            },
        }

    def generate_stock_candles(
        self, stock: StockInstrument, gate_bias: str
    ) -> Tuple[pd.DataFrame, pd.DataFrame, float]:
        """Generate realistic 5m and 1H OHLCV candles for a stock.

        Occasionally shapes a genuine VWAP Touch & Reverse setup aligned with gate_bias
        so the strategy engine can be observed firing live signals in Paper Simulation.
        """
        base = self._stock_spots.get(stock.symbol, stock.ref_price)
        prev_close = base * (1.0 - (0.009 if gate_bias == "CE" else -0.009))

        # ~8% chance per stock per scan cycle to form a clean VWAP Touch & Reverse setup
        make_setup = gate_bias in ("CE", "PE") and self._rng.random() < 0.07

        df_1h = self._build_series(base, count=30, bullish=(gate_bias == "CE"), strong_trend=make_setup)
        df_5m = self._build_series(base, count=36, bullish=(gate_bias == "CE"), strong_trend=make_setup)

        if make_setup:
            # Ensure 1H trend aligns cleanly with gate_bias (above 1H VWAP & 1H 20-MA for CE; below for PE)
            idx_1h = df_1h.index[-1]
            ma_1h = float(df_1h["close"].iloc[-20:].mean())
            tp_1h = (df_1h["high"] + df_1h["low"] + df_1h["close"]) / 3.0
            vwap_1h_ref = float((tp_1h * df_1h["volume"]).sum() / df_1h["volume"].sum())
            if gate_bias == "CE":
                c1h_target = max(ma_1h, vwap_1h_ref) * 1.006
                df_1h.loc[idx_1h, "close"] = round(c1h_target, 2)
                df_1h.loc[idx_1h, "high"] = round(c1h_target * 1.002, 2)
            else:
                c1h_target = min(ma_1h, vwap_1h_ref) * 0.994
                df_1h.loc[idx_1h, "close"] = round(c1h_target, 2)
                df_1h.loc[idx_1h, "low"] = round(c1h_target * 0.998, 2)

            # Model realistic intraday pullback/consolidation around VWAP so 5m 20-MA converges to VWAP,
            # then sculpt the final 5m bar as a genuine Touch (<=0.25%) & Reverse Close (<=0.70%).
            tp = (df_5m["high"] + df_5m["low"] + df_5m["close"]) / 3.0
            vwap_base = float((tp.iloc[:-1] * df_5m["volume"].iloc[:-1]).sum() / df_5m["volume"].iloc[:-1].sum())
            recent_idx = df_5m.index[-20:-1]
            idx = df_5m.index[-1]

            if gate_bias == "CE":
                df_5m.loc[df_5m.index[0], "open"] = round(vwap_base * 0.992, 2)
                df_5m.loc[recent_idx, "close"] = round(vwap_base * 1.0002, 2)
                df_5m.loc[recent_idx, "open"] = round(vwap_base * 0.9998, 2)
                df_5m.loc[recent_idx, "high"] = round(vwap_base * 1.0012, 2)
                df_5m.loc[recent_idx, "low"] = round(vwap_base * 0.9990, 2)

                tp2 = (df_5m["high"] + df_5m["low"] + df_5m["close"]) / 3.0
                vwap_prev = float((tp2.iloc[:-1] * df_5m["volume"].iloc[:-1]).sum() / df_5m["volume"].iloc[:-1].sum())

                touch_low = vwap_prev * (1.0 + self._rng.uniform(-0.0010, 0.0016))
                rev_close = vwap_prev * (1.0 + self._rng.uniform(0.0025, 0.0055))
                rev_open = vwap_prev * (1.0 + self._rng.uniform(0.0006, 0.0018))
                rev_high = rev_close * 1.0012
                df_5m.loc[idx, "open"] = round(rev_open, 2)
                df_5m.loc[idx, "low"] = round(min(touch_low, rev_open), 2)
                df_5m.loc[idx, "close"] = round(rev_close, 2)
                df_5m.loc[idx, "high"] = round(max(rev_high, rev_close), 2)
                prev_close = round(rev_close * 0.988, 2)
            else:
                df_5m.loc[df_5m.index[0], "open"] = round(vwap_base * 1.008, 2)
                df_5m.loc[recent_idx, "close"] = round(vwap_base * 0.9998, 2)
                df_5m.loc[recent_idx, "open"] = round(vwap_base * 1.0002, 2)
                df_5m.loc[recent_idx, "high"] = round(vwap_base * 1.0010, 2)
                df_5m.loc[recent_idx, "low"] = round(vwap_base * 0.9988, 2)

                tp2 = (df_5m["high"] + df_5m["low"] + df_5m["close"]) / 3.0
                vwap_prev = float((tp2.iloc[:-1] * df_5m["volume"].iloc[:-1]).sum() / df_5m["volume"].iloc[:-1].sum())

                touch_high = vwap_prev * (1.0 - self._rng.uniform(-0.0010, 0.0016))
                rev_close = vwap_prev * (1.0 - self._rng.uniform(0.0025, 0.0055))
                rev_open = vwap_prev * (1.0 - self._rng.uniform(0.0006, 0.0018))
                rev_low = rev_close * 0.9988
                df_5m.loc[idx, "open"] = round(rev_open, 2)
                df_5m.loc[idx, "high"] = round(max(touch_high, rev_open), 2)
                df_5m.loc[idx, "close"] = round(rev_close, 2)
                df_5m.loc[idx, "low"] = round(min(rev_low, rev_close), 2)
                prev_close = round(rev_close * 1.012, 2)

        self._stock_spots[stock.symbol] = float(df_5m["close"].iloc[-1])
        return df_5m, df_1h, round(prev_close, 2)

    def _build_series(
        self, base: float, count: int, bullish: bool, strong_trend: bool
    ) -> pd.DataFrame:
        drift = (0.0012 if bullish else -0.0012) if strong_trend else self._rng.uniform(-0.0008, 0.0008)
        price = base * (1.0 - drift * count * 0.7)
        rows = []
        for i in range(count):
            o = price
            step_pct = drift + self._rng.gauss(0.0, 0.0018)
            c = max(5.0, o * (1.0 + step_pct))
            h = max(o, c) * (1.0 + abs(self._rng.gauss(0.0, 0.0015)))
            l = min(o, c) * (1.0 - abs(self._rng.gauss(0.0, 0.0015)))
            v = float(self._rng.randint(15000, 120000))
            rows.append((i, round(o, 2), round(h, 2), round(l, 2), round(c, 2), v))
            price = c
        return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])

    def select_simulated_option(
        self, stock: StockInstrument, spot_price: float, option_type: str
    ) -> Dict[str, Any]:
        """Create a realistic ATM/OTM option contract priced strictly between ₹15 and ₹35."""
        step = stock.strike_step
        atm = round(spot_price / step) * step
        # Pick 1-step OTM (or ATM for lower-priced names)
        if option_type == "CE":
            strike = atm + step if self._rng.random() < 0.7 else atm
        else:
            strike = atm - step if self._rng.random() < 0.7 else atm
        strike = max(step, strike)

        # Ensure lot_size * premium can reasonably fit within ₹15,000–₹24,500
        max_feasible = min(OPTION_MAX_PREMIUM, 24500.0 / max(stock.lot_size, 1))
        if max_feasible >= OPTION_MIN_PREMIUM:
            premium = round(self._rng.uniform(OPTION_MIN_PREMIUM, max_feasible), 2)
        else:
            premium = round(self._rng.uniform(OPTION_MIN_PREMIUM, OPTION_MAX_PREMIUM), 2)

        expiry = self._monthly_expiry_str()
        strike_label = int(strike) if float(strike).is_integer() else strike
        sec_id = f"SIM_{stock.symbol}_{strike_label}_{option_type}"
        self._option_ltps[sec_id] = premium
        # Slight realistic directional edge (~62% win tendency in sim, still hits SL cleanly too)
        self._option_biases[sec_id] = self._rng.choice([0.0085, 0.0065, 0.005, -0.0075])

        return {
            "underlying": stock.symbol,
            "option_type": option_type,
            "strike": float(strike),
            "expiry": expiry,
            "option_symbol": f"{stock.symbol} {strike_label} {option_type}",
            "security_id": sec_id,
            "ltp": premium,
            "lot_size": stock.lot_size,
        }

    def get_option_ltp(self, security_id: str, fallback: float) -> float:
        if security_id not in self._option_ltps:
            self._option_ltps[security_id] = fallback
            self._option_biases[security_id] = self._rng.choice([0.007, -0.006])
        return self._option_ltps[security_id]

    @staticmethod
    def _monthly_expiry_str() -> str:
        """Compute last Thursday of current month (or next month if past)."""
        now = datetime.now(IST)
        year, month = now.year, now.month
        for _ in range(2):
            next_month = datetime(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
            last_day = next_month - timedelta(days=1)
            offset = (last_day.weekday() - 3) % 7  # Thursday == 3
            last_thu = last_day - timedelta(days=offset)
            if last_thu.date() >= now.date():
                return last_thu.strftime("%Y-%m-%d")
            month = 1 if month == 12 else month + 1
            year = year + 1 if month == 1 else year
        return now.strftime("%Y-%m-%d")
