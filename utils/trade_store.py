"""Local SQLite trade store — persists fetched trades as a local RDBMS.

Tables:
  - trades:    One row per trade execution (after partial-fill merge).
               UNIQUE on (trade_id, broker, symbol) to prevent duplicates.
  - fetch_log: Tracks which (broker, from_date, to_date) ranges have been
               fetched so incremental fetches only pull new data.
  - broker_pnl: Caches broker-reported P&L per fetch so dashboard can
               show authoritative numbers without re-fetching.

Kite Connect only returns today's trades; this store accumulates history.
Supports CSV import from Zerodha Console for historical data.
"""

import contextlib
import io
import json
import logging
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "journal_data.db"

_TRADE_COLS = [
    "trade_id", "trade_date", "exchange", "symbol", "instrument_type",
    "side", "qty", "price", "product", "order_type", "broker",
    "segment", "margin_type", "order_id", "charges",
    "pnl", "net_pnl", "trade_status",
]

_STR_COLS = {
    "trade_id", "trade_date", "exchange", "symbol", "instrument_type",
    "side", "product", "order_type", "broker",
    "segment", "margin_type", "order_id", "trade_status",
}


def _get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist.  Safe to call multiple times."""
    conn = _get_conn()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id    TEXT    NOT NULL,
            trade_date  TEXT    NOT NULL,
            exchange    TEXT,
            symbol      TEXT    NOT NULL,
            instrument_type TEXT,
            side        TEXT    NOT NULL,
            qty         REAL    NOT NULL,
            price       REAL    NOT NULL,
            product     TEXT,
            order_type  TEXT,
            broker      TEXT    NOT NULL,
            segment     TEXT,
            margin_type TEXT,
            order_id    TEXT,
            charges     REAL    DEFAULT 0,
            pnl         REAL    DEFAULT 0,
            net_pnl     REAL    DEFAULT 0,
            trade_status TEXT   DEFAULT 'closed',
            created_at  TEXT    DEFAULT (datetime('now','localtime')),
            UNIQUE(trade_id, broker, symbol)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS fetch_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            broker      TEXT    NOT NULL,
            from_date   TEXT    NOT NULL,
            to_date     TEXT    NOT NULL,
            trade_count INTEGER DEFAULT 0,
            fetched_at  TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS broker_pnl (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            broker      TEXT    NOT NULL,
            from_date   TEXT    NOT NULL,
            to_date     TEXT    NOT NULL,
            pnl_json    TEXT,
            fetched_at  TEXT    DEFAULT (datetime('now','localtime')),
            UNIQUE(broker, from_date, to_date)
        )
    """)

    # Create indexes for fast queries
    conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_date ON trades(trade_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_broker ON trades(broker)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_fetch_log_broker ON fetch_log(broker, from_date, to_date)")

    # ── Migrations for existing DBs ──
    _migrate(conn)

    conn.commit()
    conn.close()


def _migrate(conn):
    """Add columns / tables that may be missing from older schema versions."""
    cursor = conn.execute("PRAGMA table_info(trades)")
    existing_cols = {row[1] for row in cursor.fetchall()}
    migrations = {
        "trade_status": "ALTER TABLE trades ADD COLUMN trade_status TEXT DEFAULT 'closed'",
        "order_id":     "ALTER TABLE trades ADD COLUMN order_id TEXT",
        "created_at":   "ALTER TABLE trades ADD COLUMN created_at TEXT DEFAULT (datetime('now','localtime'))",
    }
    for col_name, alter_sql in migrations.items():
        if col_name not in existing_cols:
            try:
                conn.execute(alter_sql)
            except Exception as exc:
                log.warning("Migration for column '%s' failed: %s", col_name, exc)


# ── CRUD operations ──────────────────────────────────────────────────

def save_trades(trades_df: pd.DataFrame) -> int:
    """Upsert trades to local DB.  Returns number of new rows inserted.

    Uses INSERT OR REPLACE — if a row with the same (trade_id, broker, symbol)
    already exists, it is replaced with the newer data (updated P&L, charges, etc.).
    """
    if trades_df.empty:
        return 0

    init_db()
    conn = _get_conn()

    df = trades_df.copy()
    # Ensure trade_date stored as ISO string
    if "trade_date" in df.columns:
        df["trade_date"] = pd.to_datetime(
            df["trade_date"], errors="coerce"
        ).dt.strftime("%Y-%m-%d %H:%M:%S")

    for col_name in _TRADE_COLS:
        if col_name not in df.columns:
            if col_name == "trade_status":
                df[col_name] = "closed"
            elif col_name in _STR_COLS:
                df[col_name] = ""
            else:
                df[col_name] = 0.0

    df = df[_TRADE_COLS]

    for col_name in _STR_COLS:
        if col_name in df.columns:
            df[col_name] = df[col_name].fillna("").astype(str)
    for col_name in df.columns:
        if col_name not in _STR_COLS:
            df[col_name] = pd.to_numeric(df[col_name], errors="coerce").fillna(0)

    before = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]

    placeholders = ", ".join(["?"] * len(_TRADE_COLS))
    sql = (f"INSERT OR REPLACE INTO trades "
           f"({', '.join(_TRADE_COLS)}) VALUES ({placeholders})")
    conn.executemany(sql, df.values.tolist())
    conn.commit()

    after = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    inserted = after - before
    conn.close()
    log.info(f"save_trades: {len(df)} rows processed, {inserted} new")
    return inserted


def load_trades(from_date: date | None = None, to_date: date | None = None,
                broker: str | None = None) -> pd.DataFrame:
    """Load trades from local DB with optional filters."""
    init_db()
    conn = _get_conn()

    query = "SELECT * FROM trades WHERE 1=1"
    params = []

    if from_date:
        query += " AND trade_date >= ?"
        params.append(from_date.strftime("%Y-%m-%d"))
    if to_date:
        query += " AND trade_date < ?"
        params.append((to_date + timedelta(days=1)).strftime("%Y-%m-%d"))
    if broker and broker != "All":
        query += " AND broker = ?"
        params.append(broker)

    query += " ORDER BY trade_date ASC"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    # Drop internal DB columns the rest of the app doesn't use
    for drop_col in ("id", "created_at"):
        if drop_col in df.columns:
            df = df.drop(columns=[drop_col])

    if not df.empty and "trade_date" in df.columns:
        df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce")

    return df


def get_date_range() -> tuple | None:
    """Return (earliest_date, latest_date) in the store, or None if empty."""
    init_db()
    conn = _get_conn()
    row = conn.execute(
        "SELECT MIN(trade_date), MAX(trade_date) FROM trades"
    ).fetchone()
    conn.close()
    if row and row[0]:
        return (
            pd.to_datetime(row[0]).date(),
            pd.to_datetime(row[1]).date(),
        )
    return None


def get_trade_count(broker: str | None = None) -> int:
    """Return total number of stored trades, optionally filtered by broker."""
    init_db()
    conn = _get_conn()
    if broker:
        count = conn.execute(
            "SELECT COUNT(*) FROM trades WHERE broker=?", (broker,)
        ).fetchone()[0]
    else:
        count = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    conn.close()
    return count


def get_db_summary() -> dict:
    """Return a summary of the DB contents for diagnostics."""
    init_db()
    conn = _get_conn()
    total = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    brokers = conn.execute(
        "SELECT broker, COUNT(*) as cnt, MIN(trade_date), MAX(trade_date) "
        "FROM trades GROUP BY broker"
    ).fetchall()
    fetches = conn.execute(
        "SELECT broker, from_date, to_date, trade_count, fetched_at "
        "FROM fetch_log ORDER BY fetched_at DESC LIMIT 20"
    ).fetchall()
    conn.close()
    return {
        "total_trades": total,
        "brokers": [
            {"broker": b, "count": c, "from": f, "to": t}
            for b, c, f, t in brokers
        ],
        "recent_fetches": [
            {"broker": b, "from": f, "to": t, "count": c, "at": a}
            for b, f, t, c, a in fetches
        ],
    }


# ── Fetch log ────────────────────────────────────────────────────────

def log_fetch(broker: str, from_date: date, to_date: date, trade_count: int):
    """Record that a date range has been fetched from a broker."""
    init_db()
    conn = _get_conn()
    conn.execute(
        "INSERT INTO fetch_log (broker, from_date, to_date, trade_count) "
        "VALUES (?, ?, ?, ?)",
        (broker, from_date.strftime("%Y-%m-%d"),
         to_date.strftime("%Y-%m-%d"), trade_count),
    )
    conn.commit()
    conn.close()


def is_range_fetched(broker: str, from_date: date, to_date: date) -> bool:
    """Check if a date range has already been fully fetched for a broker."""
    init_db()
    conn = _get_conn()
    # A range is "fetched" if there's a fetch_log entry that covers it completely
    row = conn.execute(
        "SELECT COUNT(*) FROM fetch_log "
        "WHERE broker=? AND from_date<=? AND to_date>=?",
        (broker, from_date.strftime("%Y-%m-%d"),
         to_date.strftime("%Y-%m-%d")),
    ).fetchone()
    conn.close()
    return row[0] > 0


def get_unfetched_range(broker: str, from_date: date, to_date: date) -> list:
    """Return list of (from, to) sub-ranges NOT yet fetched for a broker.

    Compares requested range against fetch_log entries and returns only
    the gaps.  If fully fetched, returns empty list.
    """
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT from_date, to_date FROM fetch_log "
        "WHERE broker=? AND to_date >= ? AND from_date <= ? "
        "ORDER BY from_date",
        (broker, from_date.strftime("%Y-%m-%d"),
         to_date.strftime("%Y-%m-%d")),
    ).fetchall()
    conn.close()

    if not rows:
        return [(from_date, to_date)]  # nothing fetched, need full range

    # Build set of already-fetched dates
    fetched_dates = set()
    for f, t in rows:
        fd = pd.to_datetime(f).date()
        td = pd.to_datetime(t).date()
        d = fd
        while d <= td:
            fetched_dates.add(d)
            d += timedelta(days=1)

    # Find gaps
    gaps = []
    d = from_date
    gap_start = None
    while d <= to_date:
        if d not in fetched_dates:
            if gap_start is None:
                gap_start = d
        else:
            if gap_start is not None:
                gaps.append((gap_start, d - timedelta(days=1)))
                gap_start = None
        d += timedelta(days=1)
    if gap_start is not None:
        gaps.append((gap_start, to_date))

    return gaps


# ── Broker P&L cache ─────────────────────────────────────────────────

def save_broker_pnl(broker: str, from_date: date, to_date: date, pnl_data: dict):
    """Cache broker-reported P&L for a date range."""
    init_db()
    conn = _get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO broker_pnl (broker, from_date, to_date, pnl_json) "
        "VALUES (?, ?, ?, ?)",
        (broker, from_date.strftime("%Y-%m-%d"),
         to_date.strftime("%Y-%m-%d"), json.dumps(pnl_data)),
    )
    conn.commit()
    conn.close()


def load_broker_pnl(from_date: date, to_date: date) -> dict:
    """Load cached broker P&L for a date range.  Returns {broker: pnl_dict}."""
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT broker, pnl_json FROM broker_pnl "
        "WHERE from_date=? AND to_date=?",
        (from_date.strftime("%Y-%m-%d"), to_date.strftime("%Y-%m-%d")),
    ).fetchall()
    conn.close()
    result = {}
    for broker, pnl_json in rows:
        with contextlib.suppress(json.JSONDecodeError, TypeError):
            result[broker] = json.loads(pnl_json)
    return result


# ── Database management ──────────────────────────────────────────────

def recreate_db():
    """Drop ALL tables and recreate from scratch.  Destructive!"""
    conn = _get_conn()
    conn.execute("DROP TABLE IF EXISTS trades")
    conn.execute("DROP TABLE IF EXISTS fetch_log")
    conn.execute("DROP TABLE IF EXISTS broker_pnl")
    conn.commit()
    conn.close()
    init_db()
    log.info("Database recreated from scratch")


def delete_trades(from_date: date | None = None, to_date: date | None = None,
                  broker: str | None = None) -> int:
    """Delete trades matching the filter.  Returns count of deleted rows."""
    init_db()
    conn = _get_conn()
    query = "DELETE FROM trades WHERE 1=1"
    params = []
    if from_date:
        query += " AND trade_date >= ?"
        params.append(from_date.strftime("%Y-%m-%d"))
    if to_date:
        query += " AND trade_date < ?"
        params.append((to_date + timedelta(days=1)).strftime("%Y-%m-%d"))
    if broker:
        query += " AND broker = ?"
        params.append(broker)

    cursor = conn.execute(query, params)
    deleted = cursor.rowcount

    # Also remove matching fetch_log entries
    log_query = "DELETE FROM fetch_log WHERE 1=1"
    log_params = []
    if broker:
        log_query += " AND broker = ?"
        log_params.append(broker)
    if from_date and to_date:
        log_query += " AND from_date >= ? AND to_date <= ?"
        log_params.extend([from_date.strftime("%Y-%m-%d"),
                           to_date.strftime("%Y-%m-%d")])
    conn.execute(log_query, log_params)

    # Remove matching broker_pnl cache
    if from_date and to_date:
        pnl_query = "DELETE FROM broker_pnl WHERE from_date=? AND to_date=?"
        pnl_params = [from_date.strftime("%Y-%m-%d"),
                      to_date.strftime("%Y-%m-%d")]
        if broker:
            pnl_query += " AND broker=?"
            pnl_params.append(broker)
        conn.execute(pnl_query, pnl_params)

    conn.commit()
    conn.close()
    log.info(f"Deleted {deleted} trades")
    return deleted


# ── CSV IMPORT ────────────────────────────────────────────────────────

# Column mapping: Zerodha Console CSV → our standard columns
_ZERODHA_CSV_MAP = {
    # trade_date
    "trade_date": "trade_date", "trade date": "trade_date",
    "order_execution_time": "trade_date", "order execution time": "trade_date",
    "fill_timestamp": "trade_date",
    # symbol
    "symbol": "symbol", "tradingsymbol": "symbol", "trading symbol": "symbol",
    "instrument": "symbol", "scrip": "symbol", "scrip name": "symbol",
    # exchange
    "exchange": "exchange",
    # segment
    "segment": "segment",
    # side
    "trade_type": "side", "trade type": "side", "transaction_type": "side",
    "transaction type": "side", "type": "side", "buy/sell": "side",
    "side": "side",
    # qty
    "quantity": "qty", "qty": "qty", "traded qty": "qty",
    "traded quantity": "qty", "filled_quantity": "qty",
    # price
    "price": "price", "trade_price": "price", "trade price": "price",
    "avg_price": "price", "average_price": "price", "avg price": "price",
    # trade_id
    "trade_id": "trade_id", "trade id": "trade_id", "trade_no": "trade_id",
    "trade no": "trade_id",
    # order_id
    "order_id": "order_id", "order id": "order_id", "order_no": "order_id",
    "order no": "order_id",
    # product
    "product": "product", "product_type": "product", "product type": "product",
    # order_type
    "order_type": "order_type", "order type": "order_type",
    # instrument_type
    "instrument_type": "instrument_type", "instrument type": "instrument_type",
    "series": "instrument_type",
    # isin
    "isin": "isin",
}

# Exchange → Segment mapping
_EXCHANGE_SEGMENT = {
    "NSE": "Equity", "BSE": "Equity",
    "NFO": "F&O", "BFO": "F&O",
    "MCX": "Commodity", "CDS": "Currency",
}


def parse_zerodha_csv(file_content, filename="upload.csv") -> pd.DataFrame:
    """Parse a CSV file (Zerodha Console tradebook export or generic format)
    and return a standardized DataFrame ready for save_trades().

    Handles:
    - Zerodha Console tradebook CSV
    - Zerodha tax P&L CSV
    - Generic CSV with common column names
    """
    # Try reading with different encodings
    for encoding in ["utf-8", "latin-1", "cp1252"]:
        try:
            if isinstance(file_content, bytes):
                raw = pd.read_csv(io.BytesIO(file_content), encoding=encoding)
            else:
                raw = pd.read_csv(io.StringIO(file_content), encoding=encoding)
            break
        except Exception:
            continue
    else:
        raise ValueError("Could not parse CSV file. Check encoding and format.")

    if raw.empty:
        return pd.DataFrame()

    # Normalize column names: strip, lowercase
    raw.columns = [c.strip().lower() for c in raw.columns]

    # Map columns to standard names
    mapped = pd.DataFrame()
    for raw_col in raw.columns:
        std_col = _ZERODHA_CSV_MAP.get(raw_col)
        if std_col and std_col not in mapped.columns:
            mapped[std_col] = raw[raw_col]

    if mapped.empty or "symbol" not in mapped.columns:
        raise ValueError(
            f"CSV columns not recognized. Found: {list(raw.columns)}. "
            "Expected at least 'symbol' (or 'tradingsymbol') and 'trade_date'."
        )

    # Parse trade_date
    if "trade_date" in mapped.columns:
        mapped["trade_date"] = pd.to_datetime(mapped["trade_date"],
                                               dayfirst=True, errors="coerce")
    else:
        mapped["trade_date"] = pd.Timestamp.now()

    # Numeric columns
    if "qty" in mapped.columns:
        mapped["qty"] = pd.to_numeric(mapped["qty"], errors="coerce").fillna(0).abs()
    else:
        mapped["qty"] = 0

    if "price" in mapped.columns:
        mapped["price"] = pd.to_numeric(mapped["price"], errors="coerce").fillna(0)
    else:
        mapped["price"] = 0

    # Normalize side → BUY/SELL
    if "side" in mapped.columns:
        mapped["side"] = mapped["side"].astype(str).str.strip().str.upper()
        mapped["side"] = mapped["side"].replace({
            "B": "BUY", "S": "SELL", "BUY": "BUY", "SELL": "SELL",
        })
    else:
        mapped["side"] = "BUY"

    # Generate trade_id if missing
    if "trade_id" not in mapped.columns:
        if "order_id" in mapped.columns:
            mapped["trade_id"] = mapped["order_id"].astype(str)
        else:
            mapped["trade_id"] = [
                f"CSV-{i}-{hash(str(row.values))}"
                for i, (_, row) in enumerate(mapped.iterrows())
            ]

    # Segment from exchange
    if "segment" not in mapped.columns and "exchange" in mapped.columns:
        mapped["segment"] = mapped["exchange"].map(_EXCHANGE_SEGMENT).fillna("Other")
    elif "segment" not in mapped.columns:
        mapped["segment"] = "Equity"

    # Defaults
    mapped["broker"] = "Zerodha"
    if "product" not in mapped.columns:
        mapped["product"] = ""
    if "order_type" not in mapped.columns:
        mapped["order_type"] = ""
    if "instrument_type" not in mapped.columns:
        mapped["instrument_type"] = ""
    if "exchange" not in mapped.columns:
        mapped["exchange"] = "NSE"
    if "margin_type" not in mapped.columns:
        product_margin = {"MIS": "MIS (Intraday)", "NRML": "NRML (Overnight)",
                          "CNC": "CNC (Delivery)", "CO": "CO", "BO": "BO"}
        mapped["margin_type"] = mapped["product"].map(product_margin).fillna(mapped["product"])

    # Drop rows with no symbol or date
    mapped = mapped.dropna(subset=["symbol", "trade_date"])

    return mapped
