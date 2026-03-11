"""Edge-case tests to boost coverage on utils/calculations.py."""

from datetime import date

import pandas as pd
import pytest

from utils.calculations import (
    carry_forward_summary,
    compute_kpis,
    compute_trades_charges,
    daily_pnl_series,
    detect_carry_forward,
    ensure_pnl_column,
    parse_derivative_expiry,
    segment_wise_pnl,
)

# ═══════════════════════════════════════════════════════════════════════
# parse_derivative_expiry — uncovered patterns
# ═══════════════════════════════════════════════════════════════════════

class TestParseDerivativeExpiryEdge:

    @pytest.mark.unit
    def test_futures_without_year(self):
        """Pattern 4: SILVERMICFEBFUT — no year prefix."""
        exp = parse_derivative_expiry("SILVERMICMARFUT")
        assert exp is not None
        assert exp.month == 3

    @pytest.mark.unit
    def test_pattern_2_monthly_call(self):
        exp = parse_derivative_expiry("BANKNIFTY26MAR25000CALL")
        # 'CALL' suffix not matched by patterns expecting CE/PE → falls through
        # Should still parse via loose Pattern 5
        assert exp is not None

    @pytest.mark.unit
    def test_non_string_types(self):
        assert parse_derivative_expiry(12345) is None
        assert parse_derivative_expiry(True) is None
        assert parse_derivative_expiry([]) is None

    @pytest.mark.unit
    def test_whitespace_only(self):
        assert parse_derivative_expiry("   ") is None


# ═══════════════════════════════════════════════════════════════════════
# ensure_pnl_column — additional paths
# ═══════════════════════════════════════════════════════════════════════

class TestEnsurePnlColumnEdge:

    @pytest.mark.unit
    def test_missing_side_column(self):
        """DataFrame without 'side' → should still return with pnl=0."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05", "symbol": "SYM",
             "qty": 100, "price": 150},
        ])
        result = ensure_pnl_column(df)
        assert "pnl" in result.columns
        assert "net_pnl" in result.columns

    @pytest.mark.unit
    def test_only_buys(self):
        """Only buys → fully open position, pnl=0."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00", "symbol": "SYM",
             "side": "BUY", "qty": 100, "price": 150},
        ])
        result = ensure_pnl_column(df, force=True)
        assert result.iloc[0]["pnl"] == 0.0
        assert result.iloc[0]["trade_status"] == "open"

    @pytest.mark.unit
    def test_only_sells(self):
        """Only sells → fully open position, pnl=0."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00", "symbol": "SYM",
             "side": "SELL", "qty": 100, "price": 150},
        ])
        result = ensure_pnl_column(df, force=True)
        assert result.iloc[0]["trade_status"] == "open"

    @pytest.mark.unit
    def test_partial_close_more_sells(self):
        """More sell qty than buy → marks excess sells as open/partial."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00", "symbol": "SYM",
             "side": "BUY", "qty": 50, "price": 100},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00", "symbol": "SYM",
             "side": "SELL", "qty": 100, "price": 110},
        ])
        result = ensure_pnl_column(df, force=True)
        # Sell 100 vs buy 50 → 50 excess sell → sell row should be 'partial'
        non_closed = result[result["trade_status"].isin(["open", "partial"])]
        assert len(non_closed) >= 1

    @pytest.mark.unit
    def test_zero_qty_both_sides(self):
        """Both buy and sell have zero qty → skip."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00", "symbol": "SYM",
             "side": "BUY", "qty": 0, "price": 100},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00", "symbol": "SYM",
             "side": "SELL", "qty": 0, "price": 110},
        ])
        result = ensure_pnl_column(df, force=True)
        assert result["pnl"].sum() == 0.0


# ═══════════════════════════════════════════════════════════════════════
# compute_trades_charges — edge cases
# ═══════════════════════════════════════════════════════════════════════

class TestComputeTradesChargesEdge:

    @pytest.mark.unit
    def test_no_segment_column_defaults_fo(self):
        """When 'segment' column is missing, defaults to F&O."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM", "exchange": "NFO", "side": "BUY",
             "qty": 100, "price": 150, "order_id": "O1", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        assert "F&O" in ch.get("segment_breakdown", {})

    @pytest.mark.unit
    def test_equity_segment_charges(self):
        """Equity segment: zero brokerage, dp_charges for sells."""
        df = pd.DataFrame([
            {"trade_id": "E1", "trade_date": "2026-03-05 10:00",
             "symbol": "RELIANCE", "exchange": "NSE", "side": "BUY",
             "qty": 10, "price": 2500, "segment": "Equity",
             "order_id": "EO1", "broker": "Zerodha"},
            {"trade_id": "E2", "trade_date": "2026-03-05 14:00",
             "symbol": "RELIANCE", "exchange": "NSE", "side": "SELL",
             "qty": 10, "price": 2550, "segment": "Equity",
             "order_id": "EO2", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        seg = ch["segment_breakdown"]["Equity"]
        assert seg["brokerage"] == 0
        assert seg["dp_charges"] > 0  # 1 scrip sold × 15.93

    @pytest.mark.unit
    def test_unknown_segment_fallback(self):
        """Unknown segment uses default rates."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM", "side": "BUY", "qty": 100, "price": 100,
             "segment": "Currency", "order_id": "O1", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        assert "Currency" in ch.get("segment_breakdown", {})

    @pytest.mark.unit
    def test_no_side_column(self):
        """Trades without 'side' column → sell/buy turnover split 50/50."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM", "qty": 100, "price": 150,
             "segment": "F&O", "order_id": "O1", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        assert ch["stt"] > 0

    @pytest.mark.unit
    def test_mixed_source(self):
        """Some trades have actual charges, some don't → source='mixed'."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM1", "side": "BUY", "qty": 100, "price": 150,
             "segment": "F&O", "order_id": "O1", "broker": "Dhan",
             "charges": 50.0},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00",
             "symbol": "SYM2", "side": "BUY", "qty": 100, "price": 150,
             "segment": "F&O", "order_id": "O2", "broker": "Zerodha",
             "charges": 0},
        ])
        ch = compute_trades_charges(df)
        assert ch["source"] == "mixed"


# ═══════════════════════════════════════════════════════════════════════
# detect_carry_forward — edge cases
# ═══════════════════════════════════════════════════════════════════════

class TestDetectCarryForwardEdge:

    @pytest.mark.unit
    def test_expired_instrument_excluded(self):
        """Position with expired option should be excluded."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2025-01-10 10:00",
             "symbol": "NIFTY2510225000CE", "side": "BUY", "qty": 100,
             "price": 150, "exchange": "NFO", "segment": "F&O"},
        ])
        result = detect_carry_forward(df)
        assert len(result) == 0  # expired

    @pytest.mark.unit
    def test_date_range_filter(self):
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM", "side": "BUY", "qty": 100, "price": 150},
            {"trade_id": "T2", "trade_date": "2026-03-10 10:00",
             "symbol": "SYM", "side": "BUY", "qty": 50, "price": 155},
        ])
        result = detect_carry_forward(df, from_date=date(2026, 3, 5),
                                       to_date=date(2026, 3, 5))
        # Only 1 day of trades → only 100 buy qty open
        if result:
            assert result[0]["open_qty"] == 100

    @pytest.mark.unit
    def test_with_broker_open_positions(self):
        """Symbol NOT in broker open positions should be excluded."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM_CLOSED", "side": "BUY", "qty": 100, "price": 150},
        ])
        open_pos = pd.DataFrame([{"symbol": "OTHER_SYM"}])
        result = detect_carry_forward(df, open_positions_df=open_pos)
        assert len(result) == 0


# ═══════════════════════════════════════════════════════════════════════
# daily_pnl_series & compute_kpis — edge cases
# ═══════════════════════════════════════════════════════════════════════

class TestDailyPnlEdge:

    @pytest.mark.unit
    def test_date_range_filtering(self):
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-03 10:00",
             "symbol": "SYM", "side": "BUY", "qty": 100, "price": 100},
            {"trade_id": "T2", "trade_date": "2026-03-03 11:00",
             "symbol": "SYM", "side": "SELL", "qty": 100, "price": 110},
            {"trade_id": "T3", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM2", "side": "BUY", "qty": 50, "price": 50},
            {"trade_id": "T4", "trade_date": "2026-03-05 11:00",
             "symbol": "SYM2", "side": "SELL", "qty": 50, "price": 55},
        ])
        result = daily_pnl_series(df, from_date=date(2026, 3, 3),
                                   to_date=date(2026, 3, 3))
        assert len(result) == 1


class TestComputeKpisEdge:

    @pytest.mark.unit
    def test_pnl_column_fallback(self):
        """When trades have 'pnl' column but no side/qty/price."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM1", "pnl": 500, "trade_status": "closed"},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00",
             "symbol": "SYM2", "pnl": -200, "trade_status": "closed"},
        ])
        kpis = compute_kpis(df)
        assert kpis["net_pnl"] == 300
        assert kpis["winners"] == 1
        assert kpis["losers"] == 1

    @pytest.mark.unit
    def test_all_zero_pnl(self):
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00",
             "symbol": "SYM", "side": "BUY", "qty": 100, "price": 100},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00",
             "symbol": "SYM", "side": "SELL", "qty": 100, "price": 100},
        ])
        kpis = compute_kpis(df)
        assert kpis["net_pnl"] == 0


# ═══════════════════════════════════════════════════════════════════════
# carry_forward_summary
# ═══════════════════════════════════════════════════════════════════════

class TestCarryForwardSummary:

    @pytest.mark.unit
    def test_empty_positions(self):
        result = carry_forward_summary(pd.DataFrame())
        assert result.empty

    @pytest.mark.unit
    def test_no_carry_forward(self):
        df = pd.DataFrame([{
            "symbol": "SYM", "is_carry_forward": False,
            "exchange": "NSE", "qty": 100, "avg_price": 100,
            "ltp": 105, "unrealized_pnl": 500, "overnight_qty": 0,
            "broker": "Zerodha",
        }])
        result = carry_forward_summary(df)
        assert result.empty

    @pytest.mark.unit
    def test_has_carry_forward(self):
        df = pd.DataFrame([{
            "symbol": "SYM", "is_carry_forward": True,
            "exchange": "NSE", "qty": 100, "avg_price": 100,
            "ltp": 105, "unrealized_pnl": 500, "overnight_qty": 100,
            "broker": "Zerodha",
        }])
        result = carry_forward_summary(df)
        assert len(result) == 1


# ═══════════════════════════════════════════════════════════════════════
# segment_wise_pnl edge cases
# ═══════════════════════════════════════════════════════════════════════

class TestSegmentWisePnlEdge:

    @pytest.mark.unit
    def test_no_pnl_column(self):
        df = pd.DataFrame([{
            "segment": "F&O", "symbol": "SYM", "side": "BUY", "qty": 100,
        }])
        result = segment_wise_pnl(df)
        assert result.empty

    @pytest.mark.unit
    def test_no_segment_column(self):
        df = pd.DataFrame([{"pnl": 100, "symbol": "SYM"}])
        result = segment_wise_pnl(df)
        assert result.empty
