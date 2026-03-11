"""Tests for utils/behavioral.py — Behavioral Analytics Engine."""

from datetime import datetime, timedelta

import pandas as pd
import pytest

from utils.behavioral import (
    build_round_trips,
    day_of_week_analysis,
    detect_lot_escalation,
    detect_overtrading,
    detect_revenge_trades,
    duration_analysis,
    generate_behavioral_report,
    post_outcome_behavior,
    streak_analysis,
    time_of_day_analysis,
)


@pytest.fixture
def round_trip_trades():
    """Trades across multiple times/days for behavioral analysis."""
    base = datetime(2026, 3, 3, 10, 0, 0)
    trades = []
    scenarios = [
        # day 0 morning: win
        (0, 0, "SYM1", "BUY",  100, 100),
        (0, 1, "SYM1", "SELL", 100, 110),
        # day 0 afternoon: loss
        (0, 4, "SYM2", "BUY",  200, 80),
        (0, 5, "SYM2", "SELL", 200, 75),
        # day 1 morning: win
        (1, 0, "SYM3", "BUY",  150, 60),
        (1, 1, "SYM3", "SELL", 150, 70),
        # day 1 afternoon: loss (potential revenge after morning win)
        (1, 3, "SYM4", "BUY",  300, 90),
        (1, 4, "SYM4", "SELL", 300, 85),
        # day 2: two quick trades (overtrading signal)
        (2, 0, "SYM5", "BUY",  100, 50),
        (2, 0.1, "SYM5", "SELL", 100, 52),
        (2, 0.2, "SYM6", "BUY",  100, 40),
        (2, 0.3, "SYM6", "SELL", 100, 42),
    ]
    for i, (day, hour_offset, sym, side, qty, price) in enumerate(scenarios):
        dt = base + timedelta(days=day, hours=hour_offset)
        trades.append({
            "trade_id": f"BH{i}", "trade_date": dt.isoformat(),
            "symbol": sym, "exchange": "NFO", "side": side,
            "qty": qty, "price": price, "broker": "Zerodha",
            "segment": "F&O", "order_id": f"BO{i}",
        })
    return pd.DataFrame(trades)


class TestBuildRoundTrips:

    @pytest.mark.unit
    def test_creates_round_trips(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        assert not rt.empty
        assert "pnl" in rt.columns
        assert "entry_date" in rt.columns
        assert "exit_date" in rt.columns

    @pytest.mark.unit
    def test_correct_pnl(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        # SYM1: buy 100@100, sell 100@110 → pnl=1000
        sym1 = rt[rt["symbol"] == "SYM1"]
        if not sym1.empty:
            assert sym1.iloc[0]["pnl"] == 1000.0

    @pytest.mark.unit
    def test_empty_df(self):
        assert build_round_trips(pd.DataFrame()).empty

    @pytest.mark.unit
    def test_date_range_filter(self, round_trip_trades):
        # Only day 1 trades
        rt = build_round_trips(round_trip_trades,
                               from_date="2026-03-04", to_date="2026-03-04")
        # Should include round trips whose EXIT is on day 1
        for _, row in rt.iterrows():
            assert pd.Timestamp(row["exit_date"]).date() == pd.Timestamp("2026-03-04").date()

    @pytest.mark.unit
    def test_has_duration(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        if not rt.empty:
            assert "duration_min" in rt.columns


class TestTimeOfDayAnalysis:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = time_of_day_analysis(rt)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = time_of_day_analysis(pd.DataFrame())
        assert result.empty


class TestDayOfWeekAnalysis:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = day_of_week_analysis(rt)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = day_of_week_analysis(pd.DataFrame())
        assert result.empty


class TestPostOutcomeBehavior:

    @pytest.mark.unit
    def test_returns_dict(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = post_outcome_behavior(rt)
        assert isinstance(result, dict)
        assert "after_win" in result
        assert "after_loss" in result


class TestDetectRevengeTrades:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = detect_revenge_trades(rt)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = detect_revenge_trades(pd.DataFrame())
        assert result.empty


class TestDetectLotEscalation:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = detect_lot_escalation(rt)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = detect_lot_escalation(pd.DataFrame())
        assert result.empty


class TestStreakAnalysis:

    @pytest.mark.unit
    def test_returns_dict(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = streak_analysis(rt)
        assert isinstance(result, dict)
        assert "max_win_streak" in result
        assert "max_loss_streak" in result

    @pytest.mark.unit
    def test_empty_input(self):
        result = streak_analysis(pd.DataFrame())
        assert isinstance(result, dict)


class TestDetectOvertrading:

    @pytest.mark.unit
    def test_returns_dataframe(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = detect_overtrading(rt)
        assert isinstance(result, pd.DataFrame)

    @pytest.mark.unit
    def test_empty_input(self):
        result = detect_overtrading(pd.DataFrame())
        assert result.empty


class TestDurationAnalysis:

    @pytest.mark.unit
    def test_returns_dict(self, round_trip_trades):
        rt = build_round_trips(round_trip_trades)
        result = duration_analysis(rt)
        assert isinstance(result, dict)

    @pytest.mark.unit
    def test_empty_input(self):
        result = duration_analysis(pd.DataFrame())
        assert isinstance(result, dict)


class TestGenerateBehavioralReport:

    @pytest.mark.unit
    def test_returns_dict(self, round_trip_trades):
        report = generate_behavioral_report(round_trip_trades)
        assert isinstance(report, dict)
        assert "round_trips" in report

    @pytest.mark.unit
    def test_empty_input(self):
        report = generate_behavioral_report(pd.DataFrame())
        assert isinstance(report, dict)
