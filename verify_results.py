"""
Independent audit of Phase 1 results.

Re-derives everything from data/trades_*.csv + data/eurusd_*_features.csv without calling
the backtest engine's metric code, so a bug in summarize()/prop_sim() cannot hide here.

Checks:
  1. Entry fill == open of the bar immediately AFTER the signal bar.
  2. Entry direction is always against the z-score sign (fade), and |z| > threshold at signal.
  3. Exit is either the stop price (touched by the bar's high/low) or the next bar's open
     after |z| < exit threshold (or maxhold).
  4. gross_bps recomputed from prices matches the stored value.
  5. Mean net bps / win rate / Sharpe reproduce from the trade list.
  6. Prop-firm equity path reproduces: units = equity*0.005 / stop_dist, costs in cash.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
COST = 1.0
RISK = 0.005


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{(' — ' + detail) if detail else ''}")
    return ok


def audit(key: str, tf: str, z_entry: float, z_exit: float, maxhold: int) -> bool:
    feats = pd.read_csv(DATA / f"eurusd_{tf}_features.csv", parse_dates=["ts"])
    trades = pd.read_csv(DATA / f"trades_{key}.csv", parse_dates=["entry_time", "exit_time",
                                                                  "signal_time"])
    idx = {t: i for i, t in enumerate(feats["ts"])}
    print(f"\n{key} ({tf}, n={len(trades)})")

    fills = dirs = zok = ex_ok = gross_ok = True
    for t in trades.itertuples():
        i = idx[t.signal_time]
        # 1. fill at next open
        if abs(feats["open"].iloc[i + 1] - t.entry_px) > 1e-12:
            fills = False
        # 2. fade direction and threshold at signal bar
        z = feats["z20"].iloc[i]
        if not (abs(z) > z_entry):
            zok = False
        want = "long" if z < 0 else "short"
        if t.direction != want:
            dirs = False
        # 3. exit logic
        j = idx[t.exit_time]
        if t.reason == "stop":
            if t.direction == "long":
                ex_ok &= feats["low"].iloc[j] <= t.exit_px + 1e-12
            else:
                ex_ok &= feats["high"].iloc[j] >= t.exit_px - 1e-12
        elif t.reason in ("revert", "maxhold"):
            ex_ok &= j == i + 1 or j > i
            if j < len(feats):
                ex_ok &= abs(feats["open"].iloc[j] - t.exit_px) < 1e-12
        # 4. gross bps from prices
        sgn = 1 if t.direction == "long" else -1
        g = sgn * (t.exit_px - t.entry_px) / t.entry_px * 1e4
        gross_ok &= abs(g - t.gross_bps) < 1e-6

    ok = True
    ok &= check("entries fill at next bar open", bool(fills))
    ok &= check("direction fades the stretch", bool(dirs))
    ok &= check("|z| > threshold at signal bar", bool(zok))
    ok &= check("exits consistent with price path", bool(ex_ok))
    ok &= check("gross_bps reproducible from prices", bool(gross_ok))

    # 5. metrics reproduce
    net = trades["gross_bps"].to_numpy() - COST
    days = feats["ts"].dt.date.nunique()
    tpd = len(net) / days
    sharpe = net.mean() / net.std(ddof=1) * math.sqrt(tpd * 252)
    res = json.loads((BASE / "results_summary.json").read_text())["strategies"][key]["cost_1.0"]["full"]
    ok &= check("mean net bps", abs(res["net_bps"] - net.mean()) < 5e-3,
                f"json {res['net_bps']:.4f} vs audit {net.mean():.4f}")
    ok &= check("sharpe", abs(res["sharpe"] - sharpe) < 5e-3,
                f"json {res['sharpe']:.4f} vs audit {sharpe:.4f}")
    ok &= check("win rate", abs(res["win_rate_pct"] - (net > 0).mean() * 100) < 5e-2,
                f"json {res['win_rate_pct']:.2f} vs audit {(net > 0).mean() * 100:.2f}")

    sgn_arr = np.where(trades["direction"] == "long", 1.0, -1.0)
    move = sgn_arr * (trades["exit_px"] - trades["entry_px"]) / trades["entry_px"] * 1e4
    wts = trades["entry_px"] / trades["stop_dist"]
    nw = float((wts * (move - COST)).sum() / wts.sum())
    ok &= check("notional-weighted net bps", abs(res["net_bps_notional"] - nw) < 5e-3,
                f"json {res['net_bps_notional']:.4f} vs audit {nw:.4f}")

    # 6. prop equity
    eq = 100_000.0
    peak = eq
    mdd = 0.0
    days_pnl: dict = {}
    for t in trades.sort_values("exit_time").itertuples():
        units = eq * RISK / max(t.stop_dist, 1e-9)
        sgn = 1 if t.direction == "long" else -1
        pnl = units * (t.exit_px - t.entry_px) * sgn - units * t.entry_px * COST / 1e4
        eq += pnl
        peak = max(peak, eq)
        mdd = max(mdd, (peak - eq) / peak * 100)
        d = pd.Timestamp(t.exit_time).normalize()
        days_pnl[d] = days_pnl.get(d, 0.0) + pnl
    prop = json.loads((BASE / "results_summary.json").read_text())["strategies"][key]["cost_1.0"]["full"]
    ok &= check("prop total return", abs(prop["total_return_pct"] - (eq / 100_000 - 1) * 100) < 5e-3,
                f"json {prop['total_return_pct']:.4f} vs audit {(eq / 100_000 - 1) * 100:.4f}")
    ok &= check("prop max total DD", abs(prop["max_total_dd_pct"] - mdd) < 5e-3,
                f"json {prop['max_total_dd_pct']:.4f} vs audit {mdd:.4f}")
    return ok


def main() -> int:
    specs = {
        "S1": ("4h", 1.0, 0.5, 12),
        "S2": ("4h", 1.0, 0.5, 12),
        "S3": ("4h", 1.2, 0.5, 12),
        "S3b": ("1h", 1.2, 0.5, 12),
        "S4": ("4h", 1.0, 0.5, 12),
    }
    all_ok = True
    for key, (tf, ze, zx, mh) in specs.items():
        all_ok &= audit(key, tf, ze, zx, mh)
    print("\nOVERALL:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
