"""Integration tests for FastAPI endpoints and broker JWT extraction."""
from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient

from app.broker.dhan_client import extract_client_id_from_jwt
from app.main import app


def test_jwt_client_id_extraction():
    header = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"dhanClientId": "1100223344"}).encode()).decode().rstrip("=")
    fake_jwt = f"{header}.{payload}.sig"
    assert extract_client_id_from_jwt(fake_jwt) == "1100223344"


def test_api_health_and_initial_paper_state():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

        state_res = client.get("/api/state")
        assert state_res.status_code == 200
        body = state_res.json()
        assert body["mode"] == "PAPER"
        assert body["kpis"]["wallet_balance"] >= 0
        assert body["gate"]["status"] in ("CE", "PE", "NO TRADE")

        # Switching to LIVE without a valid connected token must be blocked
        live_res = client.post("/api/config/mode", json={"mode": "LIVE"})
        assert live_res.status_code == 400

        # Trades endpoint supports all filter options
        for flt in ("all", "today", "live", "paper"):
            tr = client.get(f"/api/trades?filter={flt}")
            assert tr.status_code == 200
            assert isinstance(tr.json(), list)

        # Verify WebSocket /ws/live pushes initial state
        with client.websocket_connect("/ws/live") as ws:
            msg = ws.receive_json()
            assert msg["mode"] == "PAPER"
            assert "kpis" in msg and "gate" in msg and "engine" in msg


def test_end_to_end_paper_trade_lifecycle():
    from app.main import worker
    from app.database import SessionLocal
    from app.models import Trade

    with TestClient(app) as client:
        # Enable 24/7 Paper Sim override so scanner runs regardless of IST clock
        res = client.post("/api/engine/toggle", json={"scanner_enabled": True, "paper_sim_override": True})
        assert res.status_code == 200

        # Force bullish gate & run scan cycles until a trade opens
        worker.sim._regime = "BULLISH"
        worker.sim.nifty_spot = worker.sim.nifty_prev_close + 95.0
        worker.sim.nifty_vwap = worker.sim.nifty_prev_close + 50.0
        worker.sim.bnf_spot = worker.sim.bnf_prev_close + 320.0
        worker.sim.bnf_vwap = worker.sim.bnf_prev_close + 180.0

        opened = False
        for _ in range(15):
            worker._last_scan_ts = None
            worker._run_cycle()
            st = client.get("/api/state").json()
            if st["active_trade"] is not None:
                opened = True
                tr = st["active_trade"]
                assert 15.0 <= tr["entry_price"] <= 35.0
                assert 15000.0 <= tr["capital_deployed"] <= 24500.0
                assert st["kpis"]["free_cash"] < st["kpis"]["wallet_balance"]
                break
        assert opened is True

        # Pause background scanner before manual square-off so a second trade doesn't immediately open
        client.post("/api/engine/toggle", json={"scanner_enabled": False})

        # Manual square-off closes the active trade and records it in history
        sq = client.post("/api/trade/square-off")
        assert sq.status_code == 200
        assert sq.json()["state"]["active_trade"] is None

        paper_trades = client.get("/api/trades?filter=paper").json()
        assert len(paper_trades) >= 1
        assert paper_trades[0]["exit_reason"] == "MANUAL_SQUAREOFF"

        # Clean up test trade & reset state
        db = SessionLocal()
        try:
            db.query(Trade).delete()
            db.commit()
        finally:
            db.close()
        client.post("/api/engine/toggle", json={"scanner_enabled": True, "paper_sim_override": False})
        client.post("/api/paper/reset")
