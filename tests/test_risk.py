"""Tests for utils/risk.py — Risk Normalization Engine."""


import pandas as pd
import pytest

from utils.risk import (
    compute_drawdown_analysis,
    compute_r_multiples,
    generate_risk_report,
    position_sizing_discipline,
    r_multiple_summary,
    risk_adjusted_returns,
    rolling_performance,
)


@pytest.fixture
def round_trips_for_risk():
    """Round-trip records with pnl for risk analysis."""
    return pd.DataFrame([
        {"symbol": "SYM1", "entry_date": "2026-03-03 10:00", "exit_date": "2026-03-03 11:00",
         "side": "long", "entry_price": 100, "exit_price": 110, "qty": 100, "pnl": 1000},
        {"symbol": "SYM2", "entry_date": "2026-03-03 12:00", "exit_date": "2026-03-03 13:00",
         "side": "long", "entry_price": 80, "exit_price": 75, "qty": 200, "pnl": -1000},
        {"symbol": "SYM3", "entry_date": "2026-03-04 10:00", "exit_date": "2026-03-04 11:00",
         "side": "long", "entry_price": 60, "exit_price": 70, "qty": 150, "pnl": 1500},
        {"symbol": "SYM4", "entry_date": "2026-03-04 12:00", "exit_date": "2026-03-04 13:00",
         "side": "long", "entry_price": 90, "exit_price": 85, "qty": 100, "pnl": -500},
        {"symbol": "SYM5", "entry_date": "2026-03-05 10:00", "exit_date": "2026-03-05 11:00",
         "side": "long", "entry_price": 50, "exit_price": 55, "qty": 200, "pnl": 1000},
    ])


class TestComputeRMultiples:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trips_for_risk):
        result = compute_r_multiples(round_trips_for_risk)
        assert isinstance(result, pd.DataFrame)
        if not result.empty:
            assert "r_multiple" in result.columns

    @pytest.mark.unit
    def test_empty_input(self):
        result = compute_r_multiples(pd.DataFrame())
        assert result.empty


class TestRMultipleSummary:

    @pytest.mark.unit
    def test_returns_dict(self, round_trips_for_risk):
        rt_with_r = compute_r_multiples(round_trips_for_risk)
        result = r_multiple_summary(rt_with_r)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        result = r_multiple_summary(pd.DataFrame())
        assert isinstance(result, dict)


class TestComputeDrawdownAnalysis:

    @pytest.mark.unit
    def test_returns_dict(self, round_trips_for_risk):
        result = compute_drawdown_analysis(round_trips_for_risk)
        assert isinstance(result, dict)
        assert "max_drawdown_abs" in result

    @pytest.mark.unit
    def test_empty_input(self):
        result = compute_drawdown_analysis(pd.DataFrame())
        assert isinstance(result, dict)
        assert result["max_drawdown_abs"] == 0


class TestRiskAdjustedReturns:

    @pytest.mark.unit
    def test_returns_dict(self, round_trips_for_risk):
        result = risk_adjusted_returns(round_trips_for_risk)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_has_sharpe_sortino(self, round_trips_for_risk):
        result = risk_adjusted_returns(round_trips_for_risk)
        assert "sharpe_ratio" in result
        assert "sortino_ratio" in result

    @pytest.mark.unit
    def test_empty_input(self):
        result = risk_adjusted_returns(pd.DataFrame())
        assert isinstance(result, dict)


class TestPositionSizingDiscipline:

    @pytest.mark.unit
    def test_returns_dict(self, round_trips_for_risk):
        result = position_sizing_discipline(round_trips_for_risk)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        result = position_sizing_discipline(pd.DataFrame())
        assert isinstance(result, dict)


class TestRollingPerformance:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trips_for_risk):
        result = rolling_performance(round_trips_for_risk)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = rolling_performance(pd.DataFrame())
        assert result.empty


class TestGenerateRiskReport:

    @pytest.mark.unit
    def test_returns_dict(self):
        trades_df = pd.DataFrame([
            {"trade_id": "A1", "trade_date": "2026-03-05 10:00", "symbol": "SYM1",
             "side": "BUY", "qty": 100, "price": 100, "segment": "F&O"},
            {"trade_id": "A2", "trade_date": "2026-03-05 11:00", "symbol": "SYM1",
             "side": "SELL", "qty": 100, "price": 110, "segment": "F&O"},
        ])
        daily_pnl_df = pd.DataFrame([
            {"date": "2026-03-05", "daily_pnl": 1000, "cumulative_pnl": 1000},
        ])
        report = generate_risk_report(trades_df, daily_pnl_df)
        assert isinstance(report, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        report = generate_risk_report(pd.DataFrame(), pd.DataFrame())
        assert isinstance(report, dict)
