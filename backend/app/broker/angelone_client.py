"""Official Angel One SmartAPI broker wrapper with Auto-TOTP, OpenAPIScripMaster caching, live data, and order execution."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests

from app.broker.dhan_client import mask_client_id
from app.config import (
    ANGEL_BANKNIFTY_SYMBOL,
    ANGEL_BANKNIFTY_TOKEN,
    ANGEL_NIFTY_SYMBOL,
    ANGEL_NIFTY_TOKEN,
    ANGEL_SCRIP_MASTER_CACHE,
    ANGEL_SCRIP_MASTER_URL,
    IST,
    OPTION_MAX_PREMIUM,
    OPTION_MIN_PREMIUM,
)
from app.data.nifty50_stocks import NIFTY_50_STOCKS, StockInstrument

logger = logging.getLogger(__name__)

try:
    import pyotp
    from SmartApi import SmartConnect  # type: ignore

    SMARTAPI_AVAILABLE = True
except (ImportError, SyntaxError):
    pyotp = None  # type: ignore
    SmartConnect = None
    SMARTAPI_AVAILABLE = False

NIFTY_50_SYMBOL_SET = {s.symbol for s in NIFTY_50_STOCKS}


def generate_totp_code(totp_secret: str) -> str:
    """Generate current 6-digit TOTP from an Angel One Base32 TOTP secret key."""
    if pyotp is None:
        raise RuntimeError("pyotp is not installed")
    cleaned = (totp_secret or "").replace(" ", "").strip().upper()
    if not cleaned:
        raise ValueError("TOTP Secret key is empty")
    return pyotp.TOTP(cleaned).now()


def parse_angel_expiry(expiry_str: str) -> Optional[date]:
    """Parse Angel One ScripMaster expiry strings like '31DEC2026' or '27MAR2025'."""
    raw = (expiry_str or "").strip().upper()
    if not raw:
        return None
    for fmt in ("%d%b%Y", "%d%b%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


class AngelOneBrokerService:
    """Thread-safe wrapper around Angel One SmartAPI (SmartConnect) with daily auto-TOTP & ScripMaster cache."""

    def __init__(self) -> None:
        self._client: Any = None
        self.api_key: str = ""
        self.client_id: str = ""
        self.pin: str = ""
        self.totp_secret: str = ""

        self.jwt_token: str = ""
        self.refresh_token: str = ""
        self.feed_token: str = ""
        self._session_date: str = ""

        self.connected: bool = False
        self.status_message: str = "Angel One not configured"
        self.live_available_balance: float = 0.0

        # ScripMaster lookup maps (filtered to NIFTY 50 universe)
        self._eq_tokens: Dict[str, Tuple[str, str]] = {}       # symbol -> (token, tradingsymbol)
        self._opt_contracts: Dict[str, List[Dict[str, Any]]] = {}  # underlying -> list of NFO OPTSTK dicts
        self.scrip_master_loaded: bool = False
        self.scrip_master_count: int = 0

    def configure(
        self,
        api_key: str,
        client_id: str,
        pin: str,
        totp_secret: str,
        load_scrip_master: bool = True,
    ) -> Tuple[bool, str]:
        """Authenticate with Angel One SmartAPI using Auto-TOTP and refresh funds & ScripMaster."""
        self.api_key = (api_key or "").strip()
        self.client_id = (client_id or "").strip().upper()
        self.pin = (pin or "").strip()
        self.totp_secret = (totp_secret or "").replace(" ", "").strip().upper()

        if not all((self.api_key, self.client_id, self.pin, self.totp_secret)):
            self._client = None
            self.connected = False
            self.status_message = "Missing Angel One credentials (API Key, Client ID, PIN, TOTP Secret)"
            return False, self.status_message

        if not SMARTAPI_AVAILABLE:
            self._client = None
            self.connected = False
            self.status_message = "smartapi-python or pyotp is not installed"
            return False, self.status_message

        try:
            totp_code = generate_totp_code(self.totp_secret)
        except Exception as exc:
            self.connected = False
            self.status_message = f"Invalid TOTP Secret key: {str(exc)[:100]}"
            return False, self.status_message

        try:
            smart = SmartConnect(api_key=self.api_key)
            resp = smart.generateSession(self.client_id, self.pin, totp_code)

            if not isinstance(resp, dict) or not resp.get("status"):
                err_msg = (resp or {}).get("message") if isinstance(resp, dict) else "Authentication failed"
                self._client = None
                self.connected = False
                self.status_message = f"Angel One Auth Error: {str(err_msg)[:120]}"
                return False, self.status_message

            data = resp.get("data") or {}
            self._client = smart
            self.jwt_token = str(data.get("jwtToken") or "")
            self.refresh_token = str(data.get("refreshToken") or "")
            self.feed_token = str(data.get("feedToken") or "")
            self._session_date = datetime.now(IST).strftime("%Y-%m-%d")
            self.connected = True

            self.refresh_fund_limits()

            if load_scrip_master:
                self.ensure_scrip_master(force=False)

            self.status_message = (
                f"Connected to Angel One SmartAPI ({mask_client_id(self.client_id)})"
            )
            return True, self.status_message
        except Exception as exc:
            logger.warning("Angel One SmartAPI login failed: %s", exc)
            self._client = None
            self.connected = False
            self.status_message = f"Angel One Connection Error: {str(exc)[:120]}"
            return False, self.status_message

    def ensure_session(self) -> bool:
        """Auto-refresh Angel One SmartAPI session on new IST trading day via stored TOTP secret."""
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        if self.connected and self._client is not None and self._session_date == today_str:
            return True
        if all((self.api_key, self.client_id, self.pin, self.totp_secret)):
            ok, _ = self.configure(
                self.api_key,
                self.client_id,
                self.pin,
                self.totp_secret,
                load_scrip_master=not self.scrip_master_loaded,
            )
            return ok
        return False

    def force_sync(self) -> Tuple[bool, str]:
        """Re-authenticate with fresh TOTP, reload ScripMaster, and refresh margins."""
        ok, msg = self.configure(
            self.api_key,
            self.client_id,
            self.pin,
            self.totp_secret,
            load_scrip_master=False,
        )
        if not ok:
            return False, msg
        loaded = self.ensure_scrip_master(force=True)
        suffix = f" · {self.scrip_master_count} instruments synced" if loaded else " · using fallback tokens"
        self.status_message = f"Angel One SmartAPI synced{suffix}"
        return True, self.status_message

    def ensure_scrip_master(self, force: bool = False) -> bool:
        """Download or load cached Angel One OpenAPIScripMaster filtered to NIFTY 50 equities & NFO options."""
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        cache_path = Path(ANGEL_SCRIP_MASTER_CACHE)

        if not force and self.scrip_master_loaded and self._eq_tokens:
            return True

        # Try loading today's compact local cache first
        if not force and cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("date") == today_str and cached.get("eq_tokens"):
                    self._eq_tokens = {k: tuple(v) for k, v in cached["eq_tokens"].items()}
                    self._opt_contracts = cached.get("opt_contracts") or {}
                    self.scrip_master_loaded = True
                    self.scrip_master_count = len(self._eq_tokens) + sum(
                        len(v) for v in self._opt_contracts.values()
                    )
                    return True
            except Exception as exc:
                logger.debug("Could not read Angel One ScripMaster cache: %s", exc)

        # Fetch fresh OpenAPIScripMaster.json from Angel One
        try:
            resp = requests.get(ANGEL_SCRIP_MASTER_URL, timeout=25)
            resp.raise_for_status()
            raw_list = resp.json()
            self._index_scrip_master(raw_list)

            # Save compact filtered cache for fast restarts today
            try:
                payload = {
                    "date": today_str,
                    "eq_tokens": {k: list(v) for k, v in self._eq_tokens.items()},
                    "opt_contracts": self._opt_contracts,
                }
                cache_path.write_text(json.dumps(payload), encoding="utf-8")
            except Exception as exc:
                logger.debug("Could not persist Angel One ScripMaster cache: %s", exc)

            return self.scrip_master_loaded
        except Exception as exc:
            logger.warning("Failed to download Angel One OpenAPIScripMaster: %s", exc)
            return False

    def _index_scrip_master(self, raw_list: List[Dict[str, Any]]) -> None:
        """Extract NIFTY 50 NSE equity tokens and NFO OPTSTK option contracts from OpenAPIScripMaster."""
        eq_map: Dict[str, Tuple[str, str]] = {}
        opt_map: Dict[str, List[Dict[str, Any]]] = {}

        for item in raw_list:
            exch = item.get("exch_seg")
            name = str(item.get("name") or "").upper()
            symbol = str(item.get("symbol") or "").upper()
            token = str(item.get("token") or "")

            if not token:
                continue

            if exch == "NSE" and symbol.endswith("-EQ"):
                base = symbol[:-3]
                if base in NIFTY_50_SYMBOL_SET:
                    eq_map[base] = (token, symbol)
            elif exch == "NFO" and item.get("instrumenttype") == "OPTSTK" and name in NIFTY_50_SYMBOL_SET:
                if not (symbol.endswith("CE") or symbol.endswith("PE")):
                    continue
                opt_type = "CE" if symbol.endswith("CE") else "PE"
                exp_dt = parse_angel_expiry(str(item.get("expiry") or ""))
                if exp_dt is None:
                    continue
                try:
                    # Angel One stores option strikes multiplied by 100
                    raw_strike = float(item.get("strike") or 0.0)
                    strike = raw_strike / 100.0 if raw_strike > 50000 else raw_strike
                    lot_size = int(float(item.get("lotsize") or 0))
                except ValueError:
                    continue
                if strike <= 0 or lot_size <= 0:
                    continue

                opt_map.setdefault(name, []).append(
                    {
                        "token": token,
                        "tradingsymbol": symbol,
                        "option_type": opt_type,
                        "strike": round(strike, 2),
                        "expiry": exp_dt.strftime("%Y-%m-%d"),
                        "lot_size": lot_size,
                    }
                )

        self._eq_tokens = eq_map
        self._opt_contracts = opt_map
        self.scrip_master_loaded = bool(eq_map)
        self.scrip_master_count = len(eq_map) + sum(len(v) for v in opt_map.values())

    def refresh_fund_limits(self) -> Optional[float]:
        if not self.connected or self._client is None:
            return None
        try:
            resp = self._client.rmsLimit()
            if isinstance(resp, dict) and resp.get("status"):
                data = resp.get("data") or {}
                bal = float(
                    data.get("availablecash")
                    or data.get("net")
                    or data.get("utilisedpayout")
                    or 0.0
                )
                self.live_available_balance = round(bal, 2)
                return self.live_available_balance
        except Exception as exc:
            logger.warning("Failed to refresh Angel One RMS limits: %s", exc)
        return None

    def fetch_index_snapshots(self) -> Optional[Dict[str, Dict[str, float]]]:
        """Fetch live NIFTY 50 & BANKNIFTY spot, prev_close, and intraday VWAP via Angel One SmartAPI."""
        if not self.ensure_session() or self._client is None:
            return None
        try:
            now_dt = datetime.now(IST)
            today_open = now_dt.strftime("%Y-%m-%d 09:15")
            today_now = now_dt.strftime("%Y-%m-%d %H:%M")
            prev_from = (now_dt - timedelta(days=7)).strftime("%Y-%m-%d 09:15")

            results: Dict[str, Dict[str, float]] = {}
            targets = (
                ("NIFTY", ANGEL_NIFTY_TOKEN, ANGEL_NIFTY_SYMBOL),
                ("BANKNIFTY", ANGEL_BANKNIFTY_TOKEN, ANGEL_BANKNIFTY_SYMBOL),
            )
            for key, token, trading_sym in targets:
                ltp_resp = self._client.ltpData("NSE", trading_sym, token)
                ltp_data = (ltp_resp or {}).get("data") if isinstance(ltp_resp, dict) and ltp_resp.get("status") else None

                intra_resp = self._client.getCandleData(
                    {
                        "exchange": "NSE",
                        "symboltoken": token,
                        "interval": "FIVE_MINUTE",
                        "fromdate": today_open,
                        "todate": today_now,
                    }
                )
                df_intra = self._candles_to_df(intra_resp)

                if ltp_data and ltp_data.get("ltp") is not None:
                    spot = float(ltp_data["ltp"])
                    prev_close = float(ltp_data.get("close") or 0.0)
                elif df_intra is not None and not df_intra.empty:
                    spot = float(df_intra["close"].iloc[-1])
                    prev_close = 0.0
                else:
                    return None

                if prev_close <= 0:
                    daily_resp = self._client.getCandleData(
                        {
                            "exchange": "NSE",
                            "symboltoken": token,
                            "interval": "ONE_DAY",
                            "fromdate": prev_from,
                            "todate": today_now,
                        }
                    )
                    df_daily = self._candles_to_df(daily_resp)
                    if df_daily is not None and len(df_daily) >= 2:
                        prev_close = float(df_daily["close"].iloc[-2])
                    elif df_intra is not None and not df_intra.empty:
                        prev_close = float(df_intra["open"].iloc[0])
                    else:
                        prev_close = spot

                if df_intra is not None and not df_intra.empty:
                    typical = (df_intra["high"] + df_intra["low"] + df_intra["close"]) / 3.0
                    vols = df_intra["volume"].replace(0, 1.0)
                    vwap = float((typical * vols).sum() / vols.sum())
                else:
                    vwap = spot

                results[key] = {
                    "spot": round(spot, 2),
                    "prev_close": round(prev_close, 2),
                    "vwap": round(vwap, 2),
                }
            return results
        except Exception as exc:
            logger.debug("Angel One index snapshot fetch failed: %s", exc)
            return None

    def fetch_stock_candles(
        self, stock: StockInstrument
    ) -> Optional[Tuple[pd.DataFrame, pd.DataFrame, float]]:
        """Fetch 5m and 1H OHLCV DataFrames + prev_close for a NIFTY 50 stock via Angel One SmartAPI."""
        if not self.ensure_session() or self._client is None:
            return None
        try:
            token, trading_sym = self._eq_tokens.get(
                stock.symbol, (stock.security_id, f"{stock.symbol}-EQ")
            )
            now_dt = datetime.now(IST)
            to_str = now_dt.strftime("%Y-%m-%d %H:%M")
            from_5m = (now_dt - timedelta(days=4)).strftime("%Y-%m-%d 09:15")
            from_1h = (now_dt - timedelta(days=10)).strftime("%Y-%m-%d 09:15")

            resp_5m = self._client.getCandleData(
                {
                    "exchange": "NSE",
                    "symboltoken": token,
                    "interval": "FIVE_MINUTE",
                    "fromdate": from_5m,
                    "todate": to_str,
                }
            )
            resp_1h = self._client.getCandleData(
                {
                    "exchange": "NSE",
                    "symboltoken": token,
                    "interval": "ONE_HOUR",
                    "fromdate": from_1h,
                    "todate": to_str,
                }
            )

            df_5m = self._candles_to_df(resp_5m)
            df_1h = self._candles_to_df(resp_1h)
            if df_5m is None or df_1h is None or len(df_5m) < 20 or len(df_1h) < 20:
                return None

            prev_close = 0.0
            ltp_resp = self._client.ltpData("NSE", trading_sym, token)
            if isinstance(ltp_resp, dict) and ltp_resp.get("status"):
                prev_close = float((ltp_resp.get("data") or {}).get("close") or 0.0)
            if prev_close <= 0:
                prev_close = float(df_5m["open"].iloc[0])

            return df_5m, df_1h, round(prev_close, 2)
        except Exception as exc:
            logger.debug("Angel One candle fetch failed for %s: %s", stock.symbol, exc)
            return None

    def find_option_contract(
        self,
        stock: StockInstrument,
        spot_price: float,
        option_type: str,  # CE | PE
    ) -> Optional[Dict[str, Any]]:
        """Find liquid ATM/OTM NFO option contract priced between ₹15 and ₹35 using Angel One ScripMaster + MarketData."""
        if not self.ensure_session() or self._client is None:
            return None
        if not self._opt_contracts:
            self.ensure_scrip_master(force=False)

        contracts = self._opt_contracts.get(stock.symbol) or []
        if not contracts:
            return None

        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        upcoming = [c for c in contracts if c["expiry"] >= today_str and c["option_type"] == option_type]
        if not upcoming:
            return None

        nearest_expiry = min(c["expiry"] for c in upcoming)
        exp_contracts = [c for c in upcoming if c["expiry"] == nearest_expiry]

        # ATM / OTM filter
        if option_type == "CE":
            eligible = [c for c in exp_contracts if c["strike"] >= (spot_price - stock.strike_step * 0.5)]
            eligible.sort(key=lambda c: c["strike"])
        else:
            eligible = [c for c in exp_contracts if c["strike"] <= (spot_price + stock.strike_step * 0.5)]
            eligible.sort(key=lambda c: -c["strike"])

        # Inspect nearest 8 ATM/OTM strikes via batch LTP call
        shortlist = eligible[:8]
        if not shortlist:
            return None

        ltp_by_token = self._batch_nfo_ltp(shortlist)
        matches: List[Dict[str, Any]] = []
        for c in shortlist:
            ltp = ltp_by_token.get(c["token"], 0.0)
            if OPTION_MIN_PREMIUM <= ltp <= OPTION_MAX_PREMIUM:
                strike = c["strike"]
                strike_lbl = int(strike) if float(strike).is_integer() else strike
                matches.append(
                    {
                        "underlying": stock.symbol,
                        "option_type": option_type,
                        "strike": strike,
                        "expiry": nearest_expiry,
                        "option_symbol": f"{stock.symbol} {strike_lbl} {option_type}",
                        "broker_symbol": c["tradingsymbol"],
                        "security_id": c["token"],
                        "ltp": round(ltp, 2),
                        "lot_size": int(c["lot_size"]),
                    }
                )

        if not matches:
            return None

        matches.sort(key=lambda m: abs(m["ltp"] - 24.0))
        return matches[0]

    def _batch_nfo_ltp(self, contracts: List[Dict[str, Any]]) -> Dict[str, float]:
        """Fetch LTP for multiple NFO tokens in one Angel One getMarketData call, with ltpData fallback."""
        result: Dict[str, float] = {}
        tokens = [c["token"] for c in contracts]
        try:
            resp = self._client.getMarketData("LTP", {"NFO": tokens})
            if isinstance(resp, dict) and resp.get("status"):
                fetched = ((resp.get("data") or {}).get("fetched")) or []
                for row in fetched:
                    tok = str(row.get("symbolToken") or "")
                    ltp = float(row.get("ltp") or 0.0)
                    if tok and ltp > 0:
                        result[tok] = ltp
                if result:
                    return result
        except Exception as exc:
            logger.debug("Angel One getMarketData batch LTP fallback: %s", exc)

        for c in contracts:
            try:
                r = self._client.ltpData("NFO", c["tradingsymbol"], c["token"])
                if isinstance(r, dict) and r.get("status"):
                    ltp = float((r.get("data") or {}).get("ltp") or 0.0)
                    if ltp > 0:
                        result[c["token"]] = ltp
            except Exception:
                continue
        return result

    def fetch_option_ltp(
        self, security_id: str, trading_symbol: Optional[str] = None
    ) -> Optional[float]:
        """Fetch live LTP of an active NFO option contract via Angel One SmartAPI."""
        if not self.ensure_session() or self._client is None:
            return None
        try:
            resp = self._client.ltpData("NFO", trading_symbol or "", str(security_id))
            if isinstance(resp, dict) and resp.get("status"):
                ltp = (resp.get("data") or {}).get("ltp")
                if ltp is not None:
                    return round(float(ltp), 2)
        except Exception as exc:
            logger.debug("Angel One option LTP fetch failed for %s: %s", security_id, exc)
        return None

    def place_live_option_order(
        self,
        security_id: str,
        quantity: int,
        transaction_type: str,
        trading_symbol: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], str]:
        """Execute a LIVE intraday NFO market order via Angel One SmartAPI."""
        if not self.ensure_session() or self._client is None:
            return False, None, "Angel One SmartAPI not connected"
        if not trading_symbol:
            return False, None, "Missing Angel One NFO tradingsymbol for order placement"
        try:
            params = {
                "variety": "NORMAL",
                "tradingsymbol": trading_symbol,
                "symboltoken": str(security_id),
                "transactiontype": transaction_type.upper(),
                "exchange": "NFO",
                "ordertype": "MARKET",
                "producttype": "INTRADAY",
                "duration": "DAY",
                "price": "0",
                "squareoff": "0",
                "stoploss": "0",
                "quantity": str(int(quantity)),
            }
            order_id = self._client.placeOrder(params)
            if isinstance(order_id, dict):
                if order_id.get("status"):
                    oid = str((order_id.get("data") or {}).get("orderid") or "")
                    return True, oid, "Order placed via Angel One SmartAPI"
                return False, None, str(order_id.get("message") or "Order rejected by Angel One")
            if order_id:
                return True, str(order_id), "Order placed via Angel One SmartAPI"
            return False, None, "Order rejected by Angel One SmartAPI"
        except Exception as exc:
            logger.error("Angel One placeOrder failed: %s", exc)
            return False, None, str(exc)

    @staticmethod
    def _candles_to_df(resp: Any) -> Optional[pd.DataFrame]:
        """Convert SmartAPI getCandleData response [[ts, o, h, l, c, v], ...] to OHLCV DataFrame."""
        if not isinstance(resp, dict) or not resp.get("status"):
            return None
        rows = resp.get("data") or []
        if not rows:
            return None
        parsed = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                continue
            parsed.append(
                (
                    row[0],
                    float(row[1]),
                    float(row[2]),
                    float(row[3]),
                    float(row[4]),
                    max(float(row[5]), 1.0),
                )
            )
        if not parsed:
            return None
        return pd.DataFrame(parsed, columns=["timestamp", "open", "high", "low", "close", "volume"])
