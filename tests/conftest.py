"""Shared fixtures for the Trading Journal test suite."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

# Ensure the project root is on sys.path so imports work
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ── Trade DataFrame Fixtures ─────────────────────────────────────────

@pytest.fixture
def sample_trades_df():
    """Basic balanced F&O trades (buy_qty == sell_qty per symbol)."""
    return pd.DataFrame([
        {"trade_id": "T1", "trade_date": "2026-03-05 14:30:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "BUY", "qty": 100, "price": 150.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "O1",
         "instrument_type": "CE", "product": "", "order_type": "", "margin_type": "NRML"},
        {"trade_id": "T2", "trade_date": "2026-03-05 14:35:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "SELL", "qty": 100, "price": 160.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "O2",
         "instrument_type": "CE", "product": "", "order_type": "", "margin_type": "NRML"},
        {"trade_id": "T3", "trade_date": "2026-03-05 15:00:00", "symbol": "NIFTY2631024800PE",
         "exchange": "NFO", "side": "BUY", "qty": 200, "price": 80.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "O3",
         "instrument_type": "PE", "product": "", "order_type": "", "margin_type": "NRML"},
        {"trade_id": "T4", "trade_date": "2026-03-05 15:10:00", "symbol": "NIFTY2631024800PE",
         "exchange": "NFO", "side": "SELL", "qty": 200, "price": 75.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "O4",
         "instrument_type": "PE", "product": "", "order_type": "", "margin_type": "NRML"},
    ])


@pytest.fixture
def sample_commodity_trades_df():
    """MCX commodity trades for testing lot normalization and charges."""
    return pd.DataFrame([
        {"trade_id": "C1", "trade_date": "2026-03-05 18:00:00", "symbol": "CRUDEOIL26MARFUT",
         "exchange": "MCX", "side": "BUY", "qty": 300, "price": 5000.0,
         "broker": "Zerodha", "segment": "Commodity", "order_id": "CO1",
         "instrument_type": "FUT", "product": "", "order_type": "", "margin_type": "NRML"},
        {"trade_id": "C2", "trade_date": "2026-03-05 18:30:00", "symbol": "CRUDEOIL26MARFUT",
         "exchange": "MCX", "side": "SELL", "qty": 300, "price": 5012.0,
         "broker": "Zerodha", "segment": "Commodity", "order_id": "CO2",
         "instrument_type": "FUT", "product": "", "order_type": "", "margin_type": "NRML"},
    ])


@pytest.fixture
def sample_equity_trades_df():
    """Equity delivery trades for testing equity-specific charges."""
    return pd.DataFrame([
        {"trade_id": "E1", "trade_date": "2026-03-05 10:00:00", "symbol": "RELIANCE",
         "exchange": "NSE", "side": "BUY", "qty": 10, "price": 2500.0,
         "broker": "Zerodha", "segment": "Equity", "order_id": "EO1",
         "instrument_type": "EQ", "product": "CNC", "order_type": "MARKET", "margin_type": "CNC"},
        {"trade_id": "E2", "trade_date": "2026-03-05 14:00:00", "symbol": "RELIANCE",
         "exchange": "NSE", "side": "SELL", "qty": 10, "price": 2550.0,
         "broker": "Zerodha", "segment": "Equity", "order_id": "EO2",
         "instrument_type": "EQ", "product": "CNC", "order_type": "MARKET", "margin_type": "CNC"},
    ])


@pytest.fixture
def partial_fills_df():
    """Partial fills sharing the same order_id — for merge_partial_fills tests."""
    return pd.DataFrame([
        {"trade_id": "PF1", "trade_date": "2026-03-05 14:30:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "BUY", "qty": 50, "price": 148.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "ORD1"},
        {"trade_id": "PF2", "trade_date": "2026-03-05 14:30:01", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "BUY", "qty": 30, "price": 149.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "ORD1"},
        {"trade_id": "PF3", "trade_date": "2026-03-05 14:30:02", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "BUY", "qty": 20, "price": 150.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "ORD1"},
        {"trade_id": "PF4", "trade_date": "2026-03-05 15:00:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "SELL", "qty": 100, "price": 160.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "ORD2"},
    ])


@pytest.fixture
def empty_trades_df():
    """Empty DataFrame with standard trade columns."""
    return pd.DataFrame(columns=[
        "trade_id", "trade_date", "symbol", "exchange", "side",
        "qty", "price", "broker", "segment", "order_id",
    ])


@pytest.fixture
def multi_day_trades_df():
    """Trades spanning multiple days for daily P&L / KPI tests."""
    base = datetime(2026, 3, 3, 10, 0, 0)
    trades = []
    for i, (day_offset, sym, side, qty, price) in enumerate([
        (0, "NIFTY2631024500CE", "BUY",  100, 150),
        (0, "NIFTY2631024500CE", "SELL", 100, 155),
        (1, "NIFTY2631024800PE", "BUY",  200, 80),
        (1, "NIFTY2631024800PE", "SELL", 200, 70),
        (2, "NIFTY2631025000CE", "BUY",  150, 60),
        (2, "NIFTY2631025000CE", "SELL", 150, 65),
    ]):
        trades.append({
            "trade_id": f"MD{i}",
            "trade_date": (base + timedelta(days=day_offset, hours=i)).isoformat(),
            "symbol": sym, "exchange": "NFO",
            "side": side, "qty": qty, "price": price,
            "broker": "Zerodha", "segment": "F&O", "order_id": f"MO{i}",
        })
    return pd.DataFrame(trades)


@pytest.fixture
def open_position_trades_df():
    """Trades with unmatched buy (open position) for carry-forward tests."""
    return pd.DataFrame([
        {"trade_id": "OP1", "trade_date": "2026-03-05 10:00:00", "symbol": "NIFTY26APR24500CE",
         "exchange": "NFO", "side": "BUY", "qty": 100, "price": 150.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "OPO1"},
        {"trade_id": "OP2", "trade_date": "2026-03-05 11:00:00", "symbol": "NIFTY26APR24500CE",
         "exchange": "NFO", "side": "BUY", "qty": 50, "price": 152.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "OPO2"},
        {"trade_id": "OP3", "trade_date": "2026-03-05 14:00:00", "symbol": "NIFTY26APR24500CE",
         "exchange": "NFO", "side": "SELL", "qty": 100, "price": 160.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "OPO3"},
    ])


# ── Database Fixtures ─────────────────────────────────────────────────

@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    """Redirect trade_store DB to a temp directory for isolation."""
    db_path = tmp_path / "test_journal.db"
    monkeypatch.setattr("utils.trade_store.DB_PATH", db_path)
    from utils.trade_store import init_db
    init_db()
    return db_path


# ── Console Raw Data Fixtures ─────────────────────────────────────────

@pytest.fixture
def raw_console_trades():
    """Raw Console tradebook API response (before standardization)."""
    return pd.DataFrame([
        {"trade_id": "RT1", "trade_date": "2026-03-05", "order_execution_time": "2026-03-05 14:30:00",
         "tradingsymbol": "NIFTY2631024500CE", "exchange": "NSE", "segment": "FO",
         "trade_type": "buy", "quantity": 100, "price": 150.0,
         "instrument_type": "CE", "order_id": "RO1"},
        {"trade_id": "RT2", "trade_date": "2026-03-05", "order_execution_time": "2026-03-05 14:35:00",
         "tradingsymbol": "NIFTY2631024500CE", "exchange": "NSE", "segment": "FO",
         "trade_type": "sell", "quantity": 100, "price": 160.0,
         "instrument_type": "CE", "order_id": "RO2"},
        {"trade_id": "RT3", "trade_date": "2026-03-05", "order_execution_time": "2026-03-05 18:00:00",
         "tradingsymbol": "CRUDEOIL26MARFUT", "exchange": "MCX", "segment": "COM",
         "trade_type": "buy", "quantity": 3, "price": 5000.0,
         "instrument_type": "FUT", "order_id": "RO3"},
        {"trade_id": "RT4", "trade_date": "2026-03-05", "order_execution_time": "2026-03-05 18:30:00",
         "tradingsymbol": "CRUDEOIL26MARFUT", "exchange": "MCX", "segment": "COM",
         "trade_type": "sell", "quantity": 3, "price": 5012.0,
         "instrument_type": "FUT", "order_id": "RO4"},
    ])


# ── Config Fixtures ───────────────────────────────────────────────────

@pytest.fixture
def tmp_config(tmp_path, monkeypatch):
    """Redirect config.py to a temp config file."""
    cfg_file = tmp_path / "credentials.yaml"
    monkeypatch.setattr("config.CONFIG_FILE", str(cfg_file))
    return cfg_file
