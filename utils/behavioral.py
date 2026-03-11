"""
Behavioral Analytics Engine for Indian Trading Journal.
========================================================
Detects trading behavior patterns:
  - Time-of-day performance
  - Day-of-week analysis
  - Post-loss / post-win behavior
  - Revenge trade detection
  - Lot-size escalation detection
  - Streak analysis
  - Overtrading detection
"""

from collections import deque

import numpy as np
import pandas as pd

from utils.calculations import coerce_numeric_columns


# ─── FIFO ROUND-TRIP BUILDER ─────────────────────────────────────────
def build_round_trips(trades_df: pd.DataFrame,
                      from_date=None, to_date=None) -> pd.DataFrame:
    """Build round-trip (completed trade) records using FIFO matching.

    Each row represents one completed position (open→flat) with:
      symbol, entry_date, exit_date, side (long/short), entry_price,
      exit_price, qty, pnl, duration_minutes, hour_of_day, day_of_week.

    Only round-trips whose exit falls inside [from_date, to_date] are kept.
    """
    if trades_df.empty or "side" not in trades_df.columns:
        return pd.DataFrame()

    df = trades_df.copy()
    coerce_numeric_columns(df)
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce")
    df = df.dropna(subset=["trade_date"]).sort_values("trade_date")

    filter_start = pd.Timestamp(from_date) if from_date is not None else None
    filter_end = pd.Timestamp(to_date) if to_date is not None else None
    if filter_end is not None and filter_end == filter_end.normalize():
        filter_end = filter_end + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)

    positions = {}   # symbol -> {side, entries: deque of (qty, price, dt)}
    running = {}     # symbol -> accumulated pnl
    round_trips = []

    for _, row in df.iterrows():
        sym = row.get("symbol", "")
        side = str(row.get("side", "")).upper()
        qty = abs(float(row.get("qty", 0)))
        price = float(row.get("price", 0))
        dt = row["trade_date"]
        if qty == 0 or not sym:
            continue

        running.setdefault(sym, 0.0)
        if sym not in positions:
            positions[sym] = {"entries": deque(), "side": None}
        pos = positions[sym]

        if pos["side"] is None or len(pos["entries"]) == 0:
            pos["entries"].append((qty, price, dt))
            pos["side"] = "long" if side == "BUY" else "short"
        elif (pos["side"] == "long" and side == "BUY") or \
             (pos["side"] == "short" and side == "SELL"):
            pos["entries"].append((qty, price, dt))
        else:
            remaining = qty
            while remaining > 0 and pos["entries"]:
                eq, ep, edt = pos["entries"][0]
                matched = min(remaining, eq)
                if pos["side"] == "long":
                    running[sym] += matched * (price - ep)
                else:
                    running[sym] += matched * (ep - price)
                remaining -= matched
                if matched >= eq:
                    pos["entries"].popleft()
                else:
                    pos["entries"][0] = (eq - matched, ep, edt)

            if len(pos["entries"]) == 0:
                rt_pnl = round(running[sym], 2)
                entry_datetime = edt
                exit_datetime = dt
                in_range = True
                if filter_start is not None and exit_datetime < filter_start:
                    in_range = False
                if filter_end is not None and exit_datetime > filter_end:
                    in_range = False
                if in_range:
                    duration = (exit_datetime - entry_datetime).total_seconds() / 60.0
                    round_trips.append({
                        "symbol": sym,
                        "direction": pos["side"],
                        "entry_date": entry_datetime,
                        "exit_date": exit_datetime,
                        "entry_price": ep,
                        "exit_price": price,
                        "qty": qty,
                        "pnl": rt_pnl,
                        "duration_min": round(duration, 1),
                        "exit_hour": exit_datetime.hour,
                        "exit_weekday": exit_datetime.strftime("%A"),
                        "entry_hour": entry_datetime.hour,
                        "entry_weekday": entry_datetime.strftime("%A"),
                    })
                running[sym] = 0.0
                pos["side"] = None
                if remaining > 0:
                    pos["entries"].append((remaining, price, dt))
                    pos["side"] = "long" if side == "BUY" else "short"
            elif remaining > 0:
                pos["entries"].append((remaining, price, dt))
                pos["side"] = "long" if side == "BUY" else "short"

    if not round_trips:
        return pd.DataFrame()
    return pd.DataFrame(round_trips)


# ─── TIME-OF-DAY ANALYSIS ────────────────────────────────────────────
def time_of_day_analysis(rt_df: pd.DataFrame) -> pd.DataFrame:
    """Analyze performance by hour of exit.

    Returns DataFrame with columns:
      hour, trades, winners, losers, win_rate, net_pnl, avg_pnl
    """
    if rt_df.empty or "exit_hour" not in rt_df.columns:
        return pd.DataFrame()

    results = []
    for hour, grp in rt_df.groupby("exit_hour"):
        wins = grp[grp["pnl"] > 0]
        losses = grp[grp["pnl"] < 0]
        results.append({
            "hour": f"{int(hour):02d}:00",
            "hour_val": int(hour),
            "trades": len(grp),
            "winners": len(wins),
            "losers": len(losses),
            "win_rate": round(len(wins) / len(grp) * 100, 1) if len(grp) > 0 else 0,
            "net_pnl": round(grp["pnl"].sum(), 2),
            "avg_pnl": round(grp["pnl"].mean(), 2),
            "total_qty": grp["qty"].sum(),
        })
    return pd.DataFrame(results).sort_values("hour_val")


# ─── DAY-OF-WEEK ANALYSIS ────────────────────────────────────────────
def day_of_week_analysis(rt_df: pd.DataFrame) -> pd.DataFrame:
    """Analyze performance by day of week (exit day).

    Returns DataFrame with columns:
      day, trades, winners, losers, win_rate, net_pnl, avg_pnl
    """
    if rt_df.empty or "exit_weekday" not in rt_df.columns:
        return pd.DataFrame()

    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    results = []
    for day, grp in rt_df.groupby("exit_weekday"):
        if day not in day_order:
            continue
        wins = grp[grp["pnl"] > 0]
        losses = grp[grp["pnl"] < 0]
        results.append({
            "day": day,
            "day_num": day_order.index(day),
            "trades": len(grp),
            "winners": len(wins),
            "losers": len(losses),
            "win_rate": round(len(wins) / len(grp) * 100, 1) if len(grp) > 0 else 0,
            "net_pnl": round(grp["pnl"].sum(), 2),
            "avg_pnl": round(grp["pnl"].mean(), 2),
        })
    return pd.DataFrame(results).sort_values("day_num")


# ─── POST-LOSS / POST-WIN BEHAVIOR ───────────────────────────────────
def post_outcome_behavior(rt_df: pd.DataFrame) -> dict:
    """Analyze trading behavior after wins and losses.

    Returns dict with:
      - after_win: {trades, win_rate, avg_pnl, avg_size_change_pct}
      - after_loss: {trades, win_rate, avg_pnl, avg_size_change_pct}
      - after_streak_loss_2plus: same metrics after 2+ consecutive losses
      - after_streak_win_2plus: same metrics after 2+ consecutive wins
    """
    if rt_df.empty or len(rt_df) < 2:
        return {
            "after_win": _empty_post_outcome(),
            "after_loss": _empty_post_outcome(),
            "after_streak_loss_2plus": _empty_post_outcome(),
            "after_streak_win_2plus": _empty_post_outcome(),
        }

    df = rt_df.sort_values("exit_date").reset_index(drop=True)
    df["prev_pnl"] = df["pnl"].shift(1)
    df["prev_qty"] = df["qty"].shift(1)
    df["size_change_pct"] = ((df["qty"] - df["prev_qty"]) / df["prev_qty"] * 100).round(1)

    # Build streak counter
    streaks = []
    current_streak = 0
    for i, row in df.iterrows():
        if i == 0:
            streaks.append(0)
            current_streak = 1 if row["pnl"] > 0 else -1
            continue
        prev = df.loc[i - 1, "pnl"]
        if prev > 0:
            current_streak = current_streak + 1 if current_streak > 0 else 1
        elif prev < 0:
            current_streak = current_streak - 1 if current_streak < 0 else -1
        else:
            current_streak = 0
        streaks.append(current_streak)
    df["prev_streak"] = streaks

    # After win
    after_win = df[df["prev_pnl"] > 0].copy() if "prev_pnl" in df.columns else pd.DataFrame()
    # After loss
    after_loss = df[df["prev_pnl"] < 0].copy() if "prev_pnl" in df.columns else pd.DataFrame()
    # After 2+ consecutive losses
    after_streak_loss = df[df["prev_streak"] <= -2].copy()
    # After 2+ consecutive wins
    after_streak_win = df[df["prev_streak"] >= 2].copy()

    return {
        "after_win": _compute_post_outcome(after_win),
        "after_loss": _compute_post_outcome(after_loss),
        "after_streak_loss_2plus": _compute_post_outcome(after_streak_loss),
        "after_streak_win_2plus": _compute_post_outcome(after_streak_win),
    }


def _compute_post_outcome(df: pd.DataFrame) -> dict:
    if df.empty:
        return _empty_post_outcome()
    wins = df[df["pnl"] > 0]
    return {
        "trades": len(df),
        "win_rate": round(len(wins) / len(df) * 100, 1),
        "avg_pnl": round(df["pnl"].mean(), 2),
        "net_pnl": round(df["pnl"].sum(), 2),
        "avg_size_change_pct": round(df["size_change_pct"].mean(), 1)
        if "size_change_pct" in df.columns and df["size_change_pct"].notna().any()
        else 0,
    }


def _empty_post_outcome() -> dict:
    return {"trades": 0, "win_rate": 0, "avg_pnl": 0,
            "net_pnl": 0, "avg_size_change_pct": 0}


# ─── REVENGE TRADE DETECTION ─────────────────────────────────────────
def detect_revenge_trades(rt_df: pd.DataFrame,
                          max_gap_minutes: int = 15,
                          min_size_increase_pct: float = 20.0) -> pd.DataFrame:
    """Detect potential revenge trades.

    A revenge trade is defined as a trade that:
    1. Occurs shortly after a losing trade (within max_gap_minutes)
    2. Is on the same or similar symbol
    3. Often has increased position size

    Returns DataFrame of suspected revenge trades with columns:
      exit_date, symbol, pnl, trigger_loss, gap_minutes, size_increase_pct,
      is_revenge (True/False)
    """
    if rt_df.empty or len(rt_df) < 2:
        return pd.DataFrame()

    df = rt_df.sort_values("entry_date").reset_index(drop=True)
    revenge_rows = []

    for i in range(1, len(df)):
        prev = df.iloc[i - 1]
        curr = df.iloc[i]

        if prev["pnl"] >= 0:
            continue  # Previous trade was not a loss

        gap = (curr["entry_date"] - prev["exit_date"]).total_seconds() / 60.0
        size_change = ((curr["qty"] - prev["qty"]) / prev["qty"] * 100
                       if prev["qty"] > 0 else 0)

        # Score revenge likelihood
        is_revenge = False
        reasons = []
        if gap <= max_gap_minutes:
            reasons.append(f"quick re-entry ({gap:.0f}min)")
        if size_change >= min_size_increase_pct:
            reasons.append(f"size ↑{size_change:.0f}%")
        if curr["symbol"] == prev["symbol"]:
            reasons.append("same symbol")

        # At least 2 signals = revenge trade
        if len(reasons) >= 2 or (gap <= 5 and prev["pnl"] < -500):
            is_revenge = True

        if is_revenge or gap <= max_gap_minutes:
            revenge_rows.append({
                "entry_date": curr["entry_date"],
                "exit_date": curr["exit_date"],
                "symbol": curr["symbol"],
                "pnl": curr["pnl"],
                "trigger_loss": prev["pnl"],
                "trigger_symbol": prev["symbol"],
                "gap_minutes": round(gap, 1),
                "size_change_pct": round(size_change, 1),
                "is_revenge": is_revenge,
                "signals": " | ".join(reasons),
            })

    return pd.DataFrame(revenge_rows) if revenge_rows else pd.DataFrame()


# ─── LOT SIZE ESCALATION DETECTION ───────────────────────────────────
def detect_lot_escalation(rt_df: pd.DataFrame,
                          escalation_pct: float = 50.0) -> pd.DataFrame:
    """Detect sudden lot-size increases that may indicate emotional trading.

    Flags trades where position size increases by more than escalation_pct
    compared to the rolling average of the last 5 trades.

    Returns DataFrame with flagged trades.
    """
    if rt_df.empty or len(rt_df) < 3:
        return pd.DataFrame()

    df = rt_df.sort_values("exit_date").reset_index(drop=True)
    df["qty_numeric"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0)
    df["rolling_avg_qty"] = df["qty_numeric"].rolling(5, min_periods=2).mean().shift(1)
    df["escalation_pct"] = (
        (df["qty_numeric"] - df["rolling_avg_qty"]) / df["rolling_avg_qty"] * 100
    ).round(1)

    flagged = df[df["escalation_pct"] > escalation_pct].copy()
    if flagged.empty:
        return pd.DataFrame()

    return flagged[["exit_date", "symbol", "qty", "rolling_avg_qty",
                     "escalation_pct", "pnl", "direction"]].copy()


# ─── STREAK ANALYSIS ─────────────────────────────────────────────────
def streak_analysis(rt_df: pd.DataFrame) -> dict:
    """Compute win/loss streak statistics.

    Returns dict with:
      max_win_streak, max_loss_streak, current_streak,
      avg_win_streak, avg_loss_streak,
      streaks_detail: list of {type, length, total_pnl}
    """
    if rt_df.empty:
        return {"max_win_streak": 0, "max_loss_streak": 0,
                "current_streak": 0, "avg_win_streak": 0,
                "avg_loss_streak": 0, "streaks_detail": []}

    df = rt_df.sort_values("exit_date").reset_index(drop=True)

    streaks = []
    current_type = None
    current_len = 0
    current_pnl = 0.0

    for _, row in df.iterrows():
        trade_type = "win" if row["pnl"] > 0 else "loss" if row["pnl"] < 0 else "be"
        if trade_type == "be":
            continue
        if trade_type == current_type:
            current_len += 1
            current_pnl += row["pnl"]
        else:
            if current_type is not None:
                streaks.append({
                    "type": current_type,
                    "length": current_len,
                    "total_pnl": round(current_pnl, 2),
                })
            current_type = trade_type
            current_len = 1
            current_pnl = row["pnl"]

    if current_type is not None:
        streaks.append({
            "type": current_type,
            "length": current_len,
            "total_pnl": round(current_pnl, 2),
        })

    win_streaks = [s["length"] for s in streaks if s["type"] == "win"]
    loss_streaks = [s["length"] for s in streaks if s["type"] == "loss"]

    return {
        "max_win_streak": max(win_streaks) if win_streaks else 0,
        "max_loss_streak": max(loss_streaks) if loss_streaks else 0,
        "current_streak": streaks[-1]["length"] * (1 if streaks[-1]["type"] == "win" else -1)
        if streaks else 0,
        "avg_win_streak": round(np.mean(win_streaks), 1) if win_streaks else 0,
        "avg_loss_streak": round(np.mean(loss_streaks), 1) if loss_streaks else 0,
        "streaks_detail": streaks[-20:],  # Last 20 streaks
    }


# ─── OVERTRADING DETECTION ───────────────────────────────────────────
def detect_overtrading(rt_df: pd.DataFrame,
                       daily_trade_threshold: int = 10) -> pd.DataFrame:
    """Detect days where trader may be overtrading.

    Flags days with more than daily_trade_threshold trades,
    especially when cumulative P&L for the day is negative.

    Returns DataFrame with:
      date, num_trades, net_pnl, avg_pnl, flag
    """
    if rt_df.empty:
        return pd.DataFrame()

    df = rt_df.copy()
    df["exit_day"] = pd.to_datetime(df["exit_date"]).dt.date

    daily = df.groupby("exit_day").agg(
        num_trades=("pnl", "count"),
        net_pnl=("pnl", "sum"),
        avg_pnl=("pnl", "mean"),
        total_qty=("qty", "sum"),
    ).round(2).reset_index()
    daily.rename(columns={"exit_day": "date"}, inplace=True)

    daily["flag"] = ""
    mask_heavy = daily["num_trades"] > daily_trade_threshold
    mask_losing = daily["net_pnl"] < 0
    daily.loc[mask_heavy & mask_losing, "flag"] = "🔴 Overtrading + Losing"
    daily.loc[mask_heavy & ~mask_losing, "flag"] = "🟡 Heavy Trading"
    daily.loc[~mask_heavy & mask_losing, "flag"] = ""

    return daily.sort_values("date", ascending=False)


# ─── TRADE DURATION ANALYSIS ─────────────────────────────────────────
def duration_analysis(rt_df: pd.DataFrame) -> dict:
    """Analyze trade holding durations vs P&L.

    Returns dict with:
      avg_winner_duration, avg_loser_duration,
      duration_buckets: DataFrame of {bucket, trades, win_rate, avg_pnl}
    """
    if rt_df.empty or "duration_min" not in rt_df.columns:
        return {"avg_winner_duration": 0, "avg_loser_duration": 0,
                "duration_buckets": pd.DataFrame()}

    df = rt_df.copy()
    winners = df[df["pnl"] > 0]
    losers = df[df["pnl"] < 0]

    # Duration buckets
    bins = [0, 5, 15, 30, 60, 120, 240, float("inf")]
    labels = ["<5m", "5-15m", "15-30m", "30m-1h", "1-2h", "2-4h", "4h+"]
    df["duration_bucket"] = pd.cut(df["duration_min"], bins=bins, labels=labels,
                                    right=False)

    bucket_stats = []
    for bucket, grp in df.groupby("duration_bucket", observed=True):
        wins = grp[grp["pnl"] > 0]
        bucket_stats.append({
            "bucket": str(bucket),
            "trades": len(grp),
            "win_rate": round(len(wins) / len(grp) * 100, 1) if len(grp) > 0 else 0,
            "avg_pnl": round(grp["pnl"].mean(), 2),
            "net_pnl": round(grp["pnl"].sum(), 2),
        })

    return {
        "avg_winner_duration": round(winners["duration_min"].mean(), 1)
        if not winners.empty else 0,
        "avg_loser_duration": round(losers["duration_min"].mean(), 1)
        if not losers.empty else 0,
        "duration_buckets": pd.DataFrame(bucket_stats),
    }


# ─── COMPREHENSIVE BEHAVIORAL REPORT ─────────────────────────────────
def generate_behavioral_report(trades_df: pd.DataFrame,
                                from_date=None, to_date=None) -> dict:
    """Generate a comprehensive behavioral analytics report.

    Returns dict with all behavioral metrics combined.
    """
    rt_df = build_round_trips(trades_df, from_date, to_date)
    if rt_df.empty:
        return {
            "round_trips": pd.DataFrame(),
            "time_of_day": pd.DataFrame(),
            "day_of_week": pd.DataFrame(),
            "post_outcome": {
                "after_win": _empty_post_outcome(),
                "after_loss": _empty_post_outcome(),
                "after_streak_loss_2plus": _empty_post_outcome(),
                "after_streak_win_2plus": _empty_post_outcome(),
            },
            "revenge_trades": pd.DataFrame(),
            "lot_escalation": pd.DataFrame(),
            "streaks": {"max_win_streak": 0, "max_loss_streak": 0,
                        "current_streak": 0, "avg_win_streak": 0,
                        "avg_loss_streak": 0, "streaks_detail": []},
            "overtrading": pd.DataFrame(),
            "duration": {"avg_winner_duration": 0, "avg_loser_duration": 0,
                         "duration_buckets": pd.DataFrame()},
        }

    return {
        "round_trips": rt_df,
        "time_of_day": time_of_day_analysis(rt_df),
        "day_of_week": day_of_week_analysis(rt_df),
        "post_outcome": post_outcome_behavior(rt_df),
        "revenge_trades": detect_revenge_trades(rt_df),
        "lot_escalation": detect_lot_escalation(rt_df),
        "streaks": streak_analysis(rt_df),
        "overtrading": detect_overtrading(rt_df),
        "duration": duration_analysis(rt_df),
    }
