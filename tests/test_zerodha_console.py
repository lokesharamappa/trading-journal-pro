"""Tests for brokers/zerodha_console.py — MCX normalization & trade standardization."""

import pandas as pd
import pytest

from brokers.zerodha_console import ZerodhaConsole

# ═══════════════════════════════════════════════════════════════════════
# _mcx_base_name
# ═══════════════════════════════════════════════════════════════════════

class TestMcxBaseName:

    @pytest.mark.unit
    def test_crudeoil(self):
        assert ZerodhaConsole._mcx_base_name("CRUDEOIL26MARFUT") == "CRUDEOIL"

    @pytest.mark.unit
    def test_crudeoilm(self):
        assert ZerodhaConsole._mcx_base_name("CRUDEOILM26MARFUT") == "CRUDEOILM"

    @pytest.mark.unit
    def test_silvermic(self):
        assert ZerodhaConsole._mcx_base_name("SILVERMIC26APRFUT") == "SILVERMIC"

    @pytest.mark.unit
    def test_silver(self):
        assert ZerodhaConsole._mcx_base_name("SILVER26MARFUT") == "SILVER"

    @pytest.mark.unit
    def test_gold(self):
        assert ZerodhaConsole._mcx_base_name("GOLD26FEBFUT") == "GOLD"

    @pytest.mark.unit
    def test_goldm(self):
        assert ZerodhaConsole._mcx_base_name("GOLDM26FEBFUT") == "GOLDM"

    @pytest.mark.unit
    def test_naturalgas(self):
        assert ZerodhaConsole._mcx_base_name("NATURALGAS26MARFUT") == "NATURALGAS"

    @pytest.mark.unit
    def test_copper(self):
        assert ZerodhaConsole._mcx_base_name("COPPER26MARFUT") == "COPPER"

    @pytest.mark.unit
    def test_no_digits_fallback(self):
        result = ZerodhaConsole._mcx_base_name("SOMETHINGFUT")
        assert result == "SOMETHINGFUT"


# ═══════════════════════════════════════════════════════════════════════
# _normalize_mcx_qty
# ═══════════════════════════════════════════════════════════════════════

class TestNormalizeMcxQty:

    @pytest.mark.unit
    def test_crudeoil_in_lots(self):
        # qty=3, not divisible by 100 → must be lots → 3*100=300
        result = ZerodhaConsole._normalize_mcx_qty("CRUDEOIL26MARFUT", 3)
        assert result == 300

    @pytest.mark.unit
    def test_crudeoil_already_units(self):
        # qty=300, divisible by 100 → already units → 300
        result = ZerodhaConsole._normalize_mcx_qty("CRUDEOIL26MARFUT", 300)
        assert result == 300

    @pytest.mark.unit
    def test_silver_in_lots(self):
        # qty=2, not divisible by 30 → 2*30=60
        result = ZerodhaConsole._normalize_mcx_qty("SILVER26MARFUT", 2)
        assert result == 60

    @pytest.mark.unit
    def test_silver_already_units(self):
        result = ZerodhaConsole._normalize_mcx_qty("SILVER26MARFUT", 60)
        assert result == 60

    @pytest.mark.unit
    def test_silvermic_multiplier_1(self):
        # SILVERMIC mult=1, so qty always returned as-is
        result = ZerodhaConsole._normalize_mcx_qty("SILVERMIC26APRFUT", 5)
        assert result == 5

    @pytest.mark.unit
    def test_goldpetal_multiplier_1(self):
        result = ZerodhaConsole._normalize_mcx_qty("GOLDPETAL26MARFUT", 10)
        assert result == 10

    @pytest.mark.unit
    def test_naturalgas_in_lots(self):
        # qty=2, not divisible by 1250 → 2*1250=2500
        result = ZerodhaConsole._normalize_mcx_qty("NATURALGAS26MARFUT", 2)
        assert result == 2500

    @pytest.mark.unit
    def test_unknown_commodity(self):
        # Unknown base → mult=1 → returned as-is
        result = ZerodhaConsole._normalize_mcx_qty("UNKNOWN26MARFUT", 5)
        assert result == 5

    @pytest.mark.unit
    def test_zero_qty(self):
        # qty=0 should not trigger multiplication (0 % anything == 0)
        result = ZerodhaConsole._normalize_mcx_qty("CRUDEOIL26MARFUT", 0)
        assert result == 0

    @pytest.mark.unit
    def test_copper_in_lots(self):
        # COPPER mult=2500; qty=1 not divisible → 1*2500=2500
        result = ZerodhaConsole._normalize_mcx_qty("COPPER26MARFUT", 1)
        assert result == 2500


# ═══════════════════════════════════════════════════════════════════════
# _standardize_console_trades
# ═══════════════════════════════════════════════════════════════════════

class TestStandardizeConsoleTrades:

    @pytest.fixture
    def console_instance(self):
        """Create a ZerodhaConsole without real credentials."""
        return ZerodhaConsole.__new__(ZerodhaConsole)

    @pytest.mark.unit
    def test_standardizes_columns(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        required_cols = ["trade_id", "trade_date", "symbol", "exchange",
                         "side", "qty", "price", "broker", "segment"]
        for col in required_cols:
            assert col in result.columns, f"Missing column: {col}"

    @pytest.mark.unit
    def test_side_normalized(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        assert set(result["side"].unique()).issubset({"BUY", "SELL"})

    @pytest.mark.unit
    def test_mcx_qty_normalized(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        crude = result[result["symbol"] == "CRUDEOIL26MARFUT"]
        # qty=3 (in lots) → should be normalized to 300
        for _, row in crude.iterrows():
            assert row["qty"] == 300

    @pytest.mark.unit
    def test_nfo_qty_unchanged(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        nifty = result[result["symbol"] == "NIFTY2631024500CE"]
        for _, row in nifty.iterrows():
            assert row["qty"] == 100

    @pytest.mark.unit
    def test_broker_set_to_zerodha(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        assert (result["broker"] == "Zerodha").all()

    @pytest.mark.unit
    def test_empty_df(self, console_instance):
        result = console_instance._standardize_console_trades(pd.DataFrame())
        assert result.empty

    @pytest.mark.unit
    def test_segment_mapping(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        nifty = result[result["symbol"] == "NIFTY2631024500CE"]
        assert (nifty["segment"] == "F&O").all()
        crude = result[result["symbol"] == "CRUDEOIL26MARFUT"]
        assert (crude["segment"] == "Commodity").all()

    @pytest.mark.unit
    def test_trade_date_is_datetime(self, console_instance, raw_console_trades):
        result = console_instance._standardize_console_trades(raw_console_trades)
        assert pd.api.types.is_datetime64_any_dtype(result["trade_date"])


# ═══════════════════════════════════════════════════════════════════════
# MCX_LOT_MULT completeness
# ═══════════════════════════════════════════════════════════════════════

class TestMcxLotMult:

    @pytest.mark.unit
    def test_all_common_commodities_present(self):
        expected = ["CRUDEOIL", "CRUDEOILM", "SILVER", "SILVERM", "SILVERMIC",
                    "GOLD", "GOLDM", "GOLDPETAL", "NATURALGAS", "COPPER",
                    "ZINC", "LEAD", "ALUMINIUM"]
        for commodity in expected:
            assert commodity in ZerodhaConsole.MCX_LOT_MULT, \
                f"Missing MCX lot multiplier for {commodity}"

    @pytest.mark.unit
    def test_multipliers_positive(self):
        for k, v in ZerodhaConsole.MCX_LOT_MULT.items():
            assert v > 0, f"Invalid multiplier for {k}: {v}"
