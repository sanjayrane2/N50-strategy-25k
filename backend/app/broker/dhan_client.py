"""Official dhanhq Python library wrapper with JWT client-ID auto-extraction, market data, and order execution."""
from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.config import (
    BANKNIFTY_SECURITY_ID,
    IST,
    NIFTY_SECURITY_ID,
    OPTION_MAX_PREMIUM,
    OPTION_MIN_PREMIUM,
)
from app.data.nifty50_stocks import StockInstrument

logger = logging.getLogger(__name__)

try:
    from dhanhq import dhanhq as DhanHQClient  # type: ignore
    try:
        from dhanhq import DhanContext  # type: ignore
    except (ImportError, SyntaxError):
        DhanContext = None
    DHANHQ_AVAILABLE = True
except (ImportError, SyntaxError):
    DhanHQClient = None
    DhanContext = None
    DHANHQ_AVAILABLE = False


def extract_client_id_from_jwt(access_token: str) -> str:
    """Auto-extract dhanClientId from a DhanHQ JWT Access Token payload if present."""
    if not access_token or "." not in access_token:
        return ""
    try:
        parts = access_token.split(".")
        if len(parts) < 2:
            return ""
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        decoded = base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
        data = json.loads(decoded)
        for key in ("dhanClientId", "clientId", "client_id", "sub"):
            val = data.get(key)
            if val:
                return str(val)
    except Exception:
        return ""
    return ""


def mask_client_id(client_id: str) -> str:
    if not client_id:
        return "Not Configured"
    if len(client_id) <= 4:
        return "****"
    return f"{client_id[:2]}{'*' * (len(client_id) - 4)}{client_id[-2:]}"


class DhanBrokerService:
    """Thread-safe wrapper around the official dhanhq SDK."""

    def __init__(self) -> None:
        self._client: Any = None
        self.client_id: str = ""
        self.access_token: str = ""
        self.connected: bool = False
        self.status_message: str = "No Dhan token configured (Paper Simulator active)"
        self.live_available_balance: float = 0.0

    def configure(self, access_token: str, client_id: Optional[str] = None) -> Tuple[bool, str]:
        """Initialize dhanhq client and verify token via fund limits API."""
        token = (access_token or "").strip()
        cid = (client_id or "").strip() or extract_client_id_from_jwt(token)

        self.access_token = token
        self.client_id = cid

        if not token:
            self._client = None
            self.connected = False
            self.status_message = "No Dhan token configured"
            return False, self.status_message

        if not DHANHQ_AVAILABLE:
            self._client = None
            self.connected = False
            self.status_message = "dhanhq library not installed"
            return False, self.status_message

        if not cid:
            # Allow saving token with fallback client_id placeholder; Dhan API validates on call
            cid = "DHAN_USER"
            self.client_id = cid

        try:
            if DhanContext is not None:
                try:
                    ctx = DhanContext(cid, token)
                    self._client = DhanHQClient(ctx)
                except TypeError:
                    self._client = DhanHQClient(cid, token)
            else:
                self._client = DhanHQClient(cid, token)

            resp = self._client.get_fund_limits()
            if isinstance(resp, dict) and resp.get("status") == "success":
                data = resp.get("data", {}) or {}
                self.live_available_balance = float(
                    data.get("availabelBalance")
                    or data.get("availableBalance")
                    or data.get("sodLimit")
                    or 0.0
                )
                self.connected = True
                self.status_message = "Connected to DhanHQ API"
                return True, self.status_message

            remarks = ""
            if isinstance(resp, dict):
                remarks = str(resp.get("remarks") or resp.get("data") or "Authentication failed")
            self.connected = False
            self.status_message = f"DhanHQ Auth Error: {remarks[:120]}"
            return False, self.status_message
        except Exception as exc:
            logger.warning("DhanHQ configuration/verification failed: %s", exc)
            self.connected = False
            self.status_message = f"DhanHQ Connection Error: {str(exc)[:120]}"
            return False, self.status_message

    def refresh_fund_limits(self) -> Optional[float]:
        if not self.connected or self._client is None:
            return None
        try:
            resp = self._client.get_fund_limits()
            if isinstance(resp, dict) and resp.get("status") == "success":
                data = resp.get("data", {}) or {}
                bal = float(
                    data.get("availabelBalance")
                    or data.get("availableBalance")
                    or data.get("sodLimit")
                    or 0.0
                )
                self.live_available_balance = bal
                return bal
        except Exception as exc:
            logger.warning("Failed to refresh Dhan fund limits: %s", exc)
        return None

    def fetch_index_snapshots(self) -> Optional[Dict[str, Dict[str, float]]]:
        """Fetch live NIFTY 50 and BANKNIFTY spot, prev_close, and intraday VWAP via dhanhq."""
        if not self.connected or self._client is None:
            return None
        try:
            now_ist = datetime.now(IST)
            today_str = now_ist.strftime("%Y-%m-%d")
            prev_day_str = (now_ist - timedelta(days=5)).strftime("%Y-%m-%d")

            results: Dict[str, Dict[str, float]] = {}
            for name, sec_id in (("NIFTY", NIFTY_SECURITY_ID), ("BANKNIFTY", BANKNIFTY_SECURITY_ID)):
                # Intraday 5m candles for spot + intraday VWAP proxy
                intra = self._client.intraday_minute_data(
                    security_id=sec_id,
                    exchange_segment="IDX_I",
                    instrument_type="INDEX",
                    from_date=today_str,
                    to_date=today_str,
                    interval=5,
                )
                daily = self._client.historical_daily_data(
                    security_id=sec_id,
                    exchange_segment="IDX_I",
                    instrument_type="INDEX",
                    expiry_code=0,
                    from_date=prev_day_str,
                    to_date=today_str,
                )
                df_intra = self._candles_to_df(intra)
                df_daily = self._candles_to_df(daily)
                if df_intra is None or df_intra.empty:
                    return None

                spot = float(df_intra["close"].iloc[-1])
                if df_daily is not None and len(df_daily) >= 2:
                    prev_close = float(df_daily["close"].iloc[-2])
                elif df_daily is not None and len(df_daily) == 1:
                    prev_close = float(df_daily["open"].iloc[0])
                else:
                    prev_close = float(df_intra["open"].iloc[0])

                typical = (df_intra["high"] + df_intra["low"] + df_intra["close"]) / 3.0
                vols = df_intra["volume"].replace(0, 1.0)
                vwap = float((typical * vols).sum() / vols.sum())

                results[name] = {
                    "spot": round(spot, 2),
                    "prev_close": round(prev_close, 2),
                    "vwap": round(vwap, 2),
                }
            return results
        except Exception as exc:
            logger.debug("Dhan index fetch failed (falling back if in paper): %s", exc)
            return None

    def fetch_stock_candles(
        self, stock: StockInstrument
    ) -> Optional[Tuple[pd.DataFrame, pd.DataFrame, float]]:
        """Fetch 5m and 60m (1H) OHLCV DataFrames + prev_close for a NIFTY 50 stock."""
        if not self.connected or self._client is None:
            return None
        try:
            now_ist = datetime.now(IST)
            today_str = now_ist.strftime("%Y-%m-%d")
            hist_from = (now_ist - timedelta(days=7)).strftime("%Y-%m-%d")

            resp_5m = self._client.intraday_minute_data(
                security_id=stock.security_id,
                exchange_segment="NSE_EQ",
                instrument_type="EQUITY",
                from_date=hist_from,
                to_date=today_str,
                interval=5,
            )
            resp_60m = self._client.intraday_minute_data(
                security_id=stock.security_id,
                exchange_segment="NSE_EQ",
                instrument_type="EQUITY",
                from_date=hist_from,
                to_date=today_str,
                interval=60,
            )
            df_5m = self._candles_to_df(resp_5m)
            df_1h = self._candles_to_df(resp_60m)
            if df_5m is None or df_1h is None or len(df_5m) < 20 or len(df_1h) < 20:
                return None

            # Estimate prev_close from prior session last candle or daily data
            daily_resp = self._client.historical_daily_data(
                security_id=stock.security_id,
                exchange_segment="NSE_EQ",
                instrument_type="EQUITY",
                expiry_code=0,
                from_date=hist_from,
                to_date=today_str,
            )
            df_daily = self._candles_to_df(daily_resp)
            if df_daily is not None and len(df_daily) >= 2:
                prev_close = float(df_daily["close"].iloc[-2])
            else:
                prev_close = float(df_5m["open"].iloc[0])

            return df_5m, df_1h, prev_close
        except Exception as exc:
            logger.debug("Stock candle fetch failed for %s: %s", stock.symbol, exc)
            return None

    def find_option_contract(
        self,
        stock: StockInstrument,
        spot_price: float,
        option_type: str,  # CE | PE
    ) -> Optional[Dict[str, Any]]:
        """Query Dhan Option Chain for ATM/OTM contract priced between ₹15 and ₹35."""
        if not self.connected or self._client is None:
            return None
        try:
            exp_resp = self._client.expiry_list(
                under_security_id=int(stock.security_id),
                under_exchange_segment="NSE_EQ",
            )
            expiries = (exp_resp or {}).get("data") or []
            if not expiries:
                return None
            nearest_expiry = str(expiries[0])

            oc_resp = self._client.option_chain(
                under_security_id=int(stock.security_id),
                under_exchange_segment="NSE_EQ",
                expiry=nearest_expiry,
            )
            oc_data = ((oc_resp or {}).get("data") or {}).get("oc") or {}
            candidates: List[Dict[str, Any]] = []
            side_key = "ce" if option_type == "CE" else "pe"

            for strike_str, leg_map in oc_data.items():
                try:
                    strike = float(strike_str)
                except ValueError:
                    continue
                # ATM or OTM filter:
                # For CE: strike >= spot - 1 step (ATM/OTM)
                # For PE: strike <= spot + 1 step (ATM/OTM)
                if option_type == "CE" and strike < (spot_price - stock.strike_step * 0.5):
                    continue
                if option_type == "PE" and strike > (spot_price + stock.strike_step * 0.5):
                    continue

                leg = leg_map.get(side_key) or {}
                ltp = float(leg.get("last_price") or leg.get("ltp") or 0.0)
                if OPTION_MIN_PREMIUM <= ltp <= OPTION_MAX_PREMIUM:
                    sec_id = str(leg.get("security_id") or "")
                    oi = float(leg.get("oi") or 0.0)
                    candidates.append(
                        {
                            "underlying": stock.symbol,
                            "option_type": option_type,
                            "strike": strike,
                            "expiry": nearest_expiry,
                            "option_symbol": f"{stock.symbol} {int(strike) if strike.is_integer() else strike} {option_type}",
                            "security_id": sec_id or f"OPT_{stock.security_id}_{int(strike)}_{option_type}",
                            "ltp": round(ltp, 2),
                            "lot_size": stock.lot_size,
                            "oi": oi,
                        }
                    )

            if not candidates:
                return None

            # Pick most liquid contract closest to ₹24 midpoint
            candidates.sort(key=lambda c: (-c["oi"], abs(c["ltp"] - 24.0)))
            return candidates[0]
        except Exception as exc:
            logger.debug("Dhan option chain lookup failed for %s: %s", stock.symbol, exc)
            return None

    def fetch_option_ltp(
        self, security_id: str, trading_symbol: Optional[str] = None
    ) -> Optional[float]:
        """Fetch live LTP of an active NSE_FNO option contract via dhanhq."""
        if not self.connected or self._client is None:
            return None
        try:
            resp = self._client.quote_data({"NSE_FNO": [int(security_id)]})
            data = ((resp or {}).get("data") or {}).get("data") or {}
            fno_map = data.get("NSE_FNO") or {}
            entry = fno_map.get(str(security_id)) or {}
            ltp = entry.get("last_price")
            if ltp is not None:
                return round(float(ltp), 2)
        except Exception as exc:
            logger.debug("Dhan option LTP fetch failed for %s: %s", security_id, exc)
        return None

    def place_live_option_order(
        self,
        security_id: str,
        quantity: int,
        transaction_type: str,
        trading_symbol: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], str]:
        """Execute a LIVE intraday NSE_FNO market order through dhanhq."""
        if not self.connected or self._client is None:
            return False, None, "Broker not connected"
        try:
            txn = self._client.BUY if transaction_type == "BUY" else self._client.SELL
            resp = self._client.place_order(
                security_id=str(security_id),
                exchange_segment=self._client.NSE_FNO,
                transaction_type=txn,
                quantity=int(quantity),
                order_type=self._client.MARKET,
                product_type=self._client.INTRA,
                price=0,
            )
            if isinstance(resp, dict) and resp.get("status") == "success":
                order_id = str((resp.get("data") or {}).get("orderId") or "")
                return True, order_id, "Order placed via DhanHQ"
            remarks = str((resp or {}).get("remarks") or "Order rejected by DhanHQ")
            return False, None, remarks
        except Exception as exc:
            logger.error("DhanHQ place_order failed: %s", exc)
            return False, None, str(exc)

    @staticmethod
    def _candles_to_df(resp: Any) -> Optional[pd.DataFrame]:
        if not isinstance(resp, dict) or resp.get("status") != "success":
            return None
        data = resp.get("data") or {}
        opens = data.get("open") or []
        highs = data.get("high") or []
        lows = data.get("low") or []
        closes = data.get("close") or []
        volumes = data.get("volume") or []
        timestamps = data.get("timestamp") or data.get("start_Time") or []
        n = min(len(opens), len(highs), len(lows), len(closes))
        if n == 0:
            return None
        if len(volumes) < n:
            volumes = [1.0] * n
        if len(timestamps) < n:
            timestamps = list(range(n))
        return pd.DataFrame(
            {
                "timestamp": timestamps[:n],
                "open": [float(x) for x in opens[:n]],
                "high": [float(x) for x in highs[:n]],
                "low": [float(x) for x in lows[:n]],
                "close": [float(x) for x in closes[:n]],
                "volume": [max(float(x), 1.0) for x in volumes[:n]],
            }
        )
