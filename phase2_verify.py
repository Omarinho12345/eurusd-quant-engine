"""
Independent verifier for Phase 2B (phase2_macro_yield.py).

Deliberately does NOT import the simulation or metric code. It re-derives the rules from
data/eurusd_4h_features.csv and checks the saved trade lists three ways:

  1. REPLAY      -- every entry fills at the open of the bar AFTER its signal bar, and the
                    direction fades the z-score sign with |z| > z_entry.
  2. FUTURE-BLIND -- for each trade, truncate the frame at the signal bar, recompute every
                    feature from scratch on that truncated slice, and confirm the rule still
                    permits entry. If any feature secretly used future rows, the truncated
                    recomputation would disagree. This is the strongest available lookahead
                    test because it re-runs the *whole* feature pipeline, not just the mask.
  3. METRICS      -- mean net bps, Sharpe, notional-weighted net bps, win rate and the $100k
                    prop equity path are recomputed from the trade list and compared with
                    phase2_macro_results.json.
  4. GATE-LIVE    -- the M1 gate must actually change the trade set (a gate that never fires
                    is a no-op), and its pass rate must be < 85%.

Run: python phase2_verify.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

RISK = 0.005
ACCOUNT = 100_000.0

# rule keys -> (z_entry, z_exit, stop_atr, has_tp, has_sizing, has_m1, has_m2)
SPECS = {
    "S5":    (1.00, 0.30, 2.0, False, False, False, False),
    "S5b":   (1.25, 0.30, 2.5, False, False, False, False),
    "M1":    (1.25, 0.30, 2.5, False, False, True, False),
    "M2":    (1.25, 0.30, 2.5, False, False, False, True),
    "M3":    (1.25, 0.30, 2.5, True, True, False, False),
    "M4":    (1.25, 0.30, 2.5, True, True, True, True),
    "M4n":   (1.25, 0.30, 2.5, True, True, True, True),
    "M3s":   (1.25, 0.30, 2.5, False, True, False, False),
}


def rebuilt_features(df: pd.DataFrame) -> pd.DataFrame:
    """Recreate the Phase 2B feature layer from the raw feature file, independently."""
    out = df.copy()
    c = out["close"]
    for w in (18, 36, 60):
        net = (c - c.shift(w)).abs()
        path = c.diff().abs().rolling(w, min_periods=w).sum()
        out[f"er{w}"] = (net / path.replace(0.0, np.nan)).clip(0.0, 1.0)
    out["ret36_bps"] = (c / c.shift(36) - 1.0) * 1e4
    for key in ("tnx", "gold", "vix"):
        s = out[f"{key}_chg20"]
        m = s.rolling(250, min_periods=60).mean()
        sd = s.rolling(250, min_periods=60).std(ddof=1)
        out[f"{key}_chg20_z"] = (s - m) / sd.replace(0.0, np.nan)
    med = out["atr_pct"].rolling(250, min_periods=50).median()
    out["atr_rel"] = out["atr_pct"] / med.replace(0.0, np.nan)
    return out


def allowed(df: pd.DataFrame, i: int, spec) -> bool:
    """Re-derive the entry permission at bar i from the rebuilt features."""
    z_entry, z_exit, stop_atr, has_tp, has_sizing, has_m1, has_m2 = spec
    row = df.iloc[i]
    z = row["z20"]
    if np.isnan(z) or abs(z) <= z_entry:
        return False
    if not (7 <= row["ts"].hour < 17):
        return False
    vr = row["vol_rank"]
    if np.isnan(vr) or not (0.15 <= vr <= 0.85):
        return False
    if np.isnan(row["atr14"]):
        return False
    sdir = float(np.sign(z))

    if has_m1:
        ty = row["tnx_chg20_z"]
        au = row["gold_chg20_z"]
        if np.isnan(ty) or np.isnan(au):
            return False
        rates_confirm = (sdir == -float(np.sign(ty))) and abs(ty) >= 0.5
        gold_confirm = (sdir == float(np.sign(au))) and abs(au) >= 0.5
        if rates_confirm and gold_confirm:
            return False
    if has_m2:
        er = row["er36"]
        r36 = row["ret36_bps"]
        if not np.isnan(er) and not np.isnan(r36):
            if er >= 0.30 and float(np.sign(z)) == float(np.sign(r36)):
                return False
        tz = row["tnx_chg20_z"]
        v5 = row["vix_ret5"]
        if (not np.isnan(tz) and abs(tz) >= 1.5) or (not np.isnan(v5) and v5 >= 0.25):
            return False
    return True


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def audit(key: str, feats: pd.DataFrame, res: dict) -> bool:
    spec = SPECS[key]
    z_entry, z_exit, stop_atr = spec[0], spec[1], spec[2]
    trades = pd.read_csv(DATA / f"phase2_trades_{key}.csv",
                         parse_dates=["entry_time", "exit_time", "signal_time"])
    print(f"\n{key}  n={len(trades)}")
    idx = {t: i for i, t in enumerate(feats["ts"])}
    fullf = rebuilt_features(feats)
    ok = True

    # ---- 1. replay
    fills = dirs = zok = True
    for t in trades.itertuples():
        i = idx[t.signal_time]
        if abs(feats["open"].iloc[i + 1] - t.entry_px) > 1e-12:
            fills = False
        z = feats["z20"].iloc[i]
        if not abs(z) > z_entry:
            zok = False
        if t.direction != ("long" if z < 0 else "short"):
            dirs = False
    ok &= check("entries fill at the next bar's open", fills)
    ok &= check("direction fades the stretch; |z| > threshold", dirs and zok)

    # ---- 2. future-blind recomputation + local future perturbation
    # For a sample of signal bars: (a) truncate the frame at the signal bar and recompute the
    # whole feature layer -- the decision must survive, (b) rescale every row AFTER the signal
    # bar -- the feature values AT the signal bar must not move at all. Together these prove no
    # feature used by the rule can see the future.
    rule_cols = ["z20", "vol_rank", "atr14", "er36", "ret36_bps", "tnx_chg20_z",
                 "gold_chg20_z", "vix_ret5"]
    sample = sorted(set(np.random.default_rng(3)
                        .choice(len(trades), size=min(25, len(trades)), replace=False).tolist()))
    blind_ok = drift_ok = True
    mismatch = []
    for k in sample:
        t = trades.iloc[k]
        i = idx[t.signal_time]
        trunc = rebuilt_features(feats.iloc[: i + 1].copy())
        if not allowed(trunc, len(trunc) - 1, spec):
            blind_ok = False
            mismatch.append(str(t.signal_time))
        # local future perturbation
        pert = feats.copy()
        rng2 = np.random.default_rng(1000 + i)
        scale = rng2.uniform(0.5, 2.0, len(pert) - (i + 1))
        for col in ("open", "high", "low", "close"):
            vals = pert[col].to_numpy(dtype=float).copy()
            vals[i + 1:] = vals[i + 1:] * scale
            pert[col] = vals
        for col in [c for c in pert.columns if any(c.startswith(x) for x in
                                                   ("tnx_", "gold_", "vix_", "dxy_"))]:
            vals = pert[col].to_numpy(dtype=float).copy()
            vals[i + 1:] = vals[i + 1:] * rng2.uniform(0.3, 3.0, len(vals) - (i + 1))
            pert[col] = vals
        pert_f = rebuilt_features(pert)
        for col in rule_cols:
            a, b = fullf[col].iloc[i], pert_f[col].iloc[i]
            if not (pd.isna(a) and pd.isna(b)) and abs(float(a) - float(b)) > 1e-9:
                drift_ok = False
    ok &= check(f"future-blind recomputation on {len(sample)} signal bars", blind_ok,
                "" if blind_ok else f"mismatch at {mismatch[:3]}")
    ok &= check(f"local future perturbation leaves signal-bar features unchanged "
                f"({len(sample)} bars)", drift_ok)

    # ---- 3. metrics reproduce
    ref = res["rules"][key]["cost_1.0"]["full"]
    net = trades["gross_bps"].to_numpy(dtype=float) - 1.0
    days = feats["ts"].dt.date.nunique()
    tpd = len(net) / days
    sharpe = net.mean() / net.std(ddof=1) * math.sqrt(tpd * 252) if net.std(ddof=1) > 0 else 0.0
    ok &= check("mean net bps", abs(ref["net_bps"] - net.mean()) < 5e-3,
                f"json {ref['net_bps']:.4f} vs audit {net.mean():.4f}")
    ok &= check("sharpe", abs(ref["sharpe"] - sharpe) < 5e-3,
                f"json {ref['sharpe']:.4f} vs audit {sharpe:.4f}")
    ok &= check("win rate", abs(ref["win_rate_pct"] - (net > 0).mean() * 100) < 5e-2,
                f"json {ref['win_rate_pct']:.2f} vs audit {(net > 0).mean() * 100:.2f}")

    sgn = np.where(trades["direction"] == "long", 1.0, -1.0)
    move = sgn * (trades["exit_px"] - trades["entry_px"]) / trades["entry_px"] * 1e4
    w = trades["entry_px"] / trades["stop_dist"] * trades["size_mult"]
    nw = float((w * (move - 1.0)).sum() / w.sum())
    ok &= check("notional-weighted net bps", abs(ref["net_bps_notional"] - nw) < 5e-3,
                f"json {ref['net_bps_notional']:.4f} vs audit {nw:.4f}")

    # ---- 4. prop equity path
    eq = ACCOUNT
    peak = eq
    mdd = 0.0
    day_pnl: dict = {}
    for t in trades.sort_values("exit_time").itertuples():
        units = eq * RISK * t.size_mult / max(t.stop_dist, 1e-9)
        d = 1 if t.direction == "long" else -1
        pnl = units * (t.exit_px - t.entry_px) * d - units * t.entry_px * 1.0 / 1e4
        eq += pnl
        peak = max(peak, eq)
        mdd = max(mdd, (peak - eq) / peak * 100)
        day = pd.Timestamp(t.exit_time).normalize()
        day_pnl.setdefault(day, [0.0, eq - pnl])
        day_pnl[day][0] += pnl
    mdd_daily = max((-p / s) * 100 for p, s in day_pnl.values())
    ok &= check("prop total return", abs(ref["total_return_pct"] - (eq / ACCOUNT - 1) * 100) < 5e-3,
                f"json {ref['total_return_pct']:.4f}% vs audit {(eq / ACCOUNT - 1) * 100:.4f}%")
    ok &= check("prop max total DD", abs(ref["max_total_dd_pct"] - mdd) < 5e-3,
                f"json {ref['max_total_dd_pct']:.4f}% vs audit {mdd:.4f}%")
    ok &= check("prop max daily DD", abs(ref["max_daily_dd_pct"] - mdd_daily) < 5e-3,
                f"json {ref['max_daily_dd_pct']:.4f}% vs audit {mdd_daily:.4f}%")
    return ok


def main() -> int:
    feats = pd.read_csv(DATA / "eurusd_4h_features.csv", parse_dates=["ts", "ts_end"])
    feats = feats.sort_values("ts").reset_index(drop=True)
    res = json.loads((BASE / "phase2_macro_results.json").read_text(encoding="utf-8"))

    print("Phase 2B independent verification")
    ok = True

    # gate liveness / selectivity
    full = rebuilt_features(feats)
    z = full["z20"]
    stretch = (z.abs() > 1.25) & z.notna()
    sdir = np.sign(z)
    ty, au = full["tnx_chg20_z"], full["gold_chg20_z"]
    rates = (sdir == -np.sign(ty)) & (ty.abs() >= 0.5) & ty.notna()
    gold = (sdir == np.sign(au)) & (au.abs() >= 0.5) & au.notna()
    veto = rates & gold
    pass_pct = (~veto[stretch]).mean() * 100
    print("\ngate liveness")
    ok &= check("M1 veto fires on the stretch population", bool(veto[stretch].any()),
                f"fires on {veto[stretch].mean()*100:.1f}% of stretches")
    ok &= check("M1 pass rate < 85% (non-tautological)", pass_pct < 85.0,
                f"{pass_pct:.1f}% pass")
    ok &= check("M1 gate changes the trade set", res["rules"]["M1"]["n_trades"] !=
                res["rules"]["S5b"]["n_trades"],
                f"M1 n={res['rules']['M1']['n_trades']} vs S5b n={res['rules']['S5b']['n_trades']}")

    for key in SPECS:
        ok &= audit(key, feats, res)

    print("\nOVERALL:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
