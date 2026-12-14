"""Unit and integration tests for Strategy Configuration CRUD, '24Seven' default, and custom indicators."""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
from fastapi.testclient import TestClient

from app.engine.indicators import (
    compute_ema,
    compute_rsi,
    compute_supertrend,
    evaluate_strategy_setup,
)
from app.main import app


def _make_bullish_df(n: int = 35, start: float = 1000.0, step: float = 2.0) -> pd.DataFrame:
    rows = []
    price = start
    for i in range(n):
        o = price
        c = price + step
        h = c + 1.0
        l = o - 0.5
        rows.append((i, o, h, l, c, 60000.0))
        price = c
    return pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])


def test_custom_indicator_modes_evaluate_cleanly():
    df_5m = _make_bullish_df(35, start=1000.0, step=2.0)
    df_1h = _make_bullish_df(30, start=950.0, step=2.5)

    assert len(compute_ema(df_5m["close"], 9)) == 35
    assert float(compute_rsi(df_5m["close"], 14).iloc[-1]) > 70.0
    assert int(compute_supertrend(df_5m, 10, 3.0).iloc[-1]) == 1

    for ind_type in ("EMA_CROSSOVER", "RSI_MOMENTUM", "SUPERTREND_VWAP", "ORB_BREAKOUT"):
        strat = SimpleNamespace(
            name=f"Test-{ind_type}",
            indicator_type=ind_type,
            use_vwap=True,
            vwap_touch_pct=0.25,
            vwap_close_max_pct=0.70,
            use_ma=True,
            ma_type="EMA",
            ma_period=20,
            use_htf_alignment=True,
            use_day_bias=True,
            use_rsi=(ind_type == "RSI_MOMENTUM"),
            rsi_period=14,
            rsi_ce_min=55.0,
            rsi_pe_max=45.0,
            fast_ema_period=9,
            slow_ema_period=21,
            use_supertrend=(ind_type == "SUPERTREND_VWAP"),
            supertrend_period=10,
            supertrend_multiplier=3.0,
        )
        res = evaluate_strategy_setup(df_5m, df_1h, prev_close=990.0, direction="CE", strategy=strat)
        assert res is not None
        assert res.qualified is True, f"Expected {ind_type} to qualify on clean uptrend"


def test_strategy_crud_and_24seven_default_first():
    with TestClient(app) as client:
        # 1. Verify '24Seven' is seeded as the first strategy and active by default
        list_res = client.get("/api/strategies")
        assert list_res.status_code == 200
        strats = list_res.json()
        assert len(strats) >= 1
        assert strats[0]["name"] == "24Seven"
        assert strats[0]["is_default"] is True
        default_id = strats[0]["id"]

        state = client.get("/api/state").json()
        assert state["active_strategy"]["name"] == "24Seven"
        assert state["strategies"][0]["name"] == "24Seven"

        # 2. Cannot delete default '24Seven'
        del_default = client.delete(f"/api/strategies/{default_id}")
        assert del_default.status_code == 400

        # 3. Create a custom multi-leg strategy with EMA Crossover + RSI
        create_res = client.post(
            "/api/strategies",
            json={
                "name": "EMA RSI Momentum",
                "description": "Fast 9/21 EMA + RSI > 55 momentum buyer with OTM hedge leg",
                "scan_start_time": "09:30",
                "scan_end_time": "14:45",
                "auto_squareoff_time": "15:10",
                "use_dual_index_gate": True,
                "nifty_min_points": 40,
                "banknifty_min_points": 150,
                "require_index_vwap": True,
                "indicator_type": "EMA_CROSSOVER",
                "use_vwap": True,
                "vwap_touch_pct": 0.30,
                "vwap_close_max_pct": 1.0,
                "use_ma": True,
                "ma_type": "EMA",
                "ma_period": 20,
                "use_htf_alignment": True,
                "use_day_bias": True,
                "use_rsi": True,
                "rsi_period": 14,
                "rsi_ce_min": 55,
                "rsi_pe_max": 45,
                "fast_ema_period": 9,
                "slow_ema_period": 21,
                "use_supertrend": False,
                "supertrend_period": 10,
                "supertrend_multiplier": 3.0,
                "leg_action": "BUY",
                "leg_direction_mode": "AUTO_GATE",
                "strike_selection": "ATM",
                "option_min_premium": 20,
                "option_max_premium": 45,
                "legs": [
                    {
                        "leg_no": 1,
                        "action": "BUY",
                        "option_type": "AUTO_GATE",
                        "strike_selection": "ATM",
                        "min_premium": 20,
                        "max_premium": 45,
                        "allocation_pct": 100,
                    },
                    {
                        "leg_no": 2,
                        "action": "SELL",
                        "option_type": "AUTO_GATE",
                        "strike_selection": "OTM_2",
                        "min_premium": 5,
                        "max_premium": 15,
                        "allocation_pct": 50,
                    },
                ],
                "min_capital": 15000,
                "max_capital": 24000,
                "stop_loss_pct": 8,
                "target_trail_pct": 12,
                "target_hard_pct": 18,
                "max_consecutive_losses": 2,
            },
        )
        assert create_res.status_code == 200
        created = create_res.json()["strategy"]
        assert created["name"] == "EMA RSI Momentum"
        assert len(created["legs"]) == 2
        custom_id = created["id"]

        # 4. Select the new strategy via main page dropdown endpoint
        sel_res = client.post("/api/strategies/select", json={"strategy_id": custom_id})
        assert sel_res.status_code == 200
        assert sel_res.json()["state"]["active_strategy"]["id"] == custom_id
        assert sel_res.json()["state"]["active_strategy"]["name"] == "EMA RSI Momentum"

        # 5. Update the custom strategy
        updated_payload = {**created, "stop_loss_pct": 9.5}
        upd_res = client.put(f"/api/strategies/{custom_id}", json=updated_payload)
        assert upd_res.status_code == 200
        assert upd_res.json()["strategy"]["stop_loss_pct"] == 9.5

        # 6. Delete custom strategy -> reverts active strategy back to '24Seven'
        del_res = client.delete(f"/api/strategies/{custom_id}")
        assert del_res.status_code == 200
        assert del_res.json()["state"]["active_strategy"]["name"] == "24Seven"
