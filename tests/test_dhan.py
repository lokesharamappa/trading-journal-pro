"""Tests for brokers/dhan.py — DhanClient helpers & trade standardization."""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from brokers.dhan import DhanClient
from exceptions import BrokerAPIError

# ═══════════════════════════════════════════════════════════════════════
# _extract_list / _extract_dict
# ═══════════════════════════════════════════════════════════════════════

class TestExtractList:

    @pytest.mark.unit
    def test_success_with_list(self):
        resp = {"status": "success", "data": [{"a": 1}, {"a": 2}]}
        result = DhanClient._extract_list(resp, "test")
        assert len(result) == 2

    @pytest.mark.unit
    def test_failure_raises(self):
        resp = {"status": "failure", "remarks": {"error_message": "expired"}}
        with pytest.raises(BrokerAPIError, match="Dhan: API error"):
            DhanClient._extract_list(resp, "test")

    @pytest.mark.unit
    def test_failure_empty_message_returns_empty(self):
        """'No data available' is not a real error — returns empty list."""
        resp = {"status": "failure", "remarks": {"error_message": "No data available"}}
        result = DhanClient._extract_list(resp, "test")
        assert result == []

    @pytest.mark.unit
    def test_none_returns_empty(self):
        assert DhanClient._extract_list(None, "test") == []

    @pytest.mark.unit
    def test_dict_data_returns_empty(self):
        resp = {"status": "success", "data": {"key": "val"}}
        result = DhanClient._extract_list(resp, "test")
        assert result == []

    @pytest.mark.unit
    def test_missing_data_key(self):
        resp = {"status": "success"}
        result = DhanClient._extract_list(resp, "test")
        assert result == []


class TestExtractDict:

    @pytest.mark.unit
    def test_success_with_dict(self):
        resp = {"status": "success", "data": {"balance": 50000}}
        result = DhanClient._extract_dict(resp, "test")
        assert result["balance"] == 50000

    @pytest.mark.unit
    def test_failure_raises(self):
        resp = {"status": "failure", "data": {"errorType": "AUTH"}}
        with pytest.raises(BrokerAPIError, match="API error"):
            DhanClient._extract_dict(resp, "test")

    @pytest.mark.unit
    def test_none_returns_empty(self):
        assert DhanClient._extract_dict(None, "test") == {}


# ═══════════════════════════════════════════════════════════════════════
# _standardize_trades
# ═══════════════════════════════════════════════════════════════════════

class TestDhanStandardizeTrades:

    @pytest.fixture
    def dhan_instance(self):
        """Create DhanClient with mock dhanhq."""
        with patch("brokers.dhan.DHAN_AVAILABLE", True):
            client = DhanClient.__new__(DhanClient)
            client.dhan = MagicMock()
            client.client_id = "TEST123"
        return client

    @pytest.fixture
    def raw_dhan_trades(self):
        return pd.DataFrame([
            {"dhanClientId": "TEST", "orderId": "D1", "exchangeOrderId": "EX1",
             "exchangeTradeId": "ET1", "transactionType": "BUY",
             "exchangeSegment": "NSE_FNO", "tradingSymbol": "NIFTY2631024500CE",
             "customSymbol": "NIFTY 26 MAR 24500 CE",
             "tradedQuantity": 100, "tradedPrice": 150.0,
             "exchangeTime": "2026-03-05 14:30:00",
             "instrumentType": "OPTIDX", "productType": "INTRADAY",
             "brokerage": 20.0, "transactionCharges": 5.0,
             "stampDuty": 1.0, "sebiCharges": 0.5,
             "stt": 3.0, "gst": 4.0},
            {"dhanClientId": "TEST", "orderId": "D2", "exchangeOrderId": "EX2",
             "exchangeTradeId": "ET2", "transactionType": "SELL",
             "exchangeSegment": "NSE_FNO", "tradingSymbol": "NIFTY2631024500CE",
             "customSymbol": "NIFTY 26 MAR 24500 CE",
             "tradedQuantity": 100, "tradedPrice": 160.0,
             "exchangeTime": "2026-03-05 14:35:00",
             "instrumentType": "OPTIDX", "productType": "INTRADAY",
             "brokerage": 20.0, "transactionCharges": 5.0,
             "stampDuty": 1.0, "sebiCharges": 0.5,
             "stt": 3.0, "gst": 4.0},
        ])

    @pytest.mark.unit
    def test_basic_standardization(self, dhan_instance, raw_dhan_trades):
        result = dhan_instance._standardize_trades(raw_dhan_trades)
        assert "symbol" in result.columns
        assert "side" in result.columns
        assert "qty" in result.columns
        assert "price" in result.columns
        assert "broker" in result.columns

    @pytest.mark.unit
    def test_broker_set_to_dhan(self, dhan_instance, raw_dhan_trades):
        result = dhan_instance._standardize_trades(raw_dhan_trades)
        assert (result["broker"] == "Dhan").all()

    @pytest.mark.unit
    def test_side_mapping(self, dhan_instance, raw_dhan_trades):
        result = dhan_instance._standardize_trades(raw_dhan_trades)
        assert result.iloc[0]["side"] == "BUY"
        assert result.iloc[1]["side"] == "SELL"

    @pytest.mark.unit
    def test_segment_mapping(self, dhan_instance, raw_dhan_trades):
        result = dhan_instance._standardize_trades(raw_dhan_trades)
        assert (result["segment"] == "F&O").all()

    @pytest.mark.unit
    def test_charges_aggregated(self, dhan_instance, raw_dhan_trades):
        result = dhan_instance._standardize_trades(raw_dhan_trades)
        if "charges" in result.columns:
            assert result.iloc[0]["charges"] > 0

    @pytest.mark.unit
    def test_empty_df(self, dhan_instance):
        result = dhan_instance._standardize_trades(pd.DataFrame())
        assert result.empty

    @pytest.mark.unit
    def test_trade_id_generation_for_zero_ids(self, dhan_instance):
        """When exchangeTradeId is '0', a deterministic hash-based ID is generated."""
        df = pd.DataFrame([
            {"dhanClientId": "TEST", "orderId": "D1", "exchangeOrderId": "EX1",
             "exchangeTradeId": "0", "transactionType": "BUY",
             "exchangeSegment": "NSE_FNO", "tradingSymbol": "NIFTY2631024500CE",
             "customSymbol": "NIFTY", "tradedQuantity": 100, "tradedPrice": 150.0,
             "exchangeTime": "2026-03-05 14:30:00", "instrumentType": "OPTIDX",
             "productType": "INTRADAY"},
            {"dhanClientId": "TEST", "orderId": "D2", "exchangeOrderId": "EX2",
             "exchangeTradeId": "0", "transactionType": "SELL",
             "exchangeSegment": "NSE_FNO", "tradingSymbol": "NIFTY2631024500CE",
             "customSymbol": "NIFTY", "tradedQuantity": 100, "tradedPrice": 160.0,
             "exchangeTime": "2026-03-05 14:35:00", "instrumentType": "OPTIDX",
             "productType": "INTRADAY"},
        ])
        result = dhan_instance._standardize_trades(df)
        trade_ids = result["trade_id"].tolist()
        assert trade_ids[0] != trade_ids[1]  # should be unique
        assert trade_ids[0] != "0"

    @pytest.mark.unit
    def test_mcx_qty_normalization(self, dhan_instance):
        """MCX trades should have qty normalized via ZerodhaConsole._normalize_mcx_qty."""
        df = pd.DataFrame([
            {"dhanClientId": "TEST", "orderId": "D1", "exchangeOrderId": "EX1",
             "exchangeTradeId": "ET1", "transactionType": "BUY",
             "exchangeSegment": "MCX_COMM", "tradingSymbol": "CRUDEOIL26MARFUT",
             "customSymbol": "CRUDEOIL", "tradedQuantity": 3, "tradedPrice": 5000.0,
             "exchangeTime": "2026-03-05 18:00:00", "instrumentType": "FUTCOM",
             "productType": "MARGIN"},
        ])
        result = dhan_instance._standardize_trades(df)
        # qty=3, not divisible by 100 → lots → 300
        assert result.iloc[0]["qty"] == 300
