"""Unit and integration tests for Angel One SmartAPI broker integration."""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.broker.angelone_client import (
    AngelOneBrokerService,
    generate_totp_code,
    parse_angel_expiry,
)
from app.data.nifty50_stocks import STOCK_BY_SYMBOL
from app.main import app


def test_totp_generation_and_expiry_parser():
    code = generate_totp_code("JBSWY3DPEHPK3PXP")
    assert len(code) == 6
    assert code.isdigit()

    assert parse_angel_expiry("31DEC2026") == date(2026, 12, 31)
    assert parse_angel_expiry("2026-12-31") == date(2026, 12, 31)
    assert parse_angel_expiry("") is None


def test_scrip_master_indexing_and_option_selection():
    svc = AngelOneBrokerService()
    sample_master = [
        {
            "token": "2885",
            "symbol": "RELIANCE-EQ",
            "name": "RELIANCE",
            "expiry": "",
            "strike": "-1.000000",
            "lotsize": "1",
            "instrumenttype": "",
            "exch_seg": "NSE",
        },
        {
            "token": "55101",
            "symbol": "RELIANCE31DEC261300CE",
            "name": "RELIANCE",
            "expiry": "31DEC2026",
            "strike": "130000.000000",
            "lotsize": "500",
            "instrumenttype": "OPTSTK",
            "exch_seg": "NFO",
        },
        {
            "token": "55102",
            "symbol": "RELIANCE31DEC261320CE",
            "name": "RELIANCE",
            "expiry": "31DEC2026",
            "strike": "132000.000000",
            "lotsize": "500",
            "instrumenttype": "OPTSTK",
            "exch_seg": "NFO",
        },
        {
            "token": "99999",
            "symbol": "NONNIFTY-EQ",
            "name": "NONNIFTY",
            "expiry": "",
            "strike": "-1",
            "lotsize": "1",
            "instrumenttype": "",
            "exch_seg": "NSE",
        },
    ]
    svc._index_scrip_master(sample_master)

    assert svc.scrip_master_loaded is True
    assert svc._eq_tokens["RELIANCE"] == ("2885", "RELIANCE-EQ")
    assert "NONNIFTY" not in svc._eq_tokens
    assert len(svc._opt_contracts["RELIANCE"]) == 2
    assert svc._opt_contracts["RELIANCE"][0]["strike"] == 1300.0

    # Mock authenticated SmartConnect client for batch NFO LTP lookup
    mock_client = MagicMock()
    mock_client.getMarketData.return_value = {
        "status": True,
        "data": {
            "fetched": [
                {"symbolToken": "55101", "ltp": 42.5},   # > ₹35 excluded
                {"symbolToken": "55102", "ltp": 24.8},   # Within ₹15–₹35 selected
            ]
        },
    }
    svc._client = mock_client
    svc.connected = True
    svc._session_date = "2099-01-01"

    with patch.object(svc, "ensure_session", return_value=True):
        selected = svc.find_option_contract(STOCK_BY_SYMBOL["RELIANCE"], 1298.0, "CE")

    assert selected is not None
    assert selected["option_symbol"] == "RELIANCE 1320 CE"
    assert selected["broker_symbol"] == "RELIANCE31DEC261320CE"
    assert selected["security_id"] == "55102"
    assert selected["ltp"] == 24.8
    assert selected["lot_size"] == 500


def test_broker_switch_and_angelone_connect_api():
    fake_smart = MagicMock()
    fake_smart.generateSession.return_value = {
        "status": True,
        "data": {
            "jwtToken": "Bearer fake_jwt",
            "refreshToken": "fake_refresh",
            "feedToken": "fake_feed",
        },
    }
    fake_smart.rmsLimit.return_value = {
        "status": True,
        "data": {"availablecash": "35000.00"},
    }

    with TestClient(app) as client:
        # Switch active broker to ANGELONE
        res = client.post("/api/config/broker", json={"broker": "ANGELONE"})
        assert res.status_code == 200
        assert res.json()["state"]["connection"]["active_broker"] == "ANGELONE"

        # Connect Angel One with Auto-TOTP via mocked SmartConnect
        with patch("app.broker.angelone_client.SmartConnect", return_value=fake_smart), patch.object(
            AngelOneBrokerService, "ensure_scrip_master", return_value=True
        ):
            conn_res = client.post(
                "/api/config/angelone",
                json={
                    "api_key": "test_api_key",
                    "client_id": "A123456",
                    "pin": "1234",
                    "totp_secret": "JBSWY3DPEHPK3PXP",
                },
            )
            assert conn_res.status_code == 200
            body = conn_res.json()
            assert body["connected"] is True
            assert body["state"]["connection"]["angel_connected"] is True
            assert body["state"]["connection"]["active_broker"] == "ANGELONE"

        # Switch back to DHAN and clear mock credentials cleanly
        back_res = client.post("/api/config/broker", json={"broker": "DHAN"})
        assert back_res.status_code == 200
        assert back_res.json()["state"]["connection"]["active_broker"] == "DHAN"

        from app.database import SessionLocal
        from app.models import SystemConfig
        db = SessionLocal()
        try:
            cfg = db.query(SystemConfig).filter(SystemConfig.id == 1).first()
            if cfg:
                cfg.angel_api_key = ""
                cfg.angel_client_id = ""
                cfg.angel_pin = ""
                cfg.angel_totp_secret = ""
                db.commit()
        finally:
            db.close()
