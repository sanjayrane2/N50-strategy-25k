"""Continuous background strategy engine, IST scheduler, execution handler, and live WebSocket broadcaster."""
from __future__ import annotations

import asyncio
import json
import logging
import time as monotonic_time
from datetime import datetime, time as dt_time
from typing import Dict, List, Optional, Set, Tuple

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.broker.angelone_client import AngelOneBrokerService
from app.broker.dhan_client import DhanBrokerService, mask_client_id
from app.broker.market_sim import PaperMarketSimulator
from app.config import (
    AUTO_SQUAREOFF_TIME,
    INITIAL_PAPER_WALLET,
    IST,
    MARKET_CLOSE_TIME,
    PRICE_TICK_INTERVAL_SEC,
    SCAN_END_TIME,
    SCAN_INTERVAL_SEC,
    SCAN_START_TIME,
)
from app.database import DEFAULT_24SEVEN_LEGS, SessionLocal, ensure_default_strategy
from app.engine.dual_index_gate import evaluate_dual_index_gate
from app.engine.risk_manager import evaluate_exit_signal, update_loss_streak
from app.engine.scanner import Nifty50Scanner, SelectedTradeSetup
from app.models import DailyStats, StrategyConfig, SystemConfig, Trade
from app.schemas import (
    ActiveTradeSchema,
    ConnectionStatus,
    DashboardState,
    EngineStatus,
    GateStatusSchema,
    KpiSummary,
    ScanCandidateSchema,
    StrategyConfigPayload,
    StrategyConfigSchema,
    StrategyLegSchema,
    TradeHistoryItem,
)

logger = logging.getLogger(__name__)


def now_ist() -> datetime:
    return datetime.now(IST)


def _parse_hhmm(value: str, fallback: dt_time) -> dt_time:
    try:
        hh, mm = str(value).strip().split(":")[:2]
        return dt_time(int(hh), int(mm), 0)
    except Exception:
        return fallback


def determine_market_phase(
    current_ist: datetime,
    mode: str,
    paper_sim_override: bool,
    scan_start: dt_time = SCAN_START_TIME,
    scan_end: dt_time = SCAN_END_TIME,
    auto_squareoff: dt_time = AUTO_SQUAREOFF_TIME,
) -> str:
    """Determine IST trading window phase."""
    if mode == "PAPER" and paper_sim_override:
        return "SIM_ACTIVE"

    if current_ist.weekday() >= 5:
        return "MARKET_CLOSED"

    t = current_ist.time()
    if t < scan_start:
        return "PRE_MARKET"
    if scan_start <= t <= scan_end:
        return "SCANNING"
    if scan_end < t < auto_squareoff:
        return "POST_SCAN_HOLD"
    if auto_squareoff <= t <= MARKET_CLOSE_TIME:
        return "AUTO_SQUAREOFF"
    return "MARKET_CLOSED"


class StrategyEngineWorker:
    """Manages continuous market scanning, Dual-Index Gate, position monitoring, and order execution."""

    def __init__(self) -> None:
        self.dhan_broker = DhanBrokerService()
        self.angel_broker = AngelOneBrokerService()
        self.broker = self.dhan_broker  # Backward-compatible default alias
        self.sim = PaperMarketSimulator()
        self.scanner = Nifty50Scanner(self.dhan_broker, self.sim)

        self._lock: Optional[asyncio.Lock] = None
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._ws_clients: Set[WebSocket] = set()

        self._last_scan_ts: Optional[float] = None
        self._last_scan_ist: Optional[str] = None
        self._stocks_scanned: int = 0
        self._candidates: List[ScanCandidateSchema] = []
        self._status_message: str = "Initializing strategy engine..."
        self._data_source: str = "PAPER_SIM"
        self._gate: GateStatusSchema = evaluate_dual_index_gate(self.sim.get_index_snapshots())

    def _get_broker(self, active_broker: str):
        return self.angel_broker if (active_broker or "").upper() == "ANGELONE" else self.dhan_broker

    def bootstrap(self) -> None:
        """Ensure DB config & default '24Seven' strategy exist and restore saved broker credentials."""
        ensure_default_strategy()
        db = SessionLocal()
        try:
            cfg = self._get_or_create_config(db)
            self._get_active_strategy(db, cfg)
            if cfg.dhan_access_token:
                self.dhan_broker.configure(cfg.dhan_access_token, cfg.dhan_client_id)
            if all((cfg.angel_api_key, cfg.angel_client_id, cfg.angel_pin, cfg.angel_totp_secret)):
                self.angel_broker.configure(
                    cfg.angel_api_key,
                    cfg.angel_client_id,
                    cfg.angel_pin,
                    cfg.angel_totp_secret,
                )
            self.broker = self._get_broker(cfg.active_broker)
            self._get_or_create_daily_stats(db, now_ist().strftime("%Y-%m-%d"))
        finally:
            db.close()

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def start(self) -> None:
        if self._running:
            return
        self.bootstrap()
        self._lock = asyncio.Lock()
        self._running = True
        self._task = asyncio.create_task(self._loop())
        logger.info("NIFTY 50 Strategy 25K background worker started.")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._lock = None
        logger.info("NIFTY 50 Strategy 25K background worker stopped.")

    async def register_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        self._ws_clients.add(ws)
        try:
            state = self.get_dashboard_state()
            await ws.send_json(state.model_dump())
        except Exception:
            self._ws_clients.discard(ws)

    def unregister_ws(self, ws: WebSocket) -> None:
        self._ws_clients.discard(ws)

    async def broadcast_state(self) -> None:
        if not self._ws_clients:
            return
        payload = self.get_dashboard_state().model_dump()
        dead: List[WebSocket] = []
        for ws in list(self._ws_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._ws_clients.discard(ws)

    async def _loop(self) -> None:
        while self._running:
            try:
                async with self._get_lock():
                    await asyncio.to_thread(self._run_cycle)
                await self.broadcast_state()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Error inside strategy worker cycle: %s", exc)
            await asyncio.sleep(PRICE_TICK_INTERVAL_SEC)

    def _run_cycle(self) -> None:
        """Execute one deterministic tick of the trading engine."""
        current = now_ist()
        today_str = current.strftime("%Y-%m-%d")

        db = SessionLocal()
        try:
            cfg = self._get_or_create_config(db)
            strategy = self._get_active_strategy(db, cfg)
            active_broker = self._get_broker(cfg.active_broker)
            self.broker = active_broker
            daily = self._get_or_create_daily_stats(db, today_str)
            phase = determine_market_phase(
                current,
                cfg.mode,
                cfg.paper_sim_override,
                scan_start=_parse_hhmm(strategy.scan_start_time, SCAN_START_TIME),
                scan_end=_parse_hhmm(strategy.scan_end_time, SCAN_END_TIME),
                auto_squareoff=_parse_hhmm(strategy.auto_squareoff_time, AUTO_SQUAREOFF_TIME),
            )

            # 1. Fetch Index Data (Live active broker if connected & not forced sim, else Paper Simulator)
            use_live_feed = active_broker.connected and not (cfg.mode == "PAPER" and cfg.paper_sim_override)
            index_data = active_broker.fetch_index_snapshots() if use_live_feed else None

            if index_data is not None:
                self._data_source = "ANGELONE_LIVE" if cfg.active_broker == "ANGELONE" else "DHAN_LIVE"
            else:
                self.sim.step()
                index_data = self.sim.get_index_snapshots()
                self._data_source = "PAPER_SIM"

            # 2. Evaluate Dual-Index Gate using active strategy's rules
            self._gate = evaluate_dual_index_gate(
                index_data,
                current,
                nifty_min_points=strategy.nifty_min_points,
                banknifty_min_points=strategy.banknifty_min_points,
                require_vwap=strategy.require_index_vwap,
                gate_enabled=strategy.use_dual_index_gate,
                direction_mode=strategy.leg_direction_mode,
            )

            # 3. Monitor Active Trade (if any)
            active_trade = (
                db.query(Trade)
                .filter(Trade.status == "OPEN")
                .order_by(Trade.id.desc())
                .first()
            )

            if active_trade is not None:
                # Mandatory Auto Square-Off at 03:12 PM IST
                if phase == "AUTO_SQUAREOFF":
                    self._close_trade(
                        db=db,
                        cfg=cfg,
                        daily=daily,
                        trade=active_trade,
                        exit_price=self._fetch_trade_ltp(active_trade),
                        exit_reason="AUTO_SQUAREOFF_1512",
                        current_ist=current,
                    )
                    self._status_message = "Auto Square-Off executed at 03:12 PM IST."
                    return

                # Update live LTP & check -10% SL / +10%–+15% Target
                ltp = self._fetch_trade_ltp(active_trade)
                active_trade.current_ltp = ltp
                active_trade.net_pnl = round((ltp - active_trade.entry_price) * active_trade.quantity, 2)
                active_trade.net_pnl_pct = round(
                    ((ltp - active_trade.entry_price) / active_trade.entry_price) * 100.0, 2
                )

                exit_reason, new_peak, new_trailing = evaluate_exit_signal(
                    entry_price=active_trade.entry_price,
                    current_ltp=ltp,
                    peak_price=active_trade.peak_price,
                    trailing_active=active_trade.trailing_active,
                    stop_loss_pct=strategy.stop_loss_pct,
                    target_trail_pct=strategy.target_trail_pct,
                    target_hard_pct=strategy.target_hard_pct,
                )
                active_trade.peak_price = new_peak
                active_trade.trailing_active = new_trailing

                if exit_reason is not None:
                    self._close_trade(
                        db=db,
                        cfg=cfg,
                        daily=daily,
                        trade=active_trade,
                        exit_price=ltp,
                        exit_reason=exit_reason,
                        current_ist=current,
                    )
                    self._status_message = f"Trade exited via {exit_reason} @ ₹{ltp:.2f}"
                else:
                    db.commit()
                    trail_tag = " [Trailing +10% Lock Active]" if active_trade.trailing_active else ""
                    self._status_message = (
                        f"Managing {active_trade.option_symbol} | LTP ₹{ltp:.2f} "
                        f"({active_trade.net_pnl_pct:+.2f}%){trail_tag}"
                    )
                return

            # 4. No Active Trade — Check if eligible to scan for new entry
            if not cfg.scanner_enabled:
                self._status_message = "Scanner paused by user."
                return

            if daily.is_locked_2l:
                self._status_message = "Trading HALTED for today: 2 Consecutive Losses (2L) limit reached."
                return

            if phase not in ("SCANNING", "SIM_ACTIVE"):
                phase_labels = {
                    "PRE_MARKET": "Waiting for 09:30 AM IST scanner window.",
                    "POST_SCAN_HOLD": "Past 02:55 PM IST entry cutoff — no new entries.",
                    "AUTO_SQUAREOFF": "03:12 PM IST Auto Square-Off window — flat.",
                    "MARKET_CLOSED": "Market closed (09:30 AM–02:55 PM IST). Enable Paper Sim Override to test live.",
                }
                self._status_message = phase_labels.get(phase, "Scanner idle.")
                return

            if self._gate.status == "NO TRADE":
                self._candidates = []
                self._status_message = "Dual-Index Gate is NO TRADE — waiting for NIFTY (±50) & BNF (±200) alignment."
                return

            if cfg.mode == "LIVE" and not active_broker.connected:
                broker_label = "Angel One SmartAPI" if cfg.active_broker == "ANGELONE" else "DhanHQ"
                self._status_message = f"LIVE mode requires a valid connected {broker_label} session."
                return

            # Rate-limit full 50-stock scan
            now_mono = monotonic_time.monotonic()
            if self._last_scan_ts is not None and (now_mono - self._last_scan_ts) < SCAN_INTERVAL_SEC:
                return
            self._last_scan_ts = now_mono

            free_cash = self._compute_free_cash(cfg, active_trade=None)
            use_live_scan = cfg.mode == "LIVE" or (active_broker.connected and not cfg.paper_sim_override)

            scanned_count, candidates, best_setup = self.scanner.scan_universe(
                gate_direction=self._gate.status,
                free_cash=free_cash,
                use_live_data=use_live_scan,
                broker=active_broker,
                strategy=strategy,
            )
            self._stocks_scanned = scanned_count
            self._candidates = candidates
            self._last_scan_ist = current.strftime("%H:%M:%S IST")

            if best_setup is not None:
                self._open_trade(db, cfg, strategy, best_setup, current)
            else:
                self._status_message = (
                    f"[{strategy.name}] Scanned {scanned_count}/50 NIFTY stocks ({self._gate.status} Gate) — "
                    f"{len(candidates)} setups found, awaiting ₹{strategy.option_min_premium:.0f}–₹{strategy.option_max_premium:.0f} option."
                )
        finally:
            db.close()

    def _open_trade(
        self,
        db: Session,
        cfg: SystemConfig,
        strategy: StrategyConfig,
        setup: SelectedTradeSetup,
        current_ist: datetime,
    ) -> None:
        if db.query(Trade).filter(Trade.status == "OPEN").first() is not None:
            return
        opt = setup.option_contract
        sizing = setup.sizing
        entry_price = float(opt["ltp"])
        broker_order_id = None
        broker_symbol = opt.get("broker_symbol") or str(opt["option_symbol"])
        active_broker = self._get_broker(cfg.active_broker)
        txn_type = "SELL" if strategy.leg_action == "SELL" else "BUY"

        if cfg.mode == "LIVE":
            ok, order_id, msg = active_broker.place_live_option_order(
                security_id=str(opt["security_id"]),
                quantity=sizing.quantity,
                transaction_type=txn_type,
                trading_symbol=broker_symbol,
            )
            if not ok:
                self._status_message = f"LIVE entry order failed: {msg}"
                logger.warning("LIVE order rejected: %s", msg)
                return
            broker_order_id = order_id

        trade = Trade(
            trade_date=current_ist.strftime("%Y-%m-%d"),
            entry_time=current_ist.replace(tzinfo=None),
            mode=cfg.mode,
            status="OPEN",
            underlying=str(opt["underlying"]),
            option_symbol=str(opt["option_symbol"]),
            option_type=str(opt["option_type"]),
            strike=float(opt["strike"]),
            expiry=str(opt["expiry"]),
            security_id=str(opt["security_id"]),
            broker_symbol=broker_symbol,
            broker_name=cfg.active_broker,
            strategy_name=strategy.name,
            lots=sizing.lots,
            lot_size=sizing.lot_size,
            quantity=sizing.quantity,
            capital_deployed=sizing.capital_deployed,
            entry_price=entry_price,
            current_ltp=entry_price,
            peak_price=entry_price,
            stop_loss_price=sizing.stop_loss_price,
            target_trail_price=sizing.target_trail_price,
            target_hard_price=sizing.target_hard_price,
            trailing_active=False,
            net_pnl=0.0,
            net_pnl_pct=0.0,
            broker_order_id=broker_order_id,
            setup_notes=setup.setup_notes,
        )
        db.add(trade)
        db.commit()
        self._status_message = (
            f"Entered {trade.mode} trade: {trade.option_symbol} | "
            f"{trade.lots} lot(s) @ ₹{entry_price:.2f} (₹{trade.capital_deployed:,.0f})"
        )
        logger.info(self._status_message)

    def _close_trade(
        self,
        db: Session,
        cfg: SystemConfig,
        daily: DailyStats,
        trade: Trade,
        exit_price: float,
        exit_reason: str,
        current_ist: datetime,
    ) -> None:
        trade_broker = self._get_broker(trade.broker_name or cfg.active_broker)
        if trade.mode == "LIVE":
            ok, _, msg = trade_broker.place_live_option_order(
                security_id=trade.security_id,
                quantity=trade.quantity,
                transaction_type="SELL",
                trading_symbol=trade.broker_symbol,
            )
            if not ok:
                logger.error("LIVE exit order error for %s: %s", trade.option_symbol, msg)

        net_pnl = round((exit_price - trade.entry_price) * trade.quantity, 2)
        net_pnl_pct = round(
            ((exit_price - trade.entry_price) / trade.entry_price) * 100.0, 2
        ) if trade.entry_price > 0 else 0.0

        trade.status = "CLOSED"
        trade.exit_time = current_ist.replace(tzinfo=None)
        trade.exit_price = round(exit_price, 2)
        trade.current_ltp = round(exit_price, 2)
        trade.net_pnl = net_pnl
        trade.net_pnl_pct = net_pnl_pct
        trade.exit_reason = exit_reason

        # Update Paper wallet balance if PAPER trade
        if trade.mode == "PAPER":
            cfg.paper_wallet_balance = round(cfg.paper_wallet_balance + net_pnl, 2)
            cfg.updated_at = datetime.utcnow()
        else:
            trade_broker.refresh_fund_limits()

        # Update Daily W/L and 2L consecutive loss tracker
        if net_pnl >= 0:
            daily.wins += 1
        else:
            daily.losses += 1
        daily.realized_pnl = round(daily.realized_pnl + net_pnl, 2)
        strategy = self._get_active_strategy(db, cfg)
        new_streak, locked = update_loss_streak(
            daily.consecutive_losses,
            net_pnl,
            max_consecutive_losses=strategy.max_consecutive_losses,
        )
        daily.consecutive_losses = new_streak
        daily.is_locked_2l = daily.is_locked_2l or locked
        daily.updated_at = datetime.utcnow()

        db.commit()
        logger.info(
            "Closed %s %s @ ₹%.2f | P&L: ₹%+.2f (%.2f%%) | Reason: %s | Streak: %dL",
            trade.mode,
            trade.option_symbol,
            exit_price,
            net_pnl,
            net_pnl_pct,
            exit_reason,
            daily.consecutive_losses,
        )

    def _fetch_trade_ltp(self, trade: Trade) -> float:
        trade_broker = self._get_broker(trade.broker_name or "DHAN")
        if trade.mode == "LIVE" or (trade_broker.connected and not trade.security_id.startswith("SIM_")):
            live_ltp = trade_broker.fetch_option_ltp(trade.security_id, trade.broker_symbol)
            if live_ltp is not None and live_ltp > 0:
                return live_ltp
        return self.sim.get_option_ltp(trade.security_id, trade.current_ltp or trade.entry_price)

    def _compute_free_cash(self, cfg: SystemConfig, active_trade: Optional[Trade]) -> float:
        deployed = active_trade.capital_deployed if active_trade is not None else 0.0
        active_broker = self._get_broker(cfg.active_broker)
        if cfg.mode == "LIVE" and active_broker.connected:
            return round(max(0.0, active_broker.live_available_balance), 2)
        return round(max(0.0, cfg.paper_wallet_balance - deployed), 2)

    # --- Public Control Actions (Called by FastAPI REST Routes) ---

    async def set_mode(self, mode: str) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                active_broker = self._get_broker(cfg.active_broker)
                active = db.query(Trade).filter(Trade.status == "OPEN").first()
                if active is not None:
                    return False, "Square off the active running trade before switching mode."
                if mode == "LIVE" and not active_broker.connected:
                    label = "Angel One SmartAPI" if cfg.active_broker == "ANGELONE" else "DhanHQ"
                    return False, f"Cannot switch to LIVE mode: connect and verify {label} credentials first."

                cfg.mode = mode
                if mode == "LIVE":
                    cfg.paper_sim_override = False
                    active_broker.refresh_fund_limits()
                cfg.updated_at = datetime.utcnow()
                db.commit()
                self._status_message = f"Switched execution mode to {mode}."
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Mode updated to {mode}"

    async def set_broker(self, broker_name: str) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                active_live = (
                    db.query(Trade)
                    .filter(Trade.status == "OPEN", Trade.mode == "LIVE")
                    .first()
                )
                if active_live is not None:
                    return False, "Square off the active LIVE trade before switching broker."

                target = broker_name.upper()
                cfg.active_broker = target
                target_broker = self._get_broker(target)
                self.broker = target_broker
                if cfg.mode == "LIVE" and not target_broker.connected:
                    cfg.mode = "PAPER"
                cfg.updated_at = datetime.utcnow()
                db.commit()
                self._last_scan_ts = None
                label = "Angel One SmartAPI" if target == "ANGELONE" else "DhanHQ"
                self._status_message = f"Active broker switched to {label}."
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Active broker switched to {'Angel One SmartAPI' if broker_name == 'ANGELONE' else 'DhanHQ'}"

    async def save_token(self, access_token: str, client_id: Optional[str] = None) -> Tuple[bool, str]:
        async with self._get_lock():
            connected, message = await asyncio.to_thread(
                self.dhan_broker.configure, access_token, client_id
            )
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                cfg.dhan_access_token = access_token.strip()
                cfg.dhan_client_id = self.dhan_broker.client_id
                cfg.active_broker = "DHAN"
                self.broker = self.dhan_broker
                if not connected and cfg.mode == "LIVE":
                    cfg.mode = "PAPER"
                cfg.updated_at = datetime.utcnow()
                db.commit()
            finally:
                db.close()
        await self.broadcast_state()
        return connected, message

    async def save_angelone_credentials(
        self, api_key: str, client_id: str, pin: str, totp_secret: str
    ) -> Tuple[bool, str]:
        async with self._get_lock():
            connected, message = await asyncio.to_thread(
                self.angel_broker.configure, api_key, client_id, pin, totp_secret, True
            )
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                cfg.angel_api_key = api_key.strip()
                cfg.angel_client_id = client_id.strip().upper()
                cfg.angel_pin = pin.strip()
                cfg.angel_totp_secret = totp_secret.replace(" ", "").strip().upper()
                cfg.active_broker = "ANGELONE"
                self.broker = self.angel_broker
                if not connected and cfg.mode == "LIVE":
                    cfg.mode = "PAPER"
                cfg.updated_at = datetime.utcnow()
                db.commit()
                self._last_scan_ts = None
            finally:
                db.close()
        await self.broadcast_state()
        return connected, message

    async def sync_angelone(self) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                if not all((cfg.angel_api_key, cfg.angel_client_id, cfg.angel_pin, cfg.angel_totp_secret)):
                    return False, "Save your Angel One API Key, Client ID, PIN, and TOTP Secret first."
                self.angel_broker.api_key = cfg.angel_api_key
                self.angel_broker.client_id = cfg.angel_client_id
                self.angel_broker.pin = cfg.angel_pin
                self.angel_broker.totp_secret = cfg.angel_totp_secret
            finally:
                db.close()

            ok, message = await asyncio.to_thread(self.angel_broker.force_sync)
            if ok:
                self._last_scan_ts = None
                self._status_message = message
        await self.broadcast_state()
        return ok, message

    async def update_engine_settings(
        self,
        scanner_enabled: Optional[bool] = None,
        paper_sim_override: Optional[bool] = None,
    ) -> None:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                if scanner_enabled is not None:
                    cfg.scanner_enabled = scanner_enabled
                if paper_sim_override is not None and cfg.mode == "PAPER":
                    cfg.paper_sim_override = paper_sim_override
                    if paper_sim_override:
                        self._last_scan_ts = None  # Trigger immediate scan
                cfg.updated_at = datetime.utcnow()
                db.commit()
            finally:
                db.close()
        await self.broadcast_state()

    async def manual_square_off(self) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                current = now_ist()
                daily = self._get_or_create_daily_stats(db, current.strftime("%Y-%m-%d"))
                trade = db.query(Trade).filter(Trade.status == "OPEN").order_by(Trade.id.desc()).first()
                if trade is None:
                    return False, "No active trade to square off."

                ltp = await asyncio.to_thread(self._fetch_trade_ltp, trade)
                self._close_trade(
                    db=db,
                    cfg=cfg,
                    daily=daily,
                    trade=trade,
                    exit_price=ltp,
                    exit_reason="MANUAL_SQUAREOFF",
                    current_ist=current,
                )
                msg = f"Manually squared off {trade.option_symbol} @ ₹{ltp:.2f} (P&L: ₹{trade.net_pnl:+,.2f})"
                self._status_message = msg
            finally:
                db.close()
        await self.broadcast_state()
        return True, msg

    async def reset_paper_wallet(self) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                active = db.query(Trade).filter(Trade.status == "OPEN", Trade.mode == "PAPER").first()
                if active is not None:
                    return False, "Square off the active PAPER trade before resetting the wallet."
                cfg.paper_wallet_balance = INITIAL_PAPER_WALLET
                cfg.updated_at = datetime.utcnow()
                today_str = now_ist().strftime("%Y-%m-%d")
                daily = self._get_or_create_daily_stats(db, today_str)
                daily.consecutive_losses = 0
                daily.is_locked_2l = False
                db.commit()
                self._status_message = f"Paper wallet reset to ₹{INITIAL_PAPER_WALLET:,.0f} and 2L lock cleared."
            finally:
                db.close()
        await self.broadcast_state()
        return True, "Paper wallet reset to ₹25,000"

    # --- Strategy Configuration CRUD & Selection ---

    def list_strategies(self) -> List[StrategyConfigSchema]:
        ensure_default_strategy()
        db = SessionLocal()
        try:
            rows = (
                db.query(StrategyConfig)
                .order_by(StrategyConfig.is_default.desc(), StrategyConfig.id.asc())
                .all()
            )
            return [self._to_strategy_schema(r) for r in rows]
        finally:
            db.close()

    async def create_strategy(self, payload: StrategyConfigPayload) -> Tuple[bool, str, Optional[StrategyConfigSchema]]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                name = payload.name.strip()
                dup = db.query(StrategyConfig).filter(StrategyConfig.name.ilike(name)).first()
                if dup is not None:
                    return False, f"A strategy named '{name}' already exists.", None

                legs = self._normalize_legs(payload)
                primary_leg = legs[0]
                row = StrategyConfig(
                    name=name,
                    description=(payload.description or "").strip(),
                    is_default=False,
                    scan_start_time=payload.scan_start_time,
                    scan_end_time=payload.scan_end_time,
                    auto_squareoff_time=payload.auto_squareoff_time,
                    use_dual_index_gate=payload.use_dual_index_gate,
                    nifty_min_points=payload.nifty_min_points,
                    banknifty_min_points=payload.banknifty_min_points,
                    require_index_vwap=payload.require_index_vwap,
                    indicator_type=payload.indicator_type,
                    use_vwap=payload.use_vwap,
                    vwap_touch_pct=payload.vwap_touch_pct,
                    vwap_close_max_pct=payload.vwap_close_max_pct,
                    use_ma=payload.use_ma,
                    ma_type=payload.ma_type,
                    ma_period=payload.ma_period,
                    use_htf_alignment=payload.use_htf_alignment,
                    use_day_bias=payload.use_day_bias,
                    use_rsi=payload.use_rsi,
                    rsi_period=payload.rsi_period,
                    rsi_ce_min=payload.rsi_ce_min,
                    rsi_pe_max=payload.rsi_pe_max,
                    fast_ema_period=payload.fast_ema_period,
                    slow_ema_period=payload.slow_ema_period,
                    use_supertrend=payload.use_supertrend,
                    supertrend_period=payload.supertrend_period,
                    supertrend_multiplier=payload.supertrend_multiplier,
                    leg_action=primary_leg["action"],
                    leg_direction_mode=payload.leg_direction_mode,
                    strike_selection=primary_leg["strike_selection"],
                    option_min_premium=primary_leg["min_premium"],
                    option_max_premium=primary_leg["max_premium"],
                    legs_json=json.dumps(legs),
                    min_capital=payload.min_capital,
                    max_capital=max(payload.min_capital, payload.max_capital),
                    stop_loss_pct=payload.stop_loss_pct,
                    target_trail_pct=payload.target_trail_pct,
                    target_hard_pct=max(payload.target_trail_pct, payload.target_hard_pct),
                    max_consecutive_losses=payload.max_consecutive_losses,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
                schema = self._to_strategy_schema(row)
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Strategy '{schema.name}' created.", schema

    async def update_strategy(
        self, strategy_id: int, payload: StrategyConfigPayload
    ) -> Tuple[bool, str, Optional[StrategyConfigSchema]]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                row = db.query(StrategyConfig).filter(StrategyConfig.id == strategy_id).first()
                if row is None:
                    return False, "Strategy not found.", None

                new_name = payload.name.strip()
                if row.is_default and new_name != row.name:
                    new_name = row.name  # Preserve default '24Seven' identity name
                else:
                    dup = (
                        db.query(StrategyConfig)
                        .filter(StrategyConfig.name.ilike(new_name), StrategyConfig.id != strategy_id)
                        .first()
                    )
                    if dup is not None:
                        return False, f"Another strategy named '{new_name}' already exists.", None

                legs = self._normalize_legs(payload)
                primary_leg = legs[0]

                row.name = new_name
                row.description = (payload.description or "").strip()
                row.scan_start_time = payload.scan_start_time
                row.scan_end_time = payload.scan_end_time
                row.auto_squareoff_time = payload.auto_squareoff_time
                row.use_dual_index_gate = payload.use_dual_index_gate
                row.nifty_min_points = payload.nifty_min_points
                row.banknifty_min_points = payload.banknifty_min_points
                row.require_index_vwap = payload.require_index_vwap
                row.indicator_type = payload.indicator_type
                row.use_vwap = payload.use_vwap
                row.vwap_touch_pct = payload.vwap_touch_pct
                row.vwap_close_max_pct = payload.vwap_close_max_pct
                row.use_ma = payload.use_ma
                row.ma_type = payload.ma_type
                row.ma_period = payload.ma_period
                row.use_htf_alignment = payload.use_htf_alignment
                row.use_day_bias = payload.use_day_bias
                row.use_rsi = payload.use_rsi
                row.rsi_period = payload.rsi_period
                row.rsi_ce_min = payload.rsi_ce_min
                row.rsi_pe_max = payload.rsi_pe_max
                row.fast_ema_period = payload.fast_ema_period
                row.slow_ema_period = payload.slow_ema_period
                row.use_supertrend = payload.use_supertrend
                row.supertrend_period = payload.supertrend_period
                row.supertrend_multiplier = payload.supertrend_multiplier
                row.leg_action = primary_leg["action"]
                row.leg_direction_mode = payload.leg_direction_mode
                row.strike_selection = primary_leg["strike_selection"]
                row.option_min_premium = primary_leg["min_premium"]
                row.option_max_premium = primary_leg["max_premium"]
                row.legs_json = json.dumps(legs)
                row.min_capital = payload.min_capital
                row.max_capital = max(payload.min_capital, payload.max_capital)
                row.stop_loss_pct = payload.stop_loss_pct
                row.target_trail_pct = payload.target_trail_pct
                row.target_hard_pct = max(payload.target_trail_pct, payload.target_hard_pct)
                row.max_consecutive_losses = payload.max_consecutive_losses
                row.updated_at = datetime.utcnow()
                db.commit()
                db.refresh(row)
                self._last_scan_ts = None
                schema = self._to_strategy_schema(row)
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Strategy '{schema.name}' updated.", schema

    async def delete_strategy(self, strategy_id: int) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                row = db.query(StrategyConfig).filter(StrategyConfig.id == strategy_id).first()
                if row is None:
                    return False, "Strategy not found."
                if row.is_default:
                    return False, "Default strategy '24Seven' cannot be deleted."

                cfg = self._get_or_create_config(db)
                name = row.name
                db.delete(row)
                db.flush()

                if cfg.active_strategy_id == strategy_id:
                    default_row = (
                        db.query(StrategyConfig)
                        .order_by(StrategyConfig.is_default.desc(), StrategyConfig.id.asc())
                        .first()
                    )
                    if default_row:
                        cfg.active_strategy_id = default_row.id
                db.commit()
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Strategy '{name}' deleted."

    async def select_strategy(self, strategy_id: int) -> Tuple[bool, str]:
        async with self._get_lock():
            db = SessionLocal()
            try:
                cfg = self._get_or_create_config(db)
                active_live = (
                    db.query(Trade)
                    .filter(Trade.status == "OPEN", Trade.mode == "LIVE")
                    .first()
                )
                if active_live is not None:
                    return False, "Square off the active LIVE trade before changing strategy."

                row = db.query(StrategyConfig).filter(StrategyConfig.id == strategy_id).first()
                if row is None:
                    return False, "Selected strategy not found."

                cfg.active_strategy_id = row.id
                cfg.updated_at = datetime.utcnow()
                db.commit()
                self._last_scan_ts = None
                self._candidates = []
                self._status_message = f"Active strategy switched to '{row.name}' ({row.indicator_type})."
                name = row.name
            finally:
                db.close()
        await self.broadcast_state()
        return True, f"Active strategy set to '{name}'"

    # --- Dashboard Snapshot Builder ---

    def get_dashboard_state(self, trade_filter: str = "all") -> DashboardState:
        current = now_ist()
        today_str = current.strftime("%Y-%m-%d")

        db = SessionLocal()
        try:
            cfg = self._get_or_create_config(db)
            active_strat = self._get_active_strategy(db, cfg)
            all_strats = (
                db.query(StrategyConfig)
                .order_by(StrategyConfig.is_default.desc(), StrategyConfig.id.asc())
                .all()
            )
            daily = self._get_or_create_daily_stats(db, today_str)

            active = (
                db.query(Trade)
                .filter(Trade.status == "OPEN")
                .order_by(Trade.id.desc())
                .first()
            )
            closed_trades = (
                db.query(Trade)
                .filter(Trade.status == "CLOSED")
                .order_by(Trade.id.desc())
                .all()
            )

            active_broker = self._get_broker(cfg.active_broker)
            capital_in_use = active.capital_deployed if active is not None else 0.0
            if cfg.mode == "LIVE" and active_broker.connected:
                free_cash = round(max(0.0, active_broker.live_available_balance), 2)
                wallet_balance = round(free_cash + capital_in_use, 2)
            else:
                wallet_balance = round(cfg.paper_wallet_balance, 2)
                free_cash = round(max(0.0, wallet_balance - capital_in_use), 2)

            running_pnl = round(active.net_pnl, 2) if active is not None else 0.0
            running_pnl_pct = round(active.net_pnl_pct, 2) if active is not None else 0.0

            today_pnl = round(daily.realized_pnl + running_pnl, 2)
            total_net_pnl = round(sum(t.net_pnl for t in closed_trades), 2)
            total_trades = len(closed_trades)
            total_wins = sum(1 for t in closed_trades if t.net_pnl >= 0)
            win_rate = round((total_wins / total_trades) * 100.0, 1) if total_trades > 0 else 0.0

            active_schema = None
            if active is not None:
                active_schema = ActiveTradeSchema(
                    id=active.id,
                    mode=active.mode,
                    underlying=active.underlying,
                    option_symbol=active.option_symbol,
                    option_type=active.option_type,
                    strike=active.strike,
                    expiry=active.expiry,
                    security_id=active.security_id,
                    lots=active.lots,
                    lot_size=active.lot_size,
                    quantity=active.quantity,
                    capital_deployed=active.capital_deployed,
                    entry_price=active.entry_price,
                    current_ltp=active.current_ltp,
                    peak_price=active.peak_price,
                    stop_loss_price=active.stop_loss_price,
                    target_trail_price=active.target_trail_price,
                    target_hard_price=active.target_hard_price,
                    trailing_active=active.trailing_active,
                    unrealized_pnl=running_pnl,
                    unrealized_pnl_pct=running_pnl_pct,
                    entry_time=active.entry_time.strftime("%Y-%m-%d %H:%M:%S"),
                    strategy_name=active.strategy_name or "24Seven",
                    setup_notes=active.setup_notes,
                )

            filtered_trades = self._filter_trades(closed_trades, trade_filter, today_str)
            trade_items = [self._to_trade_item(t) for t in filtered_trades]

            phase = determine_market_phase(
                current,
                cfg.mode,
                cfg.paper_sim_override,
                scan_start=_parse_hhmm(active_strat.scan_start_time, SCAN_START_TIME),
                scan_end=_parse_hhmm(active_strat.scan_end_time, SCAN_END_TIME),
                auto_squareoff=_parse_hhmm(active_strat.auto_squareoff_time, AUTO_SQUAREOFF_TIME),
            )

            return DashboardState(
                mode=cfg.mode,
                active_strategy=self._to_strategy_schema(active_strat),
                strategies=[self._to_strategy_schema(s) for s in all_strats],
                kpis=KpiSummary(
                    wallet_balance=wallet_balance,
                    free_cash=free_cash,
                    capital_in_use=round(capital_in_use, 2),
                    running_trade_pnl=running_pnl,
                    running_trade_pnl_pct=running_pnl_pct,
                    today_pnl=today_pnl,
                    today_wins=daily.wins,
                    today_losses=daily.losses,
                    consecutive_losses=daily.consecutive_losses,
                    is_locked_2l=daily.is_locked_2l,
                    total_net_pnl=total_net_pnl,
                    total_trades=total_trades,
                    win_rate_pct=win_rate,
                ),
                gate=self._gate,
                active_trade=active_schema,
                connection=ConnectionStatus(
                    active_broker=cfg.active_broker,
                    broker_connected=active_broker.connected,
                    broker_message=active_broker.status_message,
                    client_id_masked=mask_client_id(active_broker.client_id),
                    token_saved=bool(
                        cfg.angel_api_key if cfg.active_broker == "ANGELONE" else cfg.dhan_access_token
                    ),
                    dhan_connected=self.dhan_broker.connected,
                    dhan_token_saved=bool(cfg.dhan_access_token),
                    angel_connected=self.angel_broker.connected,
                    angel_saved=bool(cfg.angel_api_key and cfg.angel_client_id and cfg.angel_totp_secret),
                    angel_client_id_masked=mask_client_id(cfg.angel_client_id or self.angel_broker.client_id),
                    scrip_master_loaded=self.angel_broker.scrip_master_loaded,
                    scrip_master_count=self.angel_broker.scrip_master_count,
                    data_source=self._data_source,
                    ws_clients=len(self._ws_clients),
                    last_sync_ist=current.strftime("%H:%M:%S IST"),
                ),
                engine=EngineStatus(
                    scanner_enabled=cfg.scanner_enabled,
                    paper_sim_override=cfg.paper_sim_override,
                    market_phase=phase,
                    ist_time=current.strftime("%d %b %Y, %H:%M:%S IST"),
                    stocks_scanned=self._stocks_scanned,
                    last_scan_ist=self._last_scan_ist,
                    status_message=self._status_message,
                    candidates=self._candidates,
                ),
                trades=trade_items,
            )
        finally:
            db.close()

    def get_trades(self, trade_filter: str = "all") -> List[TradeHistoryItem]:
        today_str = now_ist().strftime("%Y-%m-%d")
        db = SessionLocal()
        try:
            trades = (
                db.query(Trade)
                .filter(Trade.status == "CLOSED")
                .order_by(Trade.id.desc())
                .all()
            )
            return [self._to_trade_item(t) for t in self._filter_trades(trades, trade_filter, today_str)]
        finally:
            db.close()

    @staticmethod
    def _filter_trades(trades: List[Trade], trade_filter: str, today_str: str) -> List[Trade]:
        f = (trade_filter or "all").lower()
        if f == "today":
            return [t for t in trades if t.trade_date == today_str]
        if f == "live":
            return [t for t in trades if t.mode == "LIVE"]
        if f == "paper":
            return [t for t in trades if t.mode == "PAPER"]
        return trades

    @staticmethod
    def _to_trade_item(t: Trade) -> TradeHistoryItem:
        return TradeHistoryItem(
            id=t.id,
            trade_date=t.trade_date,
            entry_time=t.entry_time.strftime("%Y-%m-%d %H:%M:%S"),
            exit_time=t.exit_time.strftime("%Y-%m-%d %H:%M:%S") if t.exit_time else None,
            mode=t.mode,
            status=t.status,
            underlying=t.underlying,
            option_symbol=t.option_symbol,
            option_type=t.option_type,
            strike=t.strike,
            expiry=t.expiry,
            lots=t.lots,
            lot_size=t.lot_size,
            quantity=t.quantity,
            capital_deployed=t.capital_deployed,
            entry_price=t.entry_price,
            exit_price=t.exit_price,
            net_pnl=t.net_pnl,
            net_pnl_pct=t.net_pnl_pct,
            exit_reason=t.exit_reason,
            strategy_name=t.strategy_name or "24Seven",
            setup_notes=t.setup_notes,
        )

    @staticmethod
    def _normalize_legs(payload: StrategyConfigPayload) -> List[Dict]:
        if payload.legs:
            out = []
            for idx, leg in enumerate(payload.legs, start=1):
                lo = min(leg.min_premium, leg.max_premium)
                hi = max(leg.min_premium, leg.max_premium)
                out.append(
                    {
                        "leg_no": idx,
                        "action": leg.action,
                        "option_type": leg.option_type,
                        "strike_selection": leg.strike_selection,
                        "min_premium": lo,
                        "max_premium": hi,
                        "allocation_pct": leg.allocation_pct,
                    }
                )
            return out
        lo = min(payload.option_min_premium, payload.option_max_premium)
        hi = max(payload.option_min_premium, payload.option_max_premium)
        opt_t = (
            "CE"
            if payload.leg_direction_mode == "CE_ONLY"
            else "PE"
            if payload.leg_direction_mode == "PE_ONLY"
            else "AUTO_GATE"
        )
        return [
            {
                "leg_no": 1,
                "action": payload.leg_action,
                "option_type": opt_t,
                "strike_selection": payload.strike_selection,
                "min_premium": lo,
                "max_premium": hi,
                "allocation_pct": 100.0,
            }
        ]

    @staticmethod
    def _to_strategy_schema(row: StrategyConfig) -> StrategyConfigSchema:
        try:
            raw_legs = json.loads(row.legs_json or "[]")
            legs = [StrategyLegSchema(**item) for item in raw_legs] if raw_legs else []
        except Exception:
            legs = []
        if not legs:
            legs = [
                StrategyLegSchema(
                    leg_no=1,
                    action=row.leg_action or "BUY",
                    option_type="AUTO_GATE",
                    strike_selection=row.strike_selection or "ATM_OTM",
                    min_premium=row.option_min_premium,
                    max_premium=row.option_max_premium,
                    allocation_pct=100.0,
                )
            ]
        return StrategyConfigSchema(
            id=row.id,
            name=row.name,
            description=row.description or "",
            is_default=bool(row.is_default),
            scan_start_time=row.scan_start_time,
            scan_end_time=row.scan_end_time,
            auto_squareoff_time=row.auto_squareoff_time,
            use_dual_index_gate=bool(row.use_dual_index_gate),
            nifty_min_points=row.nifty_min_points,
            banknifty_min_points=row.banknifty_min_points,
            require_index_vwap=bool(row.require_index_vwap),
            indicator_type=row.indicator_type,
            use_vwap=bool(row.use_vwap),
            vwap_touch_pct=row.vwap_touch_pct,
            vwap_close_max_pct=row.vwap_close_max_pct,
            use_ma=bool(row.use_ma),
            ma_type=row.ma_type,
            ma_period=row.ma_period,
            use_htf_alignment=bool(row.use_htf_alignment),
            use_day_bias=bool(row.use_day_bias),
            use_rsi=bool(row.use_rsi),
            rsi_period=row.rsi_period,
            rsi_ce_min=row.rsi_ce_min,
            rsi_pe_max=row.rsi_pe_max,
            fast_ema_period=row.fast_ema_period,
            slow_ema_period=row.slow_ema_period,
            use_supertrend=bool(row.use_supertrend),
            supertrend_period=row.supertrend_period,
            supertrend_multiplier=row.supertrend_multiplier,
            leg_action=row.leg_action,
            leg_direction_mode=row.leg_direction_mode,
            strike_selection=row.strike_selection,
            option_min_premium=row.option_min_premium,
            option_max_premium=row.option_max_premium,
            legs=legs,
            min_capital=row.min_capital,
            max_capital=row.max_capital,
            stop_loss_pct=row.stop_loss_pct,
            target_trail_pct=row.target_trail_pct,
            target_hard_pct=row.target_hard_pct,
            max_consecutive_losses=row.max_consecutive_losses,
        )

    @staticmethod
    def _get_active_strategy(db: Session, cfg: SystemConfig) -> StrategyConfig:
        row = db.query(StrategyConfig).filter(StrategyConfig.id == cfg.active_strategy_id).first()
        if row is not None:
            return row
        row = (
            db.query(StrategyConfig)
            .order_by(StrategyConfig.is_default.desc(), StrategyConfig.id.asc())
            .first()
        )
        if row is None:
            ensure_default_strategy()
            row = (
                db.query(StrategyConfig)
                .order_by(StrategyConfig.is_default.desc(), StrategyConfig.id.asc())
                .first()
            )
        if row is not None and cfg.active_strategy_id != row.id:
            cfg.active_strategy_id = row.id
            db.commit()
        return row

    @staticmethod
    def _get_or_create_config(db: Session) -> SystemConfig:
        cfg = db.query(SystemConfig).filter(SystemConfig.id == 1).first()
        if cfg is None:
            cfg = SystemConfig(
                id=1,
                mode="PAPER",
                paper_wallet_balance=INITIAL_PAPER_WALLET,
                scanner_enabled=True,
                paper_sim_override=False,
            )
            db.add(cfg)
            db.commit()
            db.refresh(cfg)
        return cfg

    @staticmethod
    def _get_or_create_daily_stats(db: Session, trade_date: str) -> DailyStats:
        stats = db.query(DailyStats).filter(DailyStats.trade_date == trade_date).first()
        if stats is None:
            stats = DailyStats(trade_date=trade_date)
            db.add(stats)
            db.commit()
            db.refresh(stats)
        return stats
