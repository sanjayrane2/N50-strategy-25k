"""FastAPI entry point for NIFTY 50 Strategy 25K backend."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.engine.worker import StrategyEngineWorker
from app.schemas import (
    AngelOneConnectRequest,
    BrokerSelectRequest,
    DashboardState,
    EngineToggleRequest,
    ModeUpdateRequest,
    StrategyConfigPayload,
    StrategyConfigSchema,
    StrategySelectRequest,
    TokenSaveRequest,
    TradeHistoryItem,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

worker = StrategyEngineWorker()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await worker.start()
    try:
        yield
    finally:
        await worker.stop()


app = FastAPI(
    title="NIFTY 50 Strategy 25K API",
    version="1.0.0",
    description="Algorithmic options trading engine & dashboard backend powered by FastAPI and DhanHQ.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "NIFTY 50 Strategy 25K"}


@app.get("/api/state", response_model=DashboardState)
def get_state(filter: str = Query("all", pattern="^(all|today|live|paper)$")):
    return worker.get_dashboard_state(trade_filter=filter)


@app.post("/api/config/mode")
async def update_mode(payload: ModeUpdateRequest):
    ok, message = await worker.set_mode(payload.mode)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.post("/api/config/broker")
async def select_broker(payload: BrokerSelectRequest):
    ok, message = await worker.set_broker(payload.broker)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.post("/api/config/token")
async def save_dhan_token(payload: TokenSaveRequest):
    connected, message = await worker.save_token(
        access_token=payload.access_token,
        client_id=payload.client_id,
    )
    return {
        "ok": True,
        "connected": connected,
        "message": message,
        "state": worker.get_dashboard_state().model_dump(),
    }


@app.post("/api/config/angelone")
async def save_angelone_config(payload: AngelOneConnectRequest):
    connected, message = await worker.save_angelone_credentials(
        api_key=payload.api_key,
        client_id=payload.client_id,
        pin=payload.pin,
        totp_secret=payload.totp_secret,
    )
    return {
        "ok": True,
        "connected": connected,
        "message": message,
        "state": worker.get_dashboard_state().model_dump(),
    }


@app.post("/api/config/angelone/sync")
async def sync_angelone_now():
    ok, message = await worker.sync_angelone()
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {
        "ok": True,
        "connected": True,
        "message": message,
        "state": worker.get_dashboard_state().model_dump(),
    }


@app.post("/api/engine/toggle")
async def toggle_engine(payload: EngineToggleRequest):
    await worker.update_engine_settings(
        scanner_enabled=payload.scanner_enabled,
        paper_sim_override=payload.paper_sim_override,
    )
    return {"ok": True, "state": worker.get_dashboard_state().model_dump()}


@app.post("/api/trade/square-off")
async def manual_square_off():
    ok, message = await worker.manual_square_off()
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.post("/api/paper/reset")
async def reset_paper_wallet():
    ok, message = await worker.reset_paper_wallet()
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.get("/api/strategies", response_model=List[StrategyConfigSchema])
def list_strategies():
    return worker.list_strategies()


@app.post("/api/strategies")
async def create_strategy(payload: StrategyConfigPayload):
    ok, message, strategy = await worker.create_strategy(payload)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {
        "ok": True,
        "message": message,
        "strategy": strategy.model_dump() if strategy else None,
        "state": worker.get_dashboard_state().model_dump(),
    }


@app.put("/api/strategies/{strategy_id}")
async def update_strategy(strategy_id: int, payload: StrategyConfigPayload):
    ok, message, strategy = await worker.update_strategy(strategy_id, payload)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {
        "ok": True,
        "message": message,
        "strategy": strategy.model_dump() if strategy else None,
        "state": worker.get_dashboard_state().model_dump(),
    }


@app.delete("/api/strategies/{strategy_id}")
async def delete_strategy(strategy_id: int):
    ok, message = await worker.delete_strategy(strategy_id)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.post("/api/strategies/select")
async def select_strategy(payload: StrategySelectRequest):
    ok, message = await worker.select_strategy(payload.strategy_id)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "state": worker.get_dashboard_state().model_dump()}


@app.get("/api/trades", response_model=List[TradeHistoryItem])
def list_trades(filter: str = Query("all", pattern="^(all|today|live|paper)$")):
    return worker.get_trades(trade_filter=filter)


@app.websocket("/ws/live")
async def websocket_live_feed(websocket: WebSocket):
    await worker.register_ws(websocket)
    try:
        while True:
            # Keep socket alive and respond to optional client pings
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        worker.unregister_ws(websocket)
    except Exception:
        worker.unregister_ws(websocket)
