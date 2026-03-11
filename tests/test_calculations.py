"""Tests for utils/calculations.py — P&L, charges, KPIs, formatting."""

from datetime import date

import pandas as pd
import pytest

from utils.calculations import (
    _last_thursday,
    _matched_pnl,
    calculate_charges,
    calculate_drawdown_series,
    compute_kpis,
    compute_trades_charges,
    daily_pnl_series,
    detect_carry_forward,
    ensure_pnl_column,
    fifo_realized_pnl,
    format_indian_number,
    format_rupee,
    merge_partial_fills,
    parse_derivative_expiry,
    segment_wise_pnl,
)

# ═══════════════════════════════════════════════════════════════════════
# parse_derivative_expiry
# ═══════════════════════════════════════════════════════════════════════

class TestParseDerivativeExpiry:
    """Test derivative symbol → expiry date parsing."""

    @pytest.mark.unit
    def test_weekly_option(self):
        # NIFTY2630225350CE → year=26, month=3(Mar), day=02
        exp = parse_derivative_expiry("NIFTY2630225350CE")
        assert exp == date(2026, 3, 2)

    @pytest.mark.unit
    def test_weekly_option_october(self):
        # Month code 'O' = October
        exp = parse_derivative_expiry("NIFTY26O0225000CE")
        assert exp == date(2026, 10, 2)

    @pytest.mark.unit
    def test_weekly_option_november(self):
        exp = parse_derivative_expiry("BANKNIFTY26N0524000PE")
        assert exp == date(2026, 11, 5)

    @pytest.mark.unit
    def test_weekly_option_december(self):
        exp = parse_derivative_expiry("NIFTY26D1025000CE")
        assert exp == date(2026, 12, 10)

    @pytest.mark.unit
    def test_monthly_option(self):
        # NIFTY26FEB25500PE → last Thursday of Feb 2026
        exp = parse_derivative_expiry("NIFTY26FEB25500PE")
        assert exp == _last_thursday(2026, 2)

    @pytest.mark.unit
    def test_futures_with_year(self):
        # SILVERMIC26FEBFUT → last Thursday of Feb 2026
        exp = parse_derivative_expiry("SILVERMIC26FEBFUT")
        assert exp == _last_thursday(2026, 2)

    @pytest.mark.unit
    def test_futures_crudeoil(self):
        exp = parse_derivative_expiry("CRUDEOIL26MARFUT")
        assert exp == _last_thursday(2026, 3)

    @pytest.mark.unit
    def test_loose_format(self):
        # Embedded YY+MMM anywhere in symbol
        exp = parse_derivative_expiry("SOMETHING26MAR")
        assert exp == _last_thursday(2026, 3)

    @pytest.mark.unit
    def test_none_for_invalid(self):
        assert parse_derivative_expiry("") is None
        assert parse_derivative_expiry("RELIANCE") is None
        assert parse_derivative_expiry(None) is None
        assert parse_derivative_expiry(123) is None

    @pytest.mark.unit
    def test_spaces_stripped(self):
        exp = parse_derivative_expiry("  NIFTY26MARFUT  ")
        assert exp == _last_thursday(2026, 3)


class TestLastThursday:
    @pytest.mark.unit
    def test_known_months(self):
        # March 2026: last Thursday is 26th
        assert _last_thursday(2026, 3) == date(2026, 3, 26)
        # February 2026: last Thursday is 26th
        assert _last_thursday(2026, 2) == date(2026, 2, 26)

    @pytest.mark.unit
    def test_december(self):
        lt = _last_thursday(2026, 12)
        assert lt.weekday() == 3  # Thursday
        assert lt.month == 12


# ═══════════════════════════════════════════════════════════════════════
# fifo_realized_pnl
# ═══════════════════════════════════════════════════════════════════════

class TestFifoRealizedPnl:

    @pytest.mark.unit
    def test_basic_profit(self, sample_trades_df):
        # NIFTY2631024500CE: buy 100@150, sell 100@160 → pnl = 1000
        sym_df = sample_trades_df[sample_trades_df["symbol"] == "NIFTY2631024500CE"]
        pnl = fifo_realized_pnl(sym_df)
        assert pnl == 1000.0

    @pytest.mark.unit
    def test_basic_loss(self, sample_trades_df):
        # NIFTY2631024800PE: buy 200@80, sell 200@75 → pnl = -1000
        sym_df = sample_trades_df[sample_trades_df["symbol"] == "NIFTY2631024800PE"]
        pnl = fifo_realized_pnl(sym_df)
        assert pnl == -1000.0

    @pytest.mark.unit
    def test_empty_df(self, empty_trades_df):
        assert fifo_realized_pnl(empty_trades_df) == 0.0

    @pytest.mark.unit
    def test_partial_close(self):
        """Buy 100, sell 60 → only 60 matched → pnl on 60 qty."""
        df = pd.DataFrame([
            {"side": "BUY", "qty": 100, "price": 100.0, "trade_date": "2026-03-05 10:00"},
            {"side": "SELL", "qty": 60, "price": 110.0, "trade_date": "2026-03-05 11:00"},
        ])
        pnl = fifo_realized_pnl(df)
        assert pnl == 60 * (110 - 100)  # 600

    @pytest.mark.unit
    def test_multiple_buys_fifo_order(self):
        """FIFO: first buy matched with first sell."""
        df = pd.DataFrame([
            {"side": "BUY", "qty": 50, "price": 100.0, "trade_date": "2026-03-05 10:00"},
            {"side": "BUY", "qty": 50, "price": 200.0, "trade_date": "2026-03-05 10:05"},
            {"side": "SELL", "qty": 100, "price": 150.0, "trade_date": "2026-03-05 11:00"},
        ])
        # FIFO: 50@100 matched → 50*(150-100)=2500, 50@200 matched → 50*(150-200)=-2500
        pnl = fifo_realized_pnl(df)
        assert pnl == 0.0

    @pytest.mark.unit
    def test_zero_qty_ignored(self):
        df = pd.DataFrame([
            {"side": "BUY", "qty": 0, "price": 100.0, "trade_date": "2026-03-05 10:00"},
            {"side": "SELL", "qty": 0, "price": 110.0, "trade_date": "2026-03-05 11:00"},
        ])
        assert fifo_realized_pnl(df) == 0.0


# ═══════════════════════════════════════════════════════════════════════
# _matched_pnl (aggregate fallback)
# ═══════════════════════════════════════════════════════════════════════

class TestMatchedPnl:
    @pytest.mark.unit
    def test_fully_closed(self):
        assert _matched_pnl(100, 100, 10000, 11000) == 1000.0

    @pytest.mark.unit
    def test_zero_both(self):
        assert _matched_pnl(0, 0, 0, 0) == 0.0

    @pytest.mark.unit
    def test_partial_match(self):
        # buy 100 @ avg 100, sell 60 @ avg 110 → matched=60, pnl=60*(110-100)=600
        pnl = _matched_pnl(100, 60, 10000, 6600)
        assert pnl == 600.0

    @pytest.mark.unit
    def test_no_match(self):
        assert _matched_pnl(100, 0, 10000, 0) == 0.0


# ═══════════════════════════════════════════════════════════════════════
# merge_partial_fills
# ═══════════════════════════════════════════════════════════════════════

class TestMergePartialFills:

    @pytest.mark.unit
    def test_merges_same_order_id(self, partial_fills_df):
        merged = merge_partial_fills(partial_fills_df)
        # ORD1 had 3 fills (50+30+20=100), ORD2 had 1 fill
        assert len(merged) == 2
        ord1 = merged[merged["order_id"] == "ORD1"]
        assert len(ord1) == 1
        assert ord1.iloc[0]["qty"] == 100
        # VWAP: (50*148 + 30*149 + 20*150) / 100 = 14870/100 = 148.70
        assert ord1.iloc[0]["price"] == 148.7

    @pytest.mark.unit
    def test_empty_df_unchanged(self, empty_trades_df):
        result = merge_partial_fills(empty_trades_df)
        assert result.empty

    @pytest.mark.unit
    def test_no_order_id_column(self):
        df = pd.DataFrame([{"trade_id": "X", "qty": 10, "price": 100}])
        result = merge_partial_fills(df)
        assert len(result) == 1

    @pytest.mark.unit
    def test_empty_order_ids_preserved(self):
        """Rows with empty order_id should NOT be merged."""
        df = pd.DataFrame([
            {"trade_id": "A", "order_id": "", "qty": 50, "price": 100,
             "symbol": "SYM", "side": "BUY"},
            {"trade_id": "B", "order_id": "", "qty": 50, "price": 100,
             "symbol": "SYM", "side": "BUY"},
        ])
        result = merge_partial_fills(df)
        assert len(result) == 2  # not merged

    @pytest.mark.unit
    def test_single_fill_orders_unchanged(self, sample_trades_df):
        """Orders with only one fill remain untouched."""
        result = merge_partial_fills(sample_trades_df)
        assert len(result) == len(sample_trades_df)

    @pytest.mark.unit
    def test_charges_summed(self):
        df = pd.DataFrame([
            {"trade_id": "X1", "order_id": "O1", "qty": 50, "price": 100,
             "trade_date": "2026-03-05 10:00", "charges": 10.5,
             "symbol": "SYM", "side": "BUY"},
            {"trade_id": "X2", "order_id": "O1", "qty": 50, "price": 102,
             "trade_date": "2026-03-05 10:01", "charges": 10.5,
             "symbol": "SYM", "side": "BUY"},
        ])
        result = merge_partial_fills(df)
        merged_row = result[result["order_id"] == "O1"].iloc[0]
        assert merged_row["charges"] == 21.0


# ═══════════════════════════════════════════════════════════════════════
# ensure_pnl_column
# ═══════════════════════════════════════════════════════════════════════

class TestEnsurePnlColumn:

    @pytest.mark.unit
    def test_basic_pnl_added(self, sample_trades_df):
        result = ensure_pnl_column(sample_trades_df)
        assert "pnl" in result.columns
        assert "trade_status" in result.columns

    @pytest.mark.unit
    def test_balanced_positions_closed(self, sample_trades_df):
        result = ensure_pnl_column(sample_trades_df)
        assert (result["trade_status"] == "closed").all()

    @pytest.mark.unit
    def test_pnl_values_correct(self, sample_trades_df):
        result = ensure_pnl_column(sample_trades_df, force=True)
        total_pnl = result["pnl"].sum()
        # CE: 100*(160-150)=1000, PE: 200*(75-80)=-1000 → net=0
        assert total_pnl == 0.0

    @pytest.mark.unit
    def test_open_positions_marked(self, open_position_trades_df):
        result = ensure_pnl_column(open_position_trades_df)
        # 150 buy, 100 sell → 50 unmatched buy
        open_rows = result[result["trade_status"] == "open"]
        assert len(open_rows) > 0

    @pytest.mark.unit
    def test_empty_df(self, empty_trades_df):
        result = ensure_pnl_column(empty_trades_df)
        assert result.empty

    @pytest.mark.unit
    def test_force_recompute(self, sample_trades_df):
        df = sample_trades_df.copy()
        df["pnl"] = 999.0
        result = ensure_pnl_column(df, force=True)
        assert not (result["pnl"] == 999.0).all()

    @pytest.mark.unit
    def test_skip_if_pnl_exists(self, sample_trades_df):
        df = sample_trades_df.copy()
        df["pnl"] = 42.0
        result = ensure_pnl_column(df, force=False)
        assert (result["pnl"] == 42.0).all()


# ═══════════════════════════════════════════════════════════════════════
# calculate_charges (standalone function)
# ═══════════════════════════════════════════════════════════════════════

class TestCalculateCharges:

    @pytest.mark.unit
    def test_fo_charges_structure(self):
        ch = calculate_charges(100000, segment="F&O", sell_turnover=50000,
                               buy_turnover=50000, num_orders=5)
        assert "brokerage" in ch
        assert "stt" in ch
        assert "gst" in ch
        assert "total" in ch
        assert ch["total"] > 0

    @pytest.mark.unit
    def test_brokerage_cap(self):
        # 1 order × 20 = 20
        ch = calculate_charges(100000, segment="F&O", num_orders=1)
        assert ch["brokerage"] == 20.0

    @pytest.mark.unit
    def test_equity_zero_brokerage(self):
        ch = calculate_charges(100000, segment="Equity", sell_turnover=50000,
                               buy_turnover=50000)
        assert ch["brokerage"] == 0

    @pytest.mark.unit
    def test_commodity_has_ipft(self):
        ch = calculate_charges(100000, segment="Commodity",
                               sell_turnover=50000, buy_turnover=50000)
        assert ch["ipft"] > 0

    @pytest.mark.unit
    def test_gst_is_18_percent(self):
        ch = calculate_charges(1000000, segment="F&O", num_orders=5,
                               sell_turnover=500000, buy_turnover=500000)
        gst_base = ch["brokerage"] + ch["exchange_txn"] + ch["sebi"] + ch["clearing"]
        expected_gst = round(gst_base * 0.18, 2)
        assert ch["gst"] == expected_gst

    @pytest.mark.unit
    def test_default_split_turnover(self):
        """When sell/buy turnover not specified, uses 50/50 split."""
        ch = calculate_charges(100000, segment="F&O", num_orders=1)
        assert ch["stt"] > 0  # calculated on sell_turnover = 50000


# ═══════════════════════════════════════════════════════════════════════
# compute_trades_charges (from DataFrame)
# ═══════════════════════════════════════════════════════════════════════

class TestComputeTradesCharges:

    @pytest.mark.unit
    def test_fo_segment_detected(self, sample_trades_df):
        ch = compute_trades_charges(sample_trades_df)
        assert "F&O" in ch.get("segment_breakdown", {})

    @pytest.mark.unit
    def test_commodity_segment_detected(self, sample_commodity_trades_df):
        ch = compute_trades_charges(sample_commodity_trades_df)
        assert "Commodity" in ch.get("segment_breakdown", {})

    @pytest.mark.unit
    def test_empty_df_returns_zero(self, empty_trades_df):
        ch = compute_trades_charges(empty_trades_df)
        assert ch["total"] == 0

    @pytest.mark.unit
    def test_order_count_by_order_id(self, sample_trades_df):
        ch = compute_trades_charges(sample_trades_df)
        # 4 distinct order_ids → 4 orders
        assert ch["num_orders"] == 4

    @pytest.mark.unit
    def test_order_count_time_clustering(self):
        """When order_id is empty, uses time-proximity clustering."""
        trades = []
        # 2 orders: fills at t=0,1,2 (same order) and t=120 (new order)
        for i, ts in enumerate(["2026-03-05 14:30:00", "2026-03-05 14:30:10",
                                 "2026-03-05 14:30:20", "2026-03-05 14:32:01"]):
            trades.append({
                "trade_id": f"T{i}", "trade_date": ts,
                "symbol": "NIFTY2631024500CE", "exchange": "NFO",
                "side": "BUY", "qty": 25, "price": 150.0,
                "broker": "Zerodha", "segment": "F&O", "order_id": "",
            })
        df = pd.DataFrame(trades)
        ch = compute_trades_charges(df)
        assert ch["num_orders"] == 2  # clustered by 60s gap

    @pytest.mark.unit
    def test_actual_charges_used_when_present(self):
        """Trades with 'charges' column > 0 use broker values, not estimates."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00:00",
             "symbol": "NIFTY", "exchange": "NFO", "side": "BUY",
             "qty": 100, "price": 150, "segment": "F&O",
             "order_id": "O1", "broker": "Dhan", "charges": 50.0},
        ])
        ch = compute_trades_charges(df)
        assert ch["total"] == 50.0
        assert ch["source"] == "broker"

    @pytest.mark.unit
    def test_stt_on_sell_side_fo(self, sample_trades_df):
        ch = compute_trades_charges(sample_trades_df)
        seg = ch["segment_breakdown"]["F&O"]
        # STT should be non-zero (0.1% on sell turnover)
        assert seg["stt"] > 0

    @pytest.mark.unit
    def test_fo_exchange_txn_rate(self):
        """F&O exchange txn ~0.035% (₹35/lakh)."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00:00",
             "symbol": "SYM", "exchange": "NFO", "side": "BUY",
             "qty": 1000, "price": 100, "segment": "F&O",
             "order_id": "O1", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        # turnover = 100000, exchange_txn = 100000 * 0.00035 = 35
        assert ch["segment_breakdown"]["F&O"]["exchange_txn"] == 35.0

    @pytest.mark.unit
    def test_commodity_stamp_duty_rate(self):
        """Commodity stamp duty = 0.002% on buy turnover."""
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 18:00:00",
             "symbol": "CRUDE", "exchange": "MCX", "side": "BUY",
             "qty": 100, "price": 5000, "segment": "Commodity",
             "order_id": "CO1", "broker": "Zerodha"},
        ])
        ch = compute_trades_charges(df)
        seg = ch["segment_breakdown"]["Commodity"]
        # buy_turnover = 500000, stamp = 500000 * 0.00002 = 10.0
        assert seg["stamp_duty"] == 10.0


# ═══════════════════════════════════════════════════════════════════════
# detect_carry_forward
# ═══════════════════════════════════════════════════════════════════════

class TestDetectCarryForward:

    @pytest.mark.unit
    def test_no_carry_balanced(self, sample_trades_df):
        result = detect_carry_forward(sample_trades_df)
        assert len(result) == 0

    @pytest.mark.unit
    def test_detects_open_buy(self, open_position_trades_df):
        result = detect_carry_forward(open_position_trades_df)
        assert len(result) == 1
        assert result[0]["open_qty"] == 50
        assert result[0]["side"] == "BUY"

    @pytest.mark.unit
    def test_empty_df(self, empty_trades_df):
        assert detect_carry_forward(empty_trades_df) == []


# ═══════════════════════════════════════════════════════════════════════
# compute_kpis
# ═══════════════════════════════════════════════════════════════════════

class TestComputeKpis:

    @pytest.mark.unit
    def test_basic_kpis(self, sample_trades_df):
        kpis = compute_kpis(sample_trades_df)
        assert kpis["total_trades"] == 4
        # 1 winner (CE: +1000), 1 loser (PE: -1000)
        assert kpis["winners"] == 1
        assert kpis["losers"] == 1
        assert kpis["net_pnl"] == 0.0
        assert kpis["win_rate"] == 50.0

    @pytest.mark.unit
    def test_empty_kpis(self, empty_trades_df):
        kpis = compute_kpis(empty_trades_df)
        assert kpis["total_trades"] == 0
        assert kpis["net_pnl"] == 0

    @pytest.mark.unit
    def test_all_winners(self):
        df = pd.DataFrame([
            {"trade_id": "T1", "trade_date": "2026-03-05 10:00:00",
             "symbol": "SYM1", "side": "BUY", "qty": 100, "price": 100},
            {"trade_id": "T2", "trade_date": "2026-03-05 11:00:00",
             "symbol": "SYM1", "side": "SELL", "qty": 100, "price": 110},
        ])
        kpis = compute_kpis(df)
        assert kpis["win_rate"] == 100.0
        assert kpis["losers"] == 0

    @pytest.mark.unit
    def test_date_range_filter(self, multi_day_trades_df):
        kpis = compute_kpis(multi_day_trades_df,
                            from_date=date(2026, 3, 3),
                            to_date=date(2026, 3, 3))
        # Only day 1 trades within range
        assert kpis["total_trades"] == 2

    @pytest.mark.unit
    def test_profit_factor(self):
        df = pd.DataFrame([
            {"trade_id": "A1", "trade_date": "2026-03-05 10:00",
             "symbol": "WIN", "side": "BUY", "qty": 100, "price": 100},
            {"trade_id": "A2", "trade_date": "2026-03-05 11:00",
             "symbol": "WIN", "side": "SELL", "qty": 100, "price": 120},
            {"trade_id": "B1", "trade_date": "2026-03-05 10:00",
             "symbol": "LOSE", "side": "BUY", "qty": 100, "price": 100},
            {"trade_id": "B2", "trade_date": "2026-03-05 11:00",
             "symbol": "LOSE", "side": "SELL", "qty": 100, "price": 90},
        ])
        kpis = compute_kpis(df)
        # profit = 2000, loss = 1000, factor = 2.0
        assert kpis["profit_factor"] == 2.0


# ═══════════════════════════════════════════════════════════════════════
# segment_wise_pnl
# ═══════════════════════════════════════════════════════════════════════

class TestSegmentWisePnl:

    @pytest.mark.unit
    def test_returns_segments(self, sample_trades_df):
        df = ensure_pnl_column(sample_trades_df, force=True)
        result = segment_wise_pnl(df)
        assert not result.empty
        assert "F&O" in result["segment"].values

    @pytest.mark.unit
    def test_empty_df(self, empty_trades_df):
        assert segment_wise_pnl(empty_trades_df).empty


# ═══════════════════════════════════════════════════════════════════════
# daily_pnl_series
# ═══════════════════════════════════════════════════════════════════════

class TestDailyPnlSeries:

    @pytest.mark.unit
    def test_multi_day(self, multi_day_trades_df):
        result = daily_pnl_series(multi_day_trades_df)
        assert not result.empty
        assert "cumulative_pnl" in result.columns

    @pytest.mark.unit
    def test_empty(self, empty_trades_df):
        result = daily_pnl_series(empty_trades_df)
        assert result.empty


# ═══════════════════════════════════════════════════════════════════════
# calculate_drawdown_series
# ═══════════════════════════════════════════════════════════════════════

class TestDrawdownSeries:
    @pytest.mark.unit
    def test_basic_drawdown(self):
        equity = pd.Series([100, 110, 105, 120, 115])
        dd = calculate_drawdown_series(equity)
        assert dd.iloc[0] == 0  # peak at start
        assert dd.iloc[2] == -5  # 105 - 110 peak = -5
        assert dd.iloc[4] == -5  # 115 - 120 peak = -5


# ═══════════════════════════════════════════════════════════════════════
# Format helpers
# ═══════════════════════════════════════════════════════════════════════

class TestFormatIndianNumber:
    @pytest.mark.unit
    def test_crore(self):
        assert "Cr" in format_indian_number(15000000)

    @pytest.mark.unit
    def test_lakh(self):
        assert "L" in format_indian_number(250000)

    @pytest.mark.unit
    def test_thousand(self):
        assert "K" in format_indian_number(5000)

    @pytest.mark.unit
    def test_small(self):
        assert format_indian_number(500) == "500.00"


class TestFormatRupee:
    @pytest.mark.unit
    def test_positive(self):
        assert "Rs." in format_rupee(1000)

    @pytest.mark.unit
    def test_negative(self):
        result = format_rupee(-5000)
        assert result.startswith("-")

    @pytest.mark.unit
    def test_crore(self):
        assert "Cr" in format_rupee(20000000)

    @pytest.mark.unit
    def test_lakh(self):
        assert "L" in format_rupee(200000)
