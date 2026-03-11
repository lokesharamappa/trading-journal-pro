"""
Zerodha Kite Connect API Integration
=====================================
Fetches trades, positions, holdings, and order history from Zerodha.
Requires: api_key, api_secret, access_token (generated via Kite login flow).

Kite Connect docs: https://kite.trade/docs/connect/v3/
"""

import logging
from datetime import datetime

import pandas as pd

from exceptions import BrokerAPIError

log = logging.getLogger(__name__)

try:
    from kiteconnect import KiteConnect
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False


class ZerodhaClient:
    """Wrapper around Kite Connect API for the Trading Journal."""

    EXCHANGE_MAP = {"NSE": "NSE", "BSE": "BSE", "NFO": "NFO", "MCX": "MCX",
                    "CDS": "CDS", "BFO": "BFO", "BCD": "BCD"}

    def __init__(self, api_key: str, api_secret: str, access_token: str):
        if not KITE_AVAILABLE:
            raise ImportError(
                "kiteconnect package not installed. Run: pip install kiteconnect"
            )
        self.kite = KiteConnect(api_key=api_key)
        self.kite.set_access_token(access_token)
        self.api_key = api_key
        self.api_secret = api_secret
        self._profile = None

    # ── Connection test ──────────────────────────────────────────────
    def test_connection(self) -> dict:
        """Returns profile dict if connected, raises on failure."""
        self._profile = self.kite.profile()
        return self._profile

    @property
    def user_name(self):
        if self._profile:
            return self._profile.get("user_name", "")
        return ""

    # ── Trades (executed orders for a date range) ────────────────────
    def get_trades_for_date(self, date) -> list[dict]:
        """Get all executed trades for a specific date (uses order history)."""
        try:
            self.kite.orders()
            trades = self.kite.trades()
            return trades
        except Exception as e:
            raise BrokerAPIError("Zerodha", f"Failed to fetch trades: {e}") from e

    def get_order_history(self) -> list[dict]:
        """Get all orders for today."""
        try:
            return self.kite.orders()
        except Exception as e:
            raise BrokerAPIError("Zerodha", f"Failed to fetch orders: {e}") from e

    def get_tradebook(self) -> pd.DataFrame:
        """Get today's tradebook as a DataFrame with standardized columns."""
        trades = self.get_trades_for_date(datetime.today().date())
        if not trades:
            return pd.DataFrame()
        df = pd.DataFrame(trades)
        return self._standardize_trades(df)

    # ── Positions ────────────────────────────────────────────────────
    def get_positions(self) -> dict:
        """Returns {'day': [...], 'net': [...]} positions."""
        try:
            return self.kite.positions()
        except Exception as e:
            raise BrokerAPIError("Zerodha", f"Failed to fetch positions: {e}") from e

    def get_positions_df(self) -> pd.DataFrame:
        """Net positions as a standardized DataFrame."""
        positions = self.get_positions()
        net = positions.get("net", [])
        if not net:
            return pd.DataFrame()
        df = pd.DataFrame(net)
        return self._standardize_positions(df)

    # ── Holdings (long-term investments) ─────────────────────────────
    def get_holdings(self) -> list[dict]:
        """Equity/MF holdings (delivery positions)."""
        try:
            return self.kite.holdings()
        except Exception as e:
            raise BrokerAPIError("Zerodha", f"Failed to fetch holdings: {e}") from e

    def get_holdings_df(self) -> pd.DataFrame:
        """Holdings as a standardized DataFrame."""
        holdings = self.get_holdings()
        if not holdings:
            return pd.DataFrame()
        df = pd.DataFrame(holdings)
        return self._standardize_holdings(df)

    # ── Margins ──────────────────────────────────────────────────────
    def get_margins(self) -> dict:
        """Returns margin details for equity and commodity segments."""
        try:
            return self.kite.margins()
        except Exception as e:
            raise BrokerAPIError("Zerodha", f"Failed to fetch margins: {e}") from e

    def get_funds_summary(self) -> dict:
        """Get capital and margin summary."""
        margins = self.get_margins()
        equity = margins.get("equity", {})
        commodity = margins.get("commodity", {})
        return {
            "equity_available": equity.get("available", {}).get("live_balance", 0),
            "equity_used": equity.get("utilised", {}).get("span", 0)
                           + equity.get("utilised", {}).get("exposure", 0),
            "commodity_available": commodity.get("available", {}).get("live_balance", 0),
            "commodity_used": commodity.get("utilised", {}).get("span", 0)
                              + commodity.get("utilised", {}).get("exposure", 0),
        }

    # ── Historical trade data via contract notes (P&L report) ────────
    def get_pnl_report(self, from_date, to_date) -> pd.DataFrame:
        """
        Kite Connect does NOT provide historical tradebook beyond today.
        For historical data, users should use Zerodha Console > Reports > P&L.
        This method returns today's trades only and logs a note.
        """
        today = datetime.today().date()
        if from_date == today and to_date == today:
            return self.get_tradebook()
        # For historical data, return empty with a note
        return pd.DataFrame()

    # ── Standardization helpers ──────────────────────────────────────
    def _standardize_trades(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Kite trade data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["trade_id"] = df.get("trade_id", df.get("order_id", ""))
        std["trade_date"] = pd.to_datetime(df.get("fill_timestamp",
                                           df.get("order_timestamp", "")))
        std["exchange"] = df.get("exchange", "")
        std["symbol"] = df.get("tradingsymbol", "")
        std["instrument_type"] = df.get("instrument_type", "")
        std["side"] = df.get("transaction_type", "")  # BUY/SELL
        std["qty"] = pd.to_numeric(df.get("quantity", df.get("filled_quantity", 0)))
        std["price"] = pd.to_numeric(df.get("average_price", df.get("price", 0)))
        std["product"] = df.get("product", "")  # MIS/NRML/CNC
        std["order_type"] = df.get("order_type", "")
        std["broker"] = "Zerodha"

        # Map exchange to segment
        exchange_segment = {
            "NSE": "Equity", "BSE": "Equity",
            "NFO": "F&O", "BFO": "F&O",
            "MCX": "Commodity", "CDS": "Currency",
        }
        std["segment"] = std["exchange"].map(exchange_segment).fillna("Other")

        # Map product to margin type
        product_margin = {"MIS": "MIS", "NRML": "NRML",
                          "CNC": "CNC", "CO": "CO", "BO": "BO"}
        std["margin_type"] = std["product"].map(product_margin).fillna(std["product"])

        return std

    def _standardize_positions(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Kite position data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingsymbol", "")
        std["exchange"] = df.get("exchange", "")
        std["instrument_type"] = df.get("instrument_type", "")
        std["product"] = df.get("product", "")
        std["qty"] = pd.to_numeric(df.get("quantity", 0))
        std["buy_qty"] = pd.to_numeric(df.get("buy_quantity", 0))
        std["sell_qty"] = pd.to_numeric(df.get("sell_quantity", 0))
        std["buy_price"] = pd.to_numeric(df.get("buy_price", 0))
        std["sell_price"] = pd.to_numeric(df.get("sell_price", 0))
        std["avg_price"] = pd.to_numeric(df.get("average_price", 0))
        std["ltp"] = pd.to_numeric(df.get("last_price", 0))
        std["pnl"] = pd.to_numeric(df.get("pnl", 0))
        std["unrealized_pnl"] = pd.to_numeric(df.get("unrealised", 0))
        std["realized_pnl"] = pd.to_numeric(df.get("realised", 0))
        std["multiplier"] = pd.to_numeric(df.get("multiplier", 1))
        std["overnight_qty"] = pd.to_numeric(df.get("overnight_quantity", 0))
        std["is_carry_forward"] = std["overnight_qty"] != 0
        std["broker"] = "Zerodha"

        # Day's change
        std["day_change"] = std["ltp"] - std["avg_price"]
        std["day_change_pct"] = std.apply(
            lambda r: (r["day_change"] / r["avg_price"] * 100)
            if r["avg_price"] != 0 else 0, axis=1
        )
        return std

    def _standardize_holdings(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Kite holdings data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingsymbol", "")
        std["exchange"] = df.get("exchange", "")
        std["isin"] = df.get("isin", "")
        std["qty"] = pd.to_numeric(df.get("quantity", 0))
        std["avg_price"] = pd.to_numeric(df.get("average_price", 0))
        std["ltp"] = pd.to_numeric(df.get("last_price", 0))
        std["invested_value"] = std["qty"] * std["avg_price"]
        std["current_value"] = std["qty"] * std["ltp"]
        std["pnl"] = std["current_value"] - std["invested_value"]
        std["pnl_pct"] = std.apply(
            lambda r: (r["pnl"] / r["invested_value"] * 100)
            if r["invested_value"] != 0 else 0, axis=1
        )
        std["day_change"] = pd.to_numeric(df.get("day_change", 0))
        std["day_change_pct"] = pd.to_numeric(df.get("day_change_percentage", 0))
        std["broker"] = "Zerodha"
        return std
