"""Complete NIFTY 50 constituent registry with DhanHQ NSE_EQ Security IDs, F&O lot sizes, and strike intervals."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class StockInstrument:
    symbol: str
    name: str
    security_id: str      # Dhan NSE_EQ security ID
    lot_size: int         # NSE F&O lot size
    strike_step: float    # Option strike step size (INR)
    ref_price: float      # Reference spot price for Paper Simulation


NIFTY_50_STOCKS: List[StockInstrument] = [
    StockInstrument("ADANIENT", "Adani Enterprises", "25", 300, 50.0, 2480.0),
    StockInstrument("ADANIPORTS", "Adani Ports & SEZ", "15083", 400, 20.0, 1260.0),
    StockInstrument("APOLLOHOSP", "Apollo Hospitals", "157", 125, 100.0, 6950.0),
    StockInstrument("ASIANPAINT", "Asian Paints", "236", 200, 50.0, 2450.0),
    StockInstrument("AXISBANK", "Axis Bank", "5900", 625, 20.0, 1140.0),
    StockInstrument("BAJAJ-AUTO", "Bajaj Auto", "16669", 75, 100.0, 9100.0),
    StockInstrument("BAJAJFINSV", "Bajaj Finserv", "16675", 500, 20.0, 1690.0),
    StockInstrument("BAJFINANCE", "Bajaj Finance", "317", 125, 100.0, 7250.0),
    StockInstrument("BEL", "Bharat Electronics", "383", 2850, 5.0, 298.0),
    StockInstrument("BHARTIARTL", "Bharti Airtel", "10604", 475, 20.0, 1640.0),
    StockInstrument("BPCL", "Bharat Petroleum", "526", 1800, 5.0, 296.0),
    StockInstrument("BRITANNIA", "Britannia Industries", "547", 100, 100.0, 5050.0),
    StockInstrument("CIPLA", "Cipla", "694", 325, 20.0, 1485.0),
    StockInstrument("COALINDIA", "Coal India", "20374", 1050, 10.0, 412.0),
    StockInstrument("DRREDDY", "Dr. Reddy's Labs", "881", 625, 20.0, 1275.0),
    StockInstrument("EICHERMOT", "Eicher Motors", "910", 175, 50.0, 4890.0),
    StockInstrument("GRASIM", "Grasim Industries", "1232", 250, 50.0, 2610.0),
    StockInstrument("HCLTECH", "HCL Technologies", "7229", 350, 20.0, 1890.0),
    StockInstrument("HDFCBANK", "HDFC Bank", "1333", 550, 20.0, 1745.0),
    StockInstrument("HDFCLIFE", "HDFC Life Insurance", "467", 1100, 10.0, 645.0),
    StockInstrument("HEROMOTOCO", "Hero MotoCorp", "1348", 150, 50.0, 4520.0),
    StockInstrument("HINDALCO", "Hindalco Industries", "1363", 1400, 10.0, 655.0),
    StockInstrument("HINDUNILVR", "Hindustan Unilever", "1394", 300, 20.0, 2415.0),
    StockInstrument("ICICIBANK", "ICICI Bank", "4963", 700, 20.0, 1295.0),
    StockInstrument("INDUSINDBK", "IndusInd Bank", "5258", 500, 20.0, 1015.0),
    StockInstrument("INFY", "Infosys", "1594", 400, 20.0, 1920.0),
    StockInstrument("ITC", "ITC Limited", "1660", 1600, 5.0, 472.0),
    StockInstrument("JSWSTEEL", "JSW Steel", "11723", 675, 20.0, 965.0),
    StockInstrument("KOTAKBANK", "Kotak Mahindra Bank", "1922", 400, 20.0, 1785.0),
    StockInstrument("LT", "Larsen & Toubro", "11483", 150, 50.0, 3680.0),
    StockInstrument("M&M", "Mahindra & Mahindra", "2031", 350, 50.0, 3040.0),
    StockInstrument("MARUTI", "Maruti Suzuki", "10999", 50, 200.0, 11450.0),
    StockInstrument("NESTLEIND", "Nestle India", "17963", 200, 50.0, 2260.0),
    StockInstrument("NTPC", "NTPC Limited", "11630", 1500, 5.0, 365.0),
    StockInstrument("ONGC", "ONGC", "2475", 1925, 5.0, 258.0),
    StockInstrument("POWERGRID", "Power Grid Corp", "14977", 1800, 5.0, 322.0),
    StockInstrument("RELIANCE", "Reliance Industries", "2885", 500, 20.0, 1290.0),
    StockInstrument("SBILIFE", "SBI Life Insurance", "21808", 375, 20.0, 1510.0),
    StockInstrument("SBIN", "State Bank of India", "3045", 750, 10.0, 845.0),
    StockInstrument("SHRIRAMFIN", "Shriram Finance", "4306", 300, 50.0, 3090.0),
    StockInstrument("SUNPHARMA", "Sun Pharma", "3351", 350, 20.0, 1815.0),
    StockInstrument("TATACONSUM", "Tata Consumer", "3432", 456, 20.0, 955.0),
    StockInstrument("TATAMOTORS", "Tata Motors", "3456", 550, 10.0, 795.0),
    StockInstrument("TATASTEEL", "Tata Steel", "3499", 5500, 2.5, 148.0),
    StockInstrument("TCS", "Tata Consultancy Services", "11536", 175, 50.0, 4240.0),
    StockInstrument("TECHM", "Tech Mahindra", "13538", 600, 20.0, 1740.0),
    StockInstrument("TITAN", "Titan Company", "3506", 175, 50.0, 3420.0),
    StockInstrument("TRENT", "Trent Limited", "1964", 100, 100.0, 6820.0),
    StockInstrument("ULTRACEMCO", "UltraTech Cement", "11532", 50, 100.0, 11420.0),
    StockInstrument("WIPRO", "Wipro Limited", "3787", 1500, 5.0, 305.0),
]

STOCK_BY_SYMBOL: Dict[str, StockInstrument] = {s.symbol: s for s in NIFTY_50_STOCKS}
assert len(NIFTY_50_STOCKS) == 50, f"Expected 50 NIFTY 50 stocks, got {len(NIFTY_50_STOCKS)}"
