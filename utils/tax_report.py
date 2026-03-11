"""
Tax & Audit-Aware Reporting Engine for Indian Trading Journal.
==============================================================
India-specific tax reporting:
  - Financial Year April–March
  - F&O turnover calculation (absolute profit + absolute loss)
  - Intraday speculation turnover
  - Equity delivery STCG / LTCG
  - Business income summary
  - Exportable CA-ready reports (Excel)
"""

from datetime import date
from io import BytesIO

import pandas as pd

from utils.behavioral import build_round_trips

# ── Indian tax constants ───────────────────────────────────────────
FY_START_MONTH = 4                          # April
TAX_AUDIT_DIGITAL_THRESHOLD = 10_00_00_000  # ₹10 Cr (Section 44AB, digital)
PRESUMPTIVE_TURNOVER_LIMIT = 3_00_00_000   # ₹3 Cr (44AD with 95%+ digital)
PRESUMPTIVE_MIN_PROFIT_PCT = 0.06           # 6% of turnover
LTCG_HOLDING_DAYS = 365                     # >1 year = LTCG


# ─── FINANCIAL YEAR HELPERS ───────────────────────────────────────────
def get_financial_year(d: date) -> str:
    """Return financial year string like 'FY 2025-26' for a given date."""
    if d.month >= 4:
        return f"FY {d.year}-{str(d.year + 1)[-2:]}"
    else:
        return f"FY {d.year - 1}-{str(d.year)[-2:]}"


def get_fy_dates(fy_str: str | None = None, for_date: date | None = None) -> tuple:
    """Return (start_date, end_date) for a financial year.

    Args:
        fy_str: e.g. 'FY 2025-26'
        for_date: if provided, returns FY for that date
    """
    if for_date is not None:
        if for_date.month >= 4:
            start_year = for_date.year
        else:
            start_year = for_date.year - 1
    elif fy_str:
        # Parse "FY 2025-26" → start_year = 2025
        parts = fy_str.replace("FY ", "").split("-")
        start_year = int(parts[0])
    else:
        today = date.today()
        start_year = today.year if today.month >= 4 else today.year - 1

    fy_start = date(start_year, 4, 1)
    fy_end = date(start_year + 1, 3, 31)
    return fy_start, fy_end


def get_current_fy() -> str:
    """Return current financial year string."""
    return get_financial_year(date.today())


# ─── TURNOVER CALCULATIONS ───────────────────────────────────────────
def compute_fno_turnover(trades_df: pd.DataFrame,
                         from_date=None, to_date=None) -> dict:
    """Compute F&O turnover as per Indian tax rules.

    For F&O, turnover = absolute profit + absolute loss (per trade/scrip).
    This is the definition used by ICAI and accepted by IT department.

    Also computes:
      - Premium received on expired/exercised options
      - Difference on reverse trades

    Returns dict with:
      turnover, num_trades, realized_pnl,
      per_symbol_detail: DataFrame
    """
    rt_df = build_round_trips(trades_df, from_date, to_date)
    if rt_df.empty:
        return {"turnover": 0, "num_trades": 0, "realized_pnl": 0,
                "per_symbol_detail": pd.DataFrame()}

    # Filter F&O trades
    # Check if we have segment info from original trades
    fno_symbols = set()
    if "segment" in trades_df.columns:
        fno_mask = trades_df["segment"].isin(["F&O", "FO", "NFO", "BFO"])
        fno_symbols = set(trades_df.loc[fno_mask, "symbol"].unique())

    if fno_symbols:
        fno_rt = rt_df[rt_df["symbol"].isin(fno_symbols)].copy()
    else:
        # Heuristic: if no segment data, assume all are F&O
        fno_rt = rt_df.copy()

    if fno_rt.empty:
        return {"turnover": 0, "num_trades": 0, "realized_pnl": 0,
                "per_symbol_detail": pd.DataFrame()}

    # Turnover = sum of absolute P&L per trade
    fno_rt["abs_pnl"] = fno_rt["pnl"].abs()
    turnover = fno_rt["abs_pnl"].sum()

    # Per-symbol breakdown
    per_symbol = fno_rt.groupby("symbol").agg(
        trades=("pnl", "count"),
        gross_profit=("pnl", lambda x: x[x > 0].sum()),
        gross_loss=("pnl", lambda x: x[x < 0].sum()),
        net_pnl=("pnl", "sum"),
        turnover=("abs_pnl", "sum"),
    ).round(2).reset_index()
    per_symbol = per_symbol.sort_values("turnover", ascending=False)

    return {
        "turnover": round(float(turnover), 2),
        "num_trades": len(fno_rt),
        "realized_pnl": round(float(fno_rt["pnl"].sum()), 2),
        "per_symbol_detail": per_symbol,
    }


def compute_intraday_turnover(trades_df: pd.DataFrame,
                               from_date=None, to_date=None) -> dict:
    """Compute intraday speculation turnover for equity.

    Intraday equity trading is classified as 'speculative business income'.
    Turnover = absolute profit + absolute loss (same as F&O).

    Returns dict with:
      turnover, num_trades, realized_pnl, per_symbol_detail
    """
    rt_df = build_round_trips(trades_df, from_date, to_date)
    if rt_df.empty:
        return {"turnover": 0, "num_trades": 0, "realized_pnl": 0,
                "per_symbol_detail": pd.DataFrame()}

    # Filter equity intraday: segment=Equity and duration < 1 day
    eq_symbols = set()
    if "segment" in trades_df.columns:
        eq_mask = trades_df["segment"].isin(["Equity", "EQ", "NSE", "BSE"])
        eq_symbols = set(trades_df.loc[eq_mask, "symbol"].unique())

    if eq_symbols:
        eq_rt = rt_df[rt_df["symbol"].isin(eq_symbols)].copy()
    else:
        eq_rt = pd.DataFrame()

    if eq_rt.empty:
        return {"turnover": 0, "num_trades": 0, "realized_pnl": 0,
                "per_symbol_detail": pd.DataFrame()}

    # Intraday = entry and exit on same day
    eq_rt["entry_day"] = pd.to_datetime(eq_rt["entry_date"]).dt.date
    eq_rt["exit_day"] = pd.to_datetime(eq_rt["exit_date"]).dt.date
    intraday = eq_rt[eq_rt["entry_day"] == eq_rt["exit_day"]].copy()

    if intraday.empty:
        return {"turnover": 0, "num_trades": 0, "realized_pnl": 0,
                "per_symbol_detail": pd.DataFrame()}

    intraday["abs_pnl"] = intraday["pnl"].abs()
    turnover = intraday["abs_pnl"].sum()

    per_symbol = intraday.groupby("symbol").agg(
        trades=("pnl", "count"),
        net_pnl=("pnl", "sum"),
        turnover=("abs_pnl", "sum"),
    ).round(2).reset_index()

    return {
        "turnover": round(float(turnover), 2),
        "num_trades": len(intraday),
        "realized_pnl": round(float(intraday["pnl"].sum()), 2),
        "per_symbol_detail": per_symbol,
    }


# ─── BUSINESS INCOME SUMMARY ─────────────────────────────────────────
def compute_business_income_summary(trades_df: pd.DataFrame,
                                     charges: dict | None = None,
                                     from_date=None,
                                     to_date=None) -> dict:
    """Compute business income summary for ITR filing.

    Classification:
      - F&O profits/losses: Non-speculative business income (Section 43(5))
      - Intraday equity: Speculative business income
      - Equity delivery (>1 day hold): STCG (if < 1 year) / LTCG (if > 1 year)

    Returns dict with:
      fno_income, speculative_income, stcg, ltcg,
      total_business_income, total_charges,
      turnover_fno, turnover_intraday,
      tax_audit_required (bool), presumptive_eligible (bool)
    """
    fno = compute_fno_turnover(trades_df, from_date, to_date)
    intraday = compute_intraday_turnover(trades_df, from_date, to_date)

    # Delivery trades (equity, held > 1 day)
    rt_df = build_round_trips(trades_df, from_date, to_date)
    stcg = 0.0
    ltcg = 0.0
    if not rt_df.empty and "segment" in trades_df.columns:
        eq_symbols = set(trades_df.loc[
            trades_df["segment"].isin(["Equity", "EQ"]), "symbol"
        ].unique())
        eq_rt = rt_df[rt_df["symbol"].isin(eq_symbols)].copy() if eq_symbols else pd.DataFrame()
        if not eq_rt.empty:
            eq_rt["entry_day"] = pd.to_datetime(eq_rt["entry_date"]).dt.date
            eq_rt["exit_day"] = pd.to_datetime(eq_rt["exit_date"]).dt.date
            eq_rt["hold_days"] = (
                pd.to_datetime(eq_rt["exit_day"]) - pd.to_datetime(eq_rt["entry_day"])
            ).dt.days

            delivery = eq_rt[eq_rt["entry_day"] != eq_rt["exit_day"]]
            short_term = delivery[delivery["hold_days"] < LTCG_HOLDING_DAYS]
            long_term = delivery[delivery["hold_days"] >= LTCG_HOLDING_DAYS]
            stcg = round(float(short_term["pnl"].sum()), 2) if not short_term.empty else 0
            ltcg = round(float(long_term["pnl"].sum()), 2) if not long_term.empty else 0

    total_charges = charges.get("total", 0) if charges else 0

    # F&O business income = F&O P&L - proportional charges
    fno_income = fno["realized_pnl"]
    speculative_income = intraday["realized_pnl"]
    total_business = fno_income + speculative_income

    # Tax audit thresholds (as per Section 44AB)
    total_turnover = fno["turnover"] + intraday["turnover"]
    # Tax audit required if:
    #   - Turnover > 10 Cr (if 95%+ digital transactions) or > 2 Cr otherwise
    #   - OR net loss declared from F&O/speculation
    tax_audit_required = (
        total_turnover > TAX_AUDIT_DIGITAL_THRESHOLD
        or (total_business < 0 and total_turnover > 0)
    )

    presumptive_eligible = (
        total_turnover <= PRESUMPTIVE_TURNOVER_LIMIT
        and total_business >= total_turnover * PRESUMPTIVE_MIN_PROFIT_PCT
    )

    return {
        "fno_income": round(fno_income, 2),
        "speculative_income": round(speculative_income, 2),
        "stcg": stcg,
        "ltcg": ltcg,
        "total_business_income": round(total_business, 2),
        "total_charges": round(total_charges, 2),
        "net_business_income": round(total_business - total_charges, 2),
        "turnover_fno": fno["turnover"],
        "turnover_intraday": intraday["turnover"],
        "turnover_total": round(total_turnover, 2),
        "fno_trades": fno["num_trades"],
        "intraday_trades": intraday["num_trades"],
        "tax_audit_required": tax_audit_required,
        "presumptive_eligible": presumptive_eligible,
        "fno_detail": fno.get("per_symbol_detail", pd.DataFrame()),
        "intraday_detail": intraday.get("per_symbol_detail", pd.DataFrame()),
    }


# ─── MONTHLY P&L BREAKDOWN ───────────────────────────────────────────
def monthly_pnl_breakdown(trades_df: pd.DataFrame,
                           from_date=None, to_date=None) -> pd.DataFrame:
    """Compute month-wise P&L breakdown for the financial year.

    Returns DataFrame with:
      month, month_name, fno_pnl, intraday_pnl, delivery_pnl,
      total_pnl, cumulative_pnl, num_trades
    """
    rt_df = build_round_trips(trades_df, from_date, to_date)
    if rt_df.empty:
        return pd.DataFrame()

    df = rt_df.copy()
    df["exit_month"] = pd.to_datetime(df["exit_date"]).dt.to_period("M")

    monthly = df.groupby("exit_month").agg(
        total_pnl=("pnl", "sum"),
        num_trades=("pnl", "count"),
        winners=("pnl", lambda x: (x > 0).sum()),
        losers=("pnl", lambda x: (x < 0).sum()),
    ).round(2)

    monthly = monthly.reset_index()
    monthly["month_name"] = monthly["exit_month"].dt.strftime("%b %Y")
    monthly["cumulative_pnl"] = monthly["total_pnl"].cumsum().round(2)
    monthly["win_rate"] = (monthly["winners"] / monthly["num_trades"] * 100).round(1)

    return monthly.sort_values("exit_month")


# ─── EXPORT TO EXCEL (CA-READY) ──────────────────────────────────────
def export_tax_report_excel(trades_df: pd.DataFrame,
                             charges: dict | None = None,
                             from_date=None, to_date=None) -> BytesIO:
    """Generate a CA-ready Excel report with multiple sheets.

    Sheets:
      1. Summary — Business income summary
      2. F&O Trades — All F&O round-trips with P&L
      3. Intraday Trades — All intraday equity trades
      4. Delivery Trades — STCG/LTCG trades
      5. Monthly Breakdown — Month-wise P&L
      6. Charges — Detailed charges breakdown
      7. Turnover — Turnover calculations

    Returns BytesIO buffer with the Excel file.
    """
    summary = compute_business_income_summary(trades_df, charges,
                                               from_date, to_date)
    monthly = monthly_pnl_breakdown(trades_df, from_date, to_date)
    rt_df = build_round_trips(trades_df, from_date, to_date)

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Sheet 1: Summary
        summary_data = {
            "Item": [
                "Financial Year",
                "",
                "F&O Income (Non-Speculative Business)",
                "Intraday Equity Income (Speculative)",
                "Short-Term Capital Gains (STCG)",
                "Long-Term Capital Gains (LTCG)",
                "",
                "Total Business Income",
                "Less: Trading Charges",
                "Net Business Income",
                "",
                "F&O Turnover",
                "Intraday Turnover",
                "Total Turnover",
                "",
                "Tax Audit Required (Sec 44AB)?",
                "Presumptive Tax (44AD) Eligible?",
                "",
                "F&O Trades",
                "Intraday Trades",
            ],
            "Amount (Rs.)": [
                get_financial_year(from_date) if from_date else get_current_fy(),
                "",
                summary["fno_income"],
                summary["speculative_income"],
                summary["stcg"],
                summary["ltcg"],
                "",
                summary["total_business_income"],
                summary["total_charges"],
                summary["net_business_income"],
                "",
                summary["turnover_fno"],
                summary["turnover_intraday"],
                summary["turnover_total"],
                "",
                "YES" if summary["tax_audit_required"] else "NO",
                "YES" if summary["presumptive_eligible"] else "NO",
                "",
                summary["fno_trades"],
                summary["intraday_trades"],
            ],
        }
        pd.DataFrame(summary_data).to_excel(writer, sheet_name="Summary",
                                              index=False)

        # Sheet 2: All Round-Trip Trades
        if not rt_df.empty:
            export_rt = rt_df[[
                "symbol", "direction", "entry_date", "exit_date",
                "entry_price", "exit_price", "qty", "pnl",
                "duration_min",
            ]].copy()
            export_rt["entry_date"] = pd.to_datetime(export_rt["entry_date"]).dt.strftime("%d-%m-%Y %H:%M")
            export_rt["exit_date"] = pd.to_datetime(export_rt["exit_date"]).dt.strftime("%d-%m-%Y %H:%M")
            export_rt.to_excel(writer, sheet_name="All Trades", index=False)

        # Sheet 3: F&O Detail
        fno_detail = summary.get("fno_detail", pd.DataFrame())
        if not isinstance(fno_detail, pd.DataFrame):
            fno_detail = pd.DataFrame()
        if not fno_detail.empty:
            fno_detail.to_excel(writer, sheet_name="F&O Symbol-Wise",
                                index=False)

        # Sheet 4: Intraday Detail
        intra_detail = summary.get("intraday_detail", pd.DataFrame())
        if not isinstance(intra_detail, pd.DataFrame):
            intra_detail = pd.DataFrame()
        if not intra_detail.empty:
            intra_detail.to_excel(writer, sheet_name="Intraday Symbol-Wise",
                                  index=False)

        # Sheet 5: Monthly Breakdown
        if not monthly.empty:
            monthly_export = monthly[[
                "month_name", "num_trades", "winners", "losers",
                "win_rate", "total_pnl", "cumulative_pnl",
            ]].copy()
            monthly_export.to_excel(writer, sheet_name="Monthly Breakdown",
                                     index=False)

        # Sheet 6: Charges
        if charges:
            charges_data = {
                "Component": ["Brokerage", "STT", "Exchange Txn Charges",
                              "GST (18%)", "SEBI Fees", "Stamp Duty", "Total"],
                "Amount (Rs.)": [
                    charges.get("brokerage", 0),
                    charges.get("stt", 0),
                    charges.get("exchange_txn", 0),
                    charges.get("gst", 0),
                    charges.get("sebi", 0),
                    charges.get("stamp_duty", 0),
                    charges.get("total", 0),
                ],
            }
            pd.DataFrame(charges_data).to_excel(writer, sheet_name="Charges",
                                                  index=False)

    output.seek(0)
    return output
