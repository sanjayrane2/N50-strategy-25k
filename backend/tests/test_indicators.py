"""Unit tests for VWAP, 20-MA, and VWAP Touch & Reverse setup detection."""
from __future__ import annotations

import pandas as pd

from app.engine.indicators import compute_vwap, evaluate_vwap_touch_and_reverse


def _make_uptrend_df(n: int = 30, start: float = 1000.0, step: float = 1.5) -> pd.DataFrame:
    rows = []
    price = start
    for i in range(n):
        o = price
        c = price + step
        h = c + 0.8
        l = o - 0.5
        rows.append((i, o, h, l, c, 50000.0))
        price = c
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def _make_downtrend_df(n: int = 30, start: float = 1000.0, step: float = 1.5) -> pd.DataFrame:
    rows = []
    price = start
    for i in range(n):
        o = price
        c = price - step
        h = o + 0.5
        l = c - 0.8
        rows.append((i, o, h, l, c, 50000.0))
        price = c
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def test_bullish_vwap_touch_and_reverse_qualifies():
    df_1h = _make_uptrend_df(30, start=980.0, step=1.5)
    df_5m = _make_uptrend_df(30, start=1000.0, step=0.6)

    # Calculate VWAP prior to last bar and adjust earlier bars first so 20-MA < close
    vwap_prior = float(compute_vwap(df_5m.iloc[:-1]).iloc[-1])
    idx = df_5m.index[-1]
    df_5m.loc[df_5m.index[-20:-1], "close"] = vwap_prior * 0.999
    df_5m.loc[df_5m.index[-20:-1], "high"] = vwap_prior * 1.0005
    df_5m.loc[df_5m.index[-20:-1], "low"] = vwap_prior * 0.9975

    vwap_adj = float(compute_vwap(df_5m.iloc[:-1]).iloc[-1])
    df_5m.loc[idx, "open"] = round(vwap_adj * 1.001, 2)
    df_5m.loc[idx, "low"] = round(vwap_adj * 1.0008, 2)    # 0.08% touch (<= 0.25%)
    df_5m.loc[idx, "close"] = round(vwap_adj * 1.0045, 2)  # 0.45% close (<= 0.70%)
    df_5m.loc[idx, "high"] = round(vwap_adj * 1.0055, 2)

    res = evaluate_vwap_touch_and_reverse(df_5m, df_1h, prev_close=995.0, direction="CE")
    assert res is not None
    assert res.qualified is True
    assert res.touch_dist_pct <= 0.25
    assert 0.0 < res.close_dist_pct <= 0.70


def test_bullish_setup_rejected_if_close_exceeds_070_pct():
    df_1h = _make_uptrend_df(30, start=980.0, step=1.5)
    df_5m = _make_uptrend_df(30, start=1000.0, step=0.6)
    vwap_prior = float(compute_vwap(df_5m.iloc[:-1]).iloc[-1])
    idx = df_5m.index[-1]
    df_5m.loc[idx, "open"] = vwap_prior * 1.001
    df_5m.loc[idx, "low"] = vwap_prior * 1.0005
    df_5m.loc[idx, "close"] = vwap_prior * 1.012  # +1.2% > 0.70% max
    df_5m.loc[idx, "high"] = vwap_prior * 1.013

    res = evaluate_vwap_touch_and_reverse(df_5m, df_1h, prev_close=990.0, direction="CE")
    assert res is not None
    assert res.qualified is False


def test_bearish_vwap_touch_and_reverse_qualifies():
    df_1h = _make_downtrend_df(30, start=1050.0, step=1.5)
    df_5m = _make_downtrend_df(30, start=1000.0, step=0.6)

    vwap_prior = float(compute_vwap(df_5m.iloc[:-1]).iloc[-1])
    idx = df_5m.index[-1]
    df_5m.loc[df_5m.index[-20:-1], "close"] = vwap_prior * 1.001
    df_5m.loc[df_5m.index[-20:-1], "high"] = vwap_prior * 1.0025
    df_5m.loc[df_5m.index[-20:-1], "low"] = vwap_prior * 0.9995

    vwap_adj = float(compute_vwap(df_5m.iloc[:-1]).iloc[-1])
    df_5m.loc[idx, "open"] = round(vwap_adj * 0.999, 2)
    df_5m.loc[idx, "high"] = round(vwap_adj * 0.9992, 2)     # 0.08% touch (<= 0.25%)
    df_5m.loc[idx, "close"] = round(vwap_adj * 0.9955, 2)    # 0.45% below VWAP (<= 0.70%)
    df_5m.loc[idx, "low"] = round(vwap_adj * 0.9945, 2)

    res = evaluate_vwap_touch_and_reverse(df_5m, df_1h, prev_close=1010.0, direction="PE")
    assert res is not None
    assert res.qualified is True
    assert res.touch_dist_pct <= 0.25
    assert 0.0 < res.close_dist_pct <= 0.70
