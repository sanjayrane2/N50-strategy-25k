"""Technical indicators (VWAP, SMA/EMA, RSI, Supertrend, ORB) and configurable strategy setup evaluator."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import pandas as pd

from app.config import MA_PERIOD, VWAP_CLOSE_MAX_PCT, VWAP_TOUCH_TOLERANCE_PCT


@dataclass
class SetupEvaluation:
    qualified: bool
    direction: str          # CE | PE
    ltp: float
    day_change_pct: float
    vwap_5m: float
    ma20_5m: float
    vwap_1h: float
    ma20_1h: float
    touch_dist_pct: float   # Percentage (e.g., 0.14 means 0.14%)
    close_dist_pct: float   # Percentage (e.g., 0.42 means 0.42%)
    reason: str


def compute_vwap(df: pd.DataFrame) -> pd.Series:
    """Compute cumulative Volume-Weighted Average Price (VWAP) over the provided OHLCV series."""
    typical_price = (df["high"] + df["low"] + df["close"]) / 3.0
    volume = df["volume"].clip(lower=1.0)
    cum_pv = (typical_price * volume).cumsum()
    cum_vol = volume.cumsum()
    return cum_pv / cum_vol


def compute_sma(series: pd.Series, period: int = MA_PERIOD) -> pd.Series:
    """Compute Simple Moving Average with graceful min_periods."""
    return series.rolling(window=period, min_periods=min(period, len(series))).mean()


def compute_ema(series: pd.Series, period: int = MA_PERIOD) -> pd.Series:
    """Compute Exponential Moving Average."""
    return series.ewm(span=max(2, period), adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Compute Wilder-smoothed Relative Strength Index (RSI)."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / max(2, period), min_periods=1, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / max(2, period), min_periods=1, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss == 0 and avg_gain > 0, RSI is 100.0; when both are 0, RSI is 50.0
    rsi = np.where((avg_loss == 0.0) & (avg_gain > 0.0), 100.0, rsi)
    return pd.Series(rsi, index=series.index).fillna(50.0)


def compute_supertrend(
    df: pd.DataFrame, period: int = 10, multiplier: float = 3.0
) -> pd.Series:
    """Compute Supertrend direction series (+1 for bullish, -1 for bearish)."""
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    prev_close = close.shift(1).fillna(close)

    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    atr = tr.rolling(window=max(2, period), min_periods=1).mean()

    hl2 = (high + low) / 2.0
    upper_basic = hl2 + multiplier * atr
    lower_basic = hl2 - multiplier * atr

    n = len(df)
    upper = upper_basic.to_numpy(copy=True)
    lower = lower_basic.to_numpy(copy=True)
    c_arr = close.to_numpy()
    direction = np.ones(n, dtype=int)

    for i in range(1, n):
        if upper[i] < upper[i - 1] or c_arr[i - 1] > upper[i - 1]:
            upper[i] = upper[i]
        else:
            upper[i] = upper[i - 1]

        if lower[i] > lower[i - 1] or c_arr[i - 1] < lower[i - 1]:
            lower[i] = lower[i]
        else:
            lower[i] = lower[i - 1]

        if direction[i - 1] == 1:
            direction[i] = -1 if c_arr[i] < lower[i] else 1
        else:
            direction[i] = 1 if c_arr[i] > upper[i] else -1

    return pd.Series(direction, index=df.index)


def evaluate_vwap_touch_and_reverse(
    df_5m: pd.DataFrame,
    df_1h: pd.DataFrame,
    prev_close: float,
    direction: str,
) -> Optional[SetupEvaluation]:
    """Evaluate default 24Seven VWAP Touch & Reverse setup (backward-compatible wrapper)."""
    return evaluate_strategy_setup(
        df_5m=df_5m,
        df_1h=df_1h,
        prev_close=prev_close,
        direction=direction,
        strategy=None,
    )


def evaluate_strategy_setup(
    df_5m: pd.DataFrame,
    df_1h: pd.DataFrame,
    prev_close: float,
    direction: str,
    strategy: Any = None,
) -> Optional[SetupEvaluation]:
    """Evaluate a stock against the active strategy's configured indicator rules & filters."""
    if direction not in ("CE", "PE"):
        return None
    if df_5m is None or df_1h is None or len(df_5m) < 5 or len(df_1h) < 5:
        return None
    if prev_close <= 0:
        return None

    # Extract strategy parameters with 24Seven defaults
    indicator_type = getattr(strategy, "indicator_type", "VWAP_TOUCH_REVERSE") if strategy else "VWAP_TOUCH_REVERSE"
    use_vwap = getattr(strategy, "use_vwap", True) if strategy else True
    touch_tol = (getattr(strategy, "vwap_touch_pct", VWAP_TOUCH_TOLERANCE_PCT * 100.0) / 100.0) if strategy else VWAP_TOUCH_TOLERANCE_PCT
    close_max = (getattr(strategy, "vwap_close_max_pct", VWAP_CLOSE_MAX_PCT * 100.0) / 100.0) if strategy else VWAP_CLOSE_MAX_PCT
    use_ma = getattr(strategy, "use_ma", True) if strategy else True
    ma_type = getattr(strategy, "ma_type", "SMA") if strategy else "SMA"
    ma_period = int(getattr(strategy, "ma_period", MA_PERIOD)) if strategy else MA_PERIOD
    use_htf = getattr(strategy, "use_htf_alignment", True) if strategy else True
    use_day_bias = getattr(strategy, "use_day_bias", True) if strategy else True
    use_rsi = getattr(strategy, "use_rsi", False) if strategy else False
    rsi_period = int(getattr(strategy, "rsi_period", 14)) if strategy else 14
    rsi_ce_min = float(getattr(strategy, "rsi_ce_min", 55.0)) if strategy else 55.0
    rsi_pe_max = float(getattr(strategy, "rsi_pe_max", 45.0)) if strategy else 45.0
    fast_ema_p = int(getattr(strategy, "fast_ema_period", 9)) if strategy else 9
    slow_ema_p = int(getattr(strategy, "slow_ema_period", 21)) if strategy else 21
    use_st = getattr(strategy, "use_supertrend", False) if strategy else False
    st_period = int(getattr(strategy, "supertrend_period", 10)) if strategy else 10
    st_mult = float(getattr(strategy, "supertrend_multiplier", 3.0)) if strategy else 3.0

    ma_fn = compute_ema if ma_type == "EMA" else compute_sma

    vwap_5m_series = compute_vwap(df_5m)
    ma_5m_series = ma_fn(df_5m["close"], ma_period)
    vwap_1h_series = compute_vwap(df_1h)
    ma_1h_series = ma_fn(df_1h["close"], ma_period)

    last_5m = df_5m.iloc[-1]
    last_1h = df_1h.iloc[-1]
    day_open = float(df_5m["open"].iloc[0])

    o5 = float(last_5m["open"])
    h5 = float(last_5m["high"])
    l5 = float(last_5m["low"])
    c5 = float(last_5m["close"])
    c1h = float(last_1h["close"])

    vwap_5m = float(vwap_5m_series.iloc[-1])
    ma_5m = float(ma_5m_series.iloc[-1])
    vwap_1h = float(vwap_1h_series.iloc[-1])
    ma_1h = float(ma_1h_series.iloc[-1])

    if vwap_5m <= 0 or vwap_1h <= 0:
        return None

    day_change_pct = ((c5 - prev_close) / prev_close) * 100.0
    is_ce = direction == "CE"

    touch_dist = abs((l5 if is_ce else h5) - vwap_5m) / vwap_5m
    close_dist = ((c5 - vwap_5m) if is_ce else (vwap_5m - c5)) / vwap_5m

    # 1. Optional Day Bias Filter (Green day for CE, Red day for PE)
    if use_day_bias:
        day_ok = (c5 > prev_close and c5 > day_open) if is_ce else (c5 < prev_close and c5 < day_open)
    else:
        day_ok = True

    # 2. Optional 1H Multi-Timeframe Alignment
    if use_htf:
        htf_vwap_ok = (c1h > vwap_1h if is_ce else c1h < vwap_1h) if use_vwap else True
        htf_ma_ok = (c1h > ma_1h if is_ce else c1h < ma_1h) if use_ma else True
        htf_ok = htf_vwap_ok and htf_ma_ok
    else:
        htf_ok = True

    # 3. 5m VWAP & MA Filters
    vwap_5m_ok = (c5 > vwap_5m if is_ce else c5 < vwap_5m) if use_vwap else True
    ma_5m_ok = (c5 > ma_5m if is_ce else c5 < ma_5m) if use_ma else True

    # 4. Optional RSI Filter
    rsi_val = float(compute_rsi(df_5m["close"], rsi_period).iloc[-1])
    if use_rsi or indicator_type == "RSI_MOMENTUM":
        rsi_ok = (rsi_val >= rsi_ce_min) if is_ce else (rsi_val <= rsi_pe_max)
    else:
        rsi_ok = True

    # 5. Optional Supertrend Filter
    if use_st or indicator_type == "SUPERTREND_VWAP":
        st_dir = int(compute_supertrend(df_5m, st_period, st_mult).iloc[-1])
        st_ok = (st_dir == 1) if is_ce else (st_dir == -1)
    else:
        st_ok = True

    # 6. Primary Signal Condition
    if indicator_type == "VWAP_TOUCH_REVERSE":
        touched = touch_dist <= touch_tol
        reversed_close = (c5 > o5 if is_ce else c5 < o5) and (0.0 < close_dist <= close_max)
        signal_ok = touched and reversed_close
        sig_label = f"VWAP Touch ({touch_dist*100:.2f}%) & Reverse ({close_dist*100:.2f}%)"
    elif indicator_type == "EMA_CROSSOVER":
        fast_s = compute_ema(df_5m["close"], fast_ema_p)
        slow_s = compute_ema(df_5m["close"], slow_ema_p)
        signal_ok = (
            (float(fast_s.iloc[-1]) > float(slow_s.iloc[-1]) and c5 > o5)
            if is_ce
            else (float(fast_s.iloc[-1]) < float(slow_s.iloc[-1]) and c5 < o5)
        )
        sig_label = f"EMA {fast_ema_p}/{slow_ema_p} Crossover"
    elif indicator_type == "RSI_MOMENTUM":
        signal_ok = rsi_ok and (c5 > o5 if is_ce else c5 < o5)
        sig_label = f"RSI({rsi_period})={rsi_val:.1f} Momentum"
    elif indicator_type == "SUPERTREND_VWAP":
        signal_ok = st_ok and (c5 > o5 if is_ce else c5 < o5)
        sig_label = f"Supertrend({st_period},{st_mult}) + VWAP"
    elif indicator_type == "ORB_BREAKOUT":
        orb_bars = df_5m.iloc[:3]
        orb_high = float(orb_bars["high"].max())
        orb_low = float(orb_bars["low"].min())
        signal_ok = (c5 > orb_high and c5 > o5) if is_ce else (c5 < orb_low and c5 < o5)
        sig_label = "ORB Breakout"
    else:
        signal_ok = False
        sig_label = indicator_type

    qualified = day_ok and htf_ok and vwap_5m_ok and ma_5m_ok and rsi_ok and st_ok and signal_ok
    reason = f"{sig_label} | {'1H/5m ' if use_htf else ''}{ma_period}-{ma_type}" if qualified else "Setup criteria not met"

    return SetupEvaluation(
        qualified=qualified,
        direction=direction,
        ltp=round(c5, 2),
        day_change_pct=round(day_change_pct, 2),
        vwap_5m=round(vwap_5m, 2),
        ma20_5m=round(ma_5m, 2),
        vwap_1h=round(vwap_1h, 2),
        ma20_1h=round(ma_1h, 2),
        touch_dist_pct=round(touch_dist * 100.0, 3),
        close_dist_pct=round(close_dist * 100.0, 3),
        reason=reason,
    )
