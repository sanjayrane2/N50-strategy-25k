"""Pydantic request and response schemas for REST and WebSocket payloads."""
from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ModeUpdateRequest(BaseModel):
    mode: str = Field(..., pattern="^(PAPER|LIVE)$")


class BrokerSelectRequest(BaseModel):
    broker: str = Field(..., pattern="^(DHAN|ANGELONE)$")


class TokenSaveRequest(BaseModel):
    access_token: str = Field(..., min_length=10)
    client_id: Optional[str] = None


class AngelOneConnectRequest(BaseModel):
    api_key: str = Field(..., min_length=4)
    client_id: str = Field(..., min_length=3)
    pin: str = Field(..., min_length=4)
    totp_secret: str = Field(..., min_length=8)


class EngineToggleRequest(BaseModel):
    scanner_enabled: Optional[bool] = None
    paper_sim_override: Optional[bool] = None


class StrategyLegSchema(BaseModel):
    leg_no: int = 1
    action: str = Field("BUY", pattern="^(BUY|SELL)$")
    option_type: str = Field("AUTO_GATE", pattern="^(AUTO_GATE|CE|PE)$")
    strike_selection: str = Field("ATM_OTM", pattern="^(ATM_OTM|ATM|OTM_1|OTM_2|ITM_1)$")
    min_premium: float = Field(15.0, ge=1.0, le=5000.0)
    max_premium: float = Field(35.0, ge=1.0, le=5000.0)
    allocation_pct: float = Field(100.0, ge=10.0, le=100.0)


class StrategyConfigPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    description: Optional[str] = ""

    # Schedule & Dual-Index Gate
    scan_start_time: str = Field("09:30", pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    scan_end_time: str = Field("14:55", pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    auto_squareoff_time: str = Field("15:12", pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    use_dual_index_gate: bool = True
    nifty_min_points: float = Field(50.0, ge=0.0, le=1000.0)
    banknifty_min_points: float = Field(200.0, ge=0.0, le=3000.0)
    require_index_vwap: bool = True

    # Indicators
    indicator_type: str = Field(
        "VWAP_TOUCH_REVERSE",
        pattern="^(VWAP_TOUCH_REVERSE|EMA_CROSSOVER|RSI_MOMENTUM|SUPERTREND_VWAP|ORB_BREAKOUT)$",
    )
    use_vwap: bool = True
    vwap_touch_pct: float = Field(0.25, ge=0.05, le=5.0)
    vwap_close_max_pct: float = Field(0.70, ge=0.10, le=10.0)
    use_ma: bool = True
    ma_type: str = Field("SMA", pattern="^(SMA|EMA)$")
    ma_period: int = Field(20, ge=5, le=200)
    use_htf_alignment: bool = True
    use_day_bias: bool = True
    use_rsi: bool = False
    rsi_period: int = Field(14, ge=5, le=50)
    rsi_ce_min: float = Field(55.0, ge=20.0, le=85.0)
    rsi_pe_max: float = Field(45.0, ge=15.0, le=80.0)
    fast_ema_period: int = Field(9, ge=3, le=50)
    slow_ema_period: int = Field(21, ge=5, le=200)
    use_supertrend: bool = False
    supertrend_period: int = Field(10, ge=5, le=50)
    supertrend_multiplier: float = Field(3.0, ge=1.0, le=6.0)

    # Legs
    leg_action: str = Field("BUY", pattern="^(BUY|SELL)$")
    leg_direction_mode: str = Field("AUTO_GATE", pattern="^(AUTO_GATE|CE_ONLY|PE_ONLY)$")
    strike_selection: str = Field("ATM_OTM", pattern="^(ATM_OTM|ATM|OTM_1|OTM_2|ITM_1)$")
    option_min_premium: float = Field(15.0, ge=1.0, le=5000.0)
    option_max_premium: float = Field(35.0, ge=1.0, le=5000.0)
    legs: List[StrategyLegSchema] = []

    # Risk
    min_capital: float = Field(15000.0, ge=1000.0, le=5000000.0)
    max_capital: float = Field(24500.0, ge=1000.0, le=5000000.0)
    stop_loss_pct: float = Field(10.0, ge=1.0, le=80.0)
    target_trail_pct: float = Field(10.0, ge=1.0, le=200.0)
    target_hard_pct: float = Field(15.0, ge=2.0, le=300.0)
    max_consecutive_losses: int = Field(2, ge=1, le=20)


class StrategyConfigSchema(StrategyConfigPayload):
    id: int
    is_default: bool = False


class StrategySelectRequest(BaseModel):
    strategy_id: int


class IndexSnapshot(BaseModel):
    symbol: str
    spot: float
    prev_close: float
    change_pts: float
    change_pct: float
    vwap: float
    above_vwap: bool
    threshold_pts: float
    meets_ce: bool
    meets_pe: bool


class GateStatusSchema(BaseModel):
    status: str  # CE | PE | NO TRADE
    reason: str
    nifty: IndexSnapshot
    banknifty: IndexSnapshot
    updated_at: str


class ActiveTradeSchema(BaseModel):
    id: int
    mode: str
    underlying: str
    option_symbol: str
    option_type: str
    strike: float
    expiry: str
    security_id: str
    lots: int
    lot_size: int
    quantity: int
    capital_deployed: float
    entry_price: float
    current_ltp: float
    peak_price: float
    stop_loss_price: float
    target_trail_price: float
    target_hard_price: float
    trailing_active: bool
    unrealized_pnl: float
    unrealized_pnl_pct: float
    entry_time: str
    strategy_name: str = "24Seven"
    setup_notes: Optional[str] = None


class TradeHistoryItem(BaseModel):
    id: int
    trade_date: str
    entry_time: str
    exit_time: Optional[str] = None
    mode: str
    status: str
    underlying: str
    option_symbol: str
    option_type: str
    strike: float
    expiry: str
    lots: int
    lot_size: int
    quantity: int
    capital_deployed: float
    entry_price: float
    exit_price: Optional[float] = None
    net_pnl: float
    net_pnl_pct: float
    exit_reason: Optional[str] = None
    strategy_name: str = "24Seven"
    setup_notes: Optional[str] = None


class ScanCandidateSchema(BaseModel):
    symbol: str
    ltp: float
    day_change_pct: float
    vwap_5m: float
    ma20_5m: float
    vwap_1h: float
    ma20_1h: float
    touch_dist_pct: float
    close_dist_pct: float
    signal: str  # CE | PE
    selected_option: Optional[str] = None
    option_ltp: Optional[float] = None


class KpiSummary(BaseModel):
    wallet_balance: float
    free_cash: float
    capital_in_use: float
    running_trade_pnl: float
    running_trade_pnl_pct: float
    today_pnl: float
    today_wins: int
    today_losses: int
    consecutive_losses: int
    is_locked_2l: bool
    total_net_pnl: float
    total_trades: int
    win_rate_pct: float


class ConnectionStatus(BaseModel):
    active_broker: str = "DHAN"  # DHAN | ANGELONE
    broker_connected: bool
    broker_message: str
    client_id_masked: str
    token_saved: bool
    dhan_connected: bool = False
    dhan_token_saved: bool = False
    angel_connected: bool = False
    angel_saved: bool = False
    angel_client_id_masked: str = "Not Configured"
    scrip_master_loaded: bool = False
    scrip_master_count: int = 0
    data_source: str  # DHAN_LIVE | ANGELONE_LIVE | PAPER_SIM
    ws_clients: int
    last_sync_ist: str


class EngineStatus(BaseModel):
    scanner_enabled: bool
    paper_sim_override: bool
    market_phase: str  # PRE_MARKET | SCANNING | POST_SCAN_HOLD | AUTO_SQUAREOFF | MARKET_CLOSED | SIM_ACTIVE
    ist_time: str
    stocks_scanned: int
    last_scan_ist: Optional[str] = None
    status_message: str
    candidates: List[ScanCandidateSchema] = []


class DashboardState(BaseModel):
    mode: str
    active_strategy: Optional[StrategyConfigSchema] = None
    strategies: List[StrategyConfigSchema] = []
    kpis: KpiSummary
    gate: GateStatusSchema
    active_trade: Optional[ActiveTradeSchema] = None
    connection: ConnectionStatus
    engine: EngineStatus
    trades: List[TradeHistoryItem] = []
