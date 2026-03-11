"""
Dhan API Integration
====================
Fetches trades, positions, holdings, and order history from Dhan.
Requires: client_id, access_token (generated via Dhan developer portal).

Dhan API docs: https://dhanhq.co/docs/v2/
"""

import hashlib
import logging
from datetime import date, datetime

import pandas as pd

from exceptions import BrokerAPIError, BrokerConnectionError

log = logging.getLogger(__name__)

try:
    from dhanhq import dhanhq
    DHAN_AVAILABLE = True
except ImportError:
    DHAN_AVAILABLE = False


class DhanClient:
    """Wrapper around Dhan API for the Trading Journal."""

    EXCHANGE_MAP = {
        "NSE": "NSE_EQ", "BSE": "BSE_EQ",
        "NFO": "NSE_FNO", "MCX": "MCX_COMM",
        "CDS": "NSE_CURRENCY", "BFO": "BSE_FNO",
    }

    def __init__(self, client_id: str, access_token: str):
        if not DHAN_AVAILABLE:
            raise ImportError(
                "dhanhq package not installed. Run: pip install dhanhq"
            )
        self.dhan = dhanhq(client_id, access_token)
        self.client_id = client_id

    # ── Response validation ───────────────────────────────────────────
    # Messages from Dhan that mean "no data" — not real errors
    _EMPTY_MESSAGES = {
        "no holdings available", "no positions available",
        "no data available", "no trades available",
        "no order available", "no records found",
    }

    @staticmethod
    def _extract_list(result: dict, context: str = "") -> list[dict]:
        """Safely extract a list from a Dhan API response.

        Dhan returns {"status": "success"/"failure", "data": ...}.
        On failure, data is a dict like {"errorType": ..., "errorMessage": ...}.
        On success, data is a list of dicts (trades, positions, etc).
        This method ensures we never return a dict where a list is expected.
        """
        if not result or not isinstance(result, dict):
            return []
        if result.get("status") == "failure":
            remarks = result.get("remarks", {})
            data = result.get("data", {})
            err_msg = ""
            if isinstance(remarks, dict):
                err_msg = remarks.get("error_message", "")
            if not err_msg and isinstance(data, dict):
                err_msg = data.get("errorMessage", "")
            # "No holdings available" etc. = empty result, not an error
            if err_msg and err_msg.lower().strip() in DhanClient._EMPTY_MESSAGES:
                return []
            raise BrokerAPIError(
                "Dhan",
                f"API error{f' ({context})' if context else ''}: "
                f"{err_msg or 'Unknown error'}"
            )
        data = result.get("data", [])
        if isinstance(data, list):
            return data
        return []

    @staticmethod
    def _extract_dict(result: dict, context: str = "") -> dict:
        """Safely extract a dict from a Dhan API response (funds, etc)."""
        if not result or not isinstance(result, dict):
            return {}
        if result.get("status") == "failure":
            remarks = result.get("remarks", {})
            data = result.get("data", {})
            err_msg = ""
            if isinstance(remarks, dict):
                err_msg = remarks.get("error_message", "")
            if not err_msg and isinstance(data, dict):
                err_msg = data.get("errorMessage", "")
            raise BrokerAPIError(
                "Dhan",
                f"API error{f' ({context})' if context else ''}: "
                f"{err_msg or 'Unknown error'}"
            )
        data = result.get("data", {})
        if isinstance(data, dict):
            return data
        return {}

    # ── Connection test ──────────────────────────────────────────────
    def test_connection(self) -> dict:
        """Test connection by fetching fund limits."""
        try:
            result = self.dhan.get_fund_limits()
            data = self._extract_dict(result, "test_connection")
            return {"status": "connected", "data": data}
        except BrokerAPIError:
            raise
        except Exception as e:
            raise BrokerConnectionError("Dhan", f"Connection failed — {e}") from e

    # ── Trades ───────────────────────────────────────────────────────
    def get_trades_for_date(self, trade_date) -> list[dict]:
        """Get all executed trades for a specific date."""
        result = self.dhan.get_trade_book()
        return self._extract_list(result, "trade_book")

    def get_tradebook(self) -> pd.DataFrame:
        """Get today's tradebook as a standardized DataFrame."""
        trades = self.get_trades_for_date(datetime.today().date())
        if not trades:
            return pd.DataFrame()
        df = pd.DataFrame(trades)
        return self._standardize_trades(df)

    def get_order_history(self) -> list[dict]:
        """Get all orders."""
        result = self.dhan.get_order_list()
        return self._extract_list(result, "order_list")

    def get_trade_history(self, from_date: date, to_date: date,
                          progress_callback=None) -> pd.DataFrame:
        """Fetch trade history for a date range using Dhan's paginated API.

        Args:
            from_date: Start date (date object or 'YYYY-MM-DD' string)
            to_date: End date (date object or 'YYYY-MM-DD' string)
            progress_callback: Optional callable(message: str) for updates
        """
        def _progress(msg):
            if progress_callback:
                progress_callback(msg)

        # Normalize dates to strings
        if isinstance(from_date, date):
            from_str = from_date.strftime("%Y-%m-%d")
        else:
            from_str = str(from_date)
        if isinstance(to_date, date):
            to_str = to_date.strftime("%Y-%m-%d")
        else:
            to_str = str(to_date)

        _progress(f"Fetching Dhan trades from {from_str} to {to_str}...")
        all_data = []
        page = 0
        max_pages = 50  # safety limit

        while page < max_pages:
            result = self.dhan.get_trade_history(from_str, to_str, page)
            if page == 0:
                # Log first response for diagnostics
                _progress(f"  Dhan API response status: {result.get('status') if isinstance(result, dict) else type(result)}")
                if isinstance(result, dict) and result.get("status") == "failure":
                    remarks = result.get("remarks", {})
                    data_err = result.get("data", {})
                    err_msg = ""
                    if isinstance(remarks, dict):
                        err_msg = remarks.get("error_message", "")
                    if not err_msg and isinstance(data_err, dict):
                        err_msg = data_err.get("errorMessage", "")
                    _progress(f"  Dhan API error: {err_msg or 'Unknown'}")
            if not result or not isinstance(result, dict):
                _progress(f"  Dhan: empty/invalid response on page {page}")
                break
            if result.get("status") == "failure":
                if page == 0:
                    # Try to extract — will raise for real errors,
                    # return [] for "no data available" type messages
                    try:
                        self._extract_list(result, "trade_history")
                    except Exception:
                        raise  # Real error — propagate
                    # "No data" — not an error, just empty
                    _progress("  Dhan: No trade data available for this range.")
                break
            data = result.get("data", [])
            if not isinstance(data, list) or not data:
                break
            all_data.extend(data)
            _progress(f"  Page {page + 1}: {len(data)} trades "
                      f"(total: {len(all_data)})")
            page += 1

        if not all_data:
            _progress("No Dhan trades found for the selected range.")
            return pd.DataFrame()

        _progress(f"Processing {len(all_data)} Dhan trades...")
        df = pd.DataFrame(all_data)
        return self._standardize_trades(df)

    # ── Authoritative P&L from Ledger ─────────────────────────────────
    def get_ledger_pnl(self, from_date: date, to_date: date,
                       progress_callback=None) -> dict:
        """Fetch authoritative P&L from Dhan ledger report.

        The ledger contains daily settlement entries ("Trades Executed")
        that represent the actual net P&L (after charges) as reported by
        the broker.  This is more accurate than FIFO-computed P&L because
        it correctly handles carry-forward positions.

        Returns dict with:
            total_net_pnl (float): Total net P&L after charges
            segment_pnl (dict): {exchange: net_pnl}  e.g. {"MCX": ..., "NSE_FNO": ...}
            daily_pnl (list): [{date, exchange, credit, debit, net}, ...]
        """
        def _progress(msg):
            if progress_callback:
                progress_callback(msg)

        if isinstance(from_date, date):
            from_str = from_date.strftime("%Y-%m-%d")
        else:
            from_str = str(from_date)
        if isinstance(to_date, date):
            to_str = to_date.strftime("%Y-%m-%d")
        else:
            to_str = str(to_date)

        _progress(f"Fetching Dhan ledger P&L ({from_str} to {to_str})...")
        result = self.dhan.ledger_report(from_str, to_str)

        if not isinstance(result, dict) or result.get("status") != "success":
            err = ""
            if isinstance(result, dict):
                err = str(result.get("remarks", ""))
            _progress(f"  Dhan ledger failed: {err}")
            return {"total_net_pnl": 0, "segment_pnl": {}, "daily_pnl": []}

        entries = result.get("data", [])
        if not isinstance(entries, list):
            return {"total_net_pnl": 0, "segment_pnl": {}, "daily_pnl": []}

        segment_pnl = {}
        daily_entries = []
        total = 0.0
        all_narrations = {}   # ALL narration types for diagnostics
        matched_narrations = {}  # narration types that we counted

        for entry in entries:
            narration = entry.get("narration", "").strip()
            narration.lower()

            # Track ALL narration types for diagnostics
            narr_key = narration.split("-")[0].strip() if "-" in narration else narration
            credit = float(entry.get("credit", 0))
            debit = float(entry.get("debit", 0))
            net_val = credit - debit
            if narr_key not in all_narrations:
                all_narrations[narr_key] = {"count": 0, "net": 0.0}
            all_narrations[narr_key]["count"] += 1
            all_narrations[narr_key]["net"] += net_val

            # Only count "Trades Executed" entries — these are the daily
            # settlement entries that represent actual trading P&L.
            if "Trades Executed" not in narration:
                continue

            exchange = entry.get("exchange", "")
            dt = entry.get("voucherdate", "")

            matched_narrations[narr_key] = matched_narrations.get(narr_key, 0) + 1

            segment_pnl[exchange] = segment_pnl.get(exchange, 0) + net_val
            total += net_val
            daily_entries.append({
                "date": dt, "exchange": exchange,
                "credit": credit, "debit": debit, "net": net_val,
                "narration": narration,
            })

        # Log diagnostics: show ALL narration types so user can verify
        matched_summary = ", ".join(
            f"{k}({v})" for k, v in matched_narrations.items())
        _progress(f"  Dhan ledger P&L: {total:,.2f} "
                  f"({len(daily_entries)} entries: {matched_summary})")
        # Log skipped narration types
        skipped = {k: v for k, v in all_narrations.items()
                   if k not in matched_narrations}
        if skipped:
            skip_summary = "; ".join(
                f"{k}: {v['count']} entries, net={v['net']:,.2f}"
                for k, v in skipped.items())
            _progress(f"  Skipped narrations: {skip_summary}")

        return {
            "total_net_pnl": round(total, 2),
            "segment_pnl": {k: round(v, 2) for k, v in segment_pnl.items()},
            "daily_pnl": daily_entries,
        }

    # ── Positions ────────────────────────────────────────────────────
    def get_positions(self) -> list[dict]:
        """Get current positions."""
        result = self.dhan.get_positions()
        return self._extract_list(result, "positions")

    def get_positions_df(self) -> pd.DataFrame:
        """Positions as a standardized DataFrame."""
        positions = self.get_positions()
        if not positions:
            return pd.DataFrame()
        df = pd.DataFrame(positions)
        return self._standardize_positions(df)

    # ── Holdings ─────────────────────────────────────────────────────
    def get_holdings(self) -> list[dict]:
        """Get equity/investment holdings."""
        result = self.dhan.get_holdings()
        return self._extract_list(result, "holdings")

    def get_holdings_df(self) -> pd.DataFrame:
        """Holdings as a standardized DataFrame."""
        holdings = self.get_holdings()
        if not holdings:
            return pd.DataFrame()
        df = pd.DataFrame(holdings)
        return self._standardize_holdings(df)

    # ── Funds ────────────────────────────────────────────────────────
    def get_fund_limits(self) -> dict:
        """Get fund/margin details."""
        result = self.dhan.get_fund_limits()
        return self._extract_dict(result, "fund_limits")

    def get_funds_summary(self) -> dict:
        """Get capital and margin summary."""
        funds = self.get_fund_limits()
        return {
            "equity_available": float(funds.get("availabelBalance", 0)),
            "equity_used": float(funds.get("utilizedAmount", 0)),
            "commodity_available": 0,
            "commodity_used": 0,
        }

    # ── Standardization helpers ──────────────────────────────────────
    _INVALID_TRADE_IDS = {"0", "", "nan", "None"}

    @staticmethod
    def _make_trade_id(exchange_trade_id: str, order_id: str,
                       exchange_time: str, side: str,
                       qty: str, price: str, symbol: str) -> str:
        """Generate a unique trade ID.

        Uses exchange_trade_id when valid; otherwise generates a
        deterministic SHA-256 hash from order details so every fill
        gets a unique, reproducible ID even when the API returns '0'.
        """
        if (exchange_trade_id
                and exchange_trade_id not in DhanClient._INVALID_TRADE_IDS):
            return exchange_trade_id
        key = f"{order_id}|{exchange_time}|{side}|{qty}|{price}|{symbol}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def _standardize_trades(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Dhan trade data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        raw_etid = df.get("exchangeTradeId", pd.Series("", index=df.index)).astype(str)
        raw_oid = df.get("orderId", pd.Series("", index=df.index)).astype(str)
        raw_time = df.get("exchangeTime",
                          df.get("createTime",
                                 pd.Series("", index=df.index))).astype(str)
        raw_side = df.get("transactionType", pd.Series("", index=df.index)).astype(str)
        raw_qty = df.get("tradedQuantity",
                         df.get("quantity", pd.Series(0, index=df.index))).astype(str)
        raw_price = df.get("tradedPrice",
                           df.get("price", pd.Series(0, index=df.index))).astype(str)
        raw_sym = df.get("customSymbol",
                         df.get("tradingSymbol", pd.Series("", index=df.index))).astype(str)

        std["trade_id"] = [
            self._make_trade_id(etid, oid, time_str, side, qty, price, sym)
            for etid, oid, time_str, side, qty, price, sym
            in zip(raw_etid, raw_oid, raw_time, raw_side, raw_qty, raw_price, raw_sym)
        ]
        std["order_id"] = raw_oid
        # Dhan's createTime/updateTime are often 'NA' for historical trades.
        # Use exchangeTime first, then fall back to createTime/updateTime.
        date_col = None
        for candidate in ["exchangeTime", "createTime", "updateTime"]:
            if candidate in df.columns:
                parsed = pd.to_datetime(df[candidate], errors="coerce")
                if parsed.notna().any():
                    date_col = parsed
                    break
        if date_col is None:
            date_col = pd.Series([datetime.now()] * len(df))
        std["trade_date"] = date_col
        # Map Dhan exchange segment
        dhan_exchange_map = {
            "NSE_EQ": "NSE", "BSE_EQ": "BSE", "NSE_FNO": "NFO",
            "MCX_COMM": "MCX", "NSE_CURRENCY": "CDS", "BSE_FNO": "BFO",
        }
        raw_exchange = df.get("exchangeSegment", "")
        std["exchange"] = raw_exchange.map(dhan_exchange_map).fillna(raw_exchange)
        std["symbol"] = df.get("tradingSymbol", df.get("customSymbol", ""))
        std["instrument_type"] = df.get("instrumentType", "")
        # Map Dhan transaction type
        dhan_side_map = {"BUY": "BUY", "SELL": "SELL", "1": "BUY", "2": "SELL"}
        raw_side = df.get("transactionType", "").astype(str)
        std["side"] = raw_side.map(dhan_side_map).fillna(raw_side)
        std["qty"] = pd.to_numeric(df.get("tradedQuantity", df.get("quantity", 0)))
        std["price"] = pd.to_numeric(df.get("tradedPrice", df.get("price", 0)))
        std["product"] = df.get("productType", "")
        std["order_type"] = df.get("orderType", "")
        std["broker"] = "Dhan"

        # Map exchange to segment
        exchange_segment = {
            "NSE": "Equity", "BSE": "Equity",
            "NFO": "F&O", "BFO": "F&O",
            "MCX": "Commodity", "CDS": "Currency",
        }
        std["segment"] = std["exchange"].map(exchange_segment).fillna("Other")

        # Normalize MCX quantities from lots to units if needed
        is_mcx = std["exchange"] == "MCX"
        if is_mcx.any():
            from brokers.zerodha_console import ZerodhaConsole
            symbols = std.loc[is_mcx, "symbol"].astype(str)
            qtys = std.loc[is_mcx, "qty"]
            std.loc[is_mcx, "qty"] = [
                ZerodhaConsole._normalize_mcx_qty(sym, q)
                for sym, q in zip(symbols, qtys)
            ]

        product_margin = {
            "INTRA": "MIS", "MARGIN": "NRML",
            "CNC": "CNC", "CO": "CO", "BO": "BO",
            "MIS": "MIS", "NRML": "NRML",
        }
        std["margin_type"] = std["product"].map(product_margin).fillna(std["product"])

        # Capture actual per-trade charges from Dhan API
        charge_cols = ["sebiTax", "stt", "brokerageCharges", "serviceTax",
                       "exchangeTransactionCharges", "stampDuty"]
        total_charges = pd.Series(0.0, index=df.index)
        for cc in charge_cols:
            if cc in df.columns:
                total_charges += pd.to_numeric(df[cc], errors="coerce").fillna(0)
        std["charges"] = total_charges.round(2)

        return std

    def _standardize_positions(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Dhan position data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingSymbol", df.get("customSymbol", ""))
        dhan_exchange_map = {
            "NSE_EQ": "NSE", "BSE_EQ": "BSE", "NSE_FNO": "NFO",
            "MCX_COMM": "MCX", "NSE_CURRENCY": "CDS", "BSE_FNO": "BFO",
        }
        raw_exchange = df.get("exchangeSegment", "")
        std["exchange"] = raw_exchange.map(dhan_exchange_map).fillna(raw_exchange)
        std["instrument_type"] = df.get("instrumentType", "")
        std["product"] = df.get("productType", "")
        std["qty"] = pd.to_numeric(df.get("netQty", df.get("quantity", 0)))
        std["buy_qty"] = pd.to_numeric(df.get("buyQty", 0))
        std["sell_qty"] = pd.to_numeric(df.get("sellQty", 0))
        std["buy_price"] = pd.to_numeric(df.get("buyAvg", 0))
        std["sell_price"] = pd.to_numeric(df.get("sellAvg", 0))
        std["avg_price"] = pd.to_numeric(df.get("costPrice", df.get("buyAvg", 0)))
        std["ltp"] = pd.to_numeric(df.get("lastTradedPrice", df.get("ltp", 0)))
        std["pnl"] = pd.to_numeric(df.get("realizedProfit", 0)) + pd.to_numeric(
            df.get("unrealizedProfit", 0)
        )
        std["unrealized_pnl"] = pd.to_numeric(df.get("unrealizedProfit", 0))
        std["realized_pnl"] = pd.to_numeric(df.get("realizedProfit", 0))
        std["multiplier"] = pd.to_numeric(df.get("multiplier", 1))
        std["overnight_qty"] = pd.to_numeric(df.get("carryForwardQty",
                                             df.get("overnightQuantity", 0)))
        std["is_carry_forward"] = std["overnight_qty"] != 0
        std["broker"] = "Dhan"

        std["day_change"] = std["ltp"] - std["avg_price"]
        std["day_change_pct"] = std.apply(
            lambda r: (r["day_change"] / r["avg_price"] * 100)
            if r["avg_price"] != 0 else 0, axis=1
        )
        return std

    def _standardize_holdings(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Dhan holdings data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingSymbol", df.get("customSymbol", ""))
        dhan_exchange_map = {
            "NSE_EQ": "NSE", "BSE_EQ": "BSE",
        }
        raw_exchange = df.get("exchangeSegment", "")
        std["exchange"] = raw_exchange.map(dhan_exchange_map).fillna("NSE")
        std["isin"] = df.get("isin", "")
        std["qty"] = pd.to_numeric(df.get("totalQty", df.get("quantity", 0)))
        std["avg_price"] = pd.to_numeric(df.get("avgCostPrice", 0))
        std["ltp"] = pd.to_numeric(df.get("lastTradedPrice", df.get("ltp", 0)))
        std["invested_value"] = std["qty"] * std["avg_price"]
        std["current_value"] = std["qty"] * std["ltp"]
        std["pnl"] = std["current_value"] - std["invested_value"]
        std["pnl_pct"] = std.apply(
            lambda r: (r["pnl"] / r["invested_value"] * 100)
            if r["invested_value"] != 0 else 0, axis=1
        )
        std["day_change"] = pd.to_numeric(df.get("dayChangeInValue",
                                          df.get("dayChange", 0)))
        std["day_change_pct"] = pd.to_numeric(df.get("dayChangePercentage", 0))
        std["broker"] = "Dhan"
        return std
