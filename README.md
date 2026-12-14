# NIFTY 50 Strategy 25K

Full-stack algorithmic options trading dashboard and execution engine powered by **FastAPI (`dhanhq` + Angel One `smartapi-python`)** for the backend and **React 19 + HeroUI v3 + Tailwind CSS v4** for the frontend.

## Key Features
- **Multi-Broker & Mode Setup**:
  - Switchable **DhanHQ** (JWT Access Token with auto-extracted Client ID) and **Angel One SmartAPI** (API Key, Client Code, MPIN, Base32 Auto-TOTP + daily `OpenAPIScripMaster` sync).
  - **LIVE / PAPER** mode toggle defaulting to **PAPER** with a persisted **₹25,000** virtual wallet and live connection/WebSocket sync indicator.
- **Strategy Configuration Studio (`24Seven` Default)**:
  - Pre-seeded with **`24Seven`** as Strategy #1 (selectable from the main dashboard dropdown).
  - Create, edit, duplicate, and switch custom strategies with configurable **Indicators** (VWAP Touch & Reverse, Fast/Slow EMA Crossover, RSI Momentum, Supertrend + VWAP, ORB Breakout), **Option Leg Builder** (multi-leg side, option type, strike, premium band, allocation), **Dual-Index Gate**, **IST Timings**, and **Risk Rules**.
- **Trading Strategy Engine (Background Worker)**:
  - Continuous market scanner between **09:30 AM and 02:55 PM IST** with mandatory **Auto Square-Off at 03:12 PM IST** (plus a **Sim 24/7** PAPER override for off-hours testing).
  - **Dual-Index Gate**: CE allowed when NIFTY ≥ `+50 pts` & BANKNIFTY ≥ `+200 pts` (both above VWAP); PE allowed when NIFTY ≤ `-50 pts` & BANKNIFTY ≤ `-200 pts` (both below VWAP); otherwise **NO TRADE**.
  - **50-Stock Scanner**: Scans all 50 NIFTY 50 stocks and selects liquid ATM/OTM options priced between **₹15 and ₹35**.
  - **Risk & Position Sizing**: Max **1 active trade**, **₹15,000 – ₹24,500** capital per trade, **-10% hard Stop-Loss**, **+10% trailing lock / +15% hard Target**, and **2 Consecutive Losses (2L)** daily halt.
- **HeroUI v3 Dashboard**:
  - 4 KPI Cards (Wallet Balance & Free Cash, Running Trade P&L, Today's P&L + W/L & 2L Lock, Total Net P&L)
  - Live Dual-Index Strategy Gate Banner
  - Running Trade Panel with live LTP, SL→Target progress bar, and Manual Square-Off
  - Filterable Trade History Table (`All`, `Today`, `LIVE`, `PAPER`)

## Quick Start

### One-Command Launch (macOS / Linux)
```bash
./start.sh
```
Open **http://localhost:5173** in your browser.

### Manual Setup

#### Backend (FastAPI on port 8000)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

#### Frontend (React 19 + HeroUI v3 on port 5173)
```bash
cd frontend
npm install
npm run dev
```

### Run Backend Tests
```bash
cd backend
.venv/bin/pytest -v
```
