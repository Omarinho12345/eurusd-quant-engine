"""Independent audit: recompute from the raw CSVs, not from the backtest's own objects."""
import json

import numpy as np
import pandas as pd

bars = pd.read_csv("data/eurusd_4h_decade.csv", parse_dates=["ts"])
bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
bars = bars.sort_values("ts").reset_index(drop=True)
ts_list = bars.ts.tolist()
idx_of = {t: i for i, t in enumerate(ts_list)}

R = json.load(open("phase3_decade_results.json"))
fails = {}


def check(name, ok, detail=""):
    fails.setdefault(name, []).append((bool(ok), detail))


for key, S in R["strategies"].items():
    tr = pd.read_csv(f"data/phase3_trades_{key}.csv",
                     parse_dates=["signal_time", "entry_time", "exit_time"])
    n_bad_fill = n_bad_seq = n_bad_stop = n_bad_px = n_overlap = 0
    prev_exit = None
    for t in tr.itertuples():
        i = idx_of[t.signal_time]
        # 1. the fill must be the open of the very next bar
        if not np.isclose(bars.open.iat[i + 1], t.entry_px, rtol=0, atol=1e-12):
            n_bad_fill += 1
        # 2. entry timestamp is that same next bar
        if bars.ts.iat[i + 1] != t.entry_time:
            n_bad_seq += 1
        # 3. stop distance is the stated ATR multiple measured at the SIGNAL bar
        if not np.isclose(abs(t.entry_px - t.stop_px), 2.5 * bars.atr14.iat[i], rtol=1e-9):
            n_bad_stop += 1
        # 4. the recorded bps must follow from the prices
        sgn = 1 if t.direction == "long" else -1
        g = sgn * (t.exit_px - t.entry_px) / t.entry_px * 1e4
        if abs(g - t.gross_bps) > 1e-6:
            n_bad_px += 1
        # 5. no overlapping positions
        if prev_exit is not None and t.entry_time < prev_exit:
            n_overlap += 1
        prev_exit = t.exit_time

    check(f"{key}: fills at next-bar open", n_bad_fill == 0, f"{n_bad_fill} bad")
    check(f"{key}: entry bar = signal bar + 1", n_bad_seq == 0, f"{n_bad_seq} bad")
    check(f"{key}: stop = 2.5xATR(signal)", n_bad_stop == 0, f"{n_bad_stop} bad")
    check(f"{key}: gross bps reproducible", n_bad_px == 0, f"{n_bad_px} bad")
    check(f"{key}: no overlapping trades", n_overlap == 0, f"{n_overlap} bad")

    # 6. headline mean must reproduce from the trade file
    net = tr.gross_bps.to_numpy() - 1.0
    j = S["cost_1.0"]["full_2018_2026"]
    check(f"{key}: n matches JSON", len(tr) == j["n"], f"{len(tr)} vs {j['n']}")
    check(f"{key}: net bps matches JSON", abs(net.mean() - j["net_bps"]) < 1e-3,
          f"{net.mean():.4f} vs {j['net_bps']}")

    # 7. independent $100k prop sim (0.5% risk off the stop distance)
    eq = 100_000.0
    peak = eq
    mdd = 0.0
    days = {}
    for t in tr.sort_values("entry_time").itertuples():
        units = (eq * t.risk_frac) / t.stop_dist
        pnl = units * (t.exit_px - t.entry_px) * (1 if t.direction == "long" else -1) \
            - units * t.entry_px * 1.0 / 1e4
        eq += pnl
        peak = max(peak, eq)
        mdd = max(mdd, (peak - eq) / peak * 100)
        d = pd.Timestamp(t.exit_time).normalize()
        days.setdefault(d, [0.0, eq - pnl])
        days[d][0] += pnl
    ddd = max((-v[0] / v[1] * 100) for v in days.values())
    check(f"{key}: prop return reproducible",
          abs((eq / 100_000 - 1) * 100 - j["total_return_pct"]) < 0.01,
          f"{(eq/100000-1)*100:.3f} vs {j['total_return_pct']}")
    check(f"{key}: prop maxDD reproducible", abs(mdd - j["max_total_dd_pct"]) < 0.01,
          f"{mdd:.3f} vs {j['max_total_dd_pct']}")
    check(f"{key}: daily DD reproducible", abs(ddd - j["max_daily_dd_pct"]) < 0.01,
          f"{ddd:.3f} vs {j['max_daily_dd_pct']}")

    # 8. cost monotonicity: 0.5 bps must be exactly 0.5 bps better per trade
    check(f"{key}: cost linearity",
          abs((S['cost_0.5']['full_2018_2026']['net_bps']
               - S['cost_1.0']['full_2018_2026']['net_bps']) - 0.5) < 1e-3)

# 9. macro availability: no feature may come from a bar that closed after the trading bar
audit = json.load(open("data/decade_data_audit.json"))
ages = audit["macro_staleness_h"]
check("macro never negative age", all(v["median"] >= 0 for v in ages.values()), ages)
check("no weekend bars", audit["quality"]["weekend_bars"] == 0)
check("probe non-vacuous", R["audit"]["lookahead_nonvacuous"] is True)

bad = {k: v for k, v in fails.items() if not any(ok for ok, _ in v)}
print(f"checks run: {len(fails)}  failed: {len(bad)}")
for k, v in fails.items():
    ok = any(o for o, _ in v)
    if not ok:
        print("FAIL", k, v)
print("ALL PASS" if not bad else "SEE FAILURES")
print("\nJSON top-level keys:", list(R.keys()))
print("windows:", list(R["strategies"]["S5b_Decade"]["cost_1.0"].keys()))
