"""
Custom exception hierarchy for Trading Journal.

Provides typed exceptions so callers can handle specific failure modes
(auth errors, API errors, config errors) instead of catching bare Exception.

Hierarchy:
    TradingJournalError
    ├── BrokerError
    │   ├── BrokerAuthError          — login / token / 2FA failures
    │   ├── BrokerAPIError           — non-auth API call failures
    │   └── BrokerConnectionError    — network / timeout / TLS failures
    ├── ConfigError                  — credential / YAML config issues
    ├── DataValidationError          — bad input data (empty DF, missing cols)
    └── DatabaseError                — SQLite / trade_store failures
"""


class TradingJournalError(Exception):
    """Base exception for all Trading Journal errors."""


# ── Broker exceptions ────────────────────────────────────────────────

class BrokerError(TradingJournalError):
    """Base exception for all broker-related errors."""

    def __init__(self, broker: str, message: str):
        self.broker = broker
        super().__init__(f"{broker}: {message}")


class BrokerAuthError(BrokerError):
    """Authentication failure — login, token expiry, 2FA."""


class BrokerAPIError(BrokerError):
    """Non-auth API call failure — bad response, unexpected format."""


class BrokerConnectionError(BrokerError):
    """Network-level failure — timeout, TLS, connection refused."""


# ── Application exceptions ───────────────────────────────────────────

class ConfigError(TradingJournalError):
    """Configuration or credential error."""


class DataValidationError(TradingJournalError):
    """Invalid input data — empty DataFrame, missing columns, bad types."""


class DatabaseError(TradingJournalError):
    """SQLite / trade_store failure."""
