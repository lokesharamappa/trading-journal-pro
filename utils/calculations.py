"""
Trading metrics and P&L calculation utilities.
"""

import re
from datetime import date, timedelta

import pandas as pd

# ── Charge rate constants (FY 2025-26) ───────────────────────────────
# Brokerage
BROKERAGE_PER_ORDER = 20.0
BROKERAGE_PCT_CAP = 0.0003          # 0.03% max
DP_CHARGES_PER_SCRIP = 15.93        # Zerodha DP charge per scrip sold

# STT / CTT rates (on sell-side turnover unless noted)
STT_FO_OPTIONS_SELL = 0.001         # 0.1% on sell (Oct 2024 revision)
STT_FO_OPTIONS_LEGACY = 0.000625    # 0.0625% on sell (pre-Oct 2024)
STT_FO_FUTURES_SELL = 0.000125      # 0.0125% on sell
STT_EQUITY_DELIVERY = 0.001         # 0.1% on buy+sell
STT_EQUITY_INTRADAY_SELL = 0.00025  # 0.025% on sell
CTT_COMMODITY_SELL = 0.0001         # 0.01% on sell (CTT)

# Exchange transaction charges
EXCHANGE_TXN_FO = 0.00035          # ~₹35/lakh (NSE F&O)
EXCHANGE_TXN_FO_LEGACY = 0.0000495 # NSE F&O (pre-Oct 2024)
EXCHANGE_TXN_FO_FUTURES = 0.0000173
EXCHANGE_TXN_EQUITY = 0.0000297    # NSE equity
EXCHANGE_TXN_COMMODITY = 0.000026  # MCX ₹2.6/lakh

# Stamp duty (on buy-side turnover)
STAMP_DUTY_FO = 0.00003            # 0.003% on buy
STAMP_DUTY_EQUITY_DELIVERY = 0.00015  # 0.015% on buy
STAMP_DUTY_COMMODITY = 0.00002      # 0.002% on buy

# Other regulatory charges
SEBI_RATE_PER_CRORE = 10.0          # ₹10 per crore
ONE_CRORE = 10_000_000
GST_RATE = 0.18                     # 18% GST
CLEARING_CHARGE_RATE = 0.0000025    # Clearing member charge
IPFT_RATE = 0.000005                # MCX IPFT

# Order clustering
ORDER_CLUSTER_GAP_SECONDS = 60      # Fills within 60s = same order

# Indian number formatting thresholds
CRORE = 10_000_000
LAKH = 100_000
THOUSAND = 1_000


def _parse_option_expiry(symbol: str) -> date | None:
    """Kept for backward compatibility — delegates to parse_derivative_expiry."""
    return parse_derivative_expiry(symbol)


def coerce_numeric_columns(df: pd.DataFrame,
                           columns: list[str] | None = None) -> pd.DataFrame:
    """Coerce specified columns to numeric, filling NaN with 0.

    Default columns: ['qty', 'price'].
    Returns the DataFrame (mutated in place for performance).
    """
    if columns is None:
        columns = ["qty", "price"]
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def filter_by_date_range(df: pd.DataFrame, from_date=None, to_date=None,
                         date_column: str = "trade_date") -> pd.DataFrame:
    """Filter a DataFrame to a date range (inclusive on both ends).

    Handles both date and datetime inputs. If to_date is a bare date
    (midnight), the filter includes the entire day.
    """
    if date_column not in df.columns:
        return df
    df[date_column] = pd.to_datetime(df[date_column], errors="coerce")
    df = df.dropna(subset=[date_column])
    if from_date is not None:
        df = df[df[date_column] >= pd.Timestamp(from_date)]
    if to_date is not None:
        end = pd.Timestamp(to_date)
        if end == end.normalize():
            end = end + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        df = df[df[date_column] <= end]
    return df


# Month code mapping for weekly options (1-9 → Jan-Sep, O/N/D → Oct/Nov/Dec)
_WEEK_MONTH_MAP = {
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5,
    "6": 6, "7": 7, "8": 8, "9": 9,
    "O": 10, "N": 11, "D": 12,
}

_MONTH_ABBR = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}


def _last_thursday(year: int, month: int) -> date:
    """Return the last Thursday of a given month (monthly F&O expiry)."""
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    d = date(year, month, last_day)
    while d.weekday() != 3:  # 3 = Thursday
        d -= timedelta(days=1)
    return d


def parse_derivative_expiry(symbol: str) -> date | None:
    """Parse expiry date from Indian derivative symbols.

    Handles all common formats:
      Weekly options:  NIFTY2630225350CE  → year=26, month=3, day=02
      Monthly options: NIFTY26FEB25500PE  → year=26, month=FEB, last Thu
      Futures:         SILVERMIC26FEBFUT  → year=26, month=FEB, last Thu
      Dhan/spaces:     SILVERMIC 26 FEB FUT → same as above
      No-year month:   SILVERMIC FEB FUT  → current/recent year, month=FEB

    Returns a date object if parseable, else None.
    """
    if not isinstance(symbol, str) or not symbol.strip():
        return None

    sym = symbol.strip().upper().replace(" ", "")
    today = date.today()

    # ── Pattern 1: Weekly options ──
    # e.g. NIFTY2630225350CE → underlying + YY + M(1-9,O,N,D) + DD + strike + CE/PE
    m = re.match(r'^[A-Z]+(\d{2})([1-9OND])(\d{2})\d+(CE|PE|CALL|PUT)$', sym)
    if m:
        yy, mon_code, dd = m.group(1), m.group(2), m.group(3)
        month = _WEEK_MONTH_MAP.get(mon_code)
        if month:
            year = 2000 + int(yy)
            try:
                return date(year, month, int(dd))
            except ValueError:
                pass

    # ── Pattern 2: Monthly options ──
    # e.g. NIFTY26FEB25500PE → underlying + YY + MMM + strike + CE/PE
    m = re.match(r'^[A-Z]+(\d{2})([A-Z]{3})\d+(CE|PE|CALL|PUT)$', sym)
    if m:
        yy, mon_str = m.group(1), m.group(2)
        month = _MONTH_ABBR.get(mon_str)
        if month:
            year = 2000 + int(yy)
            try:
                return _last_thursday(year, month)
            except ValueError:
                pass

    # ── Pattern 3: Futures with year ──
    # e.g. SILVERMIC26FEBFUT, NIFTY26MARFUT
    m = re.match(r'^[A-Z]+(\d{2})([A-Z]{3})FUT$', sym)
    if m:
        yy, mon_str = m.group(1), m.group(2)
        month = _MONTH_ABBR.get(mon_str)
        if month:
            year = 2000 + int(yy)
            try:
                return _last_thursday(year, month)
            except ValueError:
                pass

    # ── Pattern 4: Futures/options without year (Dhan display format) ──
    # e.g. SILVERMICFEBFUT, NIFTYFEB25500PE
    m = re.match(r'^[A-Z]+([A-Z]{3})FUT$', sym)
    if m:
        mon_str = m.group(1)
        month = _MONTH_ABBR.get(mon_str)
        if month:
            # Pick the most recent matching expiry (this year or last)
            for year in [today.year, today.year - 1]:
                exp = _last_thursday(year, month)
                if exp <= today + timedelta(days=60):
                    return exp

    # ── Pattern 5: Loose format — just try to find YY+MMM or MMM anywhere ──
    m = re.search(r'(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)', sym)
    if m:
        yy, mon_str = m.group(1), m.group(2)
        month = _MONTH_ABBR.get(mon_str)
        if month:
            year = 2000 + int(yy)
            try:
                return _last_thursday(year, month)
            except ValueError:
                pass

    return None


def merge_partial_fills(trades_df: pd.DataFrame) -> pd.DataFrame:
    """Merge partial fills into consolidated trade records.

    Groups trades by order_id (if available) and consolidates:
      - Quantities are summed
      - Prices are volume-weighted averaged
      - Charges are summed
      - Earliest trade_date is kept
      - All other columns (symbol, side, broker, etc.) are preserved from first row

    This reconstructs the true trade from broker partial fill records.
    If no order_id column exists, returns the DataFrame unchanged.
    """
    if trades_df.empty or "order_id" not in trades_df.columns:
        return trades_df

    df = trades_df.copy()
    for col in ["qty", "price"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # Rows without order_id (e.g. Dhan trades) must be preserved as-is
    has_oid = df["order_id"].notna() & (df["order_id"].astype(str).str.strip() != "")
    no_oid = df[~has_oid].copy()   # these are never merged
    df = df[has_oid].copy()        # only merge rows with valid order_id

    if df.empty:
        return trades_df  # nothing to merge

    # Only merge rows that share the same order_id
    fill_counts = df.groupby("order_id")["order_id"].transform("count")
    single = df[fill_counts == 1].copy()
    multi = df[fill_counts > 1].copy()

    if multi.empty:
        return trades_df  # Nothing to merge

    # Merge multi-fill orders: keep first row's metadata, aggregate qty/price/charges
    multi["_value"] = multi["qty"] * multi["price"]
    merged_rows = []
    for _oid, grp in multi.groupby("order_id", sort=False):
        row = grp.iloc[0].to_dict()  # preserves ALL columns
        total_qty = grp["qty"].sum()
        row["qty"] = total_qty
        row["price"] = round(grp["_value"].sum() / total_qty, 2) if total_qty > 0 else 0
        if "trade_date" in grp.columns:
            row["trade_date"] = grp["trade_date"].min()
        if "charges" in grp.columns:
            row["charges"] = pd.to_numeric(
                grp["charges"], errors="coerce").fillna(0).sum()
        merged_rows.append(row)

    merged = pd.DataFrame(merged_rows)
    # Drop the temp column from single if it somehow exists
    for tmp in ["_value"]:
        if tmp in single.columns:
            single = single.drop(columns=[tmp])
        if tmp in merged.columns:
            merged = merged.drop(columns=[tmp])

    combined = pd.concat([no_oid, single, merged], ignore_index=True)
    if "trade_date" in combined.columns:
        combined = combined.sort_values("trade_date").reset_index(drop=True)
    return combined


def ensure_pnl_column(trades_df: pd.DataFrame, force: bool = False) -> pd.DataFrame:
    """Ensure trades DataFrame has a 'pnl' column.
    Computes **realized** P&L only for matched buy/sell pairs.
    Open (unmatched) trades get pnl=0 and trade_status='open'.
    This prevents open positions from showing phantom losses.

    Groups by symbol across ALL dates so that cross-day trades
    (buy day 1, sell day 3) are correctly matched.

    Args:
        trades_df: DataFrame of trades.
        force: If True, recompute P&L even if column already exists.
    """
    if trades_df.empty:
        return trades_df
    df = trades_df.copy()

    if not force and "pnl" in df.columns and df["pnl"].notna().any():
        if "trade_status" not in df.columns:
            df["trade_status"] = "closed"
        return df  # Already has P&L

    # Ensure numeric
    for col in ["qty", "price"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df["pnl"] = 0.0
    df["trade_status"] = "closed"

    if "side" not in df.columns or "qty" not in df.columns or "price" not in df.columns:
        if "net_pnl" not in df.columns:
            df["net_pnl"] = 0.0
        if "charges" not in df.columns:
            df["charges"] = 0.0
        return df

    # Group by symbol only — NOT by date — so cross-day trades are matched
    for _, grp in df.groupby("symbol"):
        buy_mask = grp["side"].str.upper() == "BUY"
        sell_mask = grp["side"].str.upper() == "SELL"

        buy_qty = grp.loc[buy_mask, "qty"].sum()
        sell_qty = grp.loc[sell_mask, "qty"].sum()
        buy_value = (grp.loc[buy_mask, "qty"] * grp.loc[buy_mask, "price"]).sum()
        sell_value = (grp.loc[sell_mask, "qty"] * grp.loc[sell_mask, "price"]).sum()

        if buy_qty == 0 and sell_qty == 0:
            continue

        if buy_qty == sell_qty:
            # ── Fully closed: realized P&L = sell_value − buy_value ──
            realized_pnl = sell_value - buy_value
            df.loc[grp.index[-1], "pnl"] = realized_pnl
            df.loc[grp.index, "trade_status"] = "closed"

        elif buy_qty > 0 and sell_qty > 0:
            # ── Partially closed: FIFO realized P&L on matched qty ──
            realized_pnl = fifo_realized_pnl(grp)
            df.loc[grp.index[-1], "pnl"] = realized_pnl

            # Mark unmatched (open) trades walking backwards from the
            # side that has excess quantity
            if buy_qty > sell_qty:
                open_qty_remaining = buy_qty - sell_qty
                for idx in reversed(grp.loc[buy_mask].index.tolist()):
                    if open_qty_remaining <= 0:
                        break
                    tq = df.loc[idx, "qty"]
                    if tq <= open_qty_remaining:
                        df.loc[idx, "trade_status"] = "open"
                        open_qty_remaining -= tq
                    else:
                        df.loc[idx, "trade_status"] = "partial"
                        open_qty_remaining = 0
            else:
                open_qty_remaining = sell_qty - buy_qty
                for idx in reversed(grp.loc[sell_mask].index.tolist()):
                    if open_qty_remaining <= 0:
                        break
                    tq = df.loc[idx, "qty"]
                    if tq <= open_qty_remaining:
                        df.loc[idx, "trade_status"] = "open"
                        open_qty_remaining -= tq
                    else:
                        df.loc[idx, "trade_status"] = "partial"
                        open_qty_remaining = 0
        else:
            # ── Fully open: only buys or only sells ──
            # Mark as open with zero P&L — we cannot reliably determine
            # if an option expired worthless just from the symbol name.
            # The matching sell/buy may simply be outside the fetched date range.
            df.loc[grp.index, "pnl"] = 0.0
            df.loc[grp.index, "trade_status"] = "open"

    if "net_pnl" not in df.columns:
        df["net_pnl"] = df["pnl"]
    if "charges" not in df.columns:
        df["charges"] = 0.0

    return df


def calculate_charges(turnover: float, segment: str = "F&O",
                      exchange: str = "NSE",
                      sell_turnover: float = 0,
                      buy_turnover: float = 0,
                      num_orders: int = 1,
                      num_scrips_sold: int = 0) -> dict:
    """Calculate Indian market trading charges for a given turnover.

    Enhanced for exact replication of Zerodha / Dhan charge calculations.
    Rates as of FY 2025-26.

    Args:
        turnover: Total turnover (buy + sell value)
        segment: One of 'F&O', 'Equity', 'Equity Intraday', 'Commodity', etc.
        exchange: 'NSE', 'BSE', 'MCX'
        sell_turnover: Sell-side turnover (for STT on sell side)
        buy_turnover: Buy-side turnover (for stamp duty on buy side)
        num_orders: Number of executed orders (for brokerage cap)
        num_scrips_sold: Number of unique scrips sold (for DP charges)
    """
    brokerage = min(num_orders * BROKERAGE_PER_ORDER, turnover * BROKERAGE_PCT_CAP)

    # Use half of turnover as default if sell/buy not specified
    if sell_turnover == 0 and buy_turnover == 0:
        sell_turnover = turnover / 2
        buy_turnover = turnover / 2

    charges = {
        "brokerage": round(brokerage, 2),
        "stt": 0.0,
        "exchange_txn": 0.0,
        "sebi": round(turnover * SEBI_RATE_PER_CRORE / ONE_CRORE, 2),
        "stamp_duty": 0.0,
        "gst": 0.0,
        "clearing": 0.0,
        "ipft": 0.0,
        "dp_charges": 0.0,
    }

    if segment in ("Index Options", "Stock Options", "F&O"):
        charges["stt"] = round(sell_turnover * STT_FO_OPTIONS_LEGACY, 2)
        charges["exchange_txn"] = round(turnover * EXCHANGE_TXN_FO_LEGACY, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)
        charges["clearing"] = round(turnover * CLEARING_CHARGE_RATE, 2)
    elif segment in ("Index Futures", "Stock Futures"):
        charges["stt"] = round(sell_turnover * STT_FO_FUTURES_SELL, 2)
        charges["exchange_txn"] = round(turnover * EXCHANGE_TXN_FO_FUTURES, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)
        charges["clearing"] = round(turnover * CLEARING_CHARGE_RATE, 2)
    elif segment in ("Commodity", "Commodity Futures", "Commodity Options"):
        charges["stt"] = round(sell_turnover * CTT_COMMODITY_SELL, 2)
        charges["exchange_txn"] = round(turnover * EXCHANGE_TXN_COMMODITY, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)
        charges["ipft"] = round(turnover * IPFT_RATE, 2)
    elif segment in ("Equity Intraday",):
        charges["brokerage"] = round(min(num_orders * BROKERAGE_PER_ORDER, turnover * BROKERAGE_PCT_CAP), 2)
        charges["stt"] = round(sell_turnover * STT_EQUITY_INTRADAY_SELL, 2)
        charges["exchange_txn"] = round(turnover * EXCHANGE_TXN_EQUITY, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)
    elif segment in ("Equity", "Equity Delivery"):
        charges["brokerage"] = 0
        charges["stt"] = round(turnover * STT_EQUITY_DELIVERY, 2)
        charges["exchange_txn"] = round(turnover * EXCHANGE_TXN_EQUITY, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_EQUITY_DELIVERY, 2)
        charges["dp_charges"] = round(num_scrips_sold * DP_CHARGES_PER_SCRIP, 2)
    else:
        charges["stt"] = round(sell_turnover * 0.0005, 2)
        charges["exchange_txn"] = round(turnover * 0.00003, 2)
        charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)

    gst_base = (charges["brokerage"] + charges["exchange_txn"]
                + charges["sebi"] + charges["clearing"])
    charges["gst"] = round(gst_base * GST_RATE, 2)
    charges["total"] = round(sum(charges.values()), 2)
    return charges


def count_orders(trades_frame: pd.DataFrame) -> int:
    """Count unique orders in a trades DataFrame.

    Uses order_id.nunique() when IDs are meaningful.
    Fallback: cluster fills by (symbol, side, timestamp) — consecutive
    fills within ORDER_CLUSTER_GAP_SECONDS of each other count as one order.
    """
    _INVALID_ORDER_IDS = {"", "nan", "None", "0"}

    if "order_id" in trades_frame.columns:
        valid_ids = (
            trades_frame["order_id"]
            .astype(str)
            .replace({v: None for v in _INVALID_ORDER_IDS})
            .dropna()
        )
        if len(valid_ids) > 0 and valid_ids.nunique() > 1:
            return valid_ids.nunique()

    required_cols = {"trade_date", "symbol", "side"}
    if not required_cols.issubset(trades_frame.columns):
        return len(trades_frame)

    try:
        clustering_data = trades_frame[["symbol", "side", "trade_date"]].copy()
        clustering_data["trade_date"] = pd.to_datetime(
            clustering_data["trade_date"], errors="coerce"
        )
        order_count = 0
        for _, symbol_side_group in clustering_data.groupby(["symbol", "side"]):
            timestamps = (
                symbol_side_group["trade_date"]
                .sort_values()
                .reset_index(drop=True)
            )
            if len(timestamps) == 0:
                continue
            order_count += 1
            for i in range(1, len(timestamps)):
                gap_seconds = (
                    timestamps.iloc[i] - timestamps.iloc[i - 1]
                ).total_seconds()
                if abs(gap_seconds) > ORDER_CLUSTER_GAP_SECONDS:
                    order_count += 1
        return max(order_count, 1)
    except Exception:
        return len(trades_frame)


def compute_trades_charges(trades_df: pd.DataFrame) -> dict:
    """Compute brokerage, STT, taxes & charges from trades.

    If trades already have actual broker-reported charges (in the
    ``charges`` column, e.g. from Dhan API), those are used directly.
    Otherwise falls back to the Zerodha-style estimation model.

    Returns a dict with per-component totals and a segment breakdown.
    """
    if trades_df.empty or "qty" not in trades_df.columns:
        return {"total": 0, "brokerage": 0, "stt": 0, "exchange_txn": 0,
                "gst": 0, "sebi": 0, "stamp_duty": 0, "turnover": 0,
                "num_orders": 0, "segment_breakdown": {}, "source": "none"}

    df = trades_df.copy()
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0).abs()
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0)
    df["turnover"] = df["qty"] * df["price"]

    # ── Split: trades with actual charges vs trades needing estimation ──
    actual_charge_total = 0.0
    if "charges" in df.columns:
        df["_actual_charge"] = pd.to_numeric(df["charges"], errors="coerce").fillna(0)
        has_actual = df["_actual_charge"] > 0
        actual_charge_total = df.loc[has_actual, "_actual_charge"].sum()
        # Keep only trades without actual charges for estimation below
        df = df[~has_actual].copy()

    if df.empty:
        # All trades had actual charges — no estimation needed
        return {"total": round(actual_charge_total, 2),
                "brokerage": 0, "stt": 0, "exchange_txn": 0,
                "gst": 0, "sebi": 0, "stamp_duty": 0,
                "turnover": round((trades_df["qty"].abs() * trades_df["price"]).sum(), 2) if not trades_df.empty else 0,
                "num_orders": len(trades_df),
                "segment_breakdown": {},
                "source": "broker"}

    # Determine segment for each trade
    if "segment" not in df.columns:
        df["segment"] = "F&O"

    num_orders = count_orders(df)

    total_charges = {"brokerage": 0, "stt": 0, "exchange_txn": 0,
                     "gst": 0, "sebi": 0, "stamp_duty": 0,
                     "clearing": 0, "ipft": 0, "dp_charges": 0}
    segment_breakdown = {}

    for seg, grp in df.groupby("segment"):
        seg_turnover = grp["turnover"].sum()

        seg_orders = count_orders(grp)

        # Sell-side turnover (STT is on sell side for F&O)
        if "side" in grp.columns:
            sell_turnover = grp.loc[
                grp["side"].str.upper() == "SELL", "turnover"
            ].sum()
            buy_turnover = grp.loc[
                grp["side"].str.upper() == "BUY", "turnover"
            ].sum()
        else:
            sell_turnover = seg_turnover / 2
            buy_turnover = seg_turnover / 2

        seg_charges = {"turnover": round(seg_turnover, 2), "orders": seg_orders,
                       "clearing": 0.0, "ipft": 0.0, "dp_charges": 0.0}

        if seg in ("Equity",):
            seg_charges["brokerage"] = 0
            seg_charges["stt"] = round(seg_turnover * STT_EQUITY_DELIVERY, 2)
            seg_charges["exchange_txn"] = round(seg_turnover * EXCHANGE_TXN_EQUITY, 2)
            seg_charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_EQUITY_DELIVERY, 2)
            if "symbol" in grp.columns and "side" in grp.columns:
                scrips_sold = grp.loc[
                    grp["side"].str.upper() == "SELL", "symbol"
                ].nunique()
            else:
                scrips_sold = 0
            seg_charges["dp_charges"] = round(scrips_sold * DP_CHARGES_PER_SCRIP, 2)
        elif seg in ("F&O",):
            seg_charges["brokerage"] = round(seg_orders * BROKERAGE_PER_ORDER, 2)
            seg_charges["stt"] = round(sell_turnover * STT_FO_OPTIONS_SELL, 2)
            seg_charges["exchange_txn"] = round(seg_turnover * EXCHANGE_TXN_FO, 2)
            seg_charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)
            seg_charges["clearing"] = round(seg_turnover * CLEARING_CHARGE_RATE, 2)
        elif seg in ("Commodity",):
            seg_charges["brokerage"] = round(seg_orders * BROKERAGE_PER_ORDER, 2)
            seg_charges["stt"] = round(sell_turnover * CTT_COMMODITY_SELL, 2)
            seg_charges["exchange_txn"] = round(seg_turnover * EXCHANGE_TXN_COMMODITY, 2)
            seg_charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_COMMODITY, 2)
            seg_charges["ipft"] = round(seg_turnover * IPFT_RATE, 2)
        else:
            seg_charges["brokerage"] = round(seg_orders * BROKERAGE_PER_ORDER, 2)
            seg_charges["stt"] = round(sell_turnover * 0.0005, 2)
            seg_charges["exchange_txn"] = round(seg_turnover * 0.00003, 2)
            seg_charges["stamp_duty"] = round(buy_turnover * STAMP_DUTY_FO, 2)

        seg_charges["sebi"] = round(seg_turnover * SEBI_RATE_PER_CRORE / ONE_CRORE, 2)
        gst_base = (seg_charges["brokerage"] + seg_charges["exchange_txn"]
                     + seg_charges["sebi"] + seg_charges.get("clearing", 0))
        seg_charges["gst"] = round(gst_base * GST_RATE, 2)
        seg_charges["total"] = round(
            seg_charges["brokerage"] + seg_charges["stt"]
            + seg_charges["exchange_txn"] + seg_charges["gst"]
            + seg_charges["sebi"] + seg_charges["stamp_duty"]
            + seg_charges.get("clearing", 0) + seg_charges.get("ipft", 0)
            + seg_charges.get("dp_charges", 0), 2)

        segment_breakdown[seg] = seg_charges

        for k in total_charges:
            total_charges[k] += seg_charges.get(k, 0)

    # Round totals
    for k in total_charges:
        total_charges[k] = round(total_charges[k], 2)

    estimated_total = round(sum(total_charges.values()), 2)
    # Add actual broker-reported charges (from trades that had them)
    total_charges["total"] = round(estimated_total + actual_charge_total, 2)
    total_charges["turnover"] = round(df["turnover"].sum(), 2)
    total_charges["num_orders"] = num_orders
    total_charges["segment_breakdown"] = segment_breakdown
    total_charges["source"] = "mixed" if actual_charge_total > 0 else "estimated"

    return total_charges


def detect_carry_forward(trades_df: pd.DataFrame,
                         from_date=None, to_date=None,
                         open_positions_df=None) -> list[dict]:
    """Detect symbols where buy_qty != sell_qty (carry-forward positions).

    Excludes instruments that have already expired (based on symbol parsing)
    and instruments not present in the broker's actual open positions.

    Returns a list of dicts:
        [{symbol, buy_qty, sell_qty, open_qty, side, earliest_date, status}, ...]
    """
    if trades_df.empty or "symbol" not in trades_df.columns:
        return []

    df = trades_df.copy()
    coerce_numeric_columns(df)
    if "trade_date" in df.columns:
        df = filter_by_date_range(df, from_date, to_date)

    # Build set of actually open position symbols from broker data
    broker_open_syms = set()
    if open_positions_df is not None and not open_positions_df.empty:
        if "symbol" in open_positions_df.columns:
            broker_open_syms = set(open_positions_df["symbol"].str.upper())

    today = date.today()
    carry = []
    for sym, grp in df.groupby("symbol"):
        buy_mask = grp["side"].str.upper() == "BUY"
        sell_mask = grp["side"].str.upper() == "SELL"
        buy_qty = grp.loc[buy_mask, "qty"].sum()
        sell_qty = grp.loc[sell_mask, "qty"].sum()
        if buy_qty != sell_qty:
            # Check if instrument has expired
            expiry = parse_derivative_expiry(sym)
            if expiry and expiry < today:
                continue  # Expired — not a real open position

            # Check if symbol is in actual broker open positions
            if broker_open_syms and sym.upper() not in broker_open_syms:
                continue  # Not in broker's open positions — already closed

            open_qty = abs(buy_qty - sell_qty)
            side = "BUY" if buy_qty > sell_qty else "SELL"
            earliest = grp["trade_date"].min() if "trade_date" in grp.columns else None
            carry.append({
                "symbol": sym, "buy_qty": buy_qty, "sell_qty": sell_qty,
                "open_qty": open_qty, "side": side,
                "earliest_date": earliest,
            })
    return carry


def fifo_realized_pnl(trades_grp: pd.DataFrame) -> float:
    """Compute realized P&L using FIFO (First In, First Out) matching.

    This is the **industry standard** method used by Zerodha, Dhan, and NSE.
    Matches earliest buys with earliest sells chronologically.

    Args:
        trades_grp: DataFrame of trades for a SINGLE symbol, with columns:
            side, qty, price, trade_date

    Returns:
        Realized P&L (float).  Unmatched (open) quantity is excluded.
    """
    if trades_grp.empty:
        return 0.0

    df = trades_grp.copy()
    for col in ["qty", "price"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    if "trade_date" in df.columns:
        df = df.sort_values("trade_date")

    # Build FIFO queues: list of [remaining_qty, price]
    buy_queue = []
    sell_queue = []

    for _, row in df.iterrows():
        side = str(row.get("side", "")).upper()
        qty = float(row.get("qty", 0))
        price = float(row.get("price", 0))
        if qty <= 0:
            continue
        if side == "BUY":
            buy_queue.append([qty, price])
        elif side == "SELL":
            sell_queue.append([qty, price])

    realized_pnl = 0.0
    buy_index = 0
    sell_index = 0

    while buy_index < len(buy_queue) and sell_index < len(sell_queue):
        match_qty = min(buy_queue[buy_index][0], sell_queue[sell_index][0])
        realized_pnl += match_qty * (sell_queue[sell_index][1] - buy_queue[buy_index][1])

        buy_queue[buy_index][0] -= match_qty
        sell_queue[sell_index][0] -= match_qty

        if buy_queue[buy_index][0] <= 0:
            buy_index += 1
        if sell_queue[sell_index][0] <= 0:
            sell_index += 1

    return round(realized_pnl, 2)


def _matched_pnl(buy_qty: float, sell_qty: float,
                  buy_value: float, sell_value: float) -> float:
    """Aggregate fallback — used only when individual trades are not available.

    For fully closed positions (buy_qty == sell_qty) the result is identical
    to FIFO.  For partially matched positions this uses average-price, which
    may differ slightly from FIFO.  Prefer ``fifo_realized_pnl()`` whenever
    individual trade rows are available.
    """
    if buy_qty == 0 and sell_qty == 0:
        return 0.0
    if buy_qty == sell_qty:
        return round(sell_value - buy_value, 2)
    matched = min(buy_qty, sell_qty)
    if matched == 0:
        return 0.0
    avg_buy = buy_value / buy_qty if buy_qty > 0 else 0
    avg_sell = sell_value / sell_qty if sell_qty > 0 else 0
    return round(matched * (avg_sell - avg_buy), 2)


def compute_kpis(trades_df: pd.DataFrame, from_date=None, to_date=None) -> dict:
    """Compute key performance indicators from a trades DataFrame.

    Uses **FIFO** (First In, First Out) P&L per symbol — the industry
    standard method used by Zerodha, Dhan, and NSE.
    Unmatched (open/expired) quantity is excluded from realized P&L.
    """
    if trades_df.empty:
        return _empty_kpis()

    df = trades_df.copy()
    if "side" in df.columns and "qty" in df.columns and "price" in df.columns:
        coerce_numeric_columns(df)
        df = filter_by_date_range(df, from_date, to_date)

        # Per-symbol P&L: FIFO matching (industry standard)
        pnl_list = []
        symbol_details = []  # for diagnostics
        total_executions = len(df)  # actual trade row count
        for sym, grp in df.groupby("symbol"):
            sym_pnl = fifo_realized_pnl(grp)
            buy_mask = grp["side"].str.upper() == "BUY"
            sell_mask = grp["side"].str.upper() == "SELL"
            buy_qty = grp.loc[buy_mask, "qty"].sum()
            sell_qty = grp.loc[sell_mask, "qty"].sum()
            symbol_details.append({
                "symbol": sym, "pnl": sym_pnl,
                "buy_qty": buy_qty, "sell_qty": sell_qty,
                "num_trades": len(grp),
            })
            if sym_pnl != 0:
                pnl_list.append(sym_pnl)

    elif "pnl" in df.columns:
        total_executions = len(df)
        if "trade_status" in df.columns:
            df = df[df["trade_status"] != "open"]
        sym_pnl = df.groupby("symbol")["pnl"].sum()
        pnl_list = [round(v, 2) for v in sym_pnl[sym_pnl != 0].values]
        symbol_details = []
    else:
        return _empty_kpis()

    if not pnl_list:
        kpis = _empty_kpis()
        kpis["total_trades"] = total_executions
        kpis["symbol_details"] = symbol_details
        return kpis

    pnl = pd.Series(pnl_list)
    winners = pnl[pnl > 0]
    losers = pnl[pnl < 0]
    total_positions = len(pnl)  # unique symbols with non-zero P&L

    win_rate = len(winners) / total_positions if total_positions > 0 else 0
    avg_win = winners.mean() if len(winners) > 0 else 0
    avg_loss = losers.mean() if len(losers) > 0 else 0
    expectancy = (win_rate * avg_win) + ((1 - win_rate) * avg_loss) if total_positions > 0 else 0

    # Max drawdown from daily P&L
    daily_pnl, _ = _simple_daily_pnl(trades_df, from_date, to_date)
    daily_pnl = {k: v for k, v in daily_pnl.items()
                 if k is not None} if daily_pnl else {}
    try:
        daily_pnl = {k: v for k, v in daily_pnl.items()
                     if pd.notna(k)}
    except Exception:
        daily_pnl = {}
    if daily_pnl:
        sorted_items = sorted(daily_pnl.items(), key=lambda x: x[0])
        cum_vals = pd.Series([v for _, v in sorted_items]).cumsum()
        peak = cum_vals.cummax()
        dd = cum_vals - peak
        max_drawdown = dd.min()
    else:
        max_drawdown = 0

    # Profit factor
    gross_profit = winners.sum() if len(winners) > 0 else 0
    gross_loss = abs(losers.sum()) if len(losers) > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

    return {
        "total_trades": total_executions,          # actual trade rows
        "total_positions": total_positions,         # unique symbols w/ P&L
        "winners": len(winners),
        "losers": len(losers),
        "breakeven": total_positions - len(winners) - len(losers),
        "win_rate": round(win_rate * 100, 1),
        "net_pnl": round(pnl.sum(), 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "avg_winner": round(avg_win, 2),
        "avg_loser": round(avg_loss, 2),
        "largest_win": round(winners.max(), 2) if len(winners) > 0 else 0,
        "largest_loss": round(losers.min(), 2) if len(losers) > 0 else 0,
        "expectancy": round(expectancy, 2),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown": round(max_drawdown, 2),
        "avg_rr": round(abs(avg_win / avg_loss), 2) if avg_loss != 0 else 0,
        "symbol_details": symbol_details,           # per-symbol breakdown
    }


def _empty_kpis() -> dict:
    return {
        "total_trades": 0, "total_positions": 0,
        "winners": 0, "losers": 0, "breakeven": 0,
        "win_rate": 0, "net_pnl": 0, "gross_profit": 0, "gross_loss": 0,
        "avg_winner": 0, "avg_loser": 0, "largest_win": 0, "largest_loss": 0,
        "expectancy": 0, "profit_factor": 0, "max_drawdown": 0, "avg_rr": 0,
        "symbol_details": [],
    }


def segment_wise_pnl(trades_df: pd.DataFrame) -> pd.DataFrame:
    """Group trades by segment and compute P&L stats per segment."""
    if trades_df.empty or "segment" not in trades_df.columns:
        return pd.DataFrame()
    if "pnl" not in trades_df.columns:
        return pd.DataFrame()
    grouped = trades_df.groupby("segment").agg(
        total_trades=("pnl", "count"),
        net_pnl=("pnl", "sum"),
        avg_pnl=("pnl", "mean"),
        max_win=("pnl", "max"),
        max_loss=("pnl", "min"),
    ).round(2).reset_index()
    grouped["winners"] = trades_df[trades_df["pnl"] > 0].groupby("segment")["pnl"].count().reindex(grouped["segment"]).fillna(0).values
    grouped["win_rate"] = (grouped["winners"] / grouped["total_trades"] * 100).round(1)
    return grouped.sort_values("net_pnl", ascending=False)


def _simple_daily_pnl(trades_df: pd.DataFrame,
                      from_date=None, to_date=None) -> dict:
    """Compute daily P&L using matched-quantity P&L per symbol.

    For each symbol, computes realized P&L on matched buy/sell qty only,
    then attributes that P&L to the date of the last trade for that
    symbol (when the position was effectively realized).

    Returns (dict of {date: pnl}, dict of {date: num_trades}).
    """
    df = trades_df.copy()
    coerce_numeric_columns(df)
    df = filter_by_date_range(df, from_date, to_date)

    daily_pnl = {}
    daily_trades = {}

    for _sym, grp in df.groupby("symbol"):
        sym_pnl = fifo_realized_pnl(grp)

        # Attribute P&L to the date of the last trade for this symbol
        last_dt = grp["trade_date"].max()
        if pd.isna(last_dt):
            continue
        dt = last_dt.date() if hasattr(last_dt, "date") else last_dt

        daily_pnl.setdefault(dt, 0.0)
        daily_pnl[dt] += sym_pnl
        daily_trades.setdefault(dt, 0)
        daily_trades[dt] += len(grp)

    return daily_pnl, daily_trades




def daily_pnl_series(trades_df: pd.DataFrame,
                     from_date=None, to_date=None) -> pd.DataFrame:
    """Compute daily P&L time series for equity curve (buy_value vs sell_value per symbol)."""
    if trades_df.empty or "trade_date" not in trades_df.columns:
        return pd.DataFrame(columns=["date", "daily_pnl", "cumulative_pnl"])

    daily_pnl, daily_trades = _simple_daily_pnl(trades_df, from_date, to_date)

    if not daily_pnl:
        return pd.DataFrame(columns=["date", "daily_pnl", "cumulative_pnl"])

    rows = []
    for dt in sorted(daily_pnl.keys()):
        rows.append({
            "date": dt,
            "daily_pnl": round(daily_pnl[dt], 2),
            "trades": daily_trades.get(dt, 0),
        })

    daily = pd.DataFrame(rows)
    daily["cumulative_pnl"] = daily["daily_pnl"].cumsum()
    return daily


def carry_forward_summary(positions_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize carry-forward positions."""
    if positions_df.empty:
        return pd.DataFrame()
    cf = positions_df[positions_df.get("is_carry_forward", False) == True].copy()
    if cf.empty:
        return pd.DataFrame()
    return cf[["symbol", "exchange", "qty", "avg_price", "ltp",
               "unrealized_pnl", "overnight_qty", "broker"]].copy()


def calculate_drawdown_series(equity_curve: pd.Series) -> pd.Series:
    """Calculate running drawdown from an equity curve."""
    peak = equity_curve.cummax()
    drawdown = equity_curve - peak
    return drawdown


def format_indian_number(num: float) -> str:
    """Format number in Indian notation (lakhs, crores)."""
    if abs(num) >= CRORE:
        return f"{num / CRORE:,.2f} Cr"
    elif abs(num) >= LAKH:
        return f"{num / LAKH:,.2f} L"
    elif abs(num) >= THOUSAND:
        return f"{num / THOUSAND:,.1f} K"
    return f"{num:,.2f}"


def format_rupee(num: float) -> str:
    """Format as Indian Rupee string."""
    sign = "-" if num < 0 else ""
    abs_num = abs(num)
    if abs_num >= CRORE:
        return f"{sign}Rs.{abs_num / CRORE:,.2f} Cr"
    elif abs_num >= LAKH:
        return f"{sign}Rs.{abs_num / LAKH:,.2f} L"
    return f"{sign}Rs.{abs_num:,.2f}"
