"""Tests for exceptions.py — custom exception hierarchy."""

import pytest

from exceptions import (
    BrokerAPIError,
    BrokerAuthError,
    BrokerConnectionError,
    BrokerError,
    ConfigError,
    DatabaseError,
    DataValidationError,
    TradingJournalError,
)


class TestExceptionHierarchy:
    """Verify the inheritance chain is correct."""

    @pytest.mark.unit
    def test_broker_error_is_trading_journal_error(self):
        exc = BrokerError("TestBroker", "something broke")
        assert isinstance(exc, TradingJournalError)

    @pytest.mark.unit
    def test_broker_auth_error_is_broker_error(self):
        exc = BrokerAuthError("Zerodha", "login failed")
        assert isinstance(exc, BrokerError)
        assert isinstance(exc, TradingJournalError)

    @pytest.mark.unit
    def test_broker_api_error_is_broker_error(self):
        exc = BrokerAPIError("Dhan", "API returned 500")
        assert isinstance(exc, BrokerError)

    @pytest.mark.unit
    def test_broker_connection_error_is_broker_error(self):
        exc = BrokerConnectionError("Zerodha", "timeout")
        assert isinstance(exc, BrokerError)

    @pytest.mark.unit
    def test_config_error_is_trading_journal_error(self):
        exc = ConfigError("missing credentials.yaml")
        assert isinstance(exc, TradingJournalError)

    @pytest.mark.unit
    def test_data_validation_error_is_trading_journal_error(self):
        exc = DataValidationError("empty DataFrame")
        assert isinstance(exc, TradingJournalError)

    @pytest.mark.unit
    def test_database_error_is_trading_journal_error(self):
        exc = DatabaseError("table not found")
        assert isinstance(exc, TradingJournalError)


class TestBrokerErrorMessage:
    """Verify broker name is prepended to the message."""

    @pytest.mark.unit
    def test_message_includes_broker_name(self):
        exc = BrokerError("Dhan", "something broke")
        assert str(exc) == "Dhan: something broke"
        assert exc.broker == "Dhan"

    @pytest.mark.unit
    def test_auth_error_message(self):
        exc = BrokerAuthError("Zerodha", "2FA failed")
        assert "Zerodha" in str(exc)
        assert "2FA failed" in str(exc)

    @pytest.mark.unit
    def test_catchable_by_parent(self):
        """BrokerAuthError can be caught as BrokerError or TradingJournalError."""
        with pytest.raises(BrokerError):
            raise BrokerAuthError("Zerodha", "token expired")

        with pytest.raises(TradingJournalError):
            raise BrokerAPIError("Dhan", "rate limited")
