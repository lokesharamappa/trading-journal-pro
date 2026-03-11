"""Tests for brokers/zerodha.py — Kite Connect standardization."""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from brokers.zerodha import ZerodhaClient


class TestZerodhaStandardizeTrades:

    @pytest.fixture
    def zerodha_instance(self):
        with patch("brokers.zerodha.KiteConnect") as MockKite:
            mock_kite = MagicMock()
            MockKite.return_value = mock_kite
            client = ZerodhaClient.__new__(ZerodhaClient)
            client.kite = mock_kite
        return client

    @pytest.fixture
    def raw_kite_trades(self):
        return pd.DataFrame([
            {"trade_id": "KT1", "order_id": "KO1", "fill_timestamp": "2026-03-05 14:30:00",
             "exchange": "NFO", "tradingsymbol": "NIFTY2631024500CE",
             "instrument_type": "CE", "transaction_type": "BUY",
             "quantity": 100, "average_price": 150.0, "product": "MIS",
             "order_type": "MARKET"},
            {"trade_id": "KT2", "order_id": "KO2", "fill_timestamp": "2026-03-05 14:35:00",
             "exchange": "NFO", "tradingsymbol": "NIFTY2631024500CE",
             "instrument_type": "CE", "transaction_type": "SELL",
             "quantity": 100, "average_price": 160.0, "product": "MIS",
             "order_type": "MARKET"},
        ])

    @pytest.mark.unit
    def test_columns_present(self, zerodha_instance, raw_kite_trades):
        result = zerodha_instance._standardize_trades(raw_kite_trades)
        for col in ["trade_id", "trade_date", "symbol", "exchange", "side",
                     "qty", "price", "broker", "segment"]:
            assert col in result.columns, f"Missing: {col}"

    @pytest.mark.unit
    def test_broker_set(self, zerodha_instance, raw_kite_trades):
        result = zerodha_instance._standardize_trades(raw_kite_trades)
        assert (result["broker"] == "Zerodha").all()

    @pytest.mark.unit
    def test_segment_mapping(self, zerodha_instance, raw_kite_trades):
        result = zerodha_instance._standardize_trades(raw_kite_trades)
        assert (result["segment"] == "F&O").all()

    @pytest.mark.unit
    def test_mcx_maps_to_commodity(self, zerodha_instance):
        df = pd.DataFrame([{
            "trade_id": "KT1", "order_id": "KO1", "fill_timestamp": "2026-03-05 18:00:00",
            "exchange": "MCX", "tradingsymbol": "CRUDEOIL26MARFUT",
            "instrument_type": "FUT", "transaction_type": "BUY",
            "quantity": 100, "average_price": 5000.0, "product": "NRML",
            "order_type": "LIMIT",
        }])
        result = zerodha_instance._standardize_trades(df)
        assert result.iloc[0]["segment"] == "Commodity"

    @pytest.mark.unit
    def test_empty_df(self, zerodha_instance):
        result = zerodha_instance._standardize_trades(pd.DataFrame())
        assert result.empty

    @pytest.mark.unit
    def test_margin_type_mapping(self, zerodha_instance, raw_kite_trades):
        result = zerodha_instance._standardize_trades(raw_kite_trades)
        assert "margin_type" in result.columns
        assert result.iloc[0]["margin_type"] == "MIS"


class TestZerodhaStandardizePositions:

    @pytest.fixture
    def zerodha_instance(self):
        with patch("brokers.zerodha.KiteConnect"):
            client = ZerodhaClient.__new__(ZerodhaClient)
            client.kite = MagicMock()
        return client

    @pytest.mark.unit
    def test_basic_positions(self, zerodha_instance):
        df = pd.DataFrame([{
            "tradingsymbol": "NIFTY2631024500CE", "exchange": "NFO",
            "instrument_type": "CE", "product": "MIS",
            "quantity": 100, "buy_quantity": 100, "sell_quantity": 0,
            "buy_price": 150.0, "sell_price": 0.0,
            "average_price": 150.0, "last_price": 155.0,
            "pnl": 500.0, "unrealised": 500.0, "realised": 0.0,
            "multiplier": 1, "overnight_quantity": 0,
        }])
        result = zerodha_instance._standardize_positions(df)
        assert result.iloc[0]["symbol"] == "NIFTY2631024500CE"
        assert result.iloc[0]["broker"] == "Zerodha"

    @pytest.mark.unit
    def test_empty_df(self, zerodha_instance):
        result = zerodha_instance._standardize_positions(pd.DataFrame())
        assert result.empty
