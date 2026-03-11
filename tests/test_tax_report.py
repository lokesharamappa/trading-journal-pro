"""Tests for utils/tax_report.py — Tax & Audit Reporting."""

from datetime import date

import pandas as pd
import pytest

from utils.tax_report import (
    compute_business_income_summary,
    compute_fno_turnover,
    compute_intraday_turnover,
    get_current_fy,
    get_financial_year,
    get_fy_dates,
    monthly_pnl_breakdown,
)

# ═══════════════════════════════════════════════════════════════════════
# Financial year helpers
# ═══════════════════════════════════════════════════════════════════════

class TestGetFinancialYear:

    @pytest.mark.unit
    def test_after_april(self):
        # June 2025 → FY 2025-26
        fy = get_financial_year(date(2025, 6, 15))
        assert fy == "FY 2025-26"

    @pytest.mark.unit
    def test_before_april(self):
        # February 2026 → FY 2025-26
        fy = get_financial_year(date(2026, 2, 15))
        assert fy == "FY 2025-26"

    @pytest.mark.unit
    def test_april_first(self):
        # April 1, 2026 → FY 2026-27
        fy = get_financial_year(date(2026, 4, 1))
        assert fy == "FY 2026-27"

    @pytest.mark.unit
    def test_march_last(self):
        # March 31, 2026 → FY 2025-26
        fy = get_financial_year(date(2026, 3, 31))
        assert fy == "FY 2025-26"


class TestGetFyDates:

    @pytest.mark.unit
    def test_fy_2025_26(self):
        start, end = get_fy_dates("2025-26")
        assert start == date(2025, 4, 1)
        assert end == date(2026, 3, 31)

    @pytest.mark.unit
    def test_fy_2026_27(self):
        start, end = get_fy_dates("2026-27")
        assert start == date(2026, 4, 1)
        assert end == date(2027, 3, 31)


class TestGetCurrentFy:

    @pytest.mark.unit
    def test_returns_string(self):
        fy = get_current_fy()
        assert isinstance(fy, str)
        assert "-" in fy


# ═══════════════════════════════════════════════════════════════════════
# F&O turnover
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def fno_trades():
    return pd.DataFrame([
        {"trade_id": "F1", "trade_date": "2026-03-05 10:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "BUY", "qty": 100, "price": 150.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "FO1"},
        {"trade_id": "F2", "trade_date": "2026-03-05 11:00", "symbol": "NIFTY2631024500CE",
         "exchange": "NFO", "side": "SELL", "qty": 100, "price": 160.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "FO2"},
        {"trade_id": "F3", "trade_date": "2026-03-05 12:00", "symbol": "NIFTY2631024800PE",
         "exchange": "NFO", "side": "BUY", "qty": 200, "price": 80.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "FO3"},
        {"trade_id": "F4", "trade_date": "2026-03-05 13:00", "symbol": "NIFTY2631024800PE",
         "exchange": "NFO", "side": "SELL", "qty": 200, "price": 75.0,
         "broker": "Zerodha", "segment": "F&O", "order_id": "FO4"},
    ])


class TestComputeFnoTurnover:

    @pytest.mark.unit
    def test_returns_dict(self, fno_trades):
        result = compute_fno_turnover(fno_trades)
        assert isinstance(result, dict)
        assert "absolute_profit" in result or "turnover" in result

    @pytest.mark.unit
    def test_empty_input(self):
        result = compute_fno_turnover(pd.DataFrame())
        assert isinstance(result, dict)


class TestComputeIntradayTurnover:

    @pytest.mark.unit
    def test_returns_dict(self, fno_trades):
        result = compute_intraday_turnover(fno_trades)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        result = compute_intraday_turnover(pd.DataFrame())
        assert isinstance(result, dict)


# ═══════════════════════════════════════════════════════════════════════
# Business income summary
# ═══════════════════════════════════════════════════════════════════════

class TestComputeBusinessIncomeSummary:

    @pytest.mark.unit
    def test_returns_dict(self, fno_trades):
        result = compute_business_income_summary(fno_trades)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        result = compute_business_income_summary(pd.DataFrame())
        assert isinstance(result, dict)


# ═══════════════════════════════════════════════════════════════════════
# Monthly P&L breakdown
# ═══════════════════════════════════════════════════════════════════════

class TestMonthlyPnlBreakdown:

    @pytest.mark.unit
    def test_returns_dataframe(self, fno_trades):
        result = monthly_pnl_breakdown(fno_trades)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = monthly_pnl_breakdown(pd.DataFrame())
        assert isinstance(result, pd.DataFrame)
