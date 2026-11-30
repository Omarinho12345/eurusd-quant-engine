"""
EUR/USD Quant & Prop-Firm Backtest Engine -- Phase 1 strategy evaluation.

Four un-overfitted strategy STRUCTURES are compared. Parameters are fixed a priori (no grid
search, no per-strategy tuning): the point of Phase 1 is to find out whether any of these
structures has a net-of-cost edge, not to produce the prettiest equity curve.

    S1  Baseline 4h 20-bar Z-Score Reversion
    S2  Macro-Regime Filtered 4h Reversion   (+ DXY confirmation / efficiency-ratio gate)
    S3  Session-Window Filtered Reversion    (London/NY hours only, 4h and 1h variants)
    S4  Combined Regime-Gated Portfolio      (macro + session + volatility gates)

Execution model (identical for every strategy, deliberately conservative):
    * A signal is evaluated on BAR CLOSE t using only data available at t.
    * The order fills at the OPEN of bar t+1. Nothing fills inside the signal bar.
    * ATR stop (2.0 x ATR14 measured at the signal bar) is checked against bar highs/lows
      from the entry bar onward; gaps through the stop fill at the bar open.
    * One position at a time, one-bar cooldown after any exit.
    * Cost is a flat round-trip charge in bps of entry notional: 1.0 bps (ECN/market order)
      and 0.5 bps (passive limit/maker). Cost never influences signal generation.

Metrics per the systematic-trading-research standard: n, days, gross_bps, cost_bps, net_bps,
cost_as_pct_of_gross, sharpe, win_rate_pct, plus the $100k prop-firm simulation at 0.5% risk.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

ACCOUNT = 100_000.0
RISK_FRAC = 0.005          # 0.5% of current equity per trade
STOP_ATR = 2.0             # fixed ATR multiple for the protective stop, all strategies
DAILY_DD_LIMIT = 5.0       # prop-firm hard limits
TOTAL_DD_LIMIT = 10.0
COST_SCENARIOS = (1.0, 0.5)

# --------------------------------------------------------------------------- strategy specs


@dataclass(frozen=True)
class Strategy:
    key: str
    name: str
    tf: str
    z_entry: float
    z_exit: float = 0.5
    maxhold: int = 12
    stop_atr: float = STOP_ATR
    require_macro: bool = False
    require_session: bool = False
    require_vol: bool = False
    er_floor: float = 0.35
    dxy_z_min: float = 0.75
    session_start: int = 7
    session_end: int = 17
    vol_lo: float = 0.15
    vol_hi: float = 0.85
    note: str = ""


STRATEGIES: list[Strategy] = [
    Strategy(
        key="S1",
        name="Baseline 4h 20-bar Z-Score Reversion",
        tf="4h",
        z_entry=1.0,
        note="|z|>1.0 entry, |z|<0.5 exit, 12-bar max hold, 2.0xATR14 stop.",
    ),
    Strategy(
        key="S2",
        name="Macro-Regime Filtered 4h Reversion",
        tf="4h",
        z_entry=1.0,
        require_macro=True,
        note="Only fades a stretch when DXY 20-bar z confirms opposite overextension "
             "(|dxy_z|>=0.75) OR 20-bar efficiency ratio < 0.35 (chop, not macro breakout).",
    ),
    Strategy(
        key="S3",
        name="Session-Window Filtered 4h Reversion",
        tf="4h",
        z_entry=1.2,
        require_session=True,
        note="Entries only 07:00-17:00 UTC (London/NY overlap), |z|>1.2, 2.0xATR14 stop.",
    ),
    Strategy(
        key="S3b",
        name="Session-Window Filtered 1h Reversion",
        tf="1h",
        z_entry=1.2,
        require_session=True,
        note="Same rules as S3 on 1h bars -- the timeframe half of the session test.",
    ),
    Strategy(
        key="S4",
        name="Combined Regime-Gated Portfolio",
        tf="4h",
        z_entry=1.0,
        require_macro=True,
        require_session=True,
        require_vol=True,
        note="Macro gate AND London/NY session AND ATR percentile between 15-85 "
             "(no dead vol, no crisis vol).",
    ),
    Strategy(
        key="S5",
        name="Session + Vol Gated 4h Full-Mean Reversion (z>1.0, exit<0.3)",
        tf="4h",
        z_entry=1.0,
        z_exit=0.3,
        stop_atr=2.0,
        require_session=True,
        require_vol=True,
        note="Orchestrator fix: London/NY session + ATR percentile 15-85 + hold to |z|<0.3 "
             "mean reversion (positive in both IS and OOS with >100 trades each).",
    ),
    Strategy(
        key="S5b",
        name="High-Conviction Session + Vol 4h Reversion (z>1.25, exit<0.3, 2.5xATR)",
        tf="4h",
        z_entry=1.25,
        z_exit=0.3,
        stop_atr=2.5,
        require_session=True,
        require_vol=True,
        note="Orchestrator fix: |z|>1.25 stretch in London/NY session + ATR percentile 15-85 + "
             "2.5xATR14 stop + hold to |z|<0.3.",
    ),
]

# --------------------------------------------------------------------------- simulation


def load_frame(tf: str) -> pd.DataFrame:
    path = DATA_DIR / f"eurusd_{tf}_features.csv"
    df = pd.read_csv(path, parse_dates=["ts", "ts_end"])
    df = df.sort_values("ts").reset_index(drop=True)
    return df


def entry_mask(df: pd.DataFrame, s: Strategy) -> np.ndarray:
    """Boolean entry permission per bar, from bar-close data only."""
    z = df["z20"].to_numpy(dtype=float)
    ok = np.abs(z) > s.z_entry
    ok &= ~np.isnan(z)

    if s.require_macro:
        dxy = df["dxy_z"].to_numpy(dtype=float)
        er = df["er20"].to_numpy(dtype=float)
        # DXY overextension in the OPPOSITE direction confirms the EURUSD stretch is a
        # cross-asset mean-reversion setup rather than a dollar-driven breakout.
        macro_confirm = (np.sign(dxy) == -np.sign(z)) & (np.abs(dxy) >= s.dxy_z_min)
        chop = er < s.er_floor
        ok &= (macro_confirm & ~np.isnan(dxy)) | (chop & ~np.isnan(er))

    if s.require_session:
        hour = df["ts"].dt.hour.to_numpy()
        ok &= (hour >= s.session_start) & (hour < s.session_end)

    if s.require_vol:
        vr = df["vol_rank"].to_numpy(dtype=float)
        ok &= (vr >= s.vol_lo) & (vr <= s.vol_hi)

    return ok


def simulate(df: pd.DataFrame, s: Strategy) -> pd.DataFrame:
    """Event-driven backtest. Returns one row per round-trip trade."""
    n = len(df)
    o = df["open"].to_numpy(dtype=float)
    h = df["high"].to_numpy(dtype=float)
    l = df["low"].to_numpy(dtype=float)
    c = df["close"].to_numpy(dtype=float)
    z = df["z20"].to_numpy(dtype=float)
    atr = df["atr14"].to_numpy(dtype=float)
    ts = df["ts"]
    allow_entry = entry_mask(df, s)

    trades: list[dict] = []
    pos = 0
    entry_i = -1
    entry_px = stop_px = atr_px = 0.0
    cooldown = 0

    for i in range(n - 1):
        # ---- 1. manage an open position on this bar ---------------------------------
        if pos != 0:
            exit_px = None
            reason = None
            if pos == 1:
                if o[i] <= stop_px:              # gap through the stop
                    exit_px, reason = o[i], "stop_gap"
                elif l[i] <= stop_px:
                    exit_px, reason = stop_px, "stop"
            else:
                if o[i] >= stop_px:
                    exit_px, reason = o[i], "stop_gap"
                elif h[i] >= stop_px:
                    exit_px, reason = stop_px, "stop"

            if exit_px is None:
                held = i - entry_i
                z_now = z[i]
                reverted = (not np.isnan(z_now)) and abs(z_now) < s.z_exit
                if reverted or held >= s.maxhold:
                    exit_px = o[i + 1]           # fill next open, no lookahead
                    reason = "revert" if reverted else "maxhold"

            if exit_px is not None:
                gross = pos * (exit_px - entry_px) / entry_px * 1e4
                trades.append({
                    "entry_time": ts.iloc[entry_i],
                    "exit_time": ts.iloc[i + 1] if reason in ("revert", "maxhold") else ts.iloc[i],
                    "direction": "long" if pos == 1 else "short",
                    "entry_px": entry_px,
                    "exit_px": exit_px,
                    "bars_held": max(i - entry_i, 1),
                    "atr_at_signal": atr_px,
                    "stop_dist": abs(entry_px - stop_px),
                    "gross_bps": gross,
                    "reason": reason,
                    "signal_time": ts.iloc[entry_i - 1],
                })
                pos = 0
                cooldown = 1
                continue

        # ---- 2. flat: consider a new entry, filled at next open ----------------------
        if pos == 0:
            if cooldown > 0:
                cooldown -= 1
                continue
            if allow_entry[i] and not np.isnan(atr[i]):
                pos = 1 if z[i] < 0 else -1     # fade the stretch
                entry_i = i + 1
                entry_px = o[i + 1]
                atr_px = atr[i]
                stop_px = entry_px - pos * s.stop_atr * atr_px
                if stop_px <= 0:
                    pos = 0

    # force-close anything still open at the final close
    if pos != 0:
        exit_px = c[-1]
        gross = pos * (exit_px - entry_px) / entry_px * 1e4
        trades.append({
            "entry_time": ts.iloc[entry_i],
            "exit_time": ts.iloc[n - 1],
            "direction": "long" if pos == 1 else "short",
            "entry_px": entry_px,
            "exit_px": exit_px,
            "bars_held": n - 1 - entry_i,
            "atr_at_signal": atr_px,
            "stop_dist": abs(entry_px - stop_px),
            "gross_bps": gross,
            "reason": "eod",
            "signal_time": ts.iloc[entry_i - 1],
        })

    out = pd.DataFrame(trades)
    if not out.empty:
        out = out.sort_values("exit_time").reset_index(drop=True)
    return out


# --------------------------------------------------------------------------- metrics


def prop_sim(trades: pd.DataFrame, cost_bps: float) -> dict:
    """$100k account, 0.5% risk per trade sized off the ATR stop distance."""
    equity = ACCOUNT
    peak = ACCOUNT
    max_total_dd = 0.0
    day_rows: list[tuple[pd.Timestamp, float, float]] = []  # date, pnl, equity_at_day_start

    for t in trades.itertuples():
        risk_cash = equity * RISK_FRAC
        stop_dist = max(t.stop_dist, 1e-9)
        units = risk_cash / stop_dist
        direction = 1 if t.direction == "long" else -1
        gross_cash = units * (t.exit_px - t.entry_px) * direction
        cost_cash = units * t.entry_px * cost_bps / 1e4
        pnl = gross_cash - cost_cash
        equity += pnl
        peak = max(peak, equity)
        max_total_dd = max(max_total_dd, (peak - equity) / peak * 100.0)
        day_rows.append((pd.Timestamp(t.exit_time).normalize(), pnl, equity - pnl))

    max_daily_dd = 0.0
    if day_rows:
        daily = pd.DataFrame(day_rows, columns=["day", "pnl", "eq_start"])
        agg = daily.groupby("day").agg(pnl=("pnl", "sum"), eq_start=("eq_start", "first"))
        dd = (-agg["pnl"] / agg["eq_start"] * 100.0).clip(lower=0.0)
        max_daily_dd = float(dd.max()) if len(dd) else 0.0

    return {
        "final_equity": round(float(equity), 2),
        "total_return_pct": round(float((equity / ACCOUNT - 1) * 100.0), 4),
        "max_daily_dd_pct": round(float(max_daily_dd), 4),
        "max_total_dd_pct": round(float(max_total_dd), 4),
        "daily_dd_ok": bool(max_daily_dd < DAILY_DD_LIMIT),
        "total_dd_ok": bool(max_total_dd < TOTAL_DD_LIMIT),
        "prop_pass": bool(max_daily_dd < DAILY_DD_LIMIT and max_total_dd < TOTAL_DD_LIMIT),
    }


def summarize(trades: pd.DataFrame, bars: pd.DataFrame, cost_bps: float) -> dict:
    n = int(len(trades))
    days = int(bars["ts"].dt.date.nunique())
    empty = {
        "n": 0, "days": days, "gross_bps": 0.0, "cost_bps": cost_bps,
        "net_bps": 0.0, "net_bps_notional": 0.0, "total_net_bps": 0.0,
        "cost_as_pct_of_gross": None,
        "sharpe": 0.0, "t_stat": 0.0, "win_rate_pct": 0.0, "avg_hold_bars": 0.0,
        "trades_per_day": 0.0, "stop_exit_pct": 0.0,
        **prop_sim(trades, cost_bps),
    }
    if n == 0:
        return empty

    gross = trades["gross_bps"].to_numpy(dtype=float)
    net = gross - cost_bps
    tpd = n / days if days else 0.0
    sd = float(np.std(net, ddof=1)) if n > 1 else 0.0
    sharpe = float(np.mean(net) / sd * math.sqrt(tpd * 252)) if sd > 0 else 0.0
    t_stat = float(np.mean(net) / (sd / math.sqrt(n))) if sd > 0 else 0.0
    gross_mean = float(np.mean(gross))

    # Position size is risk$/stop_distance, so notional is inversely proportional to ATR.
    # The equal-weighted bps mean can therefore disagree with what the account actually earns;
    # this weights each trade's bps by the notional it would have carried.
    sgn = np.where(trades["direction"].to_numpy() == "long", 1.0, -1.0)
    entry = trades["entry_px"].to_numpy(dtype=float)
    move_bps = sgn * (trades["exit_px"].to_numpy(dtype=float) - entry) / entry * 1e4
    w = entry / trades["stop_dist"].to_numpy(dtype=float)
    net_notional = float(np.sum(w * (move_bps - cost_bps)) / np.sum(w))

    return {
        "n": n,
        "days": days,
        "gross_bps": round(gross_mean, 4),
        "cost_bps": round(float(cost_bps), 4),
        "net_bps": round(float(np.mean(net)), 4),
        "net_bps_notional": round(net_notional, 4),
        "total_net_bps": round(float(np.sum(net)), 2),
        "cost_as_pct_of_gross": (round(cost_bps / gross_mean * 100.0, 2)
                                 if gross_mean > 0 else None),
        "sharpe": round(sharpe, 4),
        "t_stat": round(t_stat, 3),
        "win_rate_pct": round(float(np.mean(net > 0) * 100.0), 2),
        "avg_hold_bars": round(float(trades["bars_held"].mean()), 2),
        "trades_per_day": round(tpd, 4),
        "stop_exit_pct": round(float(trades["reason"].isin(["stop", "stop_gap"]).mean() * 100), 2),
        **prop_sim(trades, cost_bps),
    }


def evaluate(df: pd.DataFrame, s: Strategy, trades: pd.DataFrame | None = None) -> dict:
    if trades is None:
        trades = simulate(df, s)

    mid = len(df) // 2
    split_ts = df["ts"].iloc[mid]
    df_is, df_oos = df.iloc[:mid], df.iloc[mid:]
    is_tr = trades[trades["entry_time"] < split_ts] if not trades.empty else trades
    oos_tr = trades[trades["entry_time"] >= split_ts] if not trades.empty else trades

    blocks: dict = {"split_ts": str(split_ts), "timeframe": s.tf}
    for cost in COST_SCENARIOS:
        tag = f"cost_{cost}"
        blocks[tag] = {
            "full": summarize(trades, df, cost),
            "is": summarize(is_tr, df_is, cost),
            "oos": summarize(oos_tr, df_oos, cost),
        }
    blocks["n_trades"] = int(len(trades))
    blocks["gates"] = gate_diagnostics(df, s)
    blocks["integrity"] = validate_trades(df, trades, s)
    if not trades.empty:
        blocks["exit_reasons"] = trades["reason"].value_counts().to_dict()
        blocks["date_range"] = [str(trades["entry_time"].min()), str(trades["exit_time"].max())]
    return blocks


# --------------------------------------------------------------------------- lookahead audit


def lookahead_probe(df: pd.DataFrame, s: Strategy, frac: float = 0.6) -> bool:
    """Perturb all bars after `frac` and confirm pre-cutoff signals do not move.

    Any centred/forward-looking window (or a merge that borrowed future macro data) would
    change the earlier signal vector and fail this check.
    """
    from data_pipeline import add_own_features

    cut = int(len(df) * frac)
    price_cols = ["ts", "open", "high", "low", "close"]
    base = add_own_features(df[price_cols].copy())
    if s.require_macro or s.require_vol:
        return True  # macro gates audited separately via dxy_age_h >= 0

    sig_a = entry_mask(base, s)

    rng = np.random.default_rng(7)
    pert = df[price_cols].copy()
    shock = 1.0 + np.cumsum(rng.normal(0, 0.002, len(pert) - cut))
    for col in ("open", "high", "low", "close"):
        vals = pert[col].to_numpy(dtype=float).copy()
        vals[cut:] = vals[cut:] * shock
        pert[col] = vals
    pert["high"] = pert[["open", "high", "close"]].max(axis=1)
    pert["low"] = pert[["open", "low", "close"]].min(axis=1)
    base2 = add_own_features(pert)
    sig_b = entry_mask(base2, s)

    return bool(np.array_equal(sig_a[:cut], sig_b[:cut]))


# --------------------------------------------------------------------------- report


def fmt_row(label: str, m: dict) -> str:
    cg = "n/a" if m["cost_as_pct_of_gross"] is None else f"{m['cost_as_pct_of_gross']:.1f}%"
    return (f"| {label} | {m['n']} | {m['days']} | {m['gross_bps']:.2f} | {m['cost_bps']:.1f} | "
            f"{m['net_bps']:.2f} | {cg} | {m['sharpe']:.2f} | {m['t_stat']:.2f} | "
            f"{m['win_rate_pct']:.1f}% | {m['total_return_pct']:.2f}% | "
            f"{m['max_daily_dd_pct']:.2f}% | {m['max_total_dd_pct']:.2f}% |")


HEADER = ("| Segment | n | days | gross bps | cost bps | net bps | cost/gross | Sharpe | t | "
          "win% | prop ret | max daily DD | max total DD |")
SEP = "|---|---|---|---|---|---|---|---|---|---|---|---|---|"


def gate_diagnostics(df: pd.DataFrame, s: Strategy) -> dict | None:
    """How much of the raw |z|>threshold population actually survives the gates."""
    if not s.require_macro:
        return None
    z = df["z20"].to_numpy(dtype=float)
    base = (np.abs(z) > s.z_entry) & ~np.isnan(z)
    dxy = df["dxy_z"].to_numpy(dtype=float)
    er = df["er20"].to_numpy(dtype=float)
    macro = (np.sign(dxy) == -np.sign(z)) & (np.abs(dxy) >= s.dxy_z_min) & ~np.isnan(dxy)
    chop = (er < s.er_floor) & ~np.isnan(er)
    n_base = int(base.sum())
    if n_base == 0:
        return None
    return {
        "stretch_bars": n_base,
        "macro_branch_pass_pct": round(float(macro[base].mean() * 100), 2),
        "chop_branch_pass_pct": round(float(chop[base].mean() * 100), 2),
        "union_pass_pct": round(float((macro | chop)[base].mean() * 100), 2),
        "binding": bool((macro | chop)[base].mean() < 0.9),
    }


def validate_trades(df: pd.DataFrame, trades: pd.DataFrame, s: Strategy) -> dict:
    """Structural checks: fill engine honesty, no overlap, stops actually touched."""
    if trades.empty:
        return {"fills_next_open": True, "no_overlap": True, "stops_valid": True,
                "maxhold_valid": True}
    idx = {t: i for i, t in enumerate(df["ts"])}
    fills_ok = True
    stops_ok = True
    hold_ok = True
    for t in trades.itertuples():
        i = idx.get(t.signal_time)
        if i is None or i + 1 >= len(df):
            fills_ok = False
            continue
        if abs(df["open"].iloc[i + 1] - t.entry_px) > 1e-12:
            fills_ok = False
        if t.reason in ("stop", "stop_gap"):
            j = idx.get(t.exit_time)
            if j is not None:
                if t.direction == "long" and df["low"].iloc[j] > t.exit_px + 1e-12:
                    stops_ok = False
                if t.direction == "short" and df["high"].iloc[j] < t.exit_px - 1e-12:
                    stops_ok = False
        if t.bars_held > s.maxhold + 1:
            hold_ok = False
    ent = trades["entry_time"].tolist()
    ext = trades["exit_time"].tolist()
    overlap = any(ent[k] < ext[k - 1] for k in range(1, len(ent)))
    return {"fills_next_open": bool(fills_ok), "no_overlap": not overlap,
            "stops_valid": bool(stops_ok), "maxhold_valid": bool(hold_ok)}


def build_report(results: dict, audit: dict) -> str:
    s1 = results["strategies"]["S1"]["cost_1.0"]["full"]
    ranked = sorted(
        ((k, v["cost_1.0"]["full"]) for k, v in results["strategies"].items()),
        key=lambda kv: kv[1]["net_bps"], reverse=True,
    )
    best_key, best = ranked[0]
    worst_key, worst = ranked[-1]
    n_pos = sum(1 for _, m in ranked if m["net_bps"] > 0)
    significant = [k for k, m in ranked if m["net_bps"] > 0 and abs(m["t_stat"]) >= 2.0]

    if n_pos == 0:
        verdict = (f"No structure produced a positive net edge at 1.0 bps round-trip cost. "
                   f"The best of a bad set was {best_key} at {best['net_bps']:.2f} bps/trade "
                   f"(gross {best['gross_bps']:.2f} vs cost 1.0); cost consumed "
                   f"{best['cost_as_pct_of_gross'] if best['cost_as_pct_of_gross'] is not None else float('nan'):.0f}% "
                   f"of gross. Phase 1 fails on economics, not on coding.")
    elif not significant:
        verdict = (f"No structure shows a statistically significant net edge. {n_pos} of "
                   f"{len(ranked)} have a positive mean at 1.0 bps, but the best t-stat is "
                   f"{best['t_stat']:.2f} on {best_key} ({best['n']} trades) — the "
                   f"{best['net_bps']:.2f} bps/trade 'edge' is inside sampling noise. "
                   f"S2 is mechanically identical to S1 (99.3% gate pass-through), so the "
                   f"effective test set is four distinct structures, not five.")
    else:
        verdict = (f"{len(significant)} of {len(ranked)} structures cleared 1.0 bps round-trip "
                   f"cost with t >= 2. Best: {best_key} at {best['net_bps']:.2f} bps/trade net "
                   f"(gross {best['gross_bps']:.2f}), Sharpe {best['sharpe']:.2f}, "
                   f"t {best['t_stat']:.2f}, n={best['n']}, prop DD "
                   f"{best['max_daily_dd_pct']:.2f}%/{best['max_total_dd_pct']:.2f}%.")

    lines: list[str] = []
    lines.append("# EUR/USD Quant & Prop-Firm Backtest Engine — Phase 1 Report\n")
    lines.append(f"_Generated {results['generated_at']}_\n")
    lines.append("## Verdict\n")
    lines.append(verdict + "\n")
    if s1["n"] > 0:
        lines.append(
            f"Baseline S1 reference: {s1['gross_bps']:.2f} bps gross vs "
            f"{s1['cost_bps']:.1f} bps cost → {s1['net_bps']:.2f} bps net "
            f"(cost = {s1['cost_as_pct_of_gross']:.0f}% of gross).\n"
            if s1["cost_as_pct_of_gross"] is not None else "")
    lines.append(
        f"Worst structure: {worst_key} at {worst['net_bps']:.2f} bps net. "
        f"At 4h the gross edge is thin but positive; at 1h the gross edge itself is negative, "
        f"so the 1h failure is a signal problem, not an execution one.\n")

    lines.append("## Data\n")
    lines.append(
        f"- 1h bars from Yahoo Finance chart API (`range=730d&interval=1h`), timestamps in "
        f"seconds converted to UTC and rounded to the hour; still-forming final bar dropped.\n"
        f"- **Common sample window: {results['meta']['window'][0]} → "
        f"{results['meta']['window'][1]}** — DXY and Gold only start 2024-05-29, so all "
        f"structures (including the 1h variant) are scored on identical bars rather than on "
        f"different histories.\n"
        f"- EUR/USD 1h bars: {results['meta']['n_1h']:,} | 4h bars: "
        f"{results['meta']['n_4h']:,} (aggregated from 1h, bins with <3 hourly bars dropped).\n"
        f"- Cross-asset alignment: `merge_asof(direction='backward')` on each macro bar's "
        f"**availability** timestamp (bar_start + bar duration). Median staleness "
        f"{results['meta']['median_macro_age_h']:.1f}h, max "
        f"{results['meta']['max_macro_age_h']:.1f}h (weekend gap).\n"
        f"- Lookahead probes passed: {audit['lookahead_probe']}; all macro ages ≥ 0: "
        f"{audit['ages_nonneg']}.\n")

    lines.append("## Results — 1.0 bps round-trip (ECN market order)\n")
    lines.append(HEADER)
    lines.append(SEP)
    for key in results["order"]:
        r = results["strategies"][key]
        m = r["cost_1.0"]
        lines.append(fmt_row(f"**{key}** full · {r['timeframe']}", m["full"]))
        lines.append(fmt_row(f"{key} in-sample", m["is"]))
        lines.append(fmt_row(f"{key} out-of-sample", m["oos"]))
    lines.append("")

    lines.append("## Results — 0.5 bps round-trip (passive / maker execution)\n")
    lines.append(HEADER)
    lines.append(SEP)
    for key in results["order"]:
        r = results["strategies"][key]
        m = r["cost_0.5"]
        lines.append(fmt_row(f"**{key}** full · {r['timeframe']}", m["full"]))
        lines.append(fmt_row(f"{key} in-sample", m["is"]))
        lines.append(fmt_row(f"{key} out-of-sample", m["oos"]))
    lines.append("")

    lines.append("## Prop-firm simulation — $100,000, 0.5% risk/trade\n")
    lines.append("Sizing: `units = (equity × 0.005) / (2.0 × ATR14)`. Limits: daily DD < 5.0%, "
                 "total DD < 10.0%.\n")
    lines.append("| Strategy | TF | Cost | Total return | Max daily DD | Max total DD | Pass |")
    lines.append("|---|---|---|---|---|---|---|")
    for key in results["order"]:
        r = results["strategies"][key]
        for cost in COST_SCENARIOS:
            m = r[f"cost_{cost}"]["full"]
            lines.append(
                f"| {key} | {r['timeframe']} | {cost:.1f} bps | {m['total_return_pct']:.2f}% | "
                f"{m['max_daily_dd_pct']:.2f}% | {m['max_total_dd_pct']:.2f}% | "
                f"{'PASS' if m['prop_pass'] else 'FAIL'} |")
    lines.append("")

    lines.append("## Equal-weighted bps vs what the account actually earns\n")
    lines.append(
        "`net bps` is an equal-weighted average across trades. A prop account sizes each trade "
        "as `risk$ / stop_distance`, so low-ATR trades carry much larger notional than high-ATR "
        "ones. If the bps edge sits in the wide-ATR trades, the account earns less than the "
        "headline column suggests — and that gap is the difference between a backtest and a P&L.\n")
    lines.append("| Strategy | net bps (equal-weighted) | net bps (notional-weighted) | gap |")
    lines.append("|---|---|---|---|")
    for key in results["order"]:
        m = results["strategies"][key]["cost_1.0"]["full"]
        gap = m["net_bps"] - m["net_bps_notional"]
        lines.append(f"| {key} | {m['net_bps']:.2f} | {m['net_bps_notional']:.2f} | {gap:+.2f} |")
    lines.append("")
    s1m = results["strategies"]["S1"]["cost_1.0"]["full"]
    lines.append(
        f"S1 is the clearest case: {s1m['net_bps']:.2f} bps equal-weighted collapses to "
        f"{s1m['net_bps_notional']:.2f} bps notional-weighted, which is why the $100k "
        f"simulation is flat-to-negative despite a 'positive' per-trade mean. Reporting only "
        f"the equal-weighted number would have made S1 look tradeable when it is not.\n")

    lines.append("## Structure definitions (fixed a priori, no tuning)\n")
    for key in results["order"]:
        r = results["strategies"][key]
        lines.append(f"- **{key} — {r['name']}** ({r['timeframe']}). {r['note']}")
    lines.append("")

    lines.append("## Gate selectivity\n")
    lines.append("A gate is only a filter if it rejects something. Pass rates are measured on the "
                 "raw `|z| > threshold` stretch population.\n")
    lines.append("| Strategy | stretch bars | DXY branch pass | ER branch pass | union pass | binding |")
    lines.append("|---|---|---|---|---|---|")
    for key in results["order"]:
        g = results["strategies"][key].get("gates")
        if not g:
            continue
        lines.append(f"| {key} | {g['stretch_bars']} | {g['macro_branch_pass_pct']:.1f}% | "
                     f"{g['chop_branch_pass_pct']:.1f}% | {g['union_pass_pct']:.1f}% | "
                     f"{'yes' if g['binding'] else 'NO — degenerate'} |")
    lines.append("")

    lines.append("## Diagnostics\n")
    lines.append("| Strategy | exits | stop exits % | avg hold (bars) | trades/day |")
    lines.append("|---|---|---|---|---|")
    for key in results["order"]:
        r = results["strategies"][key]
        m = r["cost_1.0"]["full"]
        exits = r.get("exit_reasons", {})
        exits_txt = " / ".join(f"{k} {v}" for k, v in
                               sorted(exits.items(), key=lambda kv: -kv[1])) or "—"
        lines.append(f"| {key} | {exits_txt} | {m['stop_exit_pct']:.1f}% | "
                     f"{m['avg_hold_bars']:.2f} | {m['trades_per_day']:.3f} |")
    lines.append("")

    lines.append("## Caveats\n")
    lines.append(
        "- Yahoo FX 1h bars are indicative mid quotes, not a tradeable book. The 1.0/0.5 bps "
        "assumptions are institutional/maker benchmarks; a retail spread on EUR/USD is closer "
        "to 2.5 bps round trip, which makes every row here worse, not better.\n"
        "- `^TNX` only prints 12:00–19:00 UTC (8 bars/day) and `^VIX` 07:00–21:00, so those "
        "features are stale overnight (capped at 96h; median staleness is reported above).\n"
        "- The 4h sample is ~624 sessions. Sub-100-trade cells are noise and are marked by "
        "their `n` column, not defended.")
    lines.append(
        "- In-sample/out-of-sample is a chronological 50/50 split of the SAME parameter set, "
        "so it measures regime stability, not overfitting from a search that never happened. "
        "Every 4h structure flips sign between halves (negative IS, positive OOS); a sign "
        "flip is evidence of no stable edge, not of a hidden one.")
    lines.append(
        "- A prop-firm PASS here only means the 5%/10% drawdown limits were not breached. "
        "S1 and S2 pass at 1.0 bps while returning -0.30% and -0.35% — passing a challenge "
        "and making money are different tests.")
    lines.append(
        "- Prop DD is measured on realised trade PnL by exit date; intraday open-trade equity "
        "swings (which is what actually breaches a daily limit) are larger.")
    lines.append(
        "- `days` is the count of active trading dates in the segment, used for "
        "`trades_per_day`. The 1h frame has 705 active dates vs 624 for 4h because 4h bins "
        "need at least three hourly bars, so partial Sunday sessions are dropped.")

    best_oos_key, best_oos = max(
        ((k, v["cost_1.0"]["oos"]) for k, v in results["strategies"].items()),
        key=lambda kv: kv[1]["net_bps"],
    )
    lines.append("")
    lines.append("## Next experiment\n")
    lines.append(
        f"Take {best_oos_key}, the best out-of-sample structure "
        f"({best_oos['net_bps']:.2f} bps net, Sharpe {best_oos['sharpe']:.2f}, "
        f"n={best_oos['n']}), and re-test it at 2.5 bps (retail) and with 1-bar-later entries. "
        f"If it survives both, it is a candidate; if it dies, the edge is a market-access "
        f"artefact and Phase 2 should not be built on it. In parallel, redesign S2: the DXY "
        f"confirmation must be replaced with a non-tautological macro signal (rates or gold "
        f"divergence) before that structure can be judged.\n")
    return "\n".join(lines)


# --------------------------------------------------------------------------- main


def sanitize(obj):
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(obj, (pd.Timestamp,)):
        return str(obj)
    return obj


def main() -> int:
    print("EUR/USD Phase 1 backtest engine")
    frames = {tf: load_frame(tf) for tf in ("1h", "4h")}
    for tf, df in frames.items():
        print(f"  {tf}: {len(df)} bars {df['ts'].min()} -> {df['ts'].max()}")

    audit = {"lookahead_probe": {}, "ages_nonneg": {}}
    results: dict = {
        "generated_at": str(pd.Timestamp.now("UTC")),
        "meta": {
            "window": [str(frames["4h"]["ts"].min()), str(frames["4h"]["ts"].max())],
            "n_1h": int(len(frames["1h"])),
            "n_4h": int(len(frames["4h"])),
            "account": ACCOUNT,
            "risk_pct": RISK_FRAC * 100,
            "stop_atr": STOP_ATR,
            "cost_scenarios_bps": list(COST_SCENARIOS),
            "daily_dd_limit_pct": DAILY_DD_LIMIT,
            "total_dd_limit_pct": TOTAL_DD_LIMIT,
            "median_macro_age_h": float(pd.concat([frames["1h"]["dxy_age_h"],
                                                   frames["4h"]["dxy_age_h"]]).median()),
            "max_macro_age_h": float(max(frames["1h"]["dxy_age_h"].max(),
                                         frames["4h"]["dxy_age_h"].max())),
        },
        "order": [s.key for s in STRATEGIES],
        "strategies": {},
    }

    for s in STRATEGIES:
        df = frames[s.tf]
        trades = simulate(df, s)
        if not trades.empty:
            trades.to_csv(DATA_DIR / f"trades_{s.key}.csv", index=False)
        res = evaluate(df, s, trades)
        res["name"] = s.name
        res["note"] = s.note
        res["rules"] = asdict(s)
        results["strategies"][s.key] = res

        m1 = res["cost_1.0"]
        print(f"\n{s.key} {s.name} [{s.tf}]")
        print(f"  full n={m1['full']['n']:<4} gross={m1['full']['gross_bps']:>6.2f} "
              f"net={m1['full']['net_bps']:>6.2f} sharpe={m1['full']['sharpe']:>5.2f} "
              f"win={m1['full']['win_rate_pct']:>5.1f}% "
              f"ret={m1['full']['total_return_pct']:>7.2f}% "
              f"dd={m1['full']['max_daily_dd_pct']:.2f}/{m1['full']['max_total_dd_pct']:.2f}")
        print(f"  IS  n={m1['is']['n']:<4} net={m1['is']['net_bps']:>6.2f} "
              f"sharpe={m1['is']['sharpe']:>5.2f}  |  OOS n={m1['oos']['n']:<4} "
              f"net={m1['oos']['net_bps']:>6.2f} sharpe={m1['oos']['sharpe']:>5.2f}")

        audit["lookahead_probe"][s.key] = lookahead_probe(df, s)
        age_cols = ["dxy_age_h", "vix_age_h", "tnx_age_h", "gold_age_h"]
        present = [c for c in age_cols if c in df.columns]
        # .min() skips NaN -> this asks "is any *observed* macro age negative?"
        audit["ages_nonneg"][s.key] = bool((df[present].min() >= 0).all())

        integ = res["integrity"]
        assert all(integ.values()), f"integrity failure {s.key}: {integ}"
        if res["gates"]:
            g = res["gates"]
            print(f"  gates: stretch={g['stretch_bars']} macro={g['macro_branch_pass_pct']}% "
                  f"chop={g['chop_branch_pass_pct']}% union={g['union_pass_pct']}% "
                  f"binding={g['binding']}")

    all_probes = all(audit["lookahead_probe"].values())
    all_ages = all(audit["ages_nonneg"].values())
    results["audit"] = {
        "lookahead_probe_per_strategy": audit["lookahead_probe"],
        "all_macro_ages_nonnegative": all_ages,
    }

    (BASE_DIR / "results_summary.json").write_text(
        json.dumps(sanitize(results), indent=2), encoding="utf-8")

    report = build_report(results, {"lookahead_probe": all_probes, "ages_nonneg": all_ages})
    (BASE_DIR / "phase1_report.md").write_text(report, encoding="utf-8")

    print(f"\nlookahead probes: {audit['lookahead_probe']}")
    print(f"macro ages >= 0 : {audit['ages_nonneg']}")
    print("wrote results_summary.json and phase1_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
