"""
Risk Normalization Engine for Indian Trading Journal.
=====================================================
Provides:
  - R-multiple tracking
  - Drawdown analysis (%, absolute, recovery)
  - Risk-adjusted returns (Sharpe, Sortino, Calmar)
  - Position sizing discipline tracking
  - Rolling performance metrics
  - Capital utilization analysis
"""

from datetime import date

import numpy as np
import pandas as pd

from utils.behavioral import build_round_trips

# ── Risk engine constants ────────────────────────────────────────────
DEFAULT_RISK_PCT = 0.01              # 1% of entry value as estimated risk
TRADING_DAYS_PER_YEAR = 252
DEFAULT_STARTING_CAPITAL = 100_000
INDIA_RISK_FREE_RATE = 0.065          # ~6.5% annual (10-yr GOI bond)
OVERSIZED_POSITION_THRESHOLD_PCT = 5  # >5% of capital = oversized
MAX_DRAWDOWN_PERIODS_SHOWN = 10
DEFAULT_ROLLING_WINDOWS = [5, 10, 20]


# ─── R-MULTIPLE TRACKING ─────────────────────────────────────────────
def compute_r_multiples(rt_df: pd.DataFrame,
                        default_risk_per_trade: float = 0.0) -> pd.DataFrame:
    """Compute R-multiple for each round-trip trade.

    R-multiple = P&L / Risk (initial stop-loss distance * qty).
    If no stop-loss data is available, uses default_risk_per_trade or
    estimates risk as a percentage of entry value (1% default).

    Adds 'r_multiple' and 'risk_amount' columns to the round-trips DF.
    """
    if rt_df.empty:
        return rt_df

    df = rt_df.copy()

    # Estimate risk per trade: 1% of entry value if no explicit risk data
    df["entry_value"] = df["entry_price"] * df["qty"]
    if default_risk_per_trade > 0:
        df["risk_amount"] = default_risk_per_trade
    else:
        # Default: 1% of entry value as estimated risk
        df["risk_amount"] = (df["entry_value"] * DEFAULT_RISK_PCT).round(2)

    # R-multiple = PnL / Risk
    df["r_multiple"] = (df["pnl"] / df["risk_amount"]).round(2)
    df.loc[df["risk_amount"] == 0, "r_multiple"] = 0

    return df


def r_multiple_summary(rt_df: pd.DataFrame) -> dict:
    """Compute R-multiple distribution statistics.

    Returns dict with:
      avg_r, median_r, max_r, min_r, expectancy_r,
      r_distribution: {bucket: count}
    """
    if rt_df.empty or "r_multiple" not in rt_df.columns:
        return {"avg_r": 0, "median_r": 0, "max_r": 0, "min_r": 0,
                "expectancy_r": 0, "positive_r_pct": 0, "r_distribution": {}}

    r = rt_df["r_multiple"]
    positive = r[r > 0]
    negative = r[r < 0]

    win_rate = len(positive) / len(r) if len(r) > 0 else 0
    avg_win_r = positive.mean() if len(positive) > 0 else 0
    avg_loss_r = negative.mean() if len(negative) > 0 else 0

    # R-expectancy = (win_rate × avg_win_R) + (loss_rate × avg_loss_R)
    expectancy_r = (win_rate * avg_win_r) + ((1 - win_rate) * avg_loss_r)

    # Distribution buckets
    bins = [-np.inf, -3, -2, -1, 0, 1, 2, 3, np.inf]
    labels = ["<-3R", "-3 to -2R", "-2 to -1R", "-1 to 0R",
              "0 to 1R", "1 to 2R", "2 to 3R", ">3R"]
    r_dist = pd.cut(r, bins=bins, labels=labels).value_counts().to_dict()
    # Convert to serializable format
    r_dist = {str(k): int(v) for k, v in r_dist.items()}

    return {
        "avg_r": round(r.mean(), 2),
        "median_r": round(r.median(), 2),
        "max_r": round(r.max(), 2),
        "min_r": round(r.min(), 2),
        "expectancy_r": round(expectancy_r, 3),
        "positive_r_pct": round(len(positive) / len(r) * 100, 1) if len(r) > 0 else 0,
        "r_distribution": r_dist,
    }


# ─── DRAWDOWN ANALYSIS ───────────────────────────────────────────────
def compute_drawdown_analysis(daily_pnl_df: pd.DataFrame,
                               starting_capital: float = 0) -> dict:
    """Compute comprehensive drawdown statistics.

    Args:
        daily_pnl_df: DataFrame with 'date', 'daily_pnl', 'cumulative_pnl'
        starting_capital: Starting capital for % calculations

    Returns dict with:
      max_drawdown_abs, max_drawdown_pct, current_drawdown,
      avg_drawdown, max_drawdown_duration_days,
      drawdown_periods: list of {start, end, depth, recovery_date, duration}
    """
    if daily_pnl_df.empty or "cumulative_pnl" not in daily_pnl_df.columns:
        return _empty_drawdown()

    df = daily_pnl_df.copy()
    equity = df["cumulative_pnl"].values
    if starting_capital > 0:
        equity = equity + starting_capital

    # Compute drawdown series
    peak = np.maximum.accumulate(equity)
    drawdown = equity - peak
    dd_pct = (drawdown / peak * 100) if starting_capital > 0 else np.zeros_like(drawdown)

    # Identify drawdown periods
    in_drawdown = drawdown < 0
    periods = []
    start_idx = None

    for i in range(len(drawdown)):
        if in_drawdown[i] and start_idx is None:
            start_idx = i
        elif not in_drawdown[i] and start_idx is not None:
            depth = drawdown[start_idx:i].min()
            depth_pct = dd_pct[start_idx:i].min() if starting_capital > 0 else 0
            start_date = df.iloc[start_idx]["date"]
            end_date = df.iloc[i]["date"]
            duration = (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days
            periods.append({
                "start": str(start_date),
                "end": str(end_date),
                "depth": round(float(depth), 2),
                "depth_pct": round(float(depth_pct), 2),
                "recovery_date": str(end_date),
                "duration_days": duration,
            })
            start_idx = None

    # Handle ongoing drawdown
    if start_idx is not None:
        depth = drawdown[start_idx:].min()
        depth_pct = dd_pct[start_idx:].min() if starting_capital > 0 else 0
        start_date = df.iloc[start_idx]["date"]
        periods.append({
            "start": str(start_date),
            "end": "ongoing",
            "depth": round(float(depth), 2),
            "depth_pct": round(float(depth_pct), 2),
            "recovery_date": None,
            "duration_days": (pd.Timestamp(date.today()) - pd.Timestamp(start_date)).days,
        })

    # Sort by depth (worst first)
    periods.sort(key=lambda x: x["depth"])

    max_dd = float(drawdown.min()) if len(drawdown) > 0 else 0
    max_dd_pct = float(dd_pct.min()) if starting_capital > 0 and len(dd_pct) > 0 else 0
    current_dd = float(drawdown[-1]) if len(drawdown) > 0 else 0
    avg_dd = float(drawdown[drawdown < 0].mean()) if (drawdown < 0).any() else 0
    max_dd_duration = max([p["duration_days"] for p in periods], default=0)

    return {
        "max_drawdown_abs": round(max_dd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "current_drawdown": round(current_dd, 2),
        "avg_drawdown": round(avg_dd, 2),
        "max_drawdown_duration_days": max_dd_duration,
        "drawdown_periods": periods[:MAX_DRAWDOWN_PERIODS_SHOWN],
        "drawdown_series": drawdown.tolist(),
        "equity_series": equity.tolist(),
    }


def _empty_drawdown() -> dict:
    return {
        "max_drawdown_abs": 0, "max_drawdown_pct": 0,
        "current_drawdown": 0, "avg_drawdown": 0,
        "max_drawdown_duration_days": 0,
        "drawdown_periods": [],
        "drawdown_series": [],
        "equity_series": [],
    }


# ─── RISK-ADJUSTED RETURNS ───────────────────────────────────────────
def risk_adjusted_returns(daily_pnl_df: pd.DataFrame,
                          risk_free_rate_annual: float = INDIA_RISK_FREE_RATE,
                          starting_capital: float = DEFAULT_STARTING_CAPITAL) -> dict:
    """Compute risk-adjusted return metrics.

    Args:
        daily_pnl_df: DataFrame with 'daily_pnl'
        risk_free_rate_annual: Annual risk-free rate (default 6.5% for India)
        starting_capital: Starting capital for return calculations

    Returns dict with:
      sharpe_ratio, sortino_ratio, calmar_ratio,
      daily_volatility, annual_return_pct, max_drawdown_pct
    """
    if daily_pnl_df.empty or "daily_pnl" not in daily_pnl_df.columns:
        return _empty_risk_adjusted()

    daily_returns = daily_pnl_df["daily_pnl"].values
    if starting_capital > 0:
        daily_return_pct = daily_returns / starting_capital
    else:
        daily_return_pct = daily_returns / DEFAULT_STARTING_CAPITAL

    n_days = len(daily_return_pct)
    if n_days < 2:
        return _empty_risk_adjusted()

    trading_days = TRADING_DAYS_PER_YEAR
    daily_rf = risk_free_rate_annual / trading_days

    mean_daily_return = np.mean(daily_return_pct)
    std_daily_return = np.std(daily_return_pct, ddof=1)

    # Sharpe Ratio (annualized)
    excess_return = mean_daily_return - daily_rf
    sharpe = (excess_return / std_daily_return * np.sqrt(trading_days)
              if std_daily_return > 0 else 0)

    # Sortino Ratio (downside deviation only)
    downside_returns = daily_return_pct[daily_return_pct < daily_rf]
    downside_std = np.std(downside_returns, ddof=1) if len(downside_returns) > 1 else 0
    sortino = (excess_return / downside_std * np.sqrt(trading_days)
               if downside_std > 0 else 0)

    # Calmar Ratio (annualized return / max drawdown)
    cumulative = np.cumsum(daily_return_pct)
    peak = np.maximum.accumulate(cumulative)
    max_dd_pct = float((cumulative - peak).min()) if len(cumulative) > 0 else 0
    annual_return = mean_daily_return * trading_days
    calmar = abs(annual_return / max_dd_pct) if max_dd_pct < 0 else 0

    return {
        "sharpe_ratio": round(float(sharpe), 3),
        "sortino_ratio": round(float(sortino), 3),
        "calmar_ratio": round(float(calmar), 3),
        "daily_volatility": round(float(std_daily_return * 100), 3),
        "annual_volatility": round(float(std_daily_return * np.sqrt(trading_days) * 100), 2),
        "annual_return_pct": round(float(annual_return * 100), 2),
        "max_drawdown_pct": round(float(max_dd_pct * 100), 2),
        "total_return_pct": round(float(cumulative[-1] * 100), 2) if len(cumulative) > 0 else 0,
        "trading_days": n_days,
    }


def _empty_risk_adjusted() -> dict:
    return {
        "sharpe_ratio": 0, "sortino_ratio": 0, "calmar_ratio": 0,
        "daily_volatility": 0, "annual_volatility": 0,
        "annual_return_pct": 0, "max_drawdown_pct": 0,
        "total_return_pct": 0, "trading_days": 0,
    }


# ─── POSITION SIZING DISCIPLINE ──────────────────────────────────────
def position_sizing_discipline(rt_df: pd.DataFrame,
                                capital: float = DEFAULT_STARTING_CAPITAL) -> dict:
    """Analyze position sizing consistency and discipline.

    Checks whether the trader maintains consistent position sizing
    or varies wildly, which is a sign of emotional trading.

    Returns dict with:
      avg_position_pct, max_position_pct, min_position_pct,
      position_size_cv (coefficient of variation),
      discipline_score (0-100), oversized_trades_pct
    """
    if rt_df.empty:
        return _empty_sizing()

    df = rt_df.copy()
    df["position_value"] = df["entry_price"] * df["qty"]
    df["position_pct"] = (df["position_value"] / capital * 100).round(2) if capital > 0 else 0

    pos_values = df["position_value"]
    pos_pcts = df["position_pct"] if isinstance(df["position_pct"], pd.Series) else pd.Series([0])

    # Coefficient of variation (lower = more disciplined)
    cv = (pos_values.std() / pos_values.mean() * 100) if pos_values.mean() > 0 else 0

    # Discipline score: 100 - CV (capped at 0-100)
    discipline = max(0, min(100, round(100 - cv, 1)))

    oversized = (pos_pcts > OVERSIZED_POSITION_THRESHOLD_PCT).sum() if isinstance(pos_pcts, pd.Series) else 0
    oversized_pct = round(oversized / len(df) * 100, 1) if len(df) > 0 else 0

    return {
        "avg_position_value": round(float(pos_values.mean()), 2),
        "avg_position_pct": round(float(pos_pcts.mean()), 2) if isinstance(pos_pcts, pd.Series) else 0,
        "max_position_pct": round(float(pos_pcts.max()), 2) if isinstance(pos_pcts, pd.Series) else 0,
        "min_position_pct": round(float(pos_pcts.min()), 2) if isinstance(pos_pcts, pd.Series) else 0,
        "position_size_cv": round(float(cv), 1),
        "discipline_score": discipline,
        "oversized_trades": int(oversized),
        "oversized_trades_pct": oversized_pct,
        "total_trades": len(df),
    }


def _empty_sizing() -> dict:
    return {
        "avg_position_value": 0, "avg_position_pct": 0,
        "max_position_pct": 0, "min_position_pct": 0,
        "position_size_cv": 0, "discipline_score": 0,
        "oversized_trades": 0, "oversized_trades_pct": 0,
        "total_trades": 0,
    }


# ─── ROLLING METRICS ─────────────────────────────────────────────────
def rolling_performance(daily_pnl_df: pd.DataFrame,
                        windows: list | None = None) -> pd.DataFrame:
    """Compute rolling performance metrics over multiple windows.

    Args:
        daily_pnl_df: DataFrame with 'date', 'daily_pnl'
        windows: List of rolling window sizes in days (default: [5, 10, 20])

    Returns DataFrame with date and rolling metrics for each window.
    """
    if daily_pnl_df.empty or "daily_pnl" not in daily_pnl_df.columns:
        return pd.DataFrame()

    if windows is None:
        windows = DEFAULT_ROLLING_WINDOWS

    df = daily_pnl_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")

    for w in windows:
        df[f"rolling_{w}d_pnl"] = df["daily_pnl"].rolling(w, min_periods=1).sum().round(2)
        df[f"rolling_{w}d_avg"] = df["daily_pnl"].rolling(w, min_periods=1).mean().round(2)
        df[f"rolling_{w}d_win_rate"] = (
            df["daily_pnl"].rolling(w, min_periods=1)
            .apply(lambda x: (x > 0).sum() / len(x) * 100)
            .round(1)
        )

    return df


# ─── COMPREHENSIVE RISK REPORT ───────────────────────────────────────
def generate_risk_report(trades_df: pd.DataFrame,
                         daily_pnl_df: pd.DataFrame,
                         from_date=None, to_date=None,
                         starting_capital: float = DEFAULT_STARTING_CAPITAL) -> dict:
    """Generate comprehensive risk analytics report.

    Returns dict with all risk metrics combined.
    """
    rt_df = build_round_trips(trades_df, from_date, to_date)
    rt_df = compute_r_multiples(rt_df)

    return {
        "r_multiples": r_multiple_summary(rt_df),
        "round_trips_with_r": rt_df,
        "drawdown": compute_drawdown_analysis(daily_pnl_df, starting_capital),
        "risk_adjusted": risk_adjusted_returns(daily_pnl_df,
                                                starting_capital=starting_capital),
        "position_sizing": position_sizing_discipline(rt_df, starting_capital),
        "rolling": rolling_performance(daily_pnl_df),
    }
