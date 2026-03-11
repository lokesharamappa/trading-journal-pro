"""
Indian Trading & Investment Journal — Live Dashboard
=====================================================
A comprehensive, API-connected journal for NSE/BSE/MCX traders.
Fetches live data from Zerodha and Dhan brokers.

Run:  streamlit run app.py
"""

import logging
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

log = logging.getLogger(__name__)

import contextlib

from config import (
    get_dhan_creds,
    get_zerodha_creds,
    is_dhan_configured,
    is_zerodha_configured,
    load_config,
    save_config,
)
from utils.behavioral import generate_behavioral_report
from utils.calculations import (
    calculate_drawdown_series,
    compute_kpis,
    compute_trades_charges,
    daily_pnl_series,
    detect_carry_forward,
    ensure_pnl_column,
    format_rupee,
    merge_partial_fills,
    segment_wise_pnl,
)
from utils.risk import generate_risk_report
from utils.tax_report import (
    compute_business_income_summary,
    export_tax_report_excel,
    get_current_fy,
    get_financial_year,
    monthly_pnl_breakdown,
)
from utils.trade_store import (
    get_date_range,
    get_db_summary,
    get_trade_count,
    init_db,
    load_broker_pnl,
    load_trades,
    log_fetch,
    parse_zerodha_csv,
    recreate_db,
    save_broker_pnl,
    save_trades,
)

# ─── PAGE CONFIG ─────────────────────────────────────────────────────
st.set_page_config(
    page_title="Mulakatte Traders Journal",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── CUSTOM CSS ──────────────────────────────────────────────────────
st.markdown("""
<style>
    /* ─── Premium Dark Theme ─── */
    .stApp { background-color: #0b0e14; }

    /* ─── KPI Metric Cards ─── */
    div[data-testid="stMetric"] {
        background: rgba(17, 22, 35, 0.85);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid rgba(56, 68, 97, 0.45);
        border-radius: 14px;
        padding: 18px 22px;
        box-shadow: 0 4px 24px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,255,255,0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 32px rgba(0,0,0,0.45), inset 0 1px 0 rgba(255,255,255,0.06);
    }
    div[data-testid="stMetric"] label {
        color: #6b7a99 !important;
        font-size: 0.72rem !important;
        text-transform: uppercase;
        letter-spacing: 1px;
        font-weight: 500;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        font-size: 1.45rem !important;
        font-weight: 700 !important;
        color: #e8ecf4 !important;
    }
    [data-testid="stMetricDelta"] svg { display: none; }
    [data-testid="stMetricDelta"] > div:first-child { font-weight: 600; font-size: 0.8rem; }

    /* ─── Sidebar ─── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #080b12 0%, #0f1420 50%, #111827 100%);
        border-right: 1px solid rgba(56, 68, 97, 0.3);
    }
    section[data-testid="stSidebar"] .stRadio label {
        color: #c4cdd9 !important;
        font-size: 0.92rem;
        padding: 6px 4px;
        transition: color 0.15s ease;
    }
    section[data-testid="stSidebar"] .stRadio label:hover {
        color: #ffffff !important;
    }

    /* ─── Typography ─── */
    h1 { color: #f0f4fc !important; font-weight: 800 !important; letter-spacing: -0.5px; }
    h2 { color: #e2e8f4 !important; font-weight: 700 !important; }
    h3 { color: #d0d8e8 !important; font-weight: 600 !important; }

    /* ─── DataFrames ─── */
    .stDataFrame {
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid rgba(56, 68, 97, 0.35);
    }

    /* ─── Tabs ─── */
    .stTabs [data-baseweb="tab-list"] { gap: 6px; }
    .stTabs [data-baseweb="tab"] {
        background: rgba(17, 22, 35, 0.7);
        border-radius: 10px 10px 0 0;
        border: 1px solid rgba(56, 68, 97, 0.3);
        padding: 10px 22px;
        color: #6b7a99;
        font-weight: 500;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #1a5cff 0%, #3b82f6 100%) !important;
        color: white !important;
        border-color: #3b82f6 !important;
    }

    /* ─── Custom Cards ─── */
    .dash-card {
        background: rgba(17, 22, 35, 0.75);
        backdrop-filter: blur(8px);
        border: 1px solid rgba(56, 68, 97, 0.35);
        border-radius: 14px;
        padding: 24px;
        margin-bottom: 16px;
    }

    /* ─── Status Badges ─── */
    .badge-connected {
        background: linear-gradient(135deg, #059669, #10b981);
        color: white; padding: 5px 14px; border-radius: 20px;
        font-size: 0.73rem; font-weight: 600; display: inline-block;
    }
    .badge-disconnected {
        background: linear-gradient(135deg, #dc2626, #ef4444);
        color: white; padding: 5px 14px; border-radius: 20px;
        font-size: 0.73rem; font-weight: 600; display: inline-block;
    }
    .badge-warning {
        background: linear-gradient(135deg, #d97706, #f59e0b);
        color: white; padding: 5px 14px; border-radius: 20px;
        font-size: 0.73rem; font-weight: 600; display: inline-block;
    }

    /* ─── P&L Colors ─── */
    .profit { color: #22c55e !important; font-weight: 700; }
    .loss { color: #ef4444 !important; font-weight: 700; }

    /* ─── Section Dividers ─── */
    .section-header {
        font-size: 1.1rem;
        font-weight: 600;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 1.5px;
        margin: 28px 0 16px 0;
        padding-bottom: 8px;
        border-bottom: 1px solid rgba(56, 68, 97, 0.3);
    }

    /* ─── Hide Streamlit Chrome ─── */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }

    /* ─── Expander ─── */
    .streamlit-expanderHeader {
        background: rgba(17, 22, 35, 0.6) !important;
        border-radius: 10px;
        font-weight: 500;
    }

    /* ─── Buttons ─── */
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #1a5cff 0%, #3b82f6 100%);
        border: none;
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    .stButton > button[kind="primary"]:hover {
        box-shadow: 0 4px 16px rgba(59, 130, 246, 0.35);
        transform: translateY(-1px);
    }

    /* ─── KPI Hero Cards ─── */
    .kpi-hero {
        text-align: center;
        padding: 8px 0;
    }
    .kpi-hero .value {
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -0.5px;
    }
    .kpi-hero .label {
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 1.2px;
        color: #6b7a99;
        margin-top: 4px;
    }
    .kpi-hero .delta {
        font-size: 0.82rem;
        font-weight: 600;
        margin-top: 2px;
    }
</style>
""", unsafe_allow_html=True)


# ─── ZERODHA OAUTH CALLBACK HANDLER ──────────────────────────────────
def handle_zerodha_oauth_callback():
    """Auto-detect request_token from URL params (Kite login redirect),
    exchange it for an access_token, save to config, and redirect cleanly."""
    params = st.query_params
    request_token = params.get("request_token")
    status = params.get("status")

    if not request_token or status != "success":
        return  # Not an OAuth callback

    cfg = load_config()
    api_key = cfg["zerodha"].get("api_key", "")
    api_secret = cfg["zerodha"].get("api_secret", "")

    if not api_key or not api_secret:
        st.error("Zerodha API Key and Secret must be saved in Settings before logging in.")
        return

    try:
        from kiteconnect import KiteConnect
        kite = KiteConnect(api_key=api_key)
        data = kite.generate_session(
            request_token=request_token,
            api_secret=api_secret,
        )
        access_token = data["access_token"]

        # Save the new access token
        cfg["zerodha"]["access_token"] = access_token
        cfg["zerodha"]["enabled"] = True
        save_config(cfg)

        # Clear stale data so app re-fetches with new token
        for key in ["trades_df", "positions_df", "holdings_df", "funds"]:
            st.session_state.pop(key, None)
        st.session_state["_refresh"] = True
        st.session_state["_mode"] = "live"

        # Clear URL params and rerun
        st.query_params.clear()
        st.success("Zerodha connected! Access token saved. (Expires ~6 AM IST)")
        st.rerun()

    except Exception as e:
        st.query_params.clear()
        st.error(f"Failed to exchange token: {e}")
        st.info("The request_token may have expired. Click 'Login with Zerodha' to try again.")


# Run the callback handler on every page load
handle_zerodha_oauth_callback()


# ─── BROKER CONNECTIONS ──────────────────────────────────────────────
def get_zerodha_client(api_key, api_secret, access_token):
    from brokers.zerodha import ZerodhaClient
    return ZerodhaClient(api_key, api_secret, access_token)


def get_dhan_client(client_id, access_token):
    from brokers.dhan import DhanClient
    return DhanClient(client_id, access_token)


def get_active_clients(cfg):
    """Return list of (name, client) tuples for configured brokers."""
    clients = []
    if is_zerodha_configured(cfg):
        try:
            creds = get_zerodha_creds(cfg)
            c = get_zerodha_client(creds["api_key"], creds["api_secret"],
                                   creds["access_token"])
            clients.append(("Zerodha", c))
        except Exception:
            pass
    if is_dhan_configured(cfg):
        try:
            creds = get_dhan_creds(cfg)
            c = get_dhan_client(creds["client_id"], creds["access_token"])
            clients.append(("Dhan", c))
        except Exception:
            pass
    return clients


# ─── DATA FETCHING ───────────────────────────────────────────────────
def fetch_all_positions(clients) -> pd.DataFrame:
    """Fetch and combine positions from all connected brokers.
    Uses enctoken auto-login for Zerodha if configured."""
    frames = []
    cfg = load_config()
    console_ready = bool(
        cfg["zerodha"].get("user_id")
        and cfg["zerodha"].get("password")
        and cfg["zerodha"].get("totp_secret")
    )

    # Zerodha via enctoken (preferred — no daily token refresh)
    if console_ready:
        try:
            from brokers.zerodha_console import ZerodhaConsole
            console = ZerodhaConsole(
                user_id=cfg["zerodha"]["user_id"],
                password=cfg["zerodha"]["password"],
                totp_secret=cfg["zerodha"]["totp_secret"],
            )
            console.login()
            df = console.fetch_positions()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch Zerodha positions: {e}")

    # Other brokers (Dhan, or Kite Connect fallback)
    for name, client in clients:
        if name == "Zerodha" and console_ready:
            continue  # Already fetched via enctoken
        try:
            df = client.get_positions_df()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch positions from {name}: {e}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def fetch_all_holdings(clients) -> pd.DataFrame:
    """Fetch and combine holdings from all connected brokers.
    Uses enctoken auto-login for Zerodha if configured."""
    frames = []
    cfg = load_config()
    console_ready = bool(
        cfg["zerodha"].get("user_id")
        and cfg["zerodha"].get("password")
        and cfg["zerodha"].get("totp_secret")
    )

    if console_ready:
        try:
            from brokers.zerodha_console import ZerodhaConsole
            console = ZerodhaConsole(
                user_id=cfg["zerodha"]["user_id"],
                password=cfg["zerodha"]["password"],
                totp_secret=cfg["zerodha"]["totp_secret"],
            )
            console.login()
            df = console.fetch_holdings()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch Zerodha holdings: {e}")

    for name, client in clients:
        if name == "Zerodha" and console_ready:
            continue
        try:
            df = client.get_holdings_df()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch holdings from {name}: {e}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def fetch_all_trades(clients) -> pd.DataFrame:
    """Fetch today's trades from all brokers, compute P&L, and save to local DB.
    Uses enctoken auto-login for Zerodha if configured."""
    frames = []
    cfg = load_config()
    console_ready = bool(
        cfg["zerodha"].get("user_id")
        and cfg["zerodha"].get("password")
        and cfg["zerodha"].get("totp_secret")
    )

    # Zerodha via enctoken (preferred — no daily token refresh)
    if console_ready:
        try:
            from brokers.zerodha_console import ZerodhaConsole
            console = ZerodhaConsole(
                user_id=cfg["zerodha"]["user_id"],
                password=cfg["zerodha"]["password"],
                totp_secret=cfg["zerodha"]["totp_secret"],
            )
            console.login()
            df = console.fetch_today_trades()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch Zerodha trades: {e}")

    # Other brokers (Dhan, or Kite Connect fallback)
    for name, client in clients:
        if name == "Zerodha" and console_ready:
            continue  # Already fetched via enctoken
        try:
            df = client.get_tradebook()
            if not df.empty:
                frames.append(df)
        except Exception as e:
            st.warning(f"Could not fetch trades from {name}: {e}")
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    combined = merge_partial_fills(combined)
    combined = ensure_pnl_column(combined)
    # Persist to local DB
    save_trades(combined)
    return combined


def compute_unrealized_from_trades(trades_df: pd.DataFrame) -> float:
    """Compute unrealized P&L from open (unmatched) trades by fetching LTP.

    Identifies trades with trade_status='open', groups by symbol to find
    net open quantity and average cost, fetches current LTP, and returns
    the total unrealized P&L.
    """
    if trades_df.empty or "trade_status" not in trades_df.columns:
        return 0.0

    open_trades = trades_df[trades_df["trade_status"] == "open"].copy()
    if open_trades.empty:
        return 0.0

    # Ensure numeric columns
    for col in ["qty", "price"]:
        if col in open_trades.columns:
            open_trades[col] = pd.to_numeric(open_trades[col], errors="coerce").fillna(0)

    # Build net position per symbol: sum buy qty - sell qty, weighted avg price
    positions = {}
    for _, row in open_trades.iterrows():
        sym = row.get("symbol", "")
        exch = row.get("exchange", "NFO")
        segment = str(row.get("segment", "")).upper()
        inst_type = str(row.get("instrument_type", "")).upper()
        side = str(row.get("side", "")).upper()
        qty = abs(row.get("qty", 0))
        price = row.get("price", 0)
        if not sym:
            continue

        # Map exchange for LTP lookup: F&O instruments use NFO/BFO, not NSE/BSE
        if exch == "NSE" and (segment in ("F&O", "FO", "NFO") or inst_type in ("OPT", "FUT", "CE", "PE")):
            exch = "NFO"
        elif exch == "BSE" and (segment in ("F&O", "FO", "BFO") or inst_type in ("OPT", "FUT", "CE", "PE")):
            exch = "BFO"

        key = f"{exch}:{sym}"
        if key not in positions:
            positions[key] = {"net_qty": 0, "cost": 0, "exchange": exch, "symbol": sym}

        if side == "BUY":
            positions[key]["net_qty"] += qty
            positions[key]["cost"] += qty * price
        elif side == "SELL":
            positions[key]["net_qty"] -= qty
            positions[key]["cost"] -= qty * price

    # Filter out zero-qty positions
    positions = {k: v for k, v in positions.items() if v["net_qty"] != 0}
    if not positions:
        return 0.0

    # Fetch LTP for open symbols
    cfg = load_config()
    console_ready = bool(
        cfg["zerodha"].get("user_id")
        and cfg["zerodha"].get("password")
        and cfg["zerodha"].get("totp_secret")
    )
    if not console_ready:
        return 0.0

    try:
        from brokers.zerodha_console import ZerodhaConsole
        console = ZerodhaConsole(
            user_id=cfg["zerodha"]["user_id"],
            password=cfg["zerodha"]["password"],
            totp_secret=cfg["zerodha"]["totp_secret"],
        )
        console.login()
        ltp_data = console.fetch_ltp(list(positions.keys()))
    except Exception as e:
        log.warning(f"Could not fetch LTP for unrealized P&L: {e}")
        return 0.0

    # Compute unrealized P&L
    total_unrealized = 0.0
    for key, pos in positions.items():
        ltp = ltp_data.get(key, 0)
        if ltp == 0:
            continue
        net_qty = pos["net_qty"]
        pos["cost"] / net_qty if net_qty != 0 else 0
        # Long: (ltp - avg_cost) * qty; Short: (avg_cost - ltp) * abs(qty)
        # Since cost tracks sign, simpler: current_value - cost
        current_value = net_qty * ltp
        total_unrealized += current_value - pos["cost"]

    return round(total_unrealized, 2)


def fetch_funds_summary(clients) -> dict:
    """Aggregate fund summaries from all brokers."""
    total = {"equity_available": 0, "equity_used": 0,
             "commodity_available": 0, "commodity_used": 0}
    for _name, client in clients:
        try:
            funds = client.get_funds_summary()
            for k in total:
                total[k] += funds.get(k, 0)
        except Exception:
            pass
    return total


# ─── DEMO DATA (when no broker is connected) ────────────────────────
def generate_demo_trades() -> pd.DataFrame:
    """Generate realistic demo trade data for showcasing the journal."""
    np.random.seed(42)
    n = 120
    dates = pd.date_range(end=date.today(), periods=60, freq="B")
    symbols = ["NIFTY", "BANKNIFTY", "RELIANCE", "TCS", "HDFCBANK",
               "CRUDEOIL", "GOLD", "SILVER", "TATASTEEL", "INFY"]
    segments = ["Index Options", "Index Futures", "Stock Options",
                "Stock Futures", "Commodity Futures", "Equity"]
    exchanges = ["NSE", "NSE", "NSE", "NSE", "NSE", "MCX", "MCX", "MCX", "NSE", "NSE"]
    sides = ["BUY", "SELL"]
    products = ["MIS", "NRML", "CNC"]

    data = []
    for i in range(n):
        sym_idx = np.random.randint(0, len(symbols))
        pnl = np.random.normal(800, 4500)
        trade_date = dates[np.random.randint(0, len(dates))]
        data.append({
            "trade_id": f"T{i+1:04d}",
            "trade_date": trade_date,
            "exchange": exchanges[sym_idx],
            "symbol": symbols[sym_idx],
            "segment": segments[min(sym_idx, len(segments)-1)],
            "instrument_type": np.random.choice(["CE", "PE", "FUT", "EQ"]),
            "side": np.random.choice(sides),
            "qty": np.random.choice([25, 50, 75, 100, 150, 200, 500, 5500]),
            "price": round(np.random.uniform(50, 5000), 2),
            "product": np.random.choice(products[:2]),
            "margin_type": np.random.choice(products[:2]),
            "broker": np.random.choice(["Zerodha", "Dhan"]),
            "pnl": round(pnl, 2),
            "charges": round(abs(pnl) * 0.02, 2),
        })
    df = pd.DataFrame(data)
    df["net_pnl"] = df["pnl"] - df["charges"]
    return df


def generate_demo_positions() -> pd.DataFrame:
    """Generate demo open positions."""
    data = [
        {"symbol": "NIFTY26FEB24500CE", "exchange": "NSE", "instrument_type": "CE",
         "product": "NRML", "qty": 75, "buy_qty": 75, "sell_qty": 0,
         "buy_price": 185.0, "sell_price": 0, "avg_price": 185.0, "ltp": 210.50,
         "pnl": 1912.50, "unrealized_pnl": 1912.50, "realized_pnl": 0,
         "multiplier": 1, "overnight_qty": 75, "is_carry_forward": True,
         "broker": "Zerodha", "day_change": 25.50, "day_change_pct": 13.78},
        {"symbol": "BANKNIFTY26FEB52000PE", "exchange": "NSE", "instrument_type": "PE",
         "product": "NRML", "qty": -30, "buy_qty": 0, "sell_qty": 30,
         "buy_price": 0, "sell_price": 320.0, "avg_price": 320.0, "ltp": 245.00,
         "pnl": 2250.0, "unrealized_pnl": 2250.0, "realized_pnl": 0,
         "multiplier": 1, "overnight_qty": -30, "is_carry_forward": True,
         "broker": "Zerodha", "day_change": -75.0, "day_change_pct": -23.44},
        {"symbol": "CRUDEOIL26MAR6500", "exchange": "MCX", "instrument_type": "FUT",
         "product": "NRML", "qty": 100, "buy_qty": 100, "sell_qty": 0,
         "buy_price": 6450.0, "sell_price": 0, "avg_price": 6450.0, "ltp": 6520.0,
         "pnl": 7000.0, "unrealized_pnl": 7000.0, "realized_pnl": 0,
         "multiplier": 1, "overnight_qty": 100, "is_carry_forward": True,
         "broker": "Dhan", "day_change": 70.0, "day_change_pct": 1.09},
        {"symbol": "TATASTEEL26FEB145FUT", "exchange": "NSE", "instrument_type": "FUT",
         "product": "NRML", "qty": 5500, "buy_qty": 5500, "sell_qty": 0,
         "buy_price": 145.50, "sell_price": 0, "avg_price": 145.50, "ltp": 148.20,
         "pnl": 14850.0, "unrealized_pnl": 14850.0, "realized_pnl": 0,
         "multiplier": 1, "overnight_qty": 5500, "is_carry_forward": True,
         "broker": "Dhan", "day_change": 2.70, "day_change_pct": 1.86},
    ]
    return pd.DataFrame(data)


def generate_demo_holdings() -> pd.DataFrame:
    """Generate demo investment holdings."""
    data = [
        {"symbol": "RELIANCE", "exchange": "NSE", "isin": "INE002A01018",
         "qty": 50, "avg_price": 2650.0, "ltp": 2820.0, "invested_value": 132500.0,
         "current_value": 141000.0, "pnl": 8500.0, "pnl_pct": 6.42,
         "day_change": 1250.0, "day_change_pct": 0.89, "broker": "Zerodha"},
        {"symbol": "TCS", "exchange": "NSE", "isin": "INE467B01029",
         "qty": 25, "avg_price": 3800.0, "ltp": 4100.0, "invested_value": 95000.0,
         "current_value": 102500.0, "pnl": 7500.0, "pnl_pct": 7.89,
         "day_change": 625.0, "day_change_pct": 0.61, "broker": "Zerodha"},
        {"symbol": "NIFTYBEES", "exchange": "NSE", "isin": "INF204KB14I2",
         "qty": 200, "avg_price": 245.0, "ltp": 262.50, "invested_value": 49000.0,
         "current_value": 52500.0, "pnl": 3500.0, "pnl_pct": 7.14,
         "day_change": 300.0, "day_change_pct": 1.15, "broker": "Dhan"},
        {"symbol": "HDFCBANK", "exchange": "NSE", "isin": "INE040A01034",
         "qty": 30, "avg_price": 1620.0, "ltp": 1710.0, "invested_value": 48600.0,
         "current_value": 51300.0, "pnl": 2700.0, "pnl_pct": 5.56,
         "day_change": 450.0, "day_change_pct": 0.88, "broker": "Dhan"},
        {"symbol": "GOLDBEES", "exchange": "NSE", "isin": "INF204KA1B64",
         "qty": 100, "avg_price": 52.0, "ltp": 58.50, "invested_value": 5200.0,
         "current_value": 5850.0, "pnl": 650.0, "pnl_pct": 12.50,
         "day_change": 80.0, "day_change_pct": 1.39, "broker": "Zerodha"},
    ]
    return pd.DataFrame(data)


# ─── CHART HELPERS ───────────────────────────────────────────────────
CHART_COLORS = {
    "green": "#22c55e",
    "red": "#ef4444",
    "blue": "#3b82f6",
    "amber": "#f59e0b",
    "purple": "#a78bfa",
    "cyan": "#06b6d4",
    "pink": "#ec4899",
    "grey": "#475569",
    "green_light": "#4ade80",
    "red_light": "#f87171",
    "blue_light": "#60a5fa",
}

CHART_LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, -apple-system, sans-serif", color="#94a3b8", size=12),
    margin=dict(l=48, r=24, t=48, b=40),
    legend=dict(bgcolor="rgba(0,0,0,0)", borderwidth=0, font=dict(size=11)),
    xaxis=dict(gridcolor="rgba(56,68,97,0.25)", zerolinecolor="rgba(56,68,97,0.4)",
               tickfont=dict(size=10)),
    yaxis=dict(gridcolor="rgba(56,68,97,0.25)", zerolinecolor="rgba(56,68,97,0.4)",
               tickfont=dict(size=10)),
)


def create_equity_curve(daily_df: pd.DataFrame) -> go.Figure:
    """Create equity curve chart with gradient fill."""
    final_pnl = daily_df["cumulative_pnl"].iloc[-1] if len(daily_df) > 0 else 0
    line_color = CHART_COLORS["green"] if final_pnl >= 0 else CHART_COLORS["red"]
    fill_color = "rgba(34,197,94,0.08)" if final_pnl >= 0 else "rgba(239,68,68,0.08)"

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=daily_df["date"], y=daily_df["cumulative_pnl"],
        mode="lines+markers",
        name="Cumulative P&L",
        line=dict(color=line_color, width=2.5, shape="spline"),
        marker=dict(size=5, color=line_color, line=dict(width=1, color="#0b0e14")),
        fill="tozeroy",
        fillcolor=fill_color,
        hovertemplate="<b>%{x}</b><br>P&L: ₹%{y:,.0f}<extra></extra>",
    ))
    # Add zero line
    fig.add_hline(y=0, line_dash="dot", line_color="rgba(148,163,184,0.3)", line_width=1)
    fig.update_layout(
        title=dict(text="<b>Equity Curve</b>", font=dict(size=15, color="#e2e8f0")),
        height=400,
        yaxis_title="Cumulative P&L (₹)",
        **CHART_LAYOUT,
    )
    return fig


def create_daily_pnl_bar(daily_df: pd.DataFrame) -> go.Figure:
    """Create daily P&L bar chart with gradient green/red coloring.
    Weekends (Sat/Sun) are marked as trading holidays with shaded regions."""
    colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
              for v in daily_df["daily_pnl"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=daily_df["date"], y=daily_df["daily_pnl"],
        marker=dict(color=colors, line=dict(width=0),
                    opacity=0.9),
        name="Daily P&L",
        text=[f"₹{v:+,.0f}" for v in daily_df["daily_pnl"]],
        textposition="outside",
        textfont=dict(size=10, color="#94a3b8"),
        hovertemplate="<b>%{x}</b><br>P&L: ₹%{y:,.0f}<br>Trades: %{customdata}<extra></extra>",
        customdata=daily_df["trades"] if "trades" in daily_df.columns else None,
    ))
    fig.add_hline(y=0, line_color="rgba(148,163,184,0.2)", line_width=1)

    # Mark weekends as trading holidays
    dates = pd.to_datetime(daily_df["date"])
    if len(dates) >= 2:
        all_days = pd.date_range(dates.min(), dates.max(), freq="D")
        weekends = all_days[all_days.weekday >= 5]  # Sat=5, Sun=6
        half_day = pd.Timedelta(hours=12)
        for wd in weekends:
            fig.add_vrect(
                x0=wd - half_day, x1=wd + half_day,
                fillcolor="rgba(100,116,139,0.08)",
                line_width=0,
                layer="below",
            )
        # Add a single "Sat/Sun = Holiday" annotation instead of per-day
        if len(weekends) > 0:
            fig.add_annotation(
                x=weekends[-1], y=1, yref="paper",
                text="<i>shaded = weekend</i>",
                showarrow=False,
                font=dict(size=9, color="#64748b"),
                xanchor="right",
            )

    fig.update_layout(
        title=dict(text="<b>Daily P&L</b>", font=dict(size=15, color="#e2e8f0")),
        height=380,
        yaxis_title="P&L (₹)",
        bargap=0.3,
        **CHART_LAYOUT,
    )
    return fig


def create_segment_pie(segment_df: pd.DataFrame) -> go.Figure:
    """Create segment-wise P&L donut chart."""
    colors = [CHART_COLORS["blue"], CHART_COLORS["cyan"], CHART_COLORS["amber"],
              CHART_COLORS["purple"], CHART_COLORS["green"], CHART_COLORS["pink"],
              CHART_COLORS["red"], CHART_COLORS["grey"]]
    fig = go.Figure(go.Pie(
        labels=segment_df["segment"],
        values=segment_df["net_pnl"].abs(),
        hole=0.55,
        marker=dict(colors=colors[:len(segment_df)],
                    line=dict(color="#0b0e14", width=2)),
        textinfo="label+percent",
        textfont=dict(size=11, color="#e2e8f0"),
        hovertemplate="<b>%{label}</b><br>P&L: ₹%{value:,.0f}<br>%{percent}<extra></extra>",
    ))
    total = segment_df["net_pnl"].sum()
    fig.update_layout(
        title=dict(text="<b>Segment Breakdown</b>", font=dict(size=15, color="#e2e8f0")),
        height=380,
        annotations=[dict(text=f"₹{total:,.0f}", x=0.5, y=0.5,
                          font_size=16, font_color="#e2e8f0",
                          showarrow=False)],
        **CHART_LAYOUT,
    )
    return fig


def create_win_loss_chart(kpis: dict) -> go.Figure:
    """Create win/loss donut chart."""
    fig = go.Figure(go.Pie(
        labels=["Winners", "Losers", "Breakeven"],
        values=[kpis["winners"], kpis["losers"], kpis["breakeven"]],
        hole=0.6,
        marker=dict(colors=[CHART_COLORS["green"], CHART_COLORS["red"],
                            CHART_COLORS["grey"]],
                    line=dict(color="#0b0e14", width=2)),
        textinfo="label+value",
        textfont=dict(size=11, color="#e2e8f0"),
        hovertemplate="<b>%{label}</b>: %{value} positions<extra></extra>",
    ))
    wr = kpis["win_rate"]
    wr_color = CHART_COLORS["green"] if wr >= 50 else CHART_COLORS["amber"] if wr >= 40 else CHART_COLORS["red"]
    fig.update_layout(
        title=dict(text="<b>Win / Loss</b>", font=dict(size=15, color="#e2e8f0")),
        height=380,
        annotations=[dict(text=f'<b>{wr}%</b><br><span style="font-size:10px;color:#6b7a99">Win Rate</span>',
                          x=0.5, y=0.5, font_size=22, font_color=wr_color,
                          showarrow=False)],
        **CHART_LAYOUT,
    )
    return fig


def create_drawdown_chart(daily_df: pd.DataFrame) -> go.Figure:
    """Create drawdown area chart."""
    dd = calculate_drawdown_series(daily_df["cumulative_pnl"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=daily_df["date"], y=dd,
        mode="lines", name="Drawdown",
        line=dict(color=CHART_COLORS["red"], width=2, shape="spline"),
        fill="tozeroy", fillcolor="rgba(239,68,68,0.1)",
        hovertemplate="<b>%{x}</b><br>Drawdown: ₹%{y:,.0f}<extra></extra>",
    ))
    fig.update_layout(
        title=dict(text="<b>Drawdown</b>", font=dict(size=15, color="#e2e8f0")),
        height=280,
        yaxis_title="Drawdown (₹)",
        **CHART_LAYOUT,
    )
    return fig


def create_pnl_heatmap(daily_df: pd.DataFrame) -> go.Figure:
    """Create P&L calendar heatmap from daily P&L data."""
    if daily_df.empty or "date" not in daily_df.columns:
        return go.Figure()
    df = daily_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["day"] = df["date"].dt.day_name()
    df["week"] = df["date"].dt.strftime("W%U")
    pivot = df.pivot_table(values="daily_pnl", index="day", columns="week",
                           aggfunc="sum").fillna(0)
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    pivot = pivot.reindex([d for d in day_order if d in pivot.index])
    fig = go.Figure(go.Heatmap(
        z=pivot.values, x=pivot.columns.tolist(),
        y=pivot.index,
        colorscale=[[0, "#7f1d1d"], [0.35, "#991b1b"], [0.5, "#111827"],
                     [0.65, "#166534"], [1, "#15803d"]],
        text=[[f"₹{v:+,.0f}" for v in row] for row in pivot.values],
        texttemplate="%{text}", textfont=dict(size=10, color="#e2e8f0"),
        zmid=0,
        hovertemplate="<b>%{y}, %{x}</b><br>P&L: ₹%{z:,.0f}<extra></extra>",
        colorbar=dict(title="P&L", tickprefix="₹", thickness=12,
                      outlinewidth=0),
    ))
    fig.update_layout(
        title=dict(text="<b>P&L Heatmap</b>", font=dict(size=15, color="#e2e8f0")),
        height=280,
        **CHART_LAYOUT,
    )
    return fig


def create_holdings_treemap(holdings_df: pd.DataFrame) -> go.Figure:
    """Create a treemap of investment holdings."""
    if holdings_df.empty:
        return go.Figure()
    colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
              for v in holdings_df["pnl"]]
    fig = go.Figure(go.Treemap(
        labels=holdings_df["symbol"],
        parents=["Portfolio"] * len(holdings_df),
        values=holdings_df["current_value"],
        text=[f"Rs.{v:,.0f}" for v in holdings_df["current_value"]],
        marker=dict(colors=colors),
        textinfo="label+text",
    ))
    fig.update_layout(
        title="Portfolio Composition (by Current Value)", height=400,
        **CHART_LAYOUT,
    )
    return fig


# ─── SIDEBAR ─────────────────────────────────────────────────────────
def render_sidebar():
    with st.sidebar:
        st.markdown("## 📊 Mulakatte Traders")
        st.markdown("---")

        page = st.radio(
            "Navigation",
            ["🏠 Dashboard", "📋 Trades", "🔍 Reconciliation",
             "📊 Trade Breakdown",
             "📌 Open Positions", "🔄 Carry Forward", "💼 Investments",
             "📈 Analytics", "🧠 Behavioral", "⚡ Risk Analysis",
             "🧾 Tax Report", "⚙️ Settings"],
            label_visibility="collapsed",
        )

        st.markdown("---")

        # Connection status
        cfg = load_config()
        st.markdown("##### Broker Status")
        if is_zerodha_configured(cfg):
            st.markdown('<span class="badge-connected">● Zerodha Connected</span>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<span class="badge-disconnected">● Zerodha Not Set</span>',
                        unsafe_allow_html=True)

        if is_dhan_configured(cfg):
            st.markdown('<span class="badge-connected">● Dhan Connected</span>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<span class="badge-disconnected">● Dhan Not Set</span>',
                        unsafe_allow_html=True)

        st.markdown("---")
        st.markdown(
            "<div style='text-align:center; color:#484f58; font-size:0.75rem;'>"
            "Mulakatte Traders Journal v3.0<br/>NSE · BSE · F&amp;O · MCX</div>",
            unsafe_allow_html=True,
        )
        return page


# ─── PAGE: DASHBOARD ─────────────────────────────────────────────────
def _compute_streaks(daily_df: pd.DataFrame) -> dict:
    """Compute win/loss streaks from daily P&L."""
    if daily_df.empty or "daily_pnl" not in daily_df.columns:
        return {"current": 0, "best_win": 0, "worst_loss": 0}
    pnl = daily_df["daily_pnl"].values
    current = best_win = worst_loss = streak = 0
    for v in pnl:
        if v > 0:
            streak = streak + 1 if streak > 0 else 1
        elif v < 0:
            streak = streak - 1 if streak < 0 else -1
        else:
            streak = 0
        best_win = max(best_win, streak)
        worst_loss = min(worst_loss, streak)
    current = streak
    return {"current": current, "best_win": best_win, "worst_loss": abs(worst_loss)}


def _render_dashboard_content(trades_df, positions_df, holdings_df, funds,
                              tab_key="combined", from_date=None, to_date=None):
    """Render dashboard KPIs, charts, and stats for a given set of data."""
    kpis = compute_kpis(trades_df, from_date=from_date, to_date=to_date)
    # Compute charges on date-filtered trades only
    if from_date is not None or to_date is not None:
        _cdf = trades_df.copy()
        if "trade_date" in _cdf.columns:
            _td = pd.to_datetime(_cdf["trade_date"], errors="coerce")
            if from_date is not None:
                _from = pd.Timestamp(from_date)
                _cdf = _cdf[_td >= _from]
                _td = _td[_td >= _from]
            if to_date is not None:
                _to = pd.Timestamp(to_date) + pd.Timedelta(days=1)
                _cdf = _cdf[_td < _to]
        charges = compute_trades_charges(_cdf)
    else:
        charges = compute_trades_charges(trades_df)
    daily_df = daily_pnl_series(trades_df, from_date=from_date, to_date=to_date)
    streaks = _compute_streaks(daily_df)

    total_capital = funds.get("equity_available", 0) + funds.get("equity_used", 0)
    if total_capital == 0:
        cfg = load_config()
        total_capital = cfg.get("settings", {}).get("default_capital", 2500000)

    # Unrealized P&L
    unrealized = 0
    if not positions_df.empty:
        if "unrealized_pnl" in positions_df.columns:
            unrealized = positions_df["unrealized_pnl"].sum()
        if unrealized == 0 and all(c in positions_df.columns for c in ["qty", "ltp", "avg_price"]):
            mult = positions_df["multiplier"] if "multiplier" in positions_df.columns else 1
            unrealized = (positions_df["qty"] * (positions_df["ltp"] - positions_df["avg_price"]) * mult).sum()
    if unrealized == 0 and not trades_df.empty and tab_key == "combined":
        if "unrealized_pnl_cached" not in st.session_state:
            st.session_state["unrealized_pnl_cached"] = compute_unrealized_from_trades(trades_df)
        unrealized = st.session_state["unrealized_pnl_cached"]

    total_charges = charges.get("total", 0)
    fifo_pnl = kpis["net_pnl"]

    # ── Use broker-reported authoritative P&L when available ──
    broker_pnl_data = st.session_state.get("broker_pnl", {})
    auth_net = None  # broker-reported net (after charges)
    if tab_key == "combined":
        if broker_pnl_data:
            auth_net = sum(bp.get("total_net_pnl", 0) for bp in broker_pnl_data.values())
    elif tab_key == "dhan" and "Dhan" in broker_pnl_data:
        auth_net = broker_pnl_data["Dhan"].get("total_net_pnl", 0)
    elif tab_key == "zerodha" and "Zerodha" in broker_pnl_data:
        auth_net = broker_pnl_data["Zerodha"].get("total_net_pnl", 0)

    if auth_net is not None and auth_net != 0:
        net_pnl = auth_net       # broker-reported net (already after charges)
        net_after_charges = auth_net
        pnl_source = "Broker"
    else:
        net_pnl = fifo_pnl
        net_after_charges = fifo_pnl - total_charges
        pnl_source = "Computed"

    roi_pct = (net_pnl / total_capital * 100) if total_capital > 0 else 0

    if trades_df.empty:
        st.info("No trade data for this broker.")
        return

    # KPI ROW
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        if pnl_source == "Broker":
            st.metric("Net P&L (Broker)", format_rupee(net_pnl),
                       delta=f"{net_pnl:+,.0f}")
        else:
            st.metric("Realized P&L (FIFO)", format_rupee(fifo_pnl),
                       delta="before charges", delta_color="off")
    with k2:
        if pnl_source == "Broker":
            st.metric("Computed P&L (FIFO)", format_rupee(fifo_pnl),
                       delta="before charges", delta_color="off")
        else:
            st.metric("After Charges", format_rupee(net_after_charges),
                       delta=f"{net_after_charges:+,.0f}")
    with k3:
        st.metric("Charges", format_rupee(total_charges),
                   delta=f"{kpis['total_trades']} trade executions",
                   delta_color="off")
    with k4:
        st.metric("Win Rate", f"{kpis['win_rate']}%",
                   delta=f"{kpis.get('total_positions', 0)} positions")
    with k5:
        st.metric("Profit Factor", f"{kpis['profit_factor']:.2f}",
                   delta=f"R:R {kpis['avg_rr']:.1f}")
    with k6:
        st.metric("ROI", f"{roi_pct:+.2f}%",
                   delta=f"on {format_rupee(total_capital)}")

    # ── Carry-forward position warning ──
    positions_df = st.session_state.get("positions_df", pd.DataFrame())
    cf_positions = detect_carry_forward(trades_df, from_date=from_date, to_date=to_date,
                                        open_positions_df=positions_df)
    if cf_positions:
        cf_lines = []
        for cf in cf_positions:
            sym = cf["symbol"]
            bq = int(cf["buy_qty"])
            sq = int(cf["sell_qty"])
            oq = int(cf["open_qty"])
            side_label = "more buys" if cf["side"] == "BUY" else "more sells"
            cf_lines.append(f"- **{sym}**: Buy qty={bq}, Sell qty={sq} ({oq} {side_label})")
        cf_msg = "\n".join(cf_lines)
        st.warning(
            f"**Carry-forward positions detected** — the following symbols have "
            f"unmatched buy/sell quantities. This means the position was opened "
            f"before your selected start date or is still open. "
            f"**Please select an earlier start date** to capture the full position.\n\n"
            f"{cf_msg}"
        )

    # Streak indicator
    streak_val = streaks["current"]
    streak_emoji = "🔥" if streak_val > 0 else "❄️" if streak_val < 0 else "➖"
    streak_text = f"{abs(streak_val)} {'win' if streak_val > 0 else 'loss'}" if streak_val != 0 else "even"
    st.markdown(
        f'<div style="display:flex;gap:32px;margin:4px 0 20px 0;font-size:0.82rem;color:#6b7a99;">'
        f'<span>{streak_emoji} Current streak: <b style="color:#e2e8f0">{streak_text}</b></span>'
        f'<span>Best win streak: <b style="color:#22c55e">{streaks["best_win"]} days</b></span>'
        f'<span>Worst loss streak: <b style="color:#ef4444">{streaks["worst_loss"]} days</b></span>'
        f'<span>Avg winner: <b style="color:#22c55e">{format_rupee(kpis["avg_winner"])}</b></span>'
        f'<span>Avg loser: <b style="color:#ef4444">{format_rupee(kpis["avg_loser"])}</b></span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Diagnostic: Per-symbol P&L breakdown ──
    symbol_details = kpis.get("symbol_details", [])
    if symbol_details:
        with st.expander("🔍 P&L Calculation Details (click to verify)", expanded=False):
            st.caption(
                "**How to verify:** Compare these per-symbol P&L values with your broker's "
                "contract note or P&L report. FIFO matches earliest buys with earliest sells. "
                "Symbols with Buy Qty ≠ Sell Qty have partial/carry-forward positions — "
                "only the matched (closed) portion is counted."
            )
            diag_df = pd.DataFrame(symbol_details)
            diag_df = diag_df.sort_values("pnl", ascending=False)
            diag_df["matched"] = diag_df.apply(
                lambda r: "✅ Fully Closed" if r["buy_qty"] == r["sell_qty"]
                else f"⚠️ Mismatch ({int(r['buy_qty'])}B / {int(r['sell_qty'])}S)",
                axis=1,
            )
            diag_df.columns = ["Symbol", "FIFO P&L", "Buy Qty", "Sell Qty",
                               "Trade Count", "Status"]
            st.dataframe(
                diag_df.style.format({"FIFO P&L": "₹{:,.2f}"}),
                use_container_width=True, hide_index=True,
            )
            # Summary row
            total_fifo = diag_df["FIFO P&L"].sum()
            mismatched = (diag_df["Status"].str.contains("Mismatch")).sum()
            st.markdown(
                f"**Total FIFO P&L: {format_rupee(total_fifo)}** | "
                f"Positions: {len(diag_df)} | "
                f"Fully closed: {len(diag_df) - mismatched} | "
                f"Qty mismatch: {mismatched}"
            )
            if pnl_source == "Broker":
                diff = net_pnl - total_fifo
                st.markdown(
                    f"**Broker Net P&L: {format_rupee(net_pnl)}** | "
                    f"Difference from FIFO: {format_rupee(diff)} "
                    f"(charges + settlements not in tradebook)"
                )

    # Equity Curve
    if not daily_df.empty:
        st.plotly_chart(create_equity_curve(daily_df), key=f"eq_{tab_key}", width="stretch")

    # Daily P&L + Win/Loss donut
    c2l, c2r = st.columns([3, 2])
    with c2l:
        if not daily_df.empty:
            st.plotly_chart(create_daily_pnl_bar(daily_df), key=f"dpnl_{tab_key}", width="stretch")
    with c2r:
        st.plotly_chart(create_win_loss_chart(kpis), key=f"wl_{tab_key}", width="stretch")

    # Heatmap + Segment breakdown
    c3l, c3r = st.columns([3, 2])
    with c3l:
        if not daily_df.empty:
            st.plotly_chart(create_pnl_heatmap(daily_df), key=f"hm_{tab_key}", width="stretch")
    with c3r:
        seg_df = segment_wise_pnl(trades_df)
        if not seg_df.empty:
            st.plotly_chart(create_segment_pie(seg_df), key=f"seg_{tab_key}", width="stretch")

    # Drawdown + Quick Stats
    c4l, c4r = st.columns([3, 2])
    with c4l:
        if not daily_df.empty:
            st.plotly_chart(create_drawdown_chart(daily_df), key=f"dd_{tab_key}", width="stretch")
    with c4r:
        st.markdown('<div class="section-header">Performance</div>', unsafe_allow_html=True)
        ps1, ps2 = st.columns(2)
        with ps1:
            st.metric("Best Trade", format_rupee(kpis["largest_win"]))
            st.metric("Expectancy", format_rupee(kpis["expectancy"]))
        with ps2:
            st.metric("Worst Trade", format_rupee(kpis["largest_loss"]))
            st.metric("Max Drawdown", format_rupee(kpis["max_drawdown"]))

    # Charges (collapsible)
    with st.expander("💰 Brokerage, Taxes & Charges (Estimated)", expanded=False):
        if charges["turnover"] > 0:
            ch1, ch2, ch3, ch4, ch5, ch6, ch7 = st.columns(7)
            with ch1:
                st.metric("Total Charges", format_rupee(total_charges))
            with ch2:
                st.metric("Brokerage", format_rupee(charges["brokerage"]))
            with ch3:
                st.metric("STT/CTT", format_rupee(charges["stt"]))
            with ch4:
                st.metric("Exchange Txn", format_rupee(charges["exchange_txn"]))
            with ch5:
                st.metric("GST (18%)", format_rupee(charges["gst"]))
            with ch6:
                st.metric("SEBI Fees", format_rupee(charges["sebi"]))
            with ch7:
                st.metric("Stamp Duty", format_rupee(charges["stamp_duty"]))

            seg_data = charges.get("segment_breakdown", {})
            if seg_data:
                rows = []
                for seg_name, sc in seg_data.items():
                    rows.append({
                        "Segment": seg_name,
                        "Turnover": sc.get("turnover", 0),
                        "Orders": sc.get("orders", 0),
                        "Brokerage": sc.get("brokerage", 0),
                        "STT/CTT": sc.get("stt", 0),
                        "Exchange Txn": sc.get("exchange_txn", 0),
                        "GST": sc.get("gst", 0),
                        "SEBI": sc.get("sebi", 0),
                        "Stamp Duty": sc.get("stamp_duty", 0),
                        "Total": sc.get("total", 0),
                    })
                st.dataframe(
                    pd.DataFrame(rows), hide_index=True, width="stretch",
                    column_config={
                        "Turnover": st.column_config.NumberColumn(format="₹%.2f"),
                        "Brokerage": st.column_config.NumberColumn(format="₹%.2f"),
                        "STT/CTT": st.column_config.NumberColumn(format="₹%.2f"),
                        "Exchange Txn": st.column_config.NumberColumn(format="₹%.2f"),
                        "GST": st.column_config.NumberColumn(format="₹%.2f"),
                        "SEBI": st.column_config.NumberColumn(format="₹%.2f"),
                        "Stamp Duty": st.column_config.NumberColumn(format="₹%.2f"),
                        "Total": st.column_config.NumberColumn(format="₹%.2f"),
                    },
                )

            if kpis["net_pnl"] != 0:
                charges_pct = abs(total_charges / kpis["net_pnl"] * 100)
                st.caption(
                    f"Turnover: **{format_rupee(charges['turnover'])}** · "
                    f"Orders: **{charges['num_orders']}** · "
                    f"Charges as % of P&L: **{charges_pct:.1f}%**"
                )
        else:
            st.info("No trade data available for charges computation.")


def _split_by_broker(df):
    """Split a DataFrame into (dhan_df, zerodha_df) by broker column."""
    if df.empty or "broker" not in df.columns:
        return pd.DataFrame(), pd.DataFrame()
    return (
        df[df["broker"] == "Dhan"].copy(),
        df[df["broker"] == "Zerodha"].copy(),
    )


def page_dashboard(trades_df, positions_df, holdings_df, funds):
    st.markdown(
        '<div style="margin-bottom:4px">'
        '<span style="font-size:1.8rem;font-weight:800;color:#f0f4fc;">Dashboard</span>'
        '<span style="font-size:0.85rem;color:#475569;margin-left:12px;">'
        f'{date.today().strftime("%A, %d %b %Y")}</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    # Date range filter — default to the fetched date range from Trades page
    fetch_from = st.session_state.get("_fetch_from", date.today().replace(day=1))
    fetch_to = st.session_state.get("_fetch_to", date.today())
    dc1, dc2 = st.columns(2)
    with dc1:
        dash_from = st.date_input("From Date", value=fetch_from, key="dash_from")
    with dc2:
        dash_to = st.date_input("To Date", value=fetch_to, key="dash_to")

    # Split data by broker
    dhan_trades, zerodha_trades = _split_by_broker(trades_df)
    dhan_pos, zerodha_pos = _split_by_broker(positions_df)
    dhan_hold, zerodha_hold = _split_by_broker(holdings_df)

    # Count trades in selected range for tab labels
    def _count_in_range(tdf):
        if tdf.empty or "trade_date" not in tdf.columns:
            return 0
        td = pd.to_datetime(tdf["trade_date"], errors="coerce")
        return int(((td.dt.date >= dash_from) & (td.dt.date <= dash_to)).sum())

    n_all = _count_in_range(trades_df)
    n_dhan = _count_in_range(dhan_trades)
    n_zerodha = _count_in_range(zerodha_trades)

    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        f"📊 Combined ({n_all} trades)",
        f"🟢 Dhan ({n_dhan} trades)",
        f"🔵 Zerodha ({n_zerodha} trades)",
    ])

    with tab_combined:
        _render_dashboard_content(trades_df, positions_df, holdings_df, funds,
                                  "combined", from_date=dash_from, to_date=dash_to)
    with tab_dhan:
        _render_dashboard_content(dhan_trades, dhan_pos, dhan_hold, funds,
                                  "dhan", from_date=dash_from, to_date=dash_to)
    with tab_zerodha:
        _render_dashboard_content(zerodha_trades, zerodha_pos, zerodha_hold, funds,
                                  "zerodha", from_date=dash_from, to_date=dash_to)

        # ════════════════════════════════════════════════════════════════
        # ZERODHA CONSOLE P&L (collapsible, inside Zerodha tab only)
        # ════════════════════════════════════════════════════════════════
        with st.expander("📊 Zerodha Console P&L (Authoritative)", expanded=False):
            st.caption("Fetch the authoritative realized P&L from Zerodha Console, "
                       "including option expiry settlements and exact charges.")

            cfg_pnl = load_config()
            console_pnl_ready = bool(
                cfg_pnl["zerodha"].get("user_id")
                and cfg_pnl["zerodha"].get("password")
                and cfg_pnl["zerodha"].get("totp_secret")
            )

            pnl_col1, pnl_col2, pnl_col3 = st.columns([2, 2, 1])
            with pnl_col1:
                pnl_from = st.date_input("From", value=pd.Timestamp.now().date().replace(day=1),
                                          key="console_pnl_from")
            with pnl_col2:
                pnl_to = st.date_input("To", value=pd.Timestamp.now().date() - pd.Timedelta(days=1),
                                        key="console_pnl_to")
            with pnl_col3:
                st.markdown("<br/>", unsafe_allow_html=True)
                sync_pnl_btn = st.button("Fetch Console P&L",
                                          disabled=not console_pnl_ready,
                                          type="primary",
                                          help="Fetches P&L from Zerodha Console API"
                                          if console_pnl_ready else
                                          "Set up Zerodha credentials in Settings first")

            if sync_pnl_btn and console_pnl_ready:
                import json as _json
                import os
                import subprocess
                import sys
                progress_pnl = st.empty()
                status_pnl = st.empty()
                progress_pnl.info("Fetching P&L from Zerodha Console (may take 15-30s)...")

                creds_json = _json.dumps({
                    "user_id": cfg_pnl["zerodha"]["user_id"],
                    "password": cfg_pnl["zerodha"]["password"],
                    "totp_secret": cfg_pnl["zerodha"]["totp_secret"],
                })
                fd_str = pnl_from.strftime("%Y-%m-%d")
                td_str = pnl_to.strftime("%Y-%m-%d")

                try:
                    proc = subprocess.run(
                        [sys.executable, "-m", "brokers._pnl_fetch_worker",
                         fd_str, td_str, creds_json],
                        capture_output=True, text=True, timeout=180,
                        cwd=os.path.dirname(os.path.abspath(__file__)),
                    )
                    progress_pnl.empty()

                    if proc.returncode != 0 and not proc.stdout.strip():
                        status_pnl.error(f"P&L fetch failed:\n\n{proc.stderr[:1000]}")
                    else:
                        pnl_result = _json.loads(proc.stdout)
                        if "error" in pnl_result:
                            status_pnl.error(f"P&L fetch failed: {pnl_result['error']}")
                        else:
                            st.session_state["console_pnl_result"] = pnl_result
                            st.session_state["console_pnl_range"] = f"{fd_str} to {td_str}"
                            status_pnl.success(
                                f"Fetched Console P&L for {fd_str} to {td_str}")
                except subprocess.TimeoutExpired:
                    progress_pnl.empty()
                    status_pnl.error("P&L fetch timed out (>3 minutes).")
                except Exception as e:
                    progress_pnl.empty()
                    status_pnl.error(f"P&L fetch failed: {type(e).__name__}: {e}")

            if "console_pnl_result" in st.session_state:
                cpnl = st.session_state["console_pnl_result"]
                cpnl_range = st.session_state.get("console_pnl_range", "")
                console_realized = cpnl.get("total_pnl", 0)
                console_charges = cpnl.get("charges", [])
                console_total_charges = sum(c.get("amount", 0) for c in console_charges)
                console_net = console_realized - console_total_charges

                st.markdown(f"**Period:** {cpnl_range}")
                cp1, cp2, cp3, cp4 = st.columns(4)
                with cp1:
                    st.metric("Console Realized P&L",
                               format_rupee(console_realized),
                               delta=f"{console_realized:+,.0f}")
                with cp2:
                    st.metric("Console Charges",
                               format_rupee(console_total_charges))
                with cp3:
                    st.metric("Console Net P&L",
                               format_rupee(console_net),
                               delta=f"{console_net:+,.0f}")
                with cp4:
                    _zerodha_kpis = compute_kpis(
                        zerodha_trades, from_date=dash_from, to_date=dash_to)
                    computed_pnl = _zerodha_kpis["net_pnl"]
                    diff = console_realized - computed_pnl
                    st.metric("vs Computed P&L",
                               format_rupee(diff),
                               delta=f"{diff:+,.0f} gap",
                               delta_color="inverse" if diff > 0 else "normal")

                seg_pnl = cpnl.get("segment_pnl", {})
                if seg_pnl:
                    seg_rows = []
                    for seg_name, seg_data_v in seg_pnl.items():
                        if isinstance(seg_data_v, dict):
                            seg_rows.append({
                                "Segment": seg_name,
                                "Realized": seg_data_v.get("realized", 0),
                                "Unrealized": seg_data_v.get("unrealized", 0),
                            })
                    if seg_rows:
                        st.dataframe(pd.DataFrame(seg_rows), hide_index=True,
                                     width="stretch")

                if console_charges:
                    ch_rows = []
                    for ch in console_charges:
                        head = ch.get("head", "").replace(" - Z", "")
                        ch_rows.append({
                            "Segment": ch.get("segment", ""),
                            "Charge Head": head,
                            "Amount": ch.get("amount", 0),
                        })
                    st.dataframe(pd.DataFrame(ch_rows), hide_index=True,
                                 width="stretch",
                                 column_config={
                                     "Amount": st.column_config.NumberColumn(format="₹%.2f"),
                                 })

    # ════════════════════════════════════════════════════════════════════
    # DEBUG (collapsed at very bottom)
    # ════════════════════════════════════════════════════════════════════
    with st.expander("🔧 Debug Info", expanded=False):
        st.caption("Diagnostic details for troubleshooting")
        pos_count = len(positions_df) if not positions_df.empty else 0
        open_count = 0
        if not trades_df.empty and "trade_status" in trades_df.columns:
            open_count = (trades_df["trade_status"] == "open").sum()
        _unrealized = 0.0
        if not positions_df.empty and "unrealized_pnl" in positions_df.columns:
            _unrealized = positions_df["unrealized_pnl"].sum()
        st.write(f"Positions from API: {pos_count} · Open trades: {open_count} · "
                 f"Unrealized P&L: {_unrealized:.2f}")
        if st.button("🔄 Refresh Unrealized P&L"):
            st.session_state.pop("unrealized_pnl_cached", None)
            st.session_state.pop("positions_df", None)
            st.rerun()


# ─── PAGE: TRADES ────────────────────────────────────────────────────
def page_trades(trades_df, clients):
    st.markdown("# 📋 Trade Log")

    # ── CSV import (saves to local DB) ──
    with st.expander("📥 Import Trades from CSV (optional)", expanded=False):
        st.markdown("""
        **Prefer automated fetch?** Use the **📅 Fetch Trades** button below instead.

        CSV import is a fallback option:
        1. Open **[Zerodha Console → Tradebook](https://console.zerodha.com/reports/tradebook)**
        2. Select date range → **Download** CSV
        3. Upload below — trades are saved to the local database
        """)
        uploaded = st.file_uploader(
            "Upload Tradebook CSV", type=["csv"],
            help="Supports Zerodha Console tradebook CSV export",
            key="csv_upload",
        )
        if uploaded is not None:
            file_id = f"{uploaded.name}_{uploaded.size}"
            if st.session_state.get("_last_csv_import") != file_id:
                try:
                    raw_bytes = uploaded.read()
                    parsed = parse_zerodha_csv(raw_bytes, uploaded.name)
                    if not parsed.empty:
                        parsed = ensure_pnl_column(parsed)
                        # Save to local DB (duplicates auto-skipped)
                        new_count = save_trades(parsed)
                        st.session_state["_last_csv_import"] = file_id
                        st.success(
                            f"Imported **{len(parsed)}** trades from "
                            f"**{parsed['trade_date'].min().strftime('%d-%b-%Y')}** to "
                            f"**{parsed['trade_date'].max().strftime('%d-%b-%Y')}** "
                            f"({new_count} new, rest already in DB).")
                        st.rerun()
                    else:
                        st.warning("CSV file was empty or had no valid trades.")
                except Exception as e:
                    st.error(f"Failed to parse CSV: {e}")
            else:
                st.info("This file has already been imported.")

    # ── Ensure local DB exists ──
    init_db()

    # ── Date range filter ──
    col1, col2 = st.columns(2)
    with col1:
        default_from = date.today() - timedelta(days=30)
        from_date = st.date_input("From Date", value=default_from,
                                  key="trades_from")
    with col2:
        to_date = st.date_input("To Date", value=date.today(),
                                key="trades_to")

    # ── DB status ──
    db_trades = load_trades(from_date, to_date)
    db_count = len(db_trades)
    db_range = get_date_range()

    cfg = load_config()
    console_ready = bool(
        cfg["zerodha"].get("user_id")
        and cfg["zerodha"].get("password")
        and cfg["zerodha"].get("totp_secret")
    )
    dhan_ready = is_dhan_configured(cfg)
    any_hist_ready = console_ready or dhan_ready

    hist_sources = []
    if console_ready:
        hist_sources.append("Zerodha")
    if dhan_ready:
        hist_sources.append("Dhan")

    # ── Show DB info + buttons ──
    if db_count > 0:
        brokers_in_db = db_trades["broker"].unique().tolist() if "broker" in db_trades.columns else []
        st.info(
            f"**Local DB**: {db_count} trades for selected range "
            f"({', '.join(brokers_in_db)}). "
            f"Full DB range: {db_range[0].strftime('%d-%b-%Y')} to "
            f"{db_range[1].strftime('%d-%b-%Y')}" if db_range else ""
        )

    btn_col1, btn_col2 = st.columns([3, 2])
    with btn_col1:
        fetch_btn = st.button(
            f"📅 Fetch New Trades ({' + '.join(hist_sources) if hist_sources else 'No broker'})",
            type="primary",
            use_container_width=True,
            disabled=not any_hist_ready,
            help="Fetches only NEW trades not already in the local database"
            if any_hist_ready else
            "Set up broker credentials in Settings first")
    with btn_col2:
        recreate_btn = st.button(
            "🔄 Refresh & Recreate Database",
            type="secondary",
            use_container_width=True,
            disabled=not any_hist_ready,
            help="Drops ALL local trade data and re-fetches everything from "
                 "broker APIs for the selected date range")

    # ── DB diagnostics ──
    with st.expander("Database Info", expanded=False):
        summary = get_db_summary()
        if summary["total_trades"] == 0:
            st.caption("Database is empty. Fetch trades to populate it.")
        else:
            st.caption(f"**Total trades in DB:** {summary['total_trades']}")
            for b in summary["brokers"]:
                st.caption(
                    f"- **{b['broker']}**: {b['count']} trades "
                    f"({b['from'][:10]} to {b['to'][:10]})")
            if summary["recent_fetches"]:
                st.caption("**Recent fetches:**")
                for f in summary["recent_fetches"][:5]:
                    st.caption(
                        f"- {f['broker']}: {f['from']} to {f['to']} "
                        f"({f['count']} trades) at {f['at']}")

    # ── Handle Recreate button ──
    if recreate_btn and any_hist_ready:
        recreate_db()
        # Clear ALL cached data so every page uses only the fresh fetch
        for key in [
            "trades_df", "broker_pnl", "unrealized_pnl_cached",
            "positions_df", "holdings_df", "funds",
            "_fetch_from", "_fetch_to",
            "_behavioral_cache", "_risk_cache", "_tax_cache",
            "console_pnl_result", "console_pnl_range",
            "_last_csv_import",
        ]:
            st.session_state.pop(key, None)
        st.success("Database recreated. Fetching fresh data...")
        # Fall through to fetch logic below
        fetch_btn = True  # trigger a full fetch after recreate

    # ── Fetch trades from APIs ──
    if fetch_btn and any_hist_ready:
        # Separate containers per broker so status is never overwritten
        fetch_header = st.empty()
        dhan_status = st.empty()
        zerodha_status = st.empty()
        status_area = st.empty()
        all_frames = []

        fd_str = from_date.strftime("%Y-%m-%d")
        td_str = to_date.strftime("%Y-%m-%d")

        fetch_header.info(
            f"Fetching trades from **{from_date.strftime('%d-%b-%Y')}** to "
            f"**{to_date.strftime('%d-%b-%Y')}**..."
        )

        # ── Dhan historical trades ──
        broker_pnl = {}  # {broker: {net_pnl, segment_pnl, ...}}

        if dhan_ready:
            dhan_status.info("🟢 **Dhan**: Fetching trades...")
            try:
                from brokers.dhan import DhanClient
                dcreds = get_dhan_creds(cfg)
                dclient = DhanClient(dcreds["client_id"], dcreds["access_token"])
                dhan_hist = dclient.get_trade_history(
                    from_date, to_date,
                    progress_callback=lambda msg: dhan_status.info(f"🟢 **Dhan**: {msg}"),
                )
                if not dhan_hist.empty:
                    all_frames.append(("Dhan", dhan_hist))
                # Also fetch authoritative P&L from Dhan ledger
                dhan_status.info("🟢 **Dhan**: Fetching ledger P&L...")
                dhan_ledger = dclient.get_ledger_pnl(
                    from_date, to_date,
                    progress_callback=lambda msg: dhan_status.info(f"🟢 **Dhan**: {msg}"),
                )
                broker_pnl["Dhan"] = dhan_ledger
                n_trades = len(dhan_hist) if not dhan_hist.empty else 0
                dhan_net = dhan_ledger.get('total_net_pnl', 0)
                if n_trades > 0:
                    dhan_status.success(
                        f"🟢 **Dhan**: {n_trades} trades | "
                        f"Ledger Net P&L: {format_rupee(dhan_net)}")
                else:
                    dhan_status.warning("🟢 **Dhan**: No trades found for this date range")
            except Exception as e:
                dhan_status.error(f"🟢 **Dhan**: Fetch failed — {e}")

        # ── Zerodha trades ──
        # Console tradebook doesn't have today's data (takes T+1 to update).
        # Strategy: use Kite OMS for today, Console for historical dates.
        if console_ready:
            import json as _json
            import subprocess
            import sys
            from datetime import date as _date

            today = _date.today()
            includes_today = to_date >= today
            hist_to = min(to_date, today - timedelta(days=1))  # Console: up to yesterday
            need_hist = from_date <= hist_to  # Do we need Console at all?

            creds_json = _json.dumps({
                "user_id": cfg["zerodha"]["user_id"],
                "password": cfg["zerodha"]["password"],
                "totp_secret": cfg["zerodha"]["totp_secret"],
            })
            zerodha_trade_count = 0

            # ── Today's trades via Kite OMS (enctoken) ──
            if includes_today:
                zerodha_status.info("🔵 **Zerodha**: Fetching today's trades via Kite OMS...")
                try:
                    from brokers.zerodha_console import ZerodhaConsole
                    console = ZerodhaConsole(
                        user_id=cfg["zerodha"]["user_id"],
                        password=cfg["zerodha"]["password"],
                        totp_secret=cfg["zerodha"]["totp_secret"],
                    )
                    console.login()
                    today_df = console.fetch_today_trades()
                    if not today_df.empty:
                        all_frames.append(("Zerodha", today_df))
                        zerodha_trade_count += len(today_df)
                        zerodha_status.info(
                            f"🔵 **Zerodha**: {len(today_df)} trades from Kite OMS (today)")
                    else:
                        zerodha_status.info(
                            "🔵 **Zerodha**: No trades today (Kite OMS)")
                except Exception as e:
                    zerodha_status.warning(
                        f"🔵 **Zerodha**: Kite OMS fetch failed — {e}")

            # ── Historical trades via Console tradebook (T-1 and older) ──
            if need_hist:
                hist_fd = from_date.strftime("%Y-%m-%d")
                hist_td = hist_to.strftime("%Y-%m-%d")
                zerodha_status.info(
                    f"🔵 **Zerodha**: Fetching Console trades "
                    f"({hist_fd} to {hist_td}, may take 1-2 min)...")
                try:
                    proc = subprocess.run(
                        [sys.executable, "-m", "brokers._hist_fetch_worker",
                         hist_fd, hist_td, creds_json],
                        capture_output=True, text=True, timeout=600,
                        cwd=os.path.dirname(os.path.abspath(__file__)),
                    )

                    if proc.returncode != 0 and not proc.stdout.strip():
                        zerodha_status.error(
                            f"🔵 **Zerodha**: Console fetch failed\n\n{proc.stderr[:500]}")
                    else:
                        try:
                            result = _json.loads(proc.stdout)
                        except (ValueError, _json.JSONDecodeError):
                            zerodha_status.error(
                                f"🔵 **Zerodha**: Unexpected response\n\n"
                                f"stdout: {proc.stdout[:300]}\n\nstderr: {proc.stderr[:300]}")
                            result = None

                        if result is not None:
                            if "error" in result:
                                err = result["error"]
                                tb = result.get("traceback", "")
                                if "playwright" in err.lower() and "install" in err.lower():
                                    zerodha_status.error(
                                        "🔵 **Zerodha**: Playwright not installed.\n\n"
                                        "Run: `pip install playwright && python -m playwright install chromium`")
                                else:
                                    zerodha_status.error(f"🔵 **Zerodha**: {err}")
                                    if tb:
                                        with st.expander("Zerodha Traceback"):
                                            st.code(tb)
                            elif result.get("count", 0) > 0:
                                zht = pd.DataFrame(result["trades"])
                                zht["trade_date"] = pd.to_datetime(zht["trade_date"], errors="coerce")
                                all_frames.append(("Zerodha", zht))
                                zerodha_trade_count += result["count"]
                                zerodha_status.info(
                                    f"🔵 **Zerodha**: {result['count']} Console trades + "
                                    f"fetching P&L...")
                            else:
                                zerodha_status.info(
                                    f"🔵 **Zerodha**: 0 Console trades for {hist_fd} to {hist_td}")
                except subprocess.TimeoutExpired:
                    zerodha_status.error(
                        "🔵 **Zerodha**: Timed out (>10 min). Try a shorter date range.")
                except Exception as e:
                    zerodha_status.error(f"🔵 **Zerodha**: {e}")

            if zerodha_trade_count == 0 and not includes_today:
                zerodha_status.warning(
                    "🔵 **Zerodha**: No trades found for this date range")

            # Fetch Zerodha Console P&L (authoritative)
            try:
                zerodha_status.info("🔵 **Zerodha**: Fetching Console P&L report...")
                pnl_proc = subprocess.run(
                    [sys.executable, "-m", "brokers._pnl_fetch_worker",
                     fd_str, td_str, creds_json],
                    capture_output=True, text=True, timeout=180,
                    cwd=os.path.dirname(os.path.abspath(__file__)),
                )
                if pnl_proc.stdout.strip():
                    pnl_result = _json.loads(pnl_proc.stdout)
                    if "error" not in pnl_result:
                        z_realized = pnl_result.get("total_pnl", 0)
                        z_charges = sum(c.get("amount", 0)
                                        for c in pnl_result.get("charges", []))
                        z_net = z_realized - z_charges
                        broker_pnl["Zerodha"] = {
                            "total_net_pnl": round(z_net, 2),
                            "realized_pnl": round(z_realized, 2),
                            "charges": round(z_charges, 2),
                            "segment_pnl": pnl_result.get("segment_pnl", {}),
                            "charge_details": pnl_result.get("charges", []),
                        }
                        z_count = len([f for n, f in all_frames if n == "Zerodha"])
                        z_count = z_count and len(all_frames[-1][1]) if all_frames and all_frames[-1][0] == "Zerodha" else 0
                        zerodha_status.success(
                            f"🔵 **Zerodha**: Console Net P&L: {format_rupee(z_net)}")
            except Exception:
                pass  # Console P&L is optional

        fetch_header.empty()

        # ── Save fetched trades to local DB ──
        if all_frames:
            combined = pd.concat([f for _, f in all_frames], ignore_index=True)
            # Merge partial fills (same order_id) into single trade records
            pre_merge = len(combined)
            combined = merge_partial_fills(combined)
            post_merge = len(combined)
            combined = ensure_pnl_column(combined, force=True)

            # Persist to local database
            new_count = save_trades(combined)
            for broker_name, broker_df in all_frames:
                log_fetch(broker_name, from_date, to_date, len(broker_df))

            # Cache broker-reported P&L to DB
            for b_name, b_pnl in broker_pnl.items():
                save_broker_pnl(b_name, from_date, to_date, b_pnl)

            # Update session state from DB (reload so it includes old + new)
            st.session_state["trades_df"] = load_trades(from_date, to_date)
            st.session_state["_fetch_from"] = from_date
            st.session_state["_fetch_to"] = to_date
            st.session_state["broker_pnl"] = broker_pnl
            st.session_state.pop("unrealized_pnl_cached", None)

            sources = ", ".join(f"{n} ({len(f)})" for n, f in all_frames)
            merge_note = f" (merged {pre_merge}\u2192{post_merge} partial fills)" if pre_merge != post_merge else ""
            # Show broker-authoritative P&L in summary
            auth_total = sum(bp.get("total_net_pnl", 0) for bp in broker_pnl.values())
            auth_parts = " + ".join(
                f"{b}: {format_rupee(bp.get('total_net_pnl', 0))}"
                for b, bp in broker_pnl.items() if bp.get("total_net_pnl", 0) != 0
            )
            db_total = get_trade_count()
            status_msg = (
                f"Fetched **{len(combined)}** trades{merge_note} ({sources}). "
                f"**{new_count} new** saved to DB (total in DB: {db_total})."
            )
            if auth_parts:
                status_msg += (
                    f"\n\n**Broker-Reported Net P&L: "
                    f"{format_rupee(auth_total)}** ({auth_parts})")
            status_area.success(status_msg)
            st.rerun()
        else:
            status_area.info("No trades found for the selected date range.")

    # ── Read trades from local DB ──
    all_trades = load_trades(from_date, to_date)

    # Also load cached broker P&L from DB if not in session
    if "broker_pnl" not in st.session_state or not st.session_state["broker_pnl"]:
        cached_pnl = load_broker_pnl(from_date, to_date)
        if cached_pnl:
            st.session_state["broker_pnl"] = cached_pnl

    # Always sync session state with the current date range — prevents
    # stale data from a previous date range leaking into other pages.
    if not all_trades.empty:
        all_trades = ensure_pnl_column(all_trades)
    st.session_state["trades_df"] = all_trades
    st.session_state["_fetch_from"] = from_date
    st.session_state["_fetch_to"] = to_date

    if all_trades.empty:
        # Fallback: demo mode trades
        if trades_df is not None and not trades_df.empty and st.session_state.get("_mode") == "demo":
            all_trades = trades_df.copy()

    if all_trades.empty:
        st.info(
            "No trades in local database for this date range. "
            "Click **Fetch New Trades** to pull data from your brokers."
        )
        return

    # Ensure date column is datetime
    if "trade_date" in all_trades.columns:
        all_trades["trade_date"] = pd.to_datetime(all_trades["trade_date"], errors="coerce")

    # Filter for display (date range)
    all_filtered = all_trades.copy()
    if "trade_date" in all_filtered.columns:
        all_filtered = all_filtered[
            (all_filtered["trade_date"].dt.date >= from_date)
            & (all_filtered["trade_date"].dt.date <= to_date)
        ]

    if all_filtered.empty:
        st.warning(
            f"No trades found for **{from_date.strftime('%d-%b-%Y')}** to "
            f"**{to_date.strftime('%d-%b-%Y')}**. "
            f"Try adjusting the date range or click **📅 Fetch Trades**."
        )
        return

    all_filtered = ensure_pnl_column(all_filtered)

    # Split by broker for tabs
    dhan_df = all_filtered[all_filtered["broker"] == "Dhan"] if "broker" in all_filtered.columns else pd.DataFrame()
    zerodha_df = all_filtered[all_filtered["broker"] == "Zerodha"] if "broker" in all_filtered.columns else pd.DataFrame()
    dhan_all = all_trades[all_trades["broker"] == "Dhan"] if "broker" in all_trades.columns else pd.DataFrame()
    zerodha_all = all_trades[all_trades["broker"] == "Zerodha"] if "broker" in all_trades.columns else pd.DataFrame()

    # ── Helper to render a trade tab ──
    def _render_trade_tab(tab_df, tab_key, all_trades_for_kpi=None):
        """Render sub-filters, summary metrics, and trade table for a tab."""
        if tab_df.empty:
            st.info("No trades for this broker in the selected date range.")
            return
        if all_trades_for_kpi is None:
            all_trades_for_kpi = tab_df

        # Sub-filters
        col_f1, col_f2, col_f3 = st.columns(3)
        kpi_trades = all_trades_for_kpi
        with col_f1:
            if "segment" in tab_df.columns:
                segments = ["All", *sorted(tab_df["segment"].dropna().unique().tolist())]
                seg = st.selectbox("Segment", segments, key=f"seg_{tab_key}")
                if seg != "All":
                    tab_df = tab_df[tab_df["segment"] == seg]
                    kpi_trades = kpi_trades[kpi_trades["segment"] == seg] if "segment" in kpi_trades.columns else kpi_trades
        with col_f2:
            if "symbol" in tab_df.columns:
                syms = ["All", *sorted(tab_df["symbol"].dropna().unique().tolist())]
                sym = st.selectbox("Symbol", syms, key=f"sym_{tab_key}")
                if sym != "All":
                    tab_df = tab_df[tab_df["symbol"] == sym]
                    kpi_trades = kpi_trades[kpi_trades["symbol"] == sym] if "symbol" in kpi_trades.columns else kpi_trades
        with col_f3:
            if "side" in tab_df.columns:
                sides = ["All", *sorted(tab_df["side"].dropna().unique().tolist())]
                side = st.selectbox("Side", sides, key=f"side_{tab_key}")
                if side != "All":
                    tab_df = tab_df[tab_df["side"] == side]
                    kpi_trades = kpi_trades[kpi_trades["side"] == side] if "side" in kpi_trades.columns else kpi_trades

        # Summary metrics
        st.markdown("---")
        kpis = compute_kpis(kpi_trades, from_date=from_date, to_date=to_date)
        open_count = 0
        if "trade_status" in tab_df.columns:
            open_count = (tab_df["trade_status"] == "open").sum()

        m1, m2, m3, m4, m5, m6 = st.columns(6)
        with m1:
            st.metric("Trade Executions", kpis["total_trades"])
        with m2:
            st.metric("Open Trades", open_count)
        with m3:
            st.metric("Net P&L (Realized)", format_rupee(kpis["net_pnl"]),
                       delta=f"{kpis['net_pnl']:+,.0f}")
        with m4:
            st.metric("Win Rate", f"{kpis['win_rate']}%")
        with m5:
            st.metric("Avg Winner", format_rupee(kpis["avg_winner"]))
        with m6:
            st.metric("Avg Loser", format_rupee(kpis["avg_loser"]))

        # Trade table
        st.markdown(f"### Trade Details ({len(tab_df)} rows)")
        display_cols = [c for c in ["trade_id", "trade_date", "broker", "exchange",
                                     "symbol", "segment", "instrument_type", "side",
                                     "qty", "price", "margin_type", "trade_status",
                                     "pnl", "net_pnl", "charges"]
                        if c in tab_df.columns]
        if display_cols:
            st.dataframe(
                tab_df[display_cols].sort_values("trade_date", ascending=False),
                width="stretch",
                height=500,
                column_config={
                    "pnl": st.column_config.NumberColumn("P&L", format="₹%.2f"),
                    "net_pnl": st.column_config.NumberColumn("Net P&L", format="₹%.2f"),
                    "charges": st.column_config.NumberColumn("Charges", format="₹%.2f"),
                    "price": st.column_config.NumberColumn("Price", format="₹%.2f"),
                    "trade_date": st.column_config.DatetimeColumn("Date", format="DD-MMM-YYYY HH:mm"),
                },
            )
        else:
            st.dataframe(tab_df, width="stretch", height=500)

    # ── Broker Tabs ──
    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        f"📊 Combined ({len(all_filtered)})",
        f"🟢 Dhan ({len(dhan_df)})",
        f"🔵 Zerodha ({len(zerodha_df)})",
    ])

    with tab_combined:
        _render_trade_tab(all_filtered, "combined", all_trades)
    with tab_dhan:
        _render_trade_tab(dhan_df, "dhan", dhan_all)
    with tab_zerodha:
        _render_trade_tab(zerodha_df, "zerodha", zerodha_all)


# ─── PAGE: OPEN POSITIONS ───────────────────────────────────────────
def _enrich_positions_with_trade_times(positions_df: pd.DataFrame) -> pd.DataFrame:
    """Add first/last trade timestamps to positions by looking up session trades."""
    if positions_df.empty:
        return positions_df
    trades = st.session_state.get("trades_df", pd.DataFrame())
    if trades.empty or "symbol" not in trades.columns:
        positions_df["entry_time"] = pd.NaT
        positions_df["last_trade_time"] = pd.NaT
        return positions_df

    trades["trade_date"] = pd.to_datetime(trades["trade_date"], errors="coerce")
    entry_times = trades.groupby("symbol")["trade_date"].min().rename("entry_time")
    last_times = trades.groupby("symbol")["trade_date"].max().rename("last_trade_time")
    positions_df = positions_df.merge(entry_times, on="symbol", how="left")
    positions_df = positions_df.merge(last_times, on="symbol", how="left")
    return positions_df


def _render_positions_content(positions_df, tab_key="combined"):
    """Render positions metrics, table, and chart for a tab."""
    if positions_df.empty:
        st.success("✅ No open positions — all positions are squared off.")
        return

    positions_df = _enrich_positions_with_trade_times(positions_df)

    total_unrealized = positions_df["unrealized_pnl"].sum() if "unrealized_pnl" in positions_df.columns else 0
    total_realized = positions_df["realized_pnl"].sum() if "realized_pnl" in positions_df.columns else 0
    cf_count = positions_df["is_carry_forward"].sum() if "is_carry_forward" in positions_df.columns else 0

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Open Positions", len(positions_df))
    with c2:
        st.metric("Unrealized P&L", format_rupee(total_unrealized),
                   delta=f"{total_unrealized:+,.0f}")
    with c3:
        st.metric("Realized P&L", format_rupee(total_realized))
    with c4:
        st.metric("Carry Forward", int(cf_count))

    st.markdown("---")

    display_cols = [c for c in ["symbol", "exchange", "instrument_type", "product",
                                 "qty", "avg_price", "ltp", "pnl", "unrealized_pnl",
                                 "day_change_pct", "entry_time", "last_trade_time",
                                 "overnight_qty", "is_carry_forward", "broker"]
                    if c in positions_df.columns]
    st.dataframe(
        positions_df[display_cols],
        width="stretch", height=400,
        column_config={
            "pnl": st.column_config.NumberColumn("Total P&L", format="₹%.2f"),
            "unrealized_pnl": st.column_config.NumberColumn("Unrealized", format="₹%.2f"),
            "avg_price": st.column_config.NumberColumn("Avg Price", format="₹%.2f"),
            "ltp": st.column_config.NumberColumn("LTP", format="₹%.2f"),
            "day_change_pct": st.column_config.NumberColumn("Day %", format="%.2f%%"),
            "entry_time": st.column_config.DatetimeColumn("Entry Time", format="DD/MM/YY HH:mm"),
            "last_trade_time": st.column_config.DatetimeColumn("Last Trade", format="DD/MM/YY HH:mm"),
            "is_carry_forward": st.column_config.CheckboxColumn("CF?"),
        },
    )

    if len(positions_df) > 0 and "unrealized_pnl" in positions_df.columns:
        colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                  for v in positions_df["unrealized_pnl"]]
        fig = go.Figure(go.Bar(
            x=positions_df["symbol"], y=positions_df["unrealized_pnl"],
            marker_color=colors,
            text=[format_rupee(v) for v in positions_df["unrealized_pnl"]],
            textposition="outside",
        ))
        fig.update_layout(
            title="Position-Wise Unrealized P&L", height=350,
            yaxis_title="Unrealized P&L (Rs.)",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key=f"pos_chart_{tab_key}", width="stretch")


def page_positions(positions_df, clients):
    st.markdown("# 📌 Open Positions")

    col1, col2 = st.columns([1, 5])
    with col1:
        if st.button("🔄 Refresh", type="primary"):
            with st.spinner("Fetching positions..."):
                positions_df = fetch_all_positions(clients)
                st.session_state["positions_df"] = positions_df

    dhan_pos, zerodha_pos = _split_by_broker(positions_df)

    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        f"📊 Combined ({len(positions_df)})",
        f"🟢 Dhan ({len(dhan_pos)})",
        f"🔵 Zerodha ({len(zerodha_pos)})",
    ])

    with tab_combined:
        _render_positions_content(positions_df, "combined")
    with tab_dhan:
        _render_positions_content(dhan_pos, "dhan")
    with tab_zerodha:
        _render_positions_content(zerodha_pos, "zerodha")


# ─── PAGE: CARRY FORWARD ────────────────────────────────────────────
def _render_carry_forward_content(positions_df, tab_key="combined"):
    """Render carry forward content for a tab."""
    if positions_df.empty:
        st.info("No position data available.")
        return

    cf_df = positions_df[positions_df.get("is_carry_forward", False) is True].copy()

    if cf_df.empty:
        st.info("No carry-forward positions detected.")
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("CF Positions", len(cf_df))
    with c2:
        unrealized = cf_df["unrealized_pnl"].sum() if "unrealized_pnl" in cf_df.columns else 0
        st.metric("Total Unrealized", format_rupee(unrealized),
                   delta=f"{unrealized:+,.0f}")
    with c3:
        total_overnight = cf_df["overnight_qty"].abs().sum() if "overnight_qty" in cf_df.columns else 0
        st.metric("Overnight Qty", f"{total_overnight:,.0f}")
    with c4:
        gainers = (cf_df["unrealized_pnl"] > 0).sum() if "unrealized_pnl" in cf_df.columns else 0
        st.metric("Gainers / Losers", f"{gainers} / {len(cf_df) - gainers}")

    st.markdown("---")
    st.markdown("### Position Details")
    display_cols = [c for c in ["symbol", "exchange", "instrument_type", "product",
                                 "qty", "avg_price", "ltp", "unrealized_pnl",
                                 "overnight_qty", "day_change_pct", "broker"]
                    if c in cf_df.columns]
    st.dataframe(
        cf_df[display_cols], width="stretch",
        column_config={
            "unrealized_pnl": st.column_config.NumberColumn("Unrealized P&L", format="₹%.2f"),
            "avg_price": st.column_config.NumberColumn("Avg Price", format="₹%.2f"),
            "ltp": st.column_config.NumberColumn("LTP", format="₹%.2f"),
            "day_change_pct": st.column_config.NumberColumn("Day Chg %", format="%.2f%%"),
        },
    )

    if len(cf_df) > 0 and "unrealized_pnl" in cf_df.columns:
        colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                  for v in cf_df["unrealized_pnl"]]
        fig = go.Figure(go.Bar(
            x=cf_df["symbol"], y=cf_df["unrealized_pnl"],
            marker_color=colors,
            text=[format_rupee(v) for v in cf_df["unrealized_pnl"]],
            textposition="outside",
        ))
        fig.update_layout(
            title="Carry Forward — Unrealized P&L", height=350,
            yaxis_title="P&L (Rs.)",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key=f"cf_chart_{tab_key}", width="stretch")


def page_carry_forward(positions_df):
    st.markdown("# 🔄 Carry Forward Positions")
    st.markdown("Positions held overnight or across multiple sessions")

    # Risk alerts (shown above tabs — applies to all brokers)
    st.markdown("""
    <div class="journal-card">
    <h4>⚠️ Carry Forward Risk Checklist</h4>
    <ul style="color:#c9d1d9;">
    <li><b>Margin Type:</b> Ensure all positions are on <b>NRML</b> (not MIS) before 3:15 PM</li>
    <li><b>Physical Delivery:</b> Stock F&O near expiry (&lt;4 DTE) will attract delivery margins</li>
    <li><b>Weekend/Holiday Gap:</b> Positions carried over non-trading days face gap risk</li>
    <li><b>Daily MTM:</b> Futures positions are settled daily — check your ledger</li>
    <li><b>Margin Buffer:</b> Keep 10-15% extra margin to avoid auto square-off</li>
    </ul>
    </div>
    """, unsafe_allow_html=True)

    dhan_pos, zerodha_pos = _split_by_broker(positions_df)

    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        f"📊 Combined ({len(positions_df)})",
        f"🟢 Dhan ({len(dhan_pos)})",
        f"🔵 Zerodha ({len(zerodha_pos)})",
    ])

    with tab_combined:
        _render_carry_forward_content(positions_df, "combined")
    with tab_dhan:
        _render_carry_forward_content(dhan_pos, "dhan")
    with tab_zerodha:
        _render_carry_forward_content(zerodha_pos, "zerodha")


# ─── PAGE: INVESTMENTS ──────────────────────────────────────────────
def _render_investments_content(holdings_df, tab_key="combined"):
    """Render investment holdings content for a tab."""
    if holdings_df.empty:
        st.info("No holdings data for this broker.")
        return

    total_invested = holdings_df["invested_value"].sum() if "invested_value" in holdings_df.columns else 0
    total_current = holdings_df["current_value"].sum() if "current_value" in holdings_df.columns else 0
    total_pnl = holdings_df["pnl"].sum() if "pnl" in holdings_df.columns else 0
    total_day_change = holdings_df["day_change"].sum() if "day_change" in holdings_df.columns else 0
    pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric("Invested Value", format_rupee(total_invested))
    with c2:
        st.metric("Current Value", format_rupee(total_current))
    with c3:
        st.metric("Total P&L", format_rupee(total_pnl),
                   delta=f"{pnl_pct:+.2f}%")
    with c4:
        st.metric("Day Change", format_rupee(total_day_change),
                   delta=f"{total_day_change:+,.0f}")
    with c5:
        st.metric("Holdings", len(holdings_df))

    st.markdown("---")
    st.markdown("### Holdings Detail")
    display_cols = [c for c in ["symbol", "exchange", "qty", "avg_price", "ltp",
                                 "invested_value", "current_value", "pnl", "pnl_pct",
                                 "day_change", "day_change_pct", "broker"]
                    if c in holdings_df.columns]
    st.dataframe(
        holdings_df[display_cols].sort_values("current_value", ascending=False)
        if "current_value" in holdings_df.columns else holdings_df[display_cols],
        width="stretch",
        column_config={
            "avg_price": st.column_config.NumberColumn("Avg Price", format="₹%.2f"),
            "ltp": st.column_config.NumberColumn("LTP", format="₹%.2f"),
            "invested_value": st.column_config.NumberColumn("Invested", format="₹%.0f"),
            "current_value": st.column_config.NumberColumn("Current", format="₹%.0f"),
            "pnl": st.column_config.NumberColumn("P&L", format="₹%.2f"),
            "pnl_pct": st.column_config.NumberColumn("Return %", format="%.2f%%"),
            "day_change": st.column_config.NumberColumn("Day Chg", format="₹%.2f"),
            "day_change_pct": st.column_config.NumberColumn("Day %", format="%.2f%%"),
        },
    )

    col_l, col_r = st.columns(2)
    with col_l:
        st.plotly_chart(create_holdings_treemap(holdings_df),
                        key=f"treemap_{tab_key}", width="stretch")
    with col_r:
        if "pnl" in holdings_df.columns:
            colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                      for v in holdings_df["pnl"]]
            fig = go.Figure(go.Bar(
                x=holdings_df["symbol"], y=holdings_df["pnl"],
                marker_color=colors,
                text=[format_rupee(v) for v in holdings_df["pnl"]],
                textposition="outside",
            ))
            fig.update_layout(
                title="P&L per Holding", height=400,
                yaxis_title="P&L (Rs.)",
                **CHART_LAYOUT,
            )
            st.plotly_chart(fig, key=f"hold_pnl_{tab_key}", width="stretch")


def page_investments(holdings_df, clients):
    st.markdown("# 💼 Investment Portfolio")

    col1, col2 = st.columns([1, 5])
    with col1:
        if st.button("🔄 Refresh", type="primary"):
            with st.spinner("Fetching holdings..."):
                holdings_df = fetch_all_holdings(clients)
                st.session_state["holdings_df"] = holdings_df

    dhan_hold, zerodha_hold = _split_by_broker(holdings_df)

    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        f"📊 Combined ({len(holdings_df)})",
        f"🟢 Dhan ({len(dhan_hold)})",
        f"🔵 Zerodha ({len(zerodha_hold)})",
    ])

    with tab_combined:
        _render_investments_content(holdings_df, "combined")
    with tab_dhan:
        _render_investments_content(dhan_hold, "dhan")
    with tab_zerodha:
        _render_investments_content(zerodha_hold, "zerodha")


# ─── PAGE: ANALYTICS ────────────────────────────────────────────────
def _render_analytics_content(trades_df, tab_key="combined",
                              from_date=None, to_date=None):
    """Render analytics content for a tab."""
    if trades_df.empty:
        st.info("No trade data available for analytics.")
        return

    kpis = compute_kpis(trades_df, from_date=from_date, to_date=to_date)

    st.markdown("### Performance Metrics")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        st.metric("Profit Factor", f"{kpis['profit_factor']:.2f}")
    with c2:
        st.metric("Expectancy", format_rupee(kpis["expectancy"]))
    with c3:
        st.metric("Avg R:R", f"{kpis['avg_rr']:.2f}")
    with c4:
        st.metric("Max Drawdown", format_rupee(kpis["max_drawdown"]))
    with c5:
        st.metric("Largest Win", format_rupee(kpis["largest_win"]))
    with c6:
        st.metric("Largest Loss", format_rupee(kpis["largest_loss"]))

    st.markdown("---")

    st.markdown("### Segment-Wise Breakdown")
    seg_df = segment_wise_pnl(trades_df)
    if not seg_df.empty:
        st.dataframe(
            seg_df, width="stretch",
            column_config={
                "net_pnl": st.column_config.NumberColumn("Net P&L", format="₹%.2f"),
                "avg_pnl": st.column_config.NumberColumn("Avg P&L", format="₹%.2f"),
                "max_win": st.column_config.NumberColumn("Best Trade", format="₹%.2f"),
                "max_loss": st.column_config.NumberColumn("Worst Trade", format="₹%.2f"),
                "win_rate": st.column_config.NumberColumn("Win Rate %", format="%.1f%%"),
            },
        )

        colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                  for v in seg_df["net_pnl"]]
        fig = go.Figure(go.Bar(
            x=seg_df["segment"], y=seg_df["net_pnl"],
            marker_color=colors,
            text=[format_rupee(v) for v in seg_df["net_pnl"]],
            textposition="outside",
        ))
        fig.update_layout(
            title="Net P&L by Segment", height=350,
            yaxis_title="Net P&L (Rs.)",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key=f"seg_bar_{tab_key}", width="stretch")

    st.markdown("---")

    col_l, col_r = st.columns(2)
    with col_l:
        if "pnl" in trades_df.columns:
            fig = go.Figure(go.Histogram(
                x=trades_df["pnl"], nbinsx=40,
                marker_color=CHART_COLORS["blue"], opacity=0.8,
            ))
            fig.add_vline(x=0, line_dash="dash",
                          line_color=CHART_COLORS["amber"], line_width=2)
            fig.update_layout(
                title="P&L Distribution", height=380,
                xaxis_title="P&L (Rs.)", yaxis_title="Frequency",
                **CHART_LAYOUT,
            )
            st.plotly_chart(fig, key=f"hist_{tab_key}", width="stretch")

    with col_r:
        if "pnl" in trades_df.columns:
            wins = trades_df[trades_df["pnl"] > 0]["pnl"].sort_values().reset_index(drop=True)
            losses = trades_df[trades_df["pnl"] < 0]["pnl"].sort_values(ascending=False).reset_index(drop=True)
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                y=wins.cumsum(), mode="lines", name="Cumulative Wins",
                line=dict(color=CHART_COLORS["green"], width=2),
            ))
            fig.add_trace(go.Scatter(
                y=losses.cumsum(), mode="lines", name="Cumulative Losses",
                line=dict(color=CHART_COLORS["red"], width=2),
            ))
            fig.update_layout(
                title="Cumulative Wins vs Losses", height=380,
                yaxis_title="Cumulative P&L (Rs.)",
                **CHART_LAYOUT,
            )
            st.plotly_chart(fig, key=f"cumwl_{tab_key}", width="stretch")

    st.markdown("### P&L Heatmap")
    _hm_daily = daily_pnl_series(trades_df, from_date=from_date, to_date=to_date)
    if not _hm_daily.empty:
        st.plotly_chart(create_pnl_heatmap(_hm_daily), key=f"heatmap_{tab_key}",
                        width="stretch")
    else:
        st.info("No daily P&L data available for heatmap.")


def page_analytics(trades_df):
    st.markdown("# 📈 Trading Analytics")

    # Date range filter — default to the fetched date range from Trades page
    _an_fetch_from = st.session_state.get("_fetch_from", date.today().replace(day=1))
    _an_fetch_to = st.session_state.get("_fetch_to", date.today())
    ac1, ac2 = st.columns(2)
    with ac1:
        an_from = st.date_input("From Date", value=_an_fetch_from,
                                key="analytics_from")
    with ac2:
        an_to = st.date_input("To Date", value=_an_fetch_to, key="analytics_to")

    dhan_trades, zerodha_trades = _split_by_broker(trades_df)

    # Broker comparison table (shown above tabs)
    if "broker" in trades_df.columns and trades_df["broker"].nunique() > 1:
        st.markdown("### Broker-Wise Comparison")
        broker_stats = trades_df.groupby("broker").agg(
            trades=("pnl", "count"),
            net_pnl=("pnl", "sum"),
            avg_pnl=("pnl", "mean"),
            win_count=("pnl", lambda x: (x > 0).sum()),
        ).round(2).reset_index()
        broker_stats["win_rate"] = (broker_stats["win_count"] / broker_stats["trades"] * 100).round(1)
        st.dataframe(broker_stats, width="stretch")
        st.markdown("---")

    tab_combined, tab_dhan, tab_zerodha = st.tabs([
        "📊 Combined",
        "🟢 Dhan",
        "🔵 Zerodha",
    ])

    with tab_combined:
        _render_analytics_content(trades_df, "combined",
                                  from_date=an_from, to_date=an_to)
    with tab_dhan:
        _render_analytics_content(dhan_trades, "dhan",
                                  from_date=an_from, to_date=an_to)
    with tab_zerodha:
        _render_analytics_content(zerodha_trades, "zerodha",
                                  from_date=an_from, to_date=an_to)


# ─── PAGE: BEHAVIORAL ANALYTICS ──────────────────────────────────────
def page_behavioral(trades_df):
    st.markdown("# 🧠 Behavioral Analytics")
    st.markdown("Identify patterns, biases, and emotional trading behavior")

    # Date range filter
    _bh_from = st.session_state.get("_fetch_from", date.today().replace(day=1))
    _bh_to = st.session_state.get("_fetch_to", date.today())
    bc1, bc2 = st.columns(2)
    with bc1:
        bh_from = st.date_input("From Date", value=_bh_from, key="bh_from")
    with bc2:
        bh_to = st.date_input("To Date", value=_bh_to, key="bh_to")

    if trades_df.empty:
        st.info("No trade data available. Fetch trades from the Trades page first.")
        return

    report = generate_behavioral_report(trades_df, from_date=bh_from, to_date=bh_to)
    rt_df = report["round_trips"]

    if rt_df.empty:
        st.warning("No completed round-trip trades found for analysis.")
        return

    st.markdown(f"**{len(rt_df)} completed round-trips** analyzed")

    # ── Streaks ──
    streaks = report["streaks"]
    st.markdown("### 🔥 Streak Analysis")
    sk1, sk2, sk3, sk4, sk5 = st.columns(5)
    with sk1:
        cs = streaks["current_streak"]
        cs_label = f"{'W' if cs > 0 else 'L'}{abs(cs)}" if cs != 0 else "—"
        st.metric("Current Streak", cs_label)
    with sk2:
        st.metric("Max Win Streak", f"W{streaks['max_win_streak']}")
    with sk3:
        st.metric("Max Loss Streak", f"L{streaks['max_loss_streak']}")
    with sk4:
        st.metric("Avg Win Streak", f"{streaks['avg_win_streak']}")
    with sk5:
        st.metric("Avg Loss Streak", f"{streaks['avg_loss_streak']}")

    # ── Post-Outcome Behavior ──
    st.markdown("---")
    st.markdown("### 🎯 Post-Outcome Behavior")
    po = report["post_outcome"]
    po1, po2, po3, po4 = st.columns(4)
    with po1:
        st.markdown("**After a Win**")
        st.metric("Win Rate", f"{po['after_win']['win_rate']}%")
        st.metric("Avg P&L", format_rupee(po["after_win"]["avg_pnl"]))
        sc = po["after_win"]["avg_size_change_pct"]
        st.metric("Size Change", f"{sc:+.1f}%")
    with po2:
        st.markdown("**After a Loss**")
        st.metric("Win Rate", f"{po['after_loss']['win_rate']}%")
        st.metric("Avg P&L", format_rupee(po["after_loss"]["avg_pnl"]))
        sc = po["after_loss"]["avg_size_change_pct"]
        st.metric("Size Change", f"{sc:+.1f}%")
    with po3:
        st.markdown("**After 2+ Wins**")
        st.metric("Win Rate", f"{po['after_streak_win_2plus']['win_rate']}%")
        st.metric("Avg P&L", format_rupee(po["after_streak_win_2plus"]["avg_pnl"]))
    with po4:
        st.markdown("**After 2+ Losses**")
        st.metric("Win Rate", f"{po['after_streak_loss_2plus']['win_rate']}%")
        st.metric("Avg P&L", format_rupee(po["after_streak_loss_2plus"]["avg_pnl"]))

    # ── Time of Day ──
    st.markdown("---")
    tod = report["time_of_day"]
    dow = report["day_of_week"]

    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("### ⏰ Time-of-Day Performance")
        if not tod.empty:
            colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                      for v in tod["net_pnl"]]
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=tod["hour"], y=tod["net_pnl"],
                marker_color=colors,
                text=[format_rupee(v) for v in tod["net_pnl"]],
                textposition="outside",
                name="Net P&L",
            ))
            fig.add_trace(go.Scatter(
                x=tod["hour"], y=tod["win_rate"],
                mode="lines+markers", name="Win Rate %",
                yaxis="y2",
                line=dict(color=CHART_COLORS["amber"], width=2),
            ))
            fig.update_layout(
                height=380, yaxis_title="Net P&L (₹)",
                yaxis2=dict(title="Win Rate %", overlaying="y", side="right",
                            range=[0, 100]),
                **CHART_LAYOUT,
            )
            st.plotly_chart(fig, key="tod_chart", use_container_width=True)
            st.dataframe(tod[["hour", "trades", "win_rate", "net_pnl", "avg_pnl"]],
                         use_container_width=True, hide_index=True)

    with col_r:
        st.markdown("### 📅 Day-of-Week Performance")
        if not dow.empty:
            colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                      for v in dow["net_pnl"]]
            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=dow["day"], y=dow["net_pnl"],
                marker_color=colors,
                text=[format_rupee(v) for v in dow["net_pnl"]],
                textposition="outside",
                name="Net P&L",
            ))
            fig.add_trace(go.Scatter(
                x=dow["day"], y=dow["win_rate"],
                mode="lines+markers", name="Win Rate %",
                yaxis="y2",
                line=dict(color=CHART_COLORS["amber"], width=2),
            ))
            fig.update_layout(
                height=380, yaxis_title="Net P&L (₹)",
                yaxis2=dict(title="Win Rate %", overlaying="y", side="right",
                            range=[0, 100]),
                **CHART_LAYOUT,
            )
            st.plotly_chart(fig, key="dow_chart", use_container_width=True)
            st.dataframe(dow[["day", "trades", "win_rate", "net_pnl", "avg_pnl"]],
                         use_container_width=True, hide_index=True)

    # ── Trade Duration ──
    st.markdown("---")
    st.markdown("### ⏱️ Trade Duration Analysis")
    dur = report["duration"]
    du1, du2 = st.columns(2)
    with du1:
        st.metric("Avg Winner Duration", f"{dur['avg_winner_duration']:.0f} min")
    with du2:
        st.metric("Avg Loser Duration", f"{dur['avg_loser_duration']:.0f} min")
    dur_buckets = dur.get("duration_buckets", pd.DataFrame())
    if not dur_buckets.empty:
        colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                  for v in dur_buckets["avg_pnl"]]
        fig = go.Figure(go.Bar(
            x=dur_buckets["bucket"], y=dur_buckets["net_pnl"],
            marker_color=colors,
            text=[f"{t} trades" for t in dur_buckets["trades"]],
            textposition="outside",
        ))
        fig.update_layout(
            title="P&L by Trade Duration", height=350,
            xaxis_title="Duration", yaxis_title="Net P&L (₹)",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key="dur_chart", use_container_width=True)

    # ── Revenge Trades ──
    revenge = report["revenge_trades"]
    if not revenge.empty:
        st.markdown("---")
        st.markdown("### ⚠️ Revenge Trade Detection")
        confirmed = revenge[revenge["is_revenge"] is True]
        st.metric("Suspected Revenge Trades", len(confirmed))
        if not confirmed.empty:
            st.metric("Revenge Trade P&L", format_rupee(confirmed["pnl"].sum()))
            st.dataframe(
                confirmed[["entry_date", "symbol", "pnl", "trigger_loss",
                            "trigger_symbol", "gap_minutes", "signals"]],
                use_container_width=True, hide_index=True,
                column_config={
                    "pnl": st.column_config.NumberColumn("P&L", format="₹%.2f"),
                    "trigger_loss": st.column_config.NumberColumn("Trigger Loss", format="₹%.2f"),
                },
            )

    # ── Lot Escalation ──
    escalation = report["lot_escalation"]
    if not escalation.empty:
        st.markdown("---")
        st.markdown("### 📊 Lot Size Escalation Alerts")
        st.metric("Escalation Flags", len(escalation))
        st.dataframe(
            escalation[["exit_date", "symbol", "qty", "rolling_avg_qty",
                         "escalation_pct", "pnl"]],
            use_container_width=True, hide_index=True,
            column_config={
                "pnl": st.column_config.NumberColumn("P&L", format="₹%.2f"),
                "escalation_pct": st.column_config.NumberColumn("Escalation %", format="%.1f%%"),
            },
        )

    # ── Overtrading ──
    overtrading = report["overtrading"]
    if not overtrading.empty:
        flagged = overtrading[overtrading["flag"] != ""]
        if not flagged.empty:
            st.markdown("---")
            st.markdown("### 🔴 Overtrading Detection")
            st.dataframe(
                flagged[["date", "num_trades", "net_pnl", "flag"]],
                use_container_width=True, hide_index=True,
                column_config={
                    "net_pnl": st.column_config.NumberColumn("Net P&L", format="₹%.2f"),
                },
            )


# ─── PAGE: RISK ANALYSIS ────────────────────────────────────────────
def page_risk(trades_df):
    st.markdown("# ⚡ Risk Analysis")
    st.markdown("R-multiples, drawdown analysis, risk-adjusted returns, position sizing discipline")

    _rk_from = st.session_state.get("_fetch_from", date.today().replace(day=1))
    _rk_to = st.session_state.get("_fetch_to", date.today())
    rc1, rc2, rc3 = st.columns(3)
    with rc1:
        rk_from = st.date_input("From Date", value=_rk_from, key="rk_from")
    with rc2:
        rk_to = st.date_input("To Date", value=_rk_to, key="rk_to")
    with rc3:
        starting_capital = st.number_input("Starting Capital (₹)", value=100000,
                                            step=10000, key="rk_capital")

    if trades_df.empty:
        st.info("No trade data available. Fetch trades from the Trades page first.")
        return

    daily_df = daily_pnl_series(trades_df, from_date=rk_from, to_date=rk_to)
    report = generate_risk_report(trades_df, daily_df,
                                   from_date=rk_from, to_date=rk_to,
                                   starting_capital=starting_capital)

    # ── Risk-Adjusted Returns ──
    st.markdown("### 📊 Risk-Adjusted Returns")
    ra = report["risk_adjusted"]
    ra1, ra2, ra3, ra4, ra5, ra6 = st.columns(6)
    with ra1:
        v = ra["sharpe_ratio"]
        color = "normal" if v >= 0 else "inverse"
        st.metric("Sharpe Ratio", f"{v:.2f}")
    with ra2:
        st.metric("Sortino Ratio", f"{ra['sortino_ratio']:.2f}")
    with ra3:
        st.metric("Calmar Ratio", f"{ra['calmar_ratio']:.2f}")
    with ra4:
        st.metric("Annual Return", f"{ra['annual_return_pct']:.1f}%")
    with ra5:
        st.metric("Annual Volatility", f"{ra['annual_volatility']:.1f}%")
    with ra6:
        st.metric("Trading Days", ra["trading_days"])

    # ── Drawdown Analysis ──
    st.markdown("---")
    st.markdown("### 📉 Drawdown Analysis")
    dd = report["drawdown"]
    dd1, dd2, dd3, dd4 = st.columns(4)
    with dd1:
        st.metric("Max Drawdown", format_rupee(dd["max_drawdown_abs"]))
    with dd2:
        st.metric("Max DD %", f"{dd['max_drawdown_pct']:.2f}%")
    with dd3:
        st.metric("Current DD", format_rupee(dd["current_drawdown"]))
    with dd4:
        st.metric("Max DD Duration", f"{dd['max_drawdown_duration_days']} days")

    if dd["drawdown_series"] and not daily_df.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=daily_df["date"], y=dd["equity_series"],
            mode="lines", name="Equity",
            line=dict(color=CHART_COLORS["blue"], width=2),
        ))
        fig.add_trace(go.Scatter(
            x=daily_df["date"], y=dd["drawdown_series"],
            mode="lines", name="Drawdown",
            fill="tozeroy", fillcolor="rgba(239,68,68,0.15)",
            line=dict(color=CHART_COLORS["red"], width=1),
            yaxis="y2",
        ))
        fig.update_layout(
            title="Equity Curve & Drawdown", height=400,
            yaxis=dict(title="Equity (₹)"),
            yaxis2=dict(title="Drawdown (₹)", overlaying="y", side="right"),
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key="dd_chart", use_container_width=True)

    if dd["drawdown_periods"]:
        st.markdown("#### Top Drawdown Periods")
        dd_df = pd.DataFrame(dd["drawdown_periods"][:5])
        st.dataframe(dd_df, use_container_width=True, hide_index=True)

    # ── R-Multiple Analysis ──
    st.markdown("---")
    st.markdown("### 🎯 R-Multiple Analysis")
    r_summary = report["r_multiples"]
    rm1, rm2, rm3, rm4, rm5 = st.columns(5)
    with rm1:
        st.metric("Avg R", f"{r_summary['avg_r']:.2f}")
    with rm2:
        st.metric("Median R", f"{r_summary['median_r']:.2f}")
    with rm3:
        st.metric("R-Expectancy", f"{r_summary['expectancy_r']:.3f}")
    with rm4:
        st.metric("Best Trade", f"{r_summary['max_r']:.1f}R")
    with rm5:
        st.metric("Worst Trade", f"{r_summary['min_r']:.1f}R")

    r_dist = r_summary.get("r_distribution", {})
    if r_dist:
        labels = list(r_dist.keys())
        values = list(r_dist.values())
        colors_list = [CHART_COLORS["red"] if "<" in l or "-" in l
                       else CHART_COLORS["green"] for l in labels]
        fig = go.Figure(go.Bar(
            x=labels, y=values,
            marker_color=colors_list,
            text=values, textposition="outside",
        ))
        fig.update_layout(
            title="R-Multiple Distribution", height=350,
            xaxis_title="R-Multiple Bucket", yaxis_title="Count",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key="r_dist", use_container_width=True)

    # ── Position Sizing Discipline ──
    st.markdown("---")
    st.markdown("### 📏 Position Sizing Discipline")
    ps = report["position_sizing"]
    ps1, ps2, ps3, ps4, ps5 = st.columns(5)
    with ps1:
        score = ps["discipline_score"]
        color = "🟢" if score >= 70 else "🟡" if score >= 40 else "🔴"
        st.metric("Discipline Score", f"{color} {score}/100")
    with ps2:
        st.metric("Avg Position", format_rupee(ps["avg_position_value"]))
    with ps3:
        st.metric("Size CV", f"{ps['position_size_cv']:.1f}%")
    with ps4:
        st.metric("Oversized Trades", f"{ps['oversized_trades']} ({ps['oversized_trades_pct']:.1f}%)")
    with ps5:
        st.metric("Max Position %", f"{ps['max_position_pct']:.1f}%")


# ─── PAGE: TAX REPORT ───────────────────────────────────────────────
def page_tax_report(trades_df):
    st.markdown("# 🧾 Tax Report (India)")
    st.markdown("Business income summary, turnover calculation, and CA-ready export")

    # FY selector
    get_current_fy()
    tx1, tx2, tx3 = st.columns(3)
    with tx1:
        _tx_from = st.session_state.get("_fetch_from", date.today().replace(day=1))
        tx_from = st.date_input("From Date", value=_tx_from, key="tx_from")
    with tx2:
        _tx_to = st.session_state.get("_fetch_to", date.today())
        tx_to = st.date_input("To Date", value=_tx_to, key="tx_to")
    with tx3:
        st.markdown(f"**Financial Year:** {get_financial_year(tx_from)}")

    if trades_df.empty:
        st.info("No trade data available. Fetch trades from the Trades page first.")
        return

    # Compute charges first
    _cdf = trades_df.copy()
    if "trade_date" in _cdf.columns:
        _cdf["trade_date"] = pd.to_datetime(_cdf["trade_date"], errors="coerce")
        _cdf = _cdf[(_cdf["trade_date"].dt.date >= tx_from)
                     & (_cdf["trade_date"].dt.date <= tx_to)]
    charges = compute_trades_charges(_cdf) if not _cdf.empty else {}

    summary = compute_business_income_summary(trades_df, charges,
                                               from_date=tx_from, to_date=tx_to)

    # ── Business Income Summary ──
    st.markdown("### 💰 Business Income Summary")

    st.markdown("""
    <div class="dash-card">
    <table style="width:100%; color:#c9d1d9; font-size:0.95rem;">
    <tr><td><b>F&O Income (Non-Speculative Business)</b></td>
        <td style="text-align:right"><b>{fno}</b></td></tr>
    <tr><td>Intraday Equity (Speculative Business)</td>
        <td style="text-align:right">{spec}</td></tr>
    <tr><td>Short-Term Capital Gains (STCG)</td>
        <td style="text-align:right">{stcg}</td></tr>
    <tr><td>Long-Term Capital Gains (LTCG)</td>
        <td style="text-align:right">{ltcg}</td></tr>
    <tr style="border-top:1px solid #384461;">
        <td><b>Total Business Income</b></td>
        <td style="text-align:right"><b>{total}</b></td></tr>
    <tr><td>Less: Trading Charges</td>
        <td style="text-align:right; color:#ef4444;">-{charges_total}</td></tr>
    <tr style="border-top:2px solid #384461;">
        <td><b>Net Business Income</b></td>
        <td style="text-align:right; font-size:1.1rem;"><b>{net}</b></td></tr>
    </table>
    </div>
    """.format(
        fno=format_rupee(summary["fno_income"]),
        spec=format_rupee(summary["speculative_income"]),
        stcg=format_rupee(summary["stcg"]),
        ltcg=format_rupee(summary["ltcg"]),
        total=format_rupee(summary["total_business_income"]),
        charges_total=format_rupee(summary["total_charges"]),
        net=format_rupee(summary["net_business_income"]),
    ), unsafe_allow_html=True)

    # ── Turnover & Tax Audit ──
    st.markdown("---")
    st.markdown("### 📋 Turnover & Tax Audit Assessment")
    tu1, tu2, tu3, tu4 = st.columns(4)
    with tu1:
        st.metric("F&O Turnover", format_rupee(summary["turnover_fno"]))
    with tu2:
        st.metric("Intraday Turnover", format_rupee(summary["turnover_intraday"]))
    with tu3:
        st.metric("Total Turnover", format_rupee(summary["turnover_total"]))
    with tu4:
        audit = summary["tax_audit_required"]
        summary["presumptive_eligible"]
        st.metric("Tax Audit (44AB)?",
                   "🔴 YES" if audit else "🟢 NO")

    if summary["tax_audit_required"]:
        st.warning(
            "**Tax Audit Required** under Section 44AB. "
            "This may be due to:\n"
            "- Turnover exceeding ₹10 Cr (digital) / ₹2 Cr (cash)\n"
            "- Net loss declared from F&O / speculative business"
        )
    elif summary["presumptive_eligible"]:
        st.success(
            "✅ **Eligible for Presumptive Taxation** (Section 44AD). "
            "Profit ≥ 6% of turnover and turnover ≤ ₹3 Cr."
        )

    # ── Monthly Breakdown ──
    st.markdown("---")
    st.markdown("### 📊 Monthly P&L Breakdown")
    monthly = monthly_pnl_breakdown(trades_df, from_date=tx_from, to_date=tx_to)
    if not monthly.empty:
        colors = [CHART_COLORS["green"] if v >= 0 else CHART_COLORS["red"]
                  for v in monthly["total_pnl"]]
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=monthly["month_name"], y=monthly["total_pnl"],
            marker_color=colors, name="Monthly P&L",
            text=[format_rupee(v) for v in monthly["total_pnl"]],
            textposition="outside",
        ))
        fig.add_trace(go.Scatter(
            x=monthly["month_name"], y=monthly["cumulative_pnl"],
            mode="lines+markers", name="Cumulative",
            line=dict(color=CHART_COLORS["amber"], width=2),
        ))
        fig.update_layout(
            title="Monthly P&L + Cumulative", height=400,
            yaxis_title="P&L (₹)",
            **CHART_LAYOUT,
        )
        st.plotly_chart(fig, key="monthly_pnl", use_container_width=True)

        st.dataframe(
            monthly[["month_name", "num_trades", "winners", "losers",
                      "win_rate", "total_pnl", "cumulative_pnl"]],
            use_container_width=True, hide_index=True,
            column_config={
                "total_pnl": st.column_config.NumberColumn("P&L", format="₹%.2f"),
                "cumulative_pnl": st.column_config.NumberColumn("Cumulative", format="₹%.2f"),
                "win_rate": st.column_config.NumberColumn("Win Rate %", format="%.1f%%"),
            },
        )

    # ── Export ──
    st.markdown("---")
    st.markdown("### 📥 Export CA-Ready Report")
    if st.button("📥 Download Tax Report (Excel)", type="primary"):
        excel_buf = export_tax_report_excel(trades_df, charges,
                                             from_date=tx_from, to_date=tx_to)
        fy_label = get_financial_year(tx_from).replace(" ", "_")
        st.download_button(
            label="💾 Save Excel File",
            data=excel_buf,
            file_name=f"Mulakatte_Tax_Report_{fy_label}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


# ─── PAGE: TRADE BREAKDOWN ───────────────────────────────────────────
def _categorize_trades(df: pd.DataFrame) -> dict:
    """Split trades into categories based on symbol/exchange/instrument_type.

    Returns dict of {category_name: DataFrame}.
    """
    cats = {}
    if df.empty:
        return cats

    df = df.copy()
    for col in ["qty", "price"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    sym_upper = df["symbol"].str.upper() if "symbol" in df.columns else pd.Series("", index=df.index)
    exchange = df["exchange"].str.upper() if "exchange" in df.columns else pd.Series("", index=df.index)

    # Commodity (MCX)
    mask_mcx = (exchange == "MCX") | (df.get("segment", pd.Series("")).str.upper() == "COMMODITY")
    if mask_mcx.any():
        cats["Commodity (MCX)"] = df[mask_mcx]

    # Index Derivatives — NIFTY, BANKNIFTY, FINNIFTY, SENSEX (options + futures)
    idx_patterns = ["NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "MIDCPNIFTY"]
    mask_idx = pd.Series(False, index=df.index)
    for pat in idx_patterns:
        mask_idx = mask_idx | sym_upper.str.contains(pat, na=False)
    mask_idx = mask_idx & ~mask_mcx
    if mask_idx.any():
        cats["Index Derivatives (F&O)"] = df[mask_idx]

    # Futures (FUT in symbol or instrument_type)
    inst_type = df["instrument_type"].str.upper() if "instrument_type" in df.columns else pd.Series("", index=df.index)
    mask_fut = (sym_upper.str.contains("FUT", na=False) | (inst_type == "FUT")) & ~mask_mcx & ~mask_idx
    if mask_fut.any():
        cats["Futures"] = df[mask_fut]

    # Stock Options (NFO but not index, not futures)
    mask_stock_opt = (~mask_mcx & ~mask_idx & ~mask_fut &
                      ((exchange == "NFO") | (exchange == "BFO") |
                       (df.get("segment", pd.Series("")).str.upper() == "F&O")))
    if mask_stock_opt.any():
        cats["Stock Options"] = df[mask_stock_opt]

    # Equity
    mask_eq = (~mask_mcx & ~mask_idx & ~mask_fut & ~mask_stock_opt &
               ((exchange.isin(["NSE", "BSE"])) |
                (df.get("segment", pd.Series("")).str.upper() == "EQUITY")))
    if mask_eq.any():
        cats["Equity"] = df[mask_eq]

    # Anything left
    all_covered = mask_mcx | mask_idx | mask_fut | mask_stock_opt | mask_eq
    if (~all_covered).any():
        cats["Other"] = df[~all_covered]

    return cats


def _symbol_pnl_table(cat_df: pd.DataFrame,
                      open_positions_df=None) -> pd.DataFrame:
    """Build per-symbol P&L summary for a category.

    P&L logic:
      - Uses FIFO (First In, First Out) matching — industry standard
      - Matches earliest buys with earliest sells chronologically
      - Unmatched quantity excluded from realized P&L

    Status logic:
      - buy_qty == sell_qty → "Closed"
      - symbol in broker open positions → "Open"
      - otherwise → "Closed" (qty mismatch = carry-forward from outside date range)
    """
    from utils.calculations import fifo_realized_pnl

    # Build set of broker's actually open symbols
    broker_open = set()
    if open_positions_df is not None and not open_positions_df.empty:
        if "symbol" in open_positions_df.columns:
            broker_open = set(open_positions_df["symbol"].str.upper())

    rows = []
    for sym, grp in cat_df.groupby("symbol"):
        buy_mask = grp["side"].str.upper() == "BUY"
        sell_mask = grp["side"].str.upper() == "SELL"
        buy_qty = grp.loc[buy_mask, "qty"].sum()
        sell_qty = grp.loc[sell_mask, "qty"].sum()
        buy_value = (grp.loc[buy_mask, "qty"] * grp.loc[buy_mask, "price"]).sum()
        sell_value = (grp.loc[sell_mask, "qty"] * grp.loc[sell_mask, "price"]).sum()
        pnl = fifo_realized_pnl(grp)

        note = ""
        if buy_qty == sell_qty:
            status = "Closed"
        elif sym.upper() in broker_open:
            status = "Open"
        else:
            status = "Closed"
            diff = abs(buy_qty - sell_qty)
            if buy_qty > sell_qty:
                note = f"{int(diff)} buy(s) before date range"
            else:
                note = f"{int(diff)} sell(s) before date range"

        rows.append({
            "Symbol": sym,
            "Buy Qty": int(buy_qty),
            "Sell Qty": int(sell_qty),
            "Buy Value": round(buy_value, 2),
            "Sell Value": round(sell_value, 2),
            "P&L": round(pnl, 2),
            "Status": status,
            "Note": note,
        })
    summary = pd.DataFrame(rows)
    if not summary.empty:
        summary = summary.sort_values("P&L", ascending=False)
    return summary


def page_trade_breakdown(trades_df):
    st.markdown("# 📊 Trade Breakdown")
    st.markdown("Trades categorized by instrument type with per-symbol P&L")

    if trades_df.empty or "symbol" not in trades_df.columns:
        st.info("No trades loaded. Go to 📋 Trades to fetch data first.")
        return

    # Date range from session
    from_date = st.session_state.get("_fetch_from")
    to_date = st.session_state.get("_fetch_to")
    if from_date and to_date:
        st.markdown(f"**Date range:** {from_date} to {to_date}")

    categories = _categorize_trades(trades_df)

    if not categories:
        st.warning("No categorizable trades found.")
        return

    # Get actual broker positions for cross-reference
    positions_df = st.session_state.get("positions_df", pd.DataFrame())

    # Summary metrics across all categories
    total_pnl = 0
    cat_summaries = {}
    for cat_name, cat_df in categories.items():
        summary = _symbol_pnl_table(cat_df, open_positions_df=positions_df)
        cat_summaries[cat_name] = summary
        if not summary.empty:
            total_pnl += summary["P&L"].sum()

    # ── Broker-reported P&L (source of truth) ──
    broker_pnl_data = st.session_state.get("broker_pnl", {})
    broker_total = sum(bp.get("total_net_pnl", 0) for bp in broker_pnl_data.values())
    has_broker_pnl = broker_total != 0

    total_symbols = sum(len(s) for s in cat_summaries.values())

    # Top-level KPI row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        if has_broker_pnl:
            st.metric("Broker Net P&L", format_rupee(broker_total),
                       delta="Ledger/Console", delta_color="off")
        else:
            st.metric("Calculated P&L", format_rupee(total_pnl),
                       delta="matched-qty only", delta_color="off")
    with k2:
        if has_broker_pnl:
            st.metric("Calculated P&L", format_rupee(total_pnl),
                       delta="matched-qty only", delta_color="off")
        else:
            st.metric("Categories", len(categories))
    with k3:
        if has_broker_pnl:
            st.metric("Categories", len(categories))
        else:
            st.metric("Unique Symbols", total_symbols)
    with k4:
        if has_broker_pnl:
            st.metric("Unique Symbols", total_symbols)

    # Show broker P&L breakdown
    if has_broker_pnl:
        parts = []
        for b, bp in broker_pnl_data.items():
            net = bp.get("total_net_pnl", 0)
            if net != 0:
                parts.append(f"**{b}**: {format_rupee(net)}")
        if parts:
            st.info(f"**Broker-Reported Net P&L** (after charges): {' | '.join(parts)}")


    st.markdown("---")

    # Create tabs for each category
    tab_names = list(categories.keys())
    tabs = st.tabs(tab_names)

    for tab, cat_name in zip(tabs, tab_names):
        with tab:
            cat_df = categories[cat_name]
            summary = cat_summaries[cat_name]

            # Category P&L header
            cat_pnl = summary["P&L"].sum() if not summary.empty else 0
            open_count = (summary["Status"] == "Open").sum() if not summary.empty else 0
            color = "#22c55e" if cat_pnl >= 0 else "#ef4444"

            st.markdown(
                f'<div style="display:flex;gap:24px;align-items:center;margin-bottom:12px;">'
                f'<span style="font-size:1.1rem;font-weight:700;color:#f0f4fc;">{cat_name}</span>'
                f'<span style="font-size:1.1rem;font-weight:700;color:{color};">'
                f'Net P&L: {format_rupee(cat_pnl)}</span>'
                f'<span style="font-size:0.85rem;color:#8b949e;">'
                f'{len(summary)} symbols &middot; {len(cat_df)} trades</span>'
                f'{"<span style=&quot;color:#f59e0b;font-size:0.85rem;&quot;>⚠ " + str(open_count) + " open position(s)</span>" if open_count > 0 else ""}'
                f'</div>',
                unsafe_allow_html=True,
            )

            # Symbol P&L summary table
            st.markdown("##### Per-Symbol P&L")
            if not summary.empty:
                def _color_pnl(val):
                    if isinstance(val, int | float):
                        if val > 0:
                            return "color: #22c55e"
                        elif val < 0:
                            return "color: #ef4444"
                    return ""

                styled = summary.style.applymap(
                    _color_pnl, subset=["P&L"]
                ).format({
                    "Buy Value": "₹{:,.2f}",
                    "Sell Value": "₹{:,.2f}",
                    "P&L": "₹{:,.2f}",
                })
                st.dataframe(styled, use_container_width=True, hide_index=True)

                # Totals row
                tot_buy = summary["Buy Value"].sum()
                tot_sell = summary["Sell Value"].sum()
                tot_pnl = summary["P&L"].sum()
                pnl_color = "#22c55e" if tot_pnl >= 0 else "#ef4444"
                st.markdown(
                    f'<div style="display:flex;gap:40px;padding:8px 16px;'
                    f'background:#1a1f2e;border-radius:8px;margin:4px 0 16px 0;font-size:0.9rem;">'
                    f'<span style="color:#8b949e;">Total Buy: <b style="color:#e2e8f0">₹{tot_buy:,.2f}</b></span>'
                    f'<span style="color:#8b949e;">Total Sell: <b style="color:#e2e8f0">₹{tot_sell:,.2f}</b></span>'
                    f'<span style="color:#8b949e;">Net P&L: <b style="color:{pnl_color}">₹{tot_pnl:,.2f}</b></span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            # Detailed trade log
            with st.expander(f"📋 All {cat_name} Trades ({len(cat_df)} rows)", expanded=False):
                display_cols = [c for c in ["trade_date", "symbol", "side", "qty", "price",
                                            "exchange", "broker", "product", "order_id"]
                                if c in cat_df.columns]
                show_df = cat_df[display_cols].copy()
                if "trade_date" in show_df.columns:
                    show_df["trade_date"] = pd.to_datetime(show_df["trade_date"]).dt.strftime("%Y-%m-%d %H:%M")
                    show_df = show_df.sort_values("trade_date")
                st.dataframe(show_df, use_container_width=True, hide_index=True)


# ─── PAGE: RECONCILIATION ────────────────────────────────────────────
def page_reconciliation():
    """Dedicated page comparing Journal FIFO P&L vs Broker-reported P&L."""
    from utils.calculations import fifo_realized_pnl

    st.markdown("# 🔍 Reconciliation: Journal vs Broker")
    st.caption("Compare Journal FIFO calculations against broker-reported P&L. "
               "Discrepancies are highlighted with possible reasons.")

    # ── Load data from session (set by Trades page fetch) ──
    trades_df = st.session_state.get("trades_df", pd.DataFrame())
    broker_pnl_data = st.session_state.get("broker_pnl", {})
    from_date = st.session_state.get("_fetch_from")
    to_date = st.session_state.get("_fetch_to")

    # Also try loading from DB if session is empty
    if trades_df.empty:
        db_trades = load_trades()
        if not db_trades.empty:
            trades_df = ensure_pnl_column(db_trades)

    if trades_df.empty:
        st.warning("No trade data available. Go to **📋 Trades** and fetch data first.")
        return

    if not broker_pnl_data:
        # Try loading cached broker P&L from DB
        if from_date and to_date:
            broker_pnl_data = load_broker_pnl(from_date, to_date)
        if not broker_pnl_data:
            st.warning(
                "No broker P&L data available. Go to **📋 Trades** and fetch trades "
                "— broker P&L is fetched automatically alongside trades.")
            return

    if from_date and to_date:
        st.info(f"**Date range:** {from_date.strftime('%d-%b-%Y')} to "
                f"{to_date.strftime('%d-%b-%Y')}")

    # Ensure numeric columns
    for col in ["qty", "price"]:
        if col in trades_df.columns:
            trades_df[col] = pd.to_numeric(trades_df[col], errors="coerce").fillna(0)
    if "trade_date" in trades_df.columns:
        trades_df["trade_date"] = pd.to_datetime(trades_df["trade_date"], errors="coerce")

    # ── Per-broker reconciliation ──
    brokers = sorted(broker_pnl_data.keys())
    for b_name in brokers:
        b_pnl = broker_pnl_data[b_name]
        b_trades = trades_df[trades_df["broker"] == b_name] if "broker" in trades_df.columns else pd.DataFrame()
        if b_trades.empty:
            st.info(f"No journal trades for **{b_name}** in this range.")
            continue

        broker_net = b_pnl.get("total_net_pnl", 0)
        journal_count = len(b_trades)

        # ── Compute per-symbol FIFO P&L ──
        sym_rows = []
        for sym, grp in b_trades.groupby("symbol"):
            bm = grp["side"].str.upper() == "BUY"
            sm = grp["side"].str.upper() == "SELL"
            bq = grp.loc[bm, "qty"].sum()
            sq = grp.loc[sm, "qty"].sum()
            fpnl = fifo_realized_pnl(grp)
            sch = grp["charges"].sum() if "charges" in grp.columns else 0
            seg = grp["segment"].iloc[0] if "segment" in grp.columns else ""
            status = "Closed" if bq == sq else (
                "One-sided" if bq == 0 or sq == 0 else "Partial")
            sym_rows.append({
                "Symbol": sym, "Segment": seg,
                "Buy Qty": int(bq), "Sell Qty": int(sq),
                "FIFO P&L": round(fpnl, 2),
                "Charges": round(sch, 2),
                "Net P&L": round(fpnl - sch, 2),
                "Status": status,
            })
        sym_df = pd.DataFrame(sym_rows)
        fifo_total = round(sym_df["FIFO P&L"].sum(), 2) if not sym_df.empty else 0
        journal_charges = round(sym_df["Charges"].sum(), 2) if not sym_df.empty else 0
        fifo_after_charges = round(fifo_total - journal_charges, 2)
        overall_diff = round(broker_net - fifo_after_charges, 2)

        # ── Summary metrics ──
        st.markdown(f"## {b_name}")
        rc1, rc2, rc3, rc4, rc5 = st.columns(5)
        with rc1:
            st.metric("Journal Trades", journal_count)
        with rc2:
            st.metric("FIFO P&L (gross)", format_rupee(fifo_total))
        with rc3:
            st.metric("Charges", format_rupee(journal_charges))
        with rc4:
            st.metric("FIFO Net P&L", format_rupee(fifo_after_charges))
        with rc5:
            st.metric("Broker Net P&L", format_rupee(broker_net),
                      delta=f"Diff: {format_rupee(overall_diff)}",
                      delta_color="off")

        # ── TABLE 1: Daily P&L comparison ──
        st.markdown("### 📅 Daily P&L: Journal vs Broker")
        daily_j = {}
        if "trade_date" in b_trades.columns:
            for sym, grp in b_trades.groupby("symbol"):
                grp_sorted = grp.sort_values("trade_date")
                bm = grp_sorted["side"].str.upper() == "BUY"
                sm = grp_sorted["side"].str.upper() == "SELL"
                if bm.any() and sm.any():
                    last_sell_date = grp_sorted.loc[sm, "trade_date"].max()
                    d_key = last_sell_date.strftime("%Y-%m-%d") if pd.notna(last_sell_date) else "Unknown"
                    fpnl = fifo_realized_pnl(grp_sorted)
                    sch = grp_sorted["charges"].sum() if "charges" in grp_sorted.columns else 0
                    if d_key not in daily_j:
                        daily_j[d_key] = {"fifo": 0.0, "charges": 0.0}
                    daily_j[d_key]["fifo"] += fpnl
                    daily_j[d_key]["charges"] += sch

        daily_b = {}
        for entry in b_pnl.get("daily_pnl", []):
            d_key = entry.get("date", "")
            with contextlib.suppress(Exception):
                d_key = pd.to_datetime(d_key).strftime("%Y-%m-%d")
            if d_key not in daily_b:
                daily_b[d_key] = 0.0
            daily_b[d_key] += entry.get("net", 0)

        all_dates = sorted(set(list(daily_j.keys()) + list(daily_b.keys())))
        if all_dates:
            daily_rows = []
            for d in all_dates:
                j_fifo = round(daily_j.get(d, {}).get("fifo", 0), 2)
                j_charges = round(daily_j.get(d, {}).get("charges", 0), 2)
                j_net = round(j_fifo - j_charges, 2)
                b_net = round(daily_b.get(d, 0), 2)
                diff = round(b_net - j_net, 2)
                if j_fifo == 0 and b_net != 0:
                    reason = "Broker settlement only (MTM/expiry/carry-fwd)"
                elif j_fifo != 0 and b_net == 0:
                    reason = "Journal only (broker settles on different day)"
                elif abs(diff) < 1:
                    reason = "Match"
                elif j_charges > 0 and abs(diff) < abs(j_charges) * 1.2:
                    reason = "Likely charges difference"
                else:
                    reason = "Timing / MTM / settlement difference"
                daily_rows.append({
                    "Date": d,
                    "Journal FIFO": j_fifo,
                    "Journal Charges": j_charges,
                    "Journal Net": j_net,
                    "Broker Net": b_net,
                    "Difference": diff,
                    "Possible Reason": reason,
                })
            daily_recon = pd.DataFrame(daily_rows)

            def _hl_daily(row):
                d = abs(row["Difference"])
                if d < 1:
                    return [""] * len(row)
                c = "background-color: rgba(239,68,68,0.15)" if d > 500 else "background-color: rgba(234,179,8,0.15)"
                return [""] * 5 + [c, c]

            st.dataframe(
                daily_recon.style
                    .format({
                        "Journal FIFO": "{:,.2f}", "Journal Charges": "{:,.2f}",
                        "Journal Net": "{:,.2f}", "Broker Net": "{:,.2f}",
                        "Difference": "{:+,.2f}",
                    })
                    .apply(_hl_daily, axis=1),
                use_container_width=True, hide_index=True,
            )
            st.caption(
                f"**Totals** — Journal Net: {format_rupee(daily_recon['Journal Net'].sum())} | "
                f"Broker Net: {format_rupee(daily_recon['Broker Net'].sum())} | "
                f"Diff: {format_rupee(daily_recon['Difference'].sum())}")
        else:
            st.caption("No daily P&L data available from broker ledger.")

        # ── TABLE 2: Segment breakdown ──
        st.markdown("### 📊 Segment-wise P&L")
        seg_j = {}
        if not sym_df.empty:
            for _, r in sym_df.iterrows():
                seg = r["Segment"] or "Other"
                if seg not in seg_j:
                    seg_j[seg] = {"fifo": 0.0, "charges": 0.0}
                seg_j[seg]["fifo"] += r["FIFO P&L"]
                seg_j[seg]["charges"] += r["Charges"]
        seg_b = {}
        seg_map = {
            "MCX-COMM": "Commodity", "MCX": "Commodity",
            "NSE-FNO": "F&O", "NFO": "F&O",
            "NSE-CAPITAL": "Equity", "NSE": "Equity",
            "BSE-CAPITAL": "Equity", "BSE": "Equity",
            "NSE-CURRENCY": "Currency", "CDS": "Currency",
        }
        for k, v in b_pnl.get("segment_pnl", {}).items():
            seg_name = seg_map.get(k, k)
            seg_b[seg_name] = seg_b.get(seg_name, 0) + v

        all_segs = sorted(set(list(seg_j.keys()) + list(seg_b.keys())))
        if all_segs:
            seg_rows = []
            for seg in all_segs:
                j_fifo = round(seg_j.get(seg, {}).get("fifo", 0), 2)
                j_ch = round(seg_j.get(seg, {}).get("charges", 0), 2)
                j_net = round(j_fifo - j_ch, 2)
                b_net = round(seg_b.get(seg, 0), 2)
                diff = round(b_net - j_net, 2)
                if abs(diff) < 1:
                    reason = "Match"
                elif j_fifo == 0 and b_net != 0:
                    reason = "Broker-only (MTM/expiry/settlement)"
                elif j_ch > 0 and abs(diff) <= abs(j_ch) * 1.5:
                    reason = "Likely charges/rounding"
                else:
                    reason = "Data gap or carry-forward MTM"
                seg_rows.append({
                    "Segment": seg, "Journal FIFO": j_fifo,
                    "Journal Charges": j_ch, "Journal Net": j_net,
                    "Broker Net": b_net, "Difference": diff,
                    "Possible Reason": reason,
                })
            st.dataframe(
                pd.DataFrame(seg_rows).style.format({
                    "Journal FIFO": "{:,.2f}", "Journal Charges": "{:,.2f}",
                    "Journal Net": "{:,.2f}", "Broker Net": "{:,.2f}",
                    "Difference": "{:+,.2f}",
                }),
                use_container_width=True, hide_index=True,
            )

        # ── TABLE 3: Per-symbol breakdown ──
        st.markdown("### 📋 Per-Symbol P&L Breakdown")
        if not sym_df.empty:
            display_df = sym_df.sort_values("FIFO P&L", ascending=False)

            def _hl_sym(row):
                s = row.get("Status", "")
                if s == "Closed":
                    return [""] * len(row)
                c = "background-color: rgba(239,68,68,0.15)" if s == "One-sided" else "background-color: rgba(234,179,8,0.15)"
                return [c] * len(row)

            st.dataframe(
                display_df.style
                    .format({"FIFO P&L": "{:,.2f}", "Charges": "{:,.2f}", "Net P&L": "{:,.2f}"})
                    .apply(_hl_sym, axis=1),
                use_container_width=True, hide_index=True,
            )
            one_sided = display_df[display_df["Status"] == "One-sided"]
            partial = display_df[display_df["Status"] == "Partial"]
            if not one_sided.empty:
                st.warning(
                    f"**{len(one_sided)} symbols have only BUY or only SELL trades** "
                    f"(highlighted red). Matching trades may be outside the date range "
                    f"or missing from the data. Try expanding the date range or "
                    f"click Refresh & Recreate Database on the Trades page.")
            if not partial.empty:
                st.caption(
                    f"{len(partial)} symbols have unequal buy/sell quantities "
                    f"(partial close or carry-forward).")

        st.divider()


# ─── PAGE: SETTINGS ──────────────────────────────────────────────────
def page_settings():
    st.markdown("# ⚙️ Settings")
    st.markdown("Configure your broker API connections")

    cfg = load_config()

    tab1, tab2, tab3 = st.tabs(["🔷 Zerodha", "🟢 Dhan", "⚙️ General"])

    with tab1:
        st.markdown("""
        <div class="journal-card">
        <h4>Zerodha Auto-Login</h4>
        <p style="color:#8b949e;">Automatic login using your Zerodha credentials.
        No API key needed — no daily token refresh required.</p>
        </div>
        """, unsafe_allow_html=True)

        # ── Primary: Auto-Login (User ID + Password + TOTP) ──
        st.markdown(
            '<span style="color:#8b949e;font-size:0.85rem;">'
            'Enter your Zerodha login credentials below. The app logs in automatically '
            'each time you fetch trades — no manual token refresh needed. '
            'Credentials are stored <b>locally only</b> in credentials.yaml.'
            '</span>',
            unsafe_allow_html=True,
        )

        col_c1, col_c2 = st.columns(2)
        with col_c1:
            z_user_id = st.text_input("Zerodha User ID (e.g. AB1234)",
                                       value=cfg["zerodha"].get("user_id", ""))
            z_password = st.text_input("Zerodha Password",
                                        value=cfg["zerodha"].get("password", ""),
                                        type="password")
        with col_c2:
            saved_totp = cfg["zerodha"].get("totp_secret", "")
            z_totp_secret = st.text_input(
                "TOTP Secret Key (16-32 chars, NOT the 6-digit code)",
                value=saved_totp,
                help="The SECRET KEY shown when you set up TOTP in Zerodha. "
                     "It is a 16-32 character string like 'JBSWY3DPEHPK3PXP'. "
                     "This is NOT the 6-digit code that changes every 30 seconds.",
            )
            if saved_totp:
                st.caption(f"Currently saved: {len(saved_totp)} chars → `{saved_totp[:4]}...`")

        col_s1, col_s2 = st.columns(2)
        with col_s1:
            if st.button("💾 Save Credentials", type="primary", use_container_width=True):
                # Validate TOTP secret before saving
                _ts = z_totp_secret.strip()
                if _ts and len(_ts) <= 8 and _ts.isdigit():
                    st.error(
                        f"❌ '{_ts}' looks like a 6-digit TOTP **code**, not the secret key. "
                        "The secret key is 16-32 characters (letters + digits 2-7). "
                        "Please paste the key from your authenticator setup screen."
                    )
                else:
                    cfg["zerodha"]["user_id"] = z_user_id
                    cfg["zerodha"]["password"] = z_password
                    cfg["zerodha"]["totp_secret"] = _ts
                    save_config(cfg)
                    st.success(f"Zerodha credentials saved! (TOTP key: {len(_ts)} chars)")
                    st.rerun()
        with col_s2:
            if z_user_id and z_password and z_totp_secret:
                if st.button("🧪 Test Login", use_container_width=True):
                    try:
                        from brokers.zerodha_console import ZerodhaConsole
                        console = ZerodhaConsole(z_user_id, z_password, z_totp_secret)
                        console.login()
                        st.success("✅ Login successful! You can now fetch trades from the Trades page.")
                    except Exception as e:
                        st.error(f"Login failed: {e}")

        st.markdown("---")
        st.markdown("""
        <div style="color:#8b949e; font-size:0.85rem;">
        <b>How it works:</b><br>
        • The app auto-logs into Zerodha each time you click <b>"🔄 Fetch Today's Trades"</b><br>
        • No API key or daily token refresh needed<br>
        • For historical trades, use <b>CSV import</b> from Zerodha Console &gt; Reports &gt; Tradebook
        </div>
        """, unsafe_allow_html=True)

        # ── Optional: Kite Connect API (advanced/legacy) ──
        with st.expander("🔧 Advanced: Kite Connect API (optional)", expanded=False):
            st.markdown(
                '<span style="color:#8b949e;font-size:0.85rem;">'
                'Only needed if you use the official Kite Connect paid API. '
                'The auto-login above handles everything for most users.'
                '</span>',
                unsafe_allow_html=True,
            )
            z_api_key = st.text_input("API Key", value=cfg["zerodha"]["api_key"])
            z_api_secret = st.text_input("API Secret", value=cfg["zerodha"]["api_secret"],
                                          type="password")
            current_token = cfg["zerodha"]["access_token"]
            if current_token:
                st.markdown(f'<span class="badge-connected">● Access Token Active</span> '
                            f'<span style="color:#8b949e;font-size:0.8rem;">'
                            f'({current_token[:8]}...{current_token[-4:]})</span>',
                            unsafe_allow_html=True)

            col_z1, col_z2, col_z3 = st.columns(3)
            with col_z1:
                if st.button("Save API Key", use_container_width=True):
                    cfg["zerodha"]["api_key"] = z_api_key
                    cfg["zerodha"]["api_secret"] = z_api_secret
                    save_config(cfg)
                    st.success("API Key & Secret saved!")
                    st.rerun()
            with col_z2:
                if z_api_key:
                    login_url = f"https://kite.zerodha.com/connect/login?v=3&api_key={z_api_key}"
                    st.link_button("� Login with Zerodha", login_url,
                                   use_container_width=True)
                else:
                    st.button("🔑 Login with Zerodha", disabled=True,
                              use_container_width=True,
                              help="Save API Key first")
            with col_z3:
                if current_token and z_api_key:
                    if st.button("🧪 Test API Connection", use_container_width=True):
                        try:
                            from brokers.zerodha import ZerodhaClient
                            client = ZerodhaClient(z_api_key, z_api_secret, current_token)
                            profile = client.test_connection()
                            st.success(f"Connected! User: {profile.get('user_name', 'OK')}")
                        except Exception as e:
                            st.error(f"Connection failed: {e}")

    with tab2:
        st.markdown("""
        <div class="journal-card">
        <h4>Dhan API</h4>
        <p style="color:#8b949e;">Get your credentials from
        <a href="https://dhanhq.co/docs/v2/" target="_blank">Dhan Developer Portal</a></p>
        </div>
        """, unsafe_allow_html=True)

        d_enabled = st.toggle("Enable Dhan", value=cfg["dhan"]["enabled"])
        d_client_id = st.text_input("Client ID", value=cfg["dhan"]["client_id"])
        d_access_token = st.text_input("Dhan Access Token",
                                        value=cfg["dhan"]["access_token"],
                                        type="password")

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            if st.button("Save Dhan Settings", type="primary"):
                cfg["dhan"]["client_id"] = d_client_id
                cfg["dhan"]["access_token"] = d_access_token
                cfg["dhan"]["enabled"] = d_enabled
                save_config(cfg)
                st.session_state["_refresh"] = True
                st.success("Dhan settings saved!")
                st.rerun()
        with col_d2:
            if d_enabled and d_client_id and d_access_token:
                if st.button("Test Dhan Connection"):
                    try:
                        from brokers.dhan import DhanClient
                        client = DhanClient(d_client_id, d_access_token)
                        result = client.test_connection()
                        st.success(f"Connected! Status: {result.get('status', 'OK')}")
                    except Exception as e:
                        st.error(f"Connection failed: {e}")

    with tab3:
        st.markdown("### General Settings")
        capital = st.number_input("Default Capital (Rs.)",
                                   value=cfg["settings"]["default_capital"],
                                   step=100000)
        if st.button("Save General Settings"):
            cfg["settings"]["default_capital"] = capital
            save_config(cfg)
            st.success("Settings saved!")


# ─── MAIN ────────────────────────────────────────────────────────────
def main():
    page = render_sidebar()
    cfg = load_config()
    clients = get_active_clients(cfg)

    # One-time migration: recompute P&L with fixed cross-day matching
    if not st.session_state.get("_pnl_v2_migrated"):
        for key in ["trades_df", "positions_df", "holdings_df", "funds",
                     "unrealized_pnl_cached"]:
            st.session_state.pop(key, None)
        st.session_state["_pnl_v2_migrated"] = True

    # Data: use session state to persist across pages, fallback to demo
    use_demo = len(clients) == 0
    was_demo = st.session_state.get("_mode") == "demo"

    if use_demo:
        st.session_state["_mode"] = "demo"
        if "trades_df" not in st.session_state:
            st.session_state["trades_df"] = generate_demo_trades()
        if "positions_df" not in st.session_state:
            st.session_state["positions_df"] = generate_demo_positions()
        if "holdings_df" not in st.session_state:
            st.session_state["holdings_df"] = generate_demo_holdings()
        if "funds" not in st.session_state:
            st.session_state["funds"] = {
                "equity_available": 1850000, "equity_used": 650000,
                "commodity_available": 250000, "commodity_used": 127000,
            }
    else:
        # Clear stale demo/old data when switching to live or after settings change
        if was_demo or st.session_state.get("_refresh"):
            for key in ["trades_df", "positions_df", "holdings_df", "funds"]:
                st.session_state.pop(key, None)
            st.session_state.pop("_refresh", None)
        st.session_state["_mode"] = "live"

        # Pre-validate broker connections to avoid repeated auth error warnings
        validated_clients = []
        for name, client in clients:
            if name == "Dhan":
                try:
                    client.test_connection()
                    validated_clients.append((name, client))
                except Exception as e:
                    err_msg = str(e)
                    if "Invalid Token" in err_msg or "DH-906" in err_msg:
                        st.sidebar.warning(
                            "⚠️ **Dhan token expired.** Generate a new token "
                            "from the [Dhan Developer Portal](https://dhanhq.co/) "
                            "and update it in ⚙️ Settings."
                        )
                    else:
                        st.sidebar.warning(f"⚠️ Dhan: {err_msg}")
            else:
                validated_clients.append((name, client))
        clients = validated_clients

        # Trades are fetched on-demand from the Trades page (no persistent DB)
        if "trades_df" not in st.session_state:
            st.session_state["trades_df"] = pd.DataFrame()
        if "positions_df" not in st.session_state:
            st.session_state["positions_df"] = fetch_all_positions(clients)
        if "holdings_df" not in st.session_state:
            st.session_state["holdings_df"] = fetch_all_holdings(clients)
        if "funds" not in st.session_state:
            st.session_state["funds"] = fetch_funds_summary(clients)

    trades_df = st.session_state.get("trades_df", pd.DataFrame())
    # Always ensure P&L column exists (live APIs may not provide it)
    if not trades_df.empty and "pnl" not in trades_df.columns:
        trades_df = ensure_pnl_column(trades_df, force=True)
        st.session_state["trades_df"] = trades_df
    positions_df = st.session_state.get("positions_df", pd.DataFrame())
    holdings_df = st.session_state.get("holdings_df", pd.DataFrame())
    funds = st.session_state.get("funds", {})

    # Demo banner
    if use_demo:
        st.info("📌 **Demo Mode** — No broker connected. Showing sample data. "
                "Go to ⚙️ Settings to connect Zerodha or Dhan.")

    # Route pages
    if "Reconciliation" in page:
        page_reconciliation()
    elif "Dashboard" in page:
        page_dashboard(trades_df, positions_df, holdings_df, funds)
    elif "Trade Breakdown" in page:
        page_trade_breakdown(trades_df)
    elif "Trades" in page:
        page_trades(trades_df, clients)
    elif "Open Positions" in page:
        page_positions(positions_df, clients)
    elif "Carry Forward" in page:
        page_carry_forward(positions_df)
    elif "Investments" in page:
        page_investments(holdings_df, clients)
    elif "Analytics" in page:
        page_analytics(trades_df)
    elif "Behavioral" in page:
        page_behavioral(trades_df)
    elif "Risk Analysis" in page:
        page_risk(trades_df)
    elif "Tax Report" in page:
        page_tax_report(trades_df)
    elif "Settings" in page:
        page_settings()


if __name__ == "__main__":
    main()
