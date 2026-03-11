"""Tests for utils/trade_store.py — SQLite persistence layer."""

from datetime import date

import pandas as pd
import pytest

from utils.trade_store import (
    delete_trades,
    get_date_range,
    get_db_summary,
    get_trade_count,
    get_unfetched_range,
    init_db,
    is_range_fetched,
    load_broker_pnl,
    load_trades,
    log_fetch,
    parse_zerodha_csv,
    recreate_db,
    save_broker_pnl,
    save_trades,
)

# ═══════════════════════════════════════════════════════════════════════
# init_db
# ═══════════════════════════════════════════════════════════════════════

class TestInitDb:

    @pytest.mark.unit
    def test_creates_tables(self, tmp_db):
        import sqlite3
        conn = sqlite3.connect(str(tmp_db))
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        conn.close()
        assert "trades" in tables
        assert "fetch_log" in tables
        assert "broker_pnl" in tables

    @pytest.mark.unit
    def test_idempotent(self, tmp_db):
        """Calling init_db twice should not error."""
        init_db()
        init_db()


# ═══════════════════════════════════════════════════════════════════════
# save_trades / load_trades
# ═══════════════════════════════════════════════════════════════════════

class TestSaveLoadTrades:

    @pytest.mark.unit
    def test_save_and_load(self, tmp_db, sample_trades_df):
        inserted = save_trades(sample_trades_df)
        assert inserted == 4
        loaded = load_trades()
        assert len(loaded) == 4

    @pytest.mark.unit
    def test_upsert_dedup(self, tmp_db, sample_trades_df):
        """Saving same trades twice should not create duplicates."""
        save_trades(sample_trades_df)
        save_trades(sample_trades_df)
        loaded = load_trades()
        assert len(loaded) == 4

    @pytest.mark.unit
    def test_filter_by_broker(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        loaded = load_trades(broker="Zerodha")
        assert len(loaded) == 4
        loaded_other = load_trades(broker="Dhan")
        assert len(loaded_other) == 0

    @pytest.mark.unit
    def test_filter_by_date(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        loaded = load_trades(from_date=date(2026, 3, 5), to_date=date(2026, 3, 5))
        assert len(loaded) == 4
        loaded_empty = load_trades(from_date=date(2026, 3, 6), to_date=date(2026, 3, 6))
        assert len(loaded_empty) == 0

    @pytest.mark.unit
    def test_empty_df(self, tmp_db, empty_trades_df):
        inserted = save_trades(empty_trades_df)
        assert inserted == 0

    @pytest.mark.unit
    def test_trade_date_is_datetime(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        loaded = load_trades()
        assert pd.api.types.is_datetime64_any_dtype(loaded["trade_date"])

    @pytest.mark.unit
    def test_missing_columns_get_defaults(self, tmp_db):
        """Save a minimal DataFrame — missing columns should get defaults."""
        df = pd.DataFrame([{
            "trade_id": "MIN1", "trade_date": "2026-03-05",
            "symbol": "TEST", "side": "BUY", "qty": 10,
            "price": 100, "broker": "TestBroker",
        }])
        save_trades(df)
        loaded = load_trades()
        assert len(loaded) == 1
        assert loaded.iloc[0]["segment"] == ""


# ═══════════════════════════════════════════════════════════════════════
# get_date_range / get_trade_count / get_db_summary
# ═══════════════════════════════════════════════════════════════════════

class TestDbQueries:

    @pytest.mark.unit
    def test_date_range(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        dr = get_date_range()
        assert dr is not None
        assert dr[0] == date(2026, 3, 5)
        assert dr[1] == date(2026, 3, 5)

    @pytest.mark.unit
    def test_date_range_empty(self, tmp_db):
        assert get_date_range() is None

    @pytest.mark.unit
    def test_trade_count(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        assert get_trade_count() == 4
        assert get_trade_count(broker="Zerodha") == 4
        assert get_trade_count(broker="Dhan") == 0

    @pytest.mark.unit
    def test_db_summary(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        summary = get_db_summary()
        assert summary["total_trades"] == 4
        assert len(summary["brokers"]) == 1


# ═══════════════════════════════════════════════════════════════════════
# Fetch log
# ═══════════════════════════════════════════════════════════════════════

class TestFetchLog:

    @pytest.mark.unit
    def test_log_and_check(self, tmp_db):
        log_fetch("Zerodha", date(2026, 3, 1), date(2026, 3, 5), 100)
        assert is_range_fetched("Zerodha", date(2026, 3, 1), date(2026, 3, 5))

    @pytest.mark.unit
    def test_not_fetched(self, tmp_db):
        assert not is_range_fetched("Zerodha", date(2026, 3, 1), date(2026, 3, 5))

    @pytest.mark.unit
    def test_unfetched_range_full(self, tmp_db):
        gaps = get_unfetched_range("Zerodha", date(2026, 3, 1), date(2026, 3, 5))
        assert len(gaps) == 1
        assert gaps[0] == (date(2026, 3, 1), date(2026, 3, 5))

    @pytest.mark.unit
    def test_unfetched_range_partial(self, tmp_db):
        log_fetch("Zerodha", date(2026, 3, 1), date(2026, 3, 3), 50)
        gaps = get_unfetched_range("Zerodha", date(2026, 3, 1), date(2026, 3, 5))
        # Days 4-5 are unfetched
        assert len(gaps) == 1
        assert gaps[0][0] == date(2026, 3, 4)

    @pytest.mark.unit
    def test_unfetched_range_none(self, tmp_db):
        log_fetch("Zerodha", date(2026, 3, 1), date(2026, 3, 5), 100)
        gaps = get_unfetched_range("Zerodha", date(2026, 3, 1), date(2026, 3, 5))
        assert len(gaps) == 0


# ═══════════════════════════════════════════════════════════════════════
# Broker P&L cache
# ═══════════════════════════════════════════════════════════════════════

class TestBrokerPnl:

    @pytest.mark.unit
    def test_save_and_load(self, tmp_db):
        pnl = {"realized": 5000.0, "charges": 200.0}
        save_broker_pnl("Zerodha", date(2026, 3, 1), date(2026, 3, 5), pnl)
        loaded = load_broker_pnl(date(2026, 3, 1), date(2026, 3, 5))
        assert "Zerodha" in loaded
        assert loaded["Zerodha"]["realized"] == 5000.0

    @pytest.mark.unit
    def test_load_empty(self, tmp_db):
        loaded = load_broker_pnl(date(2026, 3, 1), date(2026, 3, 5))
        assert loaded == {}

    @pytest.mark.unit
    def test_upsert(self, tmp_db):
        save_broker_pnl("Zerodha", date(2026, 3, 1), date(2026, 3, 5), {"v": 1})
        save_broker_pnl("Zerodha", date(2026, 3, 1), date(2026, 3, 5), {"v": 2})
        loaded = load_broker_pnl(date(2026, 3, 1), date(2026, 3, 5))
        assert loaded["Zerodha"]["v"] == 2


# ═══════════════════════════════════════════════════════════════════════
# delete_trades / recreate_db
# ═══════════════════════════════════════════════════════════════════════

class TestDeleteRecreate:

    @pytest.mark.unit
    def test_delete_by_broker(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        deleted = delete_trades(broker="Zerodha")
        assert deleted == 4
        assert get_trade_count() == 0

    @pytest.mark.unit
    def test_delete_by_date(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        deleted = delete_trades(from_date=date(2026, 3, 5), to_date=date(2026, 3, 5))
        assert deleted == 4

    @pytest.mark.unit
    def test_recreate_clears_all(self, tmp_db, sample_trades_df):
        save_trades(sample_trades_df)
        log_fetch("Zerodha", date(2026, 3, 5), date(2026, 3, 5), 4)
        save_broker_pnl("Zerodha", date(2026, 3, 5), date(2026, 3, 5), {"x": 1})
        recreate_db()
        assert get_trade_count() == 0
        assert load_broker_pnl(date(2026, 3, 5), date(2026, 3, 5)) == {}


# ═══════════════════════════════════════════════════════════════════════
# parse_zerodha_csv
# ═══════════════════════════════════════════════════════════════════════

class TestParseZerodhaCsv:

    @pytest.mark.unit
    def test_basic_csv(self):
        csv = (
            "symbol,trade_date,trade_type,quantity,price,exchange,order_id\n"
            "RELIANCE,2026-03-05,BUY,10,2500.0,NSE,ORD1\n"
            "RELIANCE,2026-03-05,SELL,10,2550.0,NSE,ORD2\n"
        )
        df = parse_zerodha_csv(csv)
        assert len(df) == 2
        assert "symbol" in df.columns
        assert df.iloc[0]["symbol"] == "RELIANCE"

    @pytest.mark.unit
    def test_tradingsymbol_column(self):
        csv = (
            "tradingsymbol,trade_date,trade_type,quantity,price,exchange\n"
            "NIFTY2631024500CE,2026-03-05,BUY,100,150.0,NFO\n"
        )
        df = parse_zerodha_csv(csv)
        assert df.iloc[0]["symbol"] == "NIFTY2631024500CE"

    @pytest.mark.unit
    def test_side_normalization(self):
        csv = (
            "symbol,trade_date,trade_type,quantity,price,exchange\n"
            "SYM,2026-03-05,b,10,100,NSE\n"
            "SYM,2026-03-05,s,10,110,NSE\n"
        )
        df = parse_zerodha_csv(csv)
        assert df.iloc[0]["side"] == "BUY"  # 'b' → 'B' → 'BUY'
        assert df.iloc[1]["side"] == "SELL"

    @pytest.mark.unit
    def test_segment_from_exchange(self):
        csv = (
            "symbol,trade_date,trade_type,quantity,price,exchange\n"
            "SYM,2026-03-05,BUY,10,100,MCX\n"
        )
        df = parse_zerodha_csv(csv)
        assert df.iloc[0]["segment"] == "Commodity"

    @pytest.mark.unit
    def test_bytes_input(self):
        csv_bytes = b"symbol,trade_date,trade_type,quantity,price\nSYM,2026-03-05,BUY,10,100\n"
        df = parse_zerodha_csv(csv_bytes)
        assert len(df) == 1

    @pytest.mark.unit
    def test_invalid_csv_raises(self):
        with pytest.raises(ValueError):
            parse_zerodha_csv("this,is,not,a,valid,csv\n1,2,3,4,5,6")
