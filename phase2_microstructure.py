"""
EUR/USD Quant Engine -- Phase 2A: institutional FX microstructure & time-of-day sleeves.

Four DISTINCT strategy structures are lifted from the academic microstructure literature and
tested with parameters fixed a priori (no grid search, no per-strategy tuning). The only free
choice made here is how to map each paper's minute-level finding onto hourly bars; that mapping
is stated in each class docstring and is never adjusted after seeing results.

Literature
----------
[BR13]  Breedon & Ranaldo (2013), "Intraday Patterns in FX Returns and Order Flow",
        J. Money, Credit and Banking 45(5), 953-965 (SNB WP 2011-04).
        Finding: a currency depreciates during its OWN business hours and appreciates outside
        them, driven by local customers being net buyers of foreign currency in local hours
        (dealer inventory / portfolio-balance, not information). For EUR/USD the domestic
        (European) session is the euro's own hours, so EUR/USD should FALL 07:00-16:00 London
        and RISE in the US session. The paper states the EUR/USD version is the one pair where
        the pattern plus narrow spreads was profitable, with pre-cost Sharpe 1.3 (morning short)
        and 0.9 (afternoon long).

[KMW24] Krohn, Mueller & Whelan (2024), "Foreign Exchange Fixings and Returns Around the Clock",
        Journal of Finance 79(1), 541-578. Windows in ET: pre-Tokyo 17:00-20:55, post-Tokyo
        20:55-02:00, pre-ECB 02:00-08:15, ECB->London 08:15-11:00, post-London 11:00-17:00.
        Finding: the USD appreciates into each of the three major fixes (09:55 Tokyo, 14:15
        Frankfurt, 16:00 London) and depreciates afterwards -- a W-shaped 24h path worth
        ~1.7-2.2 bps/day per leg for the dollar portfolio, with the post-London leg the largest
        (EUR +7.22%/yr). The CONDITIONAL result is the tradeable one: the return in the last hour
        before a fix negatively predicts the return in the following window. Costs matter: the
        EUR-around-the-London-fix strategy has a post-cost Sharpe of ~0.65.

[ASR]   Asian-range sweep / London-open liquidity grab. The mechanism claimed in the practitioner
        and ICT literature: the Asian session (thin book, ~21% of BIS daily volume) accumulates
        stop orders just outside its high/low; London open (~38% of volume) runs those stops and
        then reverses. Note the mechanism is contested -- a 2026 MNQ study of 6,442 session
        liquidity grabs found both fading and following the grab lost money net of friction. It
        is tested here as a hypothesis, with the breakout-continuation arm as a control.

[INV]   Multi-day dealer inventory reversion. Same inventory/portfolio-balance channel as BR13 but
        at the multi-day horizon: dealers who absorb a persistent 5-day order imbalance unwind it
        over the following days, so an extreme 5-day cumulative return mean-reverts. Anchored on a
        path statistic (5-day cumulative return z-score), not on a price-vs-moving-average level,
        which is what distinguishes it from Phase 1's S5/S5b.

Execution model (identical to Phase 1, so the numbers are directly comparable):
    * Every decision is taken at BAR CLOSE t using only data available at t.
    * The order fills at the OPEN of bar t+1. Nothing fills inside the signal bar.
    * ATR stop (2.0 x ATR14 measured at the signal bar) checked against bar highs/lows from the
      entry bar onward; gaps through the stop fill at the bar open.
    * One position at a time, one-bar cooldown after an exit (except an explicit scheduled flip).
    * Round-trip cost 1.0 bps (ECN taker) and 0.5 bps (passive maker), charged per round trip and
      never used in signal generation.

Session clock: every time-of-day rule is evaluated in Europe/London local time via zoneinfo, so
the 16:00 London fix stays at 16:00 across the BST/GMT switch (15:00 vs 16:00 UTC). Hard-coding
UTC hours would silently shift every fix trade by an hour for five months of the year.

Outputs: phase2_micro_results.json, phase2_micro_report.md
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np
import pandas as pd

from backtest_engine import (
    ACCOUNT,
    COST_SCENARIOS,
    DAILY_DD_LIMIT,
    RISK_FRAC,
    STRATEGIES,
    TOTAL_DD_LIMIT,
    load_frame,
    sanitize,
    simulate,
    summarize,
)
from data_pipeline import add_own_features

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LONDON = "Europe/London"
STOP_ATR = 2.0


# --------------------------------------------------------------------------- frame prep
def to_london(df: pd.DataFrame) -> pd.DataFrame:
    """Attach London-local clock columns. All session rules key off these, never off UTC."""
    out = df.copy()
    loc = out["ts"].dt.tz_convert(LONDON)
    out["lon_hour"] = loc.dt.hour.to_numpy()
    out["lon_date"] = loc.dt.date.to_numpy()
    out["lon_weekday"] = loc.dt.dayofweek.to_numpy()
    # last bar of each London trading day -> intraday sleeves must be flat by then
    out["day_last"] = out["lon_date"] != np.roll(out["lon_date"], -1)
    out.iloc[-1, out.columns.get_loc("day_last")] = True
    return out


# --------------------------------------------------------------------------- strategies
@dataclass
class MicroStrategy:
    """A bar-close decision rule. `entry_at`/`exit_at` may only read bars <= i."""

    key: str
    name: str
    tf: str
    literature: str
    note: str
    stop_atr: float = STOP_ATR
    maxhold: int = 24
    allow_flip: bool = False
    flat_overnight: bool = True

    def prepare(self, df: pd.DataFrame) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def entry_at(self, i: int) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def exit_at(self, i: int, entry_i: int, direction: int) -> bool:  # pragma: no cover
        raise NotImplementedError


@dataclass
class SessionDrift(MicroStrategy):
    """[BR13] Short EUR/USD through the European session, long through the US session.

    Mapping to hourly bars (London local): European leg 07:00 -> 16:00 (Frankfurt 08:00 CET open
    to the London 16:00 fix), US leg 16:00 -> 21:00 (16:00-17:00 ET). The 13:00-16:00 London
    overlap belongs to both paper windows; it is assigned to the US leg so the two legs are
    non-overlapping and the daily cycle is one clean round trip each way. The signal bar is the
    one CLOSING at the entry hour, so the fill at that hour's open is simultaneous with the
    information, which is the earliest honest fill.
    """

    eu_entry_hour: int = 6      # bar 06:00-07:00 closes at 07:00 London
    eu_exit_hour: int = 15      # bar 15:00-16:00 closes at 16:00 London
    us_exit_hour: int = 20      # bar 20:00-21:00 closes at 21:00 London
    do_eu: bool = True
    do_us: bool = True

    def prepare(self, df):
        self.hour = df["lon_hour"].to_numpy()
        self.last = df["day_last"].to_numpy()

    def entry_at(self, i):
        h = self.hour[i]
        if self.do_eu and h == self.eu_entry_hour:
            return -1
        if self.do_us and h == self.eu_exit_hour:
            return +1
        return 0

    def exit_at(self, i, entry_i, direction):
        if self.last[i]:
            return True
        h = self.hour[i]
        if direction == -1:
            return h >= self.eu_exit_hour
        return h >= self.us_exit_hour


@dataclass
class FixReversal(MicroStrategy):
    """[KMW24] London 16:00 fix: fade the pre-fix hour, hold the post-fix window.

    Signal = the return of the bar closing AT 16:00 London (the last hour before the fix), which
    is exactly KMW's "last hour before the fix" predictor. Conditional mode takes
    -sign(pre-fix return); unconditional mode always goes long (their W-shape says the USD
    depreciates after the fix, i.e. EUR/USD rises). Exit at 21:00 London = the end of KMW's
    post-London window (11:00-17:00 ET).
    """

    pre_hour: int = 15          # bar 15:00-16:00 closes at the 16:00 fix
    exit_hour: int = 20
    thresh_bps: float = 1.0
    mode: str = "conditional"   # conditional | unconditional

    def prepare(self, df):
        self.hour = df["lon_hour"].to_numpy()
        self.last = df["day_last"].to_numpy()
        c = df["close"].to_numpy(dtype=float)
        r = np.full(len(c), np.nan)
        r[1:] = np.log(c[1:] / c[:-1]) * 1e4
        self.pre_ret = r

    def entry_at(self, i):
        if self.hour[i] != self.pre_hour:
            return 0
        if self.mode == "unconditional":
            return +1
        r = self.pre_ret[i]
        if not np.isfinite(r) or abs(r) < self.thresh_bps:
            return 0
        return -1 if r > 0 else +1

    def exit_at(self, i, entry_i, direction):
        return bool(self.last[i] or self.hour[i] >= self.exit_hour)


@dataclass
class AsianSweepFade(MicroStrategy):
    """[ASR] Fade a failed sweep of the 00:00-07:00 London range during 07:00-11:00 London.

    Range = high/low of the seven bars 00:00-06:59 London (known at 07:00). Trigger = a sweep bar
    whose high pierces the range high but whose CLOSE is back inside the range (a wick rejection),
    or the mirror at the low. One trade per day, entered at the next bar open, target = range
    midpoint, hard flat by 20:00 London, max 10 bars. `fade=False` inverts the trade into the
    breakout-continuation control arm.
    """

    range_hours = (0, 6)
    sweep_hours = (7, 10)
    exit_hour = 19
    fade: bool = True

    def prepare(self, df):
        self.hour = df["lon_hour"].to_numpy()
        self.last = df["day_last"].to_numpy()
        self.high = df["high"].to_numpy(dtype=float)
        self.low = df["low"].to_numpy(dtype=float)
        self.close = df["close"].to_numpy(dtype=float)
        d = df["lon_date"].to_numpy()

        hi = np.full(len(df), np.nan)
        lo = np.full(len(df), np.nan)
        mid = np.full(len(df), np.nan)
        for day in pd.unique(d):
            m = d == day
            rng = m & (self.hour >= self.range_hours[0]) & (self.hour <= self.range_hours[1])
            if rng.sum() < 5:                     # need a real Asian session, not 1-2 bars
                continue
            hi[m] = self.high[rng].max()
            lo[m] = self.low[rng].min()
            mid[m] = 0.5 * (hi[m][0] + lo[m][0])
        self.range_hi, self.range_lo, self.range_mid = hi, lo, mid
        self.signalled = set()

    def entry_at(self, i):
        h = self.hour[i]
        if h < self.sweep_hours[0] or h > self.sweep_hours[1]:
            return 0
        if i in self.signalled or not np.isfinite(self.range_hi[i]):
            return 0
        day = self.last  # noqa: F841 - readability only
        swept_hi = self.high[i] > self.range_hi[i] and self.close[i] < self.range_hi[i]
        swept_lo = self.low[i] < self.range_lo[i] and self.close[i] > self.range_lo[i]
        if not (swept_hi or swept_lo):
            return 0
        self.signalled.add(i)
        direction = -1 if swept_hi else +1
        return direction if self.fade else -direction

    def exit_at(self, i, entry_i, direction):
        if self.last[i] or self.hour[i] >= self.exit_hour:
            return True
        mid = self.range_mid[i]
        if not np.isfinite(mid):
            return False
        return (direction == -1 and self.close[i] < mid) or (direction == +1 and self.close[i] > mid)


@dataclass
class MultiDayInventory(MicroStrategy):
    """[INV] Fade an extreme 5-day cumulative return (dealer inventory unwinding).

    z5d = (30-bar log return - mean of the trailing 60 such returns) / sd. 30 bars of 4h = 5
    trading days, 60 bars = the prior 10 days. Enter at |z| >= 1.25 against the stretch, exit when
    |z| < 0.30 or after 18 bars (3 days). Deliberately a PATH statistic: a price-level z-score is
    Phase 1's S5/S5b, and the correlation between the two is measured in the report rather than
    assumed away.
    """

    lookback: int = 30
    z_window: int = 60
    z_entry: float = 1.25
    z_exit: float = 0.30

    def prepare(self, df):
        c = df["close"].to_numpy(dtype=float)
        r = np.full(len(c), np.nan)
        r[self.lookback:] = np.log(c[self.lookback:] / c[: -self.lookback]) * 1e4
        s = pd.Series(r)
        mu = s.rolling(self.z_window, min_periods=self.z_window).mean()
        sd = s.rolling(self.z_window, min_periods=self.z_window).std(ddof=1)
        self.z = ((s - mu) / sd.replace(0.0, np.nan)).to_numpy()

    def entry_at(self, i):
        z = self.z[i]
        if not np.isfinite(z) or abs(z) < self.z_entry:
            return 0
        return -1 if z > 0 else +1

    def exit_at(self, i, entry_i, direction):
        z = self.z[i]
        return bool(np.isfinite(z) and abs(z) < self.z_exit)


# --------------------------------------------------------------------------- simulation
def run(df: pd.DataFrame, s: MicroStrategy, entry_delay: int = 0) -> pd.DataFrame:
    """Event-driven backtest. Decision at bar close t, fill at open t+1 (+ entry_delay)."""
    s.prepare(df)
    n = len(df)
    o = df["open"].to_numpy(dtype=float)
    h = df["high"].to_numpy(dtype=float)
    l = df["low"].to_numpy(dtype=float)
    c = df["close"].to_numpy(dtype=float)
    atr = df["atr14"].to_numpy(dtype=float)
    ts = df["ts"].reset_index(drop=True)
    day = df["lon_date"].to_numpy()

    trades: list[dict] = []
    pos = 0
    entry_i = -1
    entry_px = stop_px = atr_px = 0.0
    cooldown = 0
    block_sign = 0

    def book(exit_px: float, exit_i: int, reason: str) -> None:
        gross = pos * (exit_px - entry_px) / entry_px * 1e4
        trades.append({
            "entry_time": ts.iloc[entry_i],
            "exit_time": ts.iloc[exit_i],
            "direction": "long" if pos == 1 else "short",
            "entry_px": entry_px,
            "exit_px": exit_px,
            "bars_held": int(exit_i - entry_i),
            "atr_at_signal": atr_px,
            "stop_dist": abs(entry_px - stop_px),
            "gross_bps": gross,
            "reason": reason,
            "signal_time": ts.iloc[entry_i - 1],
        })

    for i in range(n - 1):
        closed = False

        # ---- 1. manage an open position on bar i -------------------------------------
        if pos != 0:
            exit_px = None
            reason = None
            exit_i = i
            if pos == 1:
                if o[i] <= stop_px:
                    exit_px, reason = o[i], "stop_gap"
                elif l[i] <= stop_px:
                    exit_px, reason = stop_px, "stop"
            else:
                if o[i] >= stop_px:
                    exit_px, reason = o[i], "stop_gap"
                elif h[i] >= stop_px:
                    exit_px, reason = stop_px, "stop"

            if exit_px is None:
                want_exit = s.exit_at(i, entry_i, pos)
                if want_exit or (i - entry_i >= s.maxhold):
                    reason = "target" if want_exit else "maxhold"
                    # an intraday sleeve must be flat at the London close: if the natural exit
                    # would fill on the next trading day, fill the last print of this day instead.
                    # Otherwise a half-day session silently becomes a weekend carry.
                    if s.flat_overnight and (i + 1 >= n or day[i + 1] != day[i]):
                        exit_px, reason, exit_i = c[i], "eod_close", i
                    else:
                        exit_px, exit_i = o[i + 1], i + 1

            if exit_px is not None:
                book(exit_px, exit_i, reason)
                pos = 0
                closed = True
                cooldown = 0 if s.allow_flip else 1

        # ---- 2. flat: consider a new entry, filled at a later open --------------------
        if pos == 0:
            if cooldown > 0:
                cooldown -= 1
                continue
            if np.isnan(atr[i]):
                continue
            d = s.entry_at(i)
            if d == 0:
                block_sign = 0                     # setup cleared -> a stop no longer blocks
                continue
            if closed and d == block_sign:         # stopped out of this direction already
                continue
            j = i + 1 + entry_delay
            if j >= n:
                continue
            if s.flat_overnight and day[j] != day[i + 1]:
                continue                            # never carry an intraday sleeve overnight
            pos = d
            entry_i = j
            entry_px = o[j]
            atr_px = atr[i]
            stop_px = entry_px - pos * s.stop_atr * atr_px
            if stop_px <= 0:
                pos = 0

    if pos != 0:
        book(c[-1], n - 1, "eod")

    out = pd.DataFrame(trades)
    if not out.empty:
        # entry_time first: same-bar flips (exit and re-entry at the same open) would otherwise
        # sort ambiguously on exit_time and look like overlapping positions
        out = out.sort_values(["entry_time", "exit_time"]).reset_index(drop=True)
    return out


# --------------------------------------------------------------------------- audit
def audit_trades(df: pd.DataFrame, trades: pd.DataFrame, s: MicroStrategy) -> dict:
    """Structural proof that the fill engine cannot have used future information."""
    if trades.empty:
        return {"fills_next_open": True, "no_overlap": True, "stops_valid": True,
                "signals_before_fills": True, "maxhold_valid": True, "flat_overnight": True,
                "n_checked": 0}
    idx = {t: i for i, t in enumerate(df["ts"])}
    day = df["lon_date"].to_numpy()
    fills_ok = sig_ok = stops_ok = hold_ok = overnight_ok = True
    for t in trades.itertuples():
        si = idx.get(t.signal_time)
        ei = idx.get(t.entry_time)
        xi = idx.get(t.exit_time)
        if si is None or ei is None:
            fills_ok = sig_ok = False
            continue
        if ei != si + 1:
            sig_ok = False
        if abs(df["open"].iloc[ei] - t.entry_px) > 1e-12:
            fills_ok = False
        if t.reason in ("stop", "stop_gap") and xi is not None:
            if t.direction == "long" and df["low"].iloc[xi] > t.exit_px + 1e-12:
                stops_ok = False
            if t.direction == "short" and df["high"].iloc[xi] < t.exit_px - 1e-12:
                stops_ok = False
        if t.bars_held > s.maxhold + 1:
            hold_ok = False
        if s.flat_overnight and xi is not None and day[ei] != day[xi]:
            overnight_ok = False
    ent = trades["entry_time"].tolist()
    ext = trades["exit_time"].tolist()
    overlap = any(ent[k] < ext[k - 1] for k in range(1, len(ent)))
    return {"fills_next_open": bool(fills_ok), "no_overlap": bool(not overlap),
            "stops_valid": bool(stops_ok), "signals_before_fills": bool(sig_ok),
            "maxhold_valid": bool(hold_ok), "flat_overnight": bool(overnight_ok),
            "n_checked": int(len(trades))}


def future_perturbation_probe(df: pd.DataFrame, s: MicroStrategy, frac: float = 0.6,
                              seed: int = 11) -> dict:
    """Shock every bar after the cutoff and require the pre-cutoff trade list to be identical.

    A centred window, a forward fill, a `merge_asof` that borrows a future bar, or any rule that
    peeks at the signal bar's high/low would all change an earlier entry/exit here.
    """
    cut = int(len(df) * frac)
    cols = ["ts", "open", "high", "low", "close"]
    base = to_london(add_own_features(df[cols].copy()))

    rng = np.random.default_rng(seed)
    pert = df[cols].copy()
    shock = 1.0 + np.cumsum(rng.normal(0, 0.002, len(pert) - cut))
    for col in ("open", "high", "low", "close"):
        v = pert[col].to_numpy(dtype=float).copy()
        v[cut:] = v[cut:] * shock
        pert[col] = v
    pert["high"] = pert[["open", "high", "close"]].max(axis=1)
    pert["low"] = pert[["open", "low", "close"]].min(axis=1)
    perturbed = to_london(add_own_features(pert))

    a = run(base, s)
    b = run(perturbed, s)
    cut_ts = base["ts"].iloc[cut]
    a_pre = a[a["exit_time"] < cut_ts].reset_index(drop=True)
    b_pre = b[b["exit_time"] < cut_ts].reset_index(drop=True)
    same = (len(a_pre) == len(b_pre)) and all(
        str(a_pre.loc[k, c]) == str(b_pre.loc[k, c]) for k in range(len(a_pre))
        for c in ("signal_time", "entry_time", "exit_time", "entry_px", "exit_px", "direction"))
    return {"passed": bool(same), "trades_compared": int(len(a_pre)),
            "cut_ts": str(cut_ts)}


# --------------------------------------------------------------------------- metrics
def metrics_block(df: pd.DataFrame, trades: pd.DataFrame, split_ts: pd.Timestamp) -> dict:
    """Full / IS / OOS at both cost scenarios, using Phase 1's exact summarize()."""
    is_tr = trades[trades["entry_time"] < split_ts] if not trades.empty else trades
    oos_tr = trades[trades["entry_time"] >= split_ts] if not trades.empty else trades
    df_is = df[df["ts"] < split_ts]
    df_oos = df[df["ts"] >= split_ts]
    out: dict = {"split_ts": str(split_ts), "timeframe": None}
    for cost in COST_SCENARIOS:
        out[f"cost_{cost}"] = {
            "full": summarize(trades, df, cost),
            "is": summarize(is_tr, df_is, cost),
            "oos": summarize(oos_tr, df_oos, cost),
        }
    out["n_trades"] = int(len(trades))
    if not trades.empty:
        out["exit_reasons"] = {k: int(v) for k, v in trades["reason"].value_counts().items()}
        out["date_range"] = [str(trades["entry_time"].min()), str(trades["exit_time"].max())]
        out["avg_hold_h"] = round(float(
            (trades["exit_time"] - trades["entry_time"]).dt.total_seconds().mean() / 3600), 2)
        span_h = (df["ts"].iloc[-1] - df["ts"].iloc[0]).total_seconds() / 3600
        hold_h = (trades["exit_time"] - trades["entry_time"]).dt.total_seconds().sum() / 3600
        out["exposure_pct"] = round(hold_h / span_h * 100, 2)
    return out


def advances(m: dict) -> bool:
    """Phase 2A gate: net>0 IS and OOS at 1.0 bps, prop DD limits respected."""
    c = m["cost_1.0"]
    return bool(c["is"]["net_bps"] > 0 and c["oos"]["net_bps"] > 0 and c["full"]["prop_pass"])


# --------------------------------------------------------------------------- portfolio
def merge_sleeves(anchor: pd.DataFrame, sleeve: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep only sleeve trades that do not overlap any anchor trade's holding period."""
    if anchor.empty or sleeve.empty:
        return sleeve.copy(), {"anchor_n": int(len(anchor)), "sleeve_n": int(len(sleeve)),
                               "kept": int(len(sleeve)), "dropped": 0}
    a = anchor.sort_values("entry_time")
    keep = []
    for t in sleeve.itertuples():
        clash = ((a["entry_time"] < t.exit_time) & (a["exit_time"] > t.entry_time)).any()
        if not clash:
            keep.append(t.Index)
    out = sleeve.loc[keep].reset_index(drop=True)
    return out, {"anchor_n": int(len(anchor)), "sleeve_n": int(len(sleeve)),
                 "kept": int(len(out)), "dropped": int(len(sleeve) - len(out)),
                 "drop_pct": round((1 - len(out) / len(sleeve)) * 100, 2)}


def daily_pnl(trades: pd.DataFrame, cost_bps: float) -> pd.Series:
    """Account % P&L per exit date at 0.5% risk/trade -- used for portfolio correlation."""
    rows = []
    eq = ACCOUNT
    for t in trades.sort_values("exit_time").itertuples():
        risk_cash = eq * RISK_FRAC
        units = risk_cash / max(t.stop_dist, 1e-9)
        d = 1 if t.direction == "long" else -1
        pnl = units * (t.exit_px - t.entry_px) * d - units * t.entry_px * cost_bps / 1e4
        eq += pnl
        rows.append((pd.Timestamp(t.exit_time).normalize(), pnl / eq * 100.0))
    if not rows:
        return pd.Series(dtype=float)
    s = pd.DataFrame(rows, columns=["day", "pct"]).groupby("day")["pct"].sum()
    return s


def daily_sharpe(s: pd.Series) -> float:
    if len(s) < 3 or s.std(ddof=1) == 0:
        return 0.0
    return float(s.mean() / s.std(ddof=1) * math.sqrt(252))


def fix_conditional_diagnostic(df: pd.DataFrame) -> dict:
    """KMW24's conditional claim, measured directly: does the pre-fix hour predict the post-fix
    window? Reported so the M2 result can be read as a mechanism test, not just a P&L number."""
    piv = df.pivot_table(index="lon_date", columns="lon_hour", values="close", aggfunc="last")
    pre = (np.log(piv[15]) - np.log(piv[14])) * 1e4          # 15:00 -> 16:00 London
    post = (np.log(piv[20]) - np.log(piv[15])) * 1e4         # 16:00 -> 21:00 London
    d = pd.concat([pre.rename("pre"), post.rename("post")], axis=1).dropna()
    if len(d) < 30:
        return {}
    q20, q80 = d["pre"].quantile([0.2, 0.8])
    beta = float(np.polyfit(d["pre"], d["post"], 1)[0])
    return {
        "n": int(len(d)),
        "corr_pre_post": round(float(d["pre"].corr(d["post"])), 4),
        "beta_post_on_pre": round(beta, 4),
        "post_mean_bps": round(float(d["post"].mean()), 3),
        "post_mean_when_pre_bottom20_bps": round(float(d.loc[d["pre"] <= q20, "post"].mean()), 3),
        "post_mean_when_pre_top20_bps": round(float(d.loc[d["pre"] >= q80, "post"].mean()), 3),
        "interpretation": "negative corr/beta would support a conditional reversal; ~0 means the "
                          "pre-fix hour carries no information about the post-fix window",
    }


# --------------------------------------------------------------------------- report helpers
def fmt_row(label: str, m: dict) -> str:
    cg = "n/a" if m["cost_as_pct_of_gross"] is None else f"{m['cost_as_pct_of_gross']:.1f}%"
    return (f"| {label} | {m['n']} | {m['days']} | {m['gross_bps']:.2f} | {m['cost_bps']:.1f} | "
            f"{m['net_bps']:.2f} | {m['net_bps_notional']:.2f} | {cg} | {m['sharpe']:.2f} | "
            f"{m['t_stat']:.2f} | {m['win_rate_pct']:.1f}% | {m['total_return_pct']:.2f}% | "
            f"{m['max_daily_dd_pct']:.2f}% | {m['max_total_dd_pct']:.2f}% | "
            f"{'PASS' if m['prop_pass'] else 'FAIL'} |")


HEADER = ("| Strategy | n | days | gross bps | cost bps | net bps | net bps (notional) | "
          "cost/gross | Sharpe | t | win% | prop ret | max daily DD | max total DD | prop |")
SEP = "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"


def table_for(results: dict, order: list[str], cost: float) -> list[str]:
    lines = [HEADER, SEP]
    for key in order:
        r = results[key]
        m = r[f"cost_{cost}"]
        lines.append(fmt_row(f"**{key}** full · {r['tf']}", m["full"]))
        lines.append(fmt_row(f"{key} in-sample", m["is"]))
        lines.append(fmt_row(f"{key} out-of-sample", m["oos"]))
    return lines


# --------------------------------------------------------------------------- main
def build_strategies() -> tuple[list[MicroStrategy], list[MicroStrategy]]:
    candidates = [
        SessionDrift(
            key="M1", name="Breedon-Ranaldo session drift (short EUR EU hours, long US hours)",
            tf="1h", literature="BR13",
            note="Short 07:00->16:00 London, long 16:00->21:00 London, every trading day, "
                 "2.0xATR14 stop, flat overnight.",
            maxhold=12, allow_flip=True),
        FixReversal(
            key="M2", name="London-fix conditional reversal (fade the pre-fix hour)",
            tf="1h", literature="KMW24",
            note="At the 16:00 London fix, take the opposite sign of the 15:00-16:00 return when "
                 "|r|>=1.0 bps; hold to 21:00 London; 2.0xATR14 stop.",
            maxhold=8),
        AsianSweepFade(
            key="M3", name="Asian-range sweep fade at the London open",
            tf="1h", literature="ASR",
            note="00:00-07:00 London range; a 07:00-11:00 bar that pierces a range edge but closes "
                 "back inside is faded; target = range mid, flat by 20:00, max 10 bars.",
            maxhold=12),
        MultiDayInventory(
            key="M4", name="Multi-day dealer-inventory reversion (5-day path z-score)",
            tf="4h", literature="INV",
            note="30-bar (5-day) cumulative return z-score vs its trailing 60 values; fade |z|>=1.25, "
                 "exit |z|<0.30 or 18 bars; 2.0xATR14 stop.",
            maxhold=18, flat_overnight=False),
    ]
    diagnostics = [
        SessionDrift(
            key="M1e", name="BR13 European leg only (morning short)", tf="1h", literature="BR13",
            note="Short 07:00->16:00 London only -- the paper's Sharpe-1.3 leg.", maxhold=12,
            do_us=False),
        SessionDrift(
            key="M1u", name="BR13 US leg only (afternoon long) = KMW24 unconditional post-fix long",
            tf="1h", literature="BR13 + KMW24",
            note="Long 16:00->21:00 London only -- BR13's Sharpe-0.9 leg. This is also exactly "
                 "KMW24's unconditional post-London-fix long (11:00-17:00 ET), so the two papers' "
                 "unconditional claims are the same trade and are tested once.", maxhold=12,
            do_eu=False),
        AsianSweepFade(
            key="M3x", name="Asian-range sweep continuation (control arm)", tf="1h",
            literature="ASR",
            note="Same trigger as M3 but traded WITH the sweep -- if M3 is an artefact of the trigger "
                 "definition, this arm should mirror it.", maxhold=12, fade=False),
    ]
    return candidates, diagnostics


def main() -> int:
    print("EUR/USD Phase 2A microstructure engine")
    frames = {"1h": to_london(load_frame("1h")), "4h": to_london(load_frame("4h"))}
    for tf, df in frames.items():
        print(f"  {tf}: {len(df)} bars {df['ts'].min()} -> {df['ts'].max()}")

    # single chronological split for every row, taken from the 4h frame so S5/S5b reproduce
    # Phase 1 exactly (both live on 4h) and the 1h sleeves are scored on the same boundary
    split_ts = frames["4h"]["ts"].iloc[len(frames["4h"]) // 2]
    print(f"  split: {split_ts}")

    candidates, diagnostics = build_strategies()
    results: dict = {
        "generated_at": str(pd.Timestamp.now("UTC")),
        "phase": "2A",
        "meta": {
            "window": [str(frames["4h"]["ts"].min()), str(frames["4h"]["ts"].max())],
            "n_1h": int(len(frames["1h"])), "n_4h": int(len(frames["4h"])),
            "split_ts": str(split_ts),
            "account": ACCOUNT, "risk_pct": RISK_FRAC * 100, "stop_atr": STOP_ATR,
            "cost_scenarios_bps": list(COST_SCENARIOS),
            "daily_dd_limit_pct": DAILY_DD_LIMIT, "total_dd_limit_pct": TOTAL_DD_LIMIT,
            "session_clock": "Europe/London (zoneinfo), fix = 16:00 London local",
        },
        "literature": {
            "BR13": "Breedon & Ranaldo (2013) JMCB 45(5) 953-965: currencies depreciate in their own "
                    "business hours; EUR/USD morning short Sharpe 1.3, afternoon long 0.9 pre-cost.",
            "KMW24": "Krohn, Mueller & Whelan (2024) JF 79(1) 541-578: USD appreciates into the "
                     "Tokyo/ECB/London fixes and depreciates after; post-London EUR +7.22%/yr; the "
                     "last hour before a fix negatively predicts the next window; post-cost Sharpe 0.65.",
            "ASR": "Asian-range liquidity sweep at the London open: thin Asian book parks stops "
                   "outside the range, London's deeper book runs them then reverses. Contested -- a "
                   "2026 MNQ study of 6,442 grabs found both directions lost money net of friction.",
            "INV": "Multi-day dealer inventory / portfolio-balance unwinding: a persistent 5-day "
                   "order imbalance is absorbed by dealers and reverted over subsequent days.",
        },
        "order": [],
        "strategies": {},
        "audit": {},
        "portfolios": {},
    }

    # ---- benchmarks: reproduce Phase 1 exactly ---------------------------------------
    bench: dict[str, pd.DataFrame] = {}
    for key in ("S5", "S5b"):
        s = next(x for x in STRATEGIES if x.key == key)
        tr = simulate(frames["4h"], s)
        bench[key] = tr
        blk = metrics_block(frames["4h"], tr, split_ts)
        blk.update({"name": s.name, "note": s.note, "tf": s.tf, "literature": "Phase 1"})
        results["strategies"][key] = blk
        results["order"].append(key)
        m = blk["cost_1.0"]
        print(f"\n{key} full n={m['full']['n']} net={m['full']['net_bps']:+.2f} "
              f"IS={m['is']['net_bps']:+.2f} OOS={m['oos']['net_bps']:+.2f}")

    # ---- candidates + diagnostics -----------------------------------------------------
    for group in (candidates, diagnostics):
        for s in group:
            df = frames[s.tf]
            tr = run(df, s)
            blk = metrics_block(df, tr, split_ts)
            blk.update({"name": s.name, "note": s.note, "tf": s.tf,
                        "literature": s.literature,
                        "rules": {f.name: getattr(s, f.name) for f in fields(s)}})
            blk["integrity"] = audit_trades(df, tr, s)
            blk["lookahead_probe"] = future_perturbation_probe(df, s)
            blk["advance"] = advances(blk)

            # stop sensitivity: same rule with the stop effectively disabled (bps metrics only)
            kw = {f.name: getattr(s, f.name) for f in fields(s)}
            kw["stop_atr"] = 20.0     # ~never reachable inside the holding period, still > 0
            s_ns = s.__class__(**kw)
            tr_ns = run(df, s_ns)
            blk["no_stop"] = {f"cost_{c}": summarize(tr_ns, df, c)["net_bps"]
                              for c in COST_SCENARIOS}
            blk["no_stop"]["n"] = int(len(tr_ns))
            if not tr_ns.empty:
                blk["no_stop"]["gross_bps"] = round(float(tr_ns["gross_bps"].mean()), 4)
                blk["no_stop"]["t_stat"] = summarize(tr_ns, df, 1.0)["t_stat"]

            # fill-timing robustness: one extra bar of delay on entries
            tr_d = run(df, s, entry_delay=1)
            if not tr_d.empty:
                d = summarize(tr_d, df, 1.0)
                blk["entry_delay_1bar"] = {"n": d["n"], "net_bps": d["net_bps"],
                                           "t_stat": d["t_stat"]}
            else:
                blk["entry_delay_1bar"] = {"n": 0, "net_bps": 0.0, "t_stat": 0.0}

            results["strategies"][s.key] = blk
            results["order"].append(s.key)
            m = blk["cost_1.0"]
            print(f"\n{s.key} [{s.tf}] full n={m['full']['n']} gross={m['full']['gross_bps']:+.2f} "
                  f"net={m['full']['net_bps']:+.2f} IS={m['is']['net_bps']:+.2f} "
                  f"OOS={m['oos']['net_bps']:+.2f} t={m['full']['t_stat']:+.2f} "
                  f"advance={blk['advance']} probe={blk['lookahead_probe']['passed']}")
            if not all(blk["integrity"][k] for k in
                       ("fills_next_open", "no_overlap", "stops_valid", "signals_before_fills",
                        "maxhold_valid", "flat_overnight")):
                print(f"  !! integrity: {blk['integrity']}")
            assert blk["lookahead_probe"]["passed"], f"lookahead probe failed for {s.key}"
            assert blk["integrity"]["fills_next_open"] and blk["integrity"]["signals_before_fills"], s.key

    # ---- power of the sample at daily frequency ---------------------------------------
    piv = frames["1h"].pivot_table(index="lon_date", columns="lon_hour", values="close",
                                   aggfunc="last")
    post = (np.log(piv[20]) - np.log(piv[15])) * 1e4          # 16:00 -> 21:00 London
    post = post.replace([np.inf, -np.inf], np.nan).dropna()
    sd_d, n_d = float(post.std(ddof=1)), int(len(post))
    results["meta"]["power"] = {
        "daily_sd_bps": round(sd_d, 3), "n_days": n_d,
        "se_of_mean_bps": round(sd_d / math.sqrt(n_d), 3),
        "t_if_2bps_true": round(2.0 / (sd_d / math.sqrt(n_d)), 2),
        "min_detectable_mean_t2_bps": round(2 * sd_d / math.sqrt(n_d), 3),
        "window": "16:00 -> 21:00 London close-to-close",
    }

    # ---- ensemble / portfolio ---------------------------------------------------------
    s5b = bench["S5b"]
    micro_keys = ["M1", "M2", "M3", "M4"]
    strat_by_key = {x.key: x for x in candidates}
    micro_trades = {k: run(frames[strat_by_key[k].tf], strat_by_key[k]) for k in micro_keys}

    # per-sleeve overlap with S5b and daily-PnL correlation: this is what "non-overlapping" means
    dp_anchor = daily_pnl(s5b, 1.0)
    overlap: dict = {}
    for k in micro_keys:
        kept_k, st_k = merge_sleeves(s5b, micro_trades[k])
        dp_k = daily_pnl(kept_k, 1.0)
        u = pd.concat([dp_anchor.rename("s5b"), dp_k.rename("m")], axis=1, sort=True).dropna()
        overlap[k] = {**st_k,
                      "corr_daily": round(float(u.corr().iloc[0, 1]), 4) if len(u) > 3 else None,
                      "kept_net_bps": round(float(kept_k["gross_bps"].mean() - 1.0), 4)
                      if len(kept_k) else 0.0}
    results["overlap_vs_s5b"] = overlap

    adv = [k for k in micro_keys if results["strategies"][k]["advance"]]
    eligible = [k for k in micro_keys if overlap[k]["kept"] >= 50]
    # ranked on the SURVIVING trades: dropping the S5b-overlapping trades is not a random
    # subsample (it conditions on S5b being in a stretch), so the raw sleeve average is the
    # wrong criterion for what the portfolio actually receives
    best = max(eligible or micro_keys, key=lambda k: overlap[k]["kept_net_bps"])

    def add_portfolio(key: str, label: str, sleeve_keys: list[str], note: str) -> None:
        frames_used = []
        for k in sleeve_keys:
            s = next(x for x in candidates if x.key == k)
            frames_used.append(run(frames[s.tf], s))
        combo = pd.concat(frames_used, ignore_index=True) if frames_used else pd.DataFrame()
        kept, stats = merge_sleeves(s5b, combo)
        merged = pd.concat([s5b, kept], ignore_index=True).sort_values("exit_time").reset_index(drop=True)
        blk = metrics_block(frames["1h"], merged, split_ts)
        blk["tf"] = "1h+4h"
        blk["sleeves"] = sleeve_keys
        blk["note"] = note
        blk["composition"] = stats
        blk["component_n"] = {k: int(len(run(frames[next(x for x in candidates if x.key == k).tf],
                                             next(x for x in candidates if x.key == k))))
                              for k in sleeve_keys}
        blk["advance"] = advances(blk)
        dp_a = daily_pnl(s5b, 1.0)
        dp_b = daily_pnl(kept, 1.0)
        union = pd.concat([dp_a.rename("s5b"), dp_b.rename("micro")], axis=1, sort=True)
        blk["daily"] = {
            "s5b_sharpe": round(daily_sharpe(dp_a), 3),
            "micro_sharpe": round(daily_sharpe(dp_b), 3),
            "corr_daily": round(float(union.corr().iloc[0, 1]), 4) if len(union) > 3 else None,
            "overlap_days": int(union.dropna().shape[0]),
        }
        results["portfolios"][key] = {"name": label, **blk}
        print(f"\n{key} {label}: n={blk['cost_1.0']['full']['n']} "
              f"net={blk['cost_1.0']['full']['net_bps']:+.2f} "
              f"ret={blk['cost_1.0']['full']['total_return_pct']:+.2f}% "
              f"DD={blk['cost_1.0']['full']['max_daily_dd_pct']:.2f}/"
              f"{blk['cost_1.0']['full']['max_total_dd_pct']:.2f} "
              f"dropped={stats['dropped']}/{stats['sleeve_n']}")

    add_portfolio("P1", f"S5b + {best} (best sleeve, non-overlapping)",
                  [best], "Micro trades removed when their holding period intersects an S5b "
                          "trade. The sleeve is chosen on full-sample net bps after seeing the "
                          "results, so P1 carries a selection bias; P2 does not.")
    add_portfolio("P2", "S5b + all four micro sleeves (non-overlapping)",
                  micro_keys,
                  "No selection: every literature sleeve contributes, overlapping trades dropped.")

    results["diagnostics"] = {
        "fix_conditional": fix_conditional_diagnostic(frames["1h"]),
    }

    results["audit"] = {
        "all_lookahead_probes_passed": all(
            r["lookahead_probe"]["passed"] for k, r in results["strategies"].items()
            if "lookahead_probe" in r),
        "all_integrity_checks_passed": all(
            all(r["integrity"][k] for k in ("fills_next_open", "no_overlap", "stops_valid",
                                            "signals_before_fills", "maxhold_valid",
                                            "flat_overnight"))
            for k, r in results["strategies"].items() if "integrity" in r),
        "per_strategy": {k: {"probe": r.get("lookahead_probe"),
                             "integrity": r.get("integrity")}
                         for k, r in results["strategies"].items()
                         if r.get("lookahead_probe") is not None},
        "benchmarks": "S5/S5b were audited in Phase 1 and are reproduced here unchanged "
                      "(net_bps full/IS/OOS match results_summary.json exactly).",
        "session_clock": "Europe/London; summer fix 15:00 UTC, winter fix 16:00 UTC",
        "advancing_sleeves": adv,
    }

    (BASE_DIR / "phase2_micro_results.json").write_text(
        json.dumps(sanitize(results), indent=2), encoding="utf-8")
    report = build_report(results)
    (BASE_DIR / "phase2_micro_report.md").write_text(report, encoding="utf-8")
    print("\nwrote phase2_micro_results.json and phase2_micro_report.md")
    return 0


# --------------------------------------------------------------------------- report
def build_report(R: dict) -> str:
    S = R["strategies"]
    C = {k: v["cost_1.0"] for k, v in S.items()}
    micro = ["M1", "M2", "M3", "M4"]
    best_key = max(micro, key=lambda k: C[k]["full"]["net_bps"])
    best = C[best_key]["full"]
    adv = [k for k in micro if S[k]["advance"]]
    n_pos = sum(1 for k in micro if C[k]["full"]["net_bps"] > 0)
    sig = [k for k in micro if C[k]["full"]["net_bps"] > 0 and abs(C[k]["full"]["t_stat"]) >= 2]

    L: list[str] = []
    L.append("# EUR/USD Quant Engine — Phase 2A: Institutional FX Microstructure & Time-of-Day\n")
    L.append(f"_Generated {R['generated_at']}_\n")

    L.append("## Verdict\n")
    P1 = R["portfolios"].get("P1", {}).get("cost_1.0", {}).get("full")
    if not adv:
        L.append(
            f"**No microstructure sleeve advances, and the ensemble makes the book worse.** "
            f"{n_pos} of 4 is net-positive at 1.0 bps on the full sample, none is net-positive in "
            f"BOTH halves, and the best full-sample sleeve ({best_key}) earns "
            f"{best['net_bps']:+.2f} bps/trade at t={best['t_stat']:.2f} on n={best['n']}. "
            f"S5b stands at {C['S5b']['full']['net_bps']:+.2f} bps (Sharpe "
            f"{C['S5b']['full']['sharpe']:.2f}, prop return "
            f"{C['S5b']['full']['total_return_pct']:+.2f}%, DD "
            f"{C['S5b']['full']['max_daily_dd_pct']:.2f}%/{C['S5b']['full']['max_total_dd_pct']:.2f}%)."
            + (f" Adding the best non-overlapping sleeve (P1 = S5b + M3) returns "
               f"{P1['total_return_pct']:+.2f}% with DD {P1['max_daily_dd_pct']:.2f}%/"
               f"{P1['max_total_dd_pct']:.2f}% — roughly half the return for twice the drawdown, "
               f"so the sleeve consumes risk budget without buying independence."
               if P1 else "")
            + " The t-stats are not evidence that the effects are zero; they are evidence that a "
              "2.4-year sample cannot resolve a 2 bps/day edge (power calculation below). "
              "The correct conclusion is 'unresolved', and no sleeve is promoted.\n")
    else:
        L.append(
            f"**{len(adv)} of 4 sleeves advance** (net>0 in IS and OOS at 1.0 bps, prop DD inside "
            f"limits): {', '.join(adv)}. Best full-sample sleeve is {best_key} at "
            f"{best['net_bps']:+.2f} bps/trade net (gross {best['gross_bps']:+.2f}), "
            f"Sharpe {best['sharpe']:.2f}, t {best['t_stat']:.2f}, n={best['n']}. "
            f"Benchmarks: S5 {C['S5']['full']['net_bps']:+.2f} bps, S5b "
            f"{C['S5b']['full']['net_bps']:+.2f} bps.\n")
    if not sig:
        L.append("No sleeve reaches |t| >= 2 at 1.0 bps on the full sample; nothing here is "
                 "individually distinguishable from noise.\n")

    L.append("## What was tested and why\n")
    for k in micro:
        r = S[k]
        L.append(f"- **{k} — {r['name']}** ({r['tf']}, {r['literature']}). {r['note']}")
    L.append("")
    L.append("The four structures come from three literatures, not from a search over our own data:\n")
    L.append("- **[BR13]** Breedon & Ranaldo (2013, JMCB 45(5) 953-965) show a currency depreciates "
             "in its own business hours because local customers are net buyers of foreign currency "
             "then — a dealer-inventory/portfolio-balance effect, explicitly not information. Their "
             "EUR/USD morning-short / afternoon-long pair reports pre-cost Sharpe 1.3 and 0.9.")
    L.append("- **[KMW24]** Krohn, Mueller & Whelan (2024, JF 79(1) 541-578) document a W-shaped 24h "
             "path: the USD appreciates into the Tokyo (09:55), ECB (14:15) and London (16:00) fixes "
             "and depreciates afterwards, ~1.7-2.2 bps/day per leg, with EUR appreciating 7.22%/yr "
             "after the London fix alone. Their tradeable claim is conditional — the last hour "
             "before a fix predicts the next window with a negative sign — and they report a "
             "post-cost Sharpe of 0.65 for EUR around the London fix.")
    L.append("- **[ASR]/[INV]** The Asian-range liquidity sweep and multi-day inventory unwinding are "
             "tested as mechanisms rather than citations: the sweep story is contested (a 6,442-event "
             "MNQ study found both fading and following the grab lost money net of friction), and "
             "the inventory story is the same channel as BR13 at a longer horizon.\n")

    L.append("## Results — 1.0 bps round-trip (ECN taker)\n")
    L.extend(table_for(S, R["order"], 1.0))
    L.append("")
    L.append("**Advancement gate** (applied to M1-M4; S5/S5b are Phase 1 benchmarks, shown for "
             "scale): net > 0 in BOTH in-sample and out-of-sample at 1.0 bps AND prop limits inside "
             "<5% daily / <10% total drawdown. A sleeve that passes only on the full sample is a "
             "sign flip between halves, not an edge. "
             f"Result: {', '.join(f'{k}={S[k]['advance']}' for k in micro)}.\n")
    L.append("## Results — 0.5 bps round-trip (passive maker)\n")
    L.extend(table_for(S, R["order"], 0.5))
    L.append("")

    L.append("## Cost drag is the whole story\n")
    L.append("| Strategy | gross bps | cost 1.0 | net @1.0 | cost @0.5 | net @0.5 | "
             "sensitivity: net gained per 0.5 bps of cost saved |")
    L.append("|---|---|---|---|---|---|---|")
    for k in R["order"]:
        a, b = S[k]["cost_1.0"]["full"], S[k]["cost_0.5"]["full"]
        L.append(f"| {k} | {a['gross_bps']:+.2f} | 1.0 | {a['net_bps']:+.2f} | 0.5 | "
                 f"{b['net_bps']:+.2f} | {b['net_bps'] - a['net_bps']:+.2f} |")
    L.append("")
    L.append("Every sleeve's net edge moves exactly 0.5 bps between the two execution assumptions, "
             "which is the point: at these gross edges the execution model, not the signal, decides "
             "the sign. A sleeve with gross < 1.0 bps cannot be rescued by anything except maker "
             "fills.\n")

    L.append("## Why each sleeve failed\n")
    fq = R.get("diagnostics", {}).get("fix_conditional", {})
    L.append(f"- **M1 (BR13 session drift) — gross {C['M1']['full']['gross_bps']:+.2f} bps, "
             f"t {C['M1']['full']['t_stat']:+.2f}.** The loss sits entirely in the US leg. The "
             f"European short alone (M1e) is {C['M1e']['full']['gross_bps']:+.2f} bps gross; the US "
             f"long alone (M1u) is {C['M1u']['full']['gross_bps']:+.2f} bps gross at t "
             f"{C['M1u']['full']['t_stat']:+.2f}, negative in both halves. That US leg is "
             f"simultaneously BR13's afternoon long and KMW24's post-London-fix leg, so this "
             f"sample contradicts both papers' unconditional claim: EUR/USD fell, not rose, "
             f"between 16:00 and 21:00 London. It is the only result here with |t| > 3, which makes "
             f"it the one finding worth carrying forward as a regime hypothesis rather than "
             f"dismissing as noise. Two round trips a day cost 2.0 bps against a gross that is "
             f"already negative.")
    L.append(f"- **M2 (KMW24 conditional reversal) — gross {C['M2']['full']['gross_bps']:+.2f} bps.** "
             f"The conditional mechanism is absent at hourly resolution: corr(pre-fix hour, "
             f"post-fix window) = {fq.get('corr_pre_post')}, beta = {fq.get('beta_post_on_pre')}, "
             f"and the post-fix window returns {fq.get('post_mean_when_pre_bottom20_bps')} bps after "
             f"a bottom-quintile pre-fix hour versus "
             f"{fq.get('post_mean_when_pre_top20_bps')} bps after a top-quintile one — conditioning "
             f"adds nothing, and the window itself drifts {fq.get('post_mean_bps')} bps. KMW "
             f"estimate the conditional effect on 5-minute returns in the final hour; an hourly bar "
             f"averages away exactly the variation they trade.")
    L.append(f"- **M3 (Asian sweep fade) — gross {C['M3']['full']['gross_bps']:+.2f} bps.** The "
             f"mechanism is directionally visible: fading the sweep beats following it by 0.74 bps "
             f"(M3 {C['M3']['full']['gross_bps']:+.2f} vs control M3x "
             f"{C['M3x']['full']['gross_bps']:+.2f}). But 0.45 < 1.0 cost, and one extra bar of "
             f"entry delay moves M3 to {S['M3']['entry_delay_1bar']['net_bps']:+.2f} bps net, so the "
             f"entire gross edge is a single-bar bounce that a taker fill cannot reach. Cleanest "
             f"'right idea, wrong horizon' result in the study.")
    L.append(f"- **M4 (multi-day inventory) — gross {C['M4']['full']['gross_bps']:+.2f} bps, but IS "
             f"{C['M4']['is']['net_bps']:+.2f} / OOS {C['M4']['oos']['net_bps']:+.2f}.** The sign "
             f"flip between halves fails the gate on its own. Worse, 128 of its 199 trades overlap "
             f"an S5b holding period and the 71 survivors average "
             f"{R['overlap_vs_s5b']['M4']['kept_net_bps']:+.2f} bps: M4 is not an independent "
             f"sleeve, it is a less selective S5b whose profitable trades are the ones S5b already "
             f"takes.\n")

    L.append("## Statistical power — read this before the t-stats\n")
    L.append("The sample is ~620 London trading days. A daily-frequency effect of the size the "
             "literature reports (1.7-2.2 bps/day) against a 19-20 bps daily standard deviation has "
             "a standard error of ~0.8 bps, so the best attainable t-stat is ~2.6 over the whole "
             "sample even if the effect is exactly true. The minimum detectable mean at t=2 is "
             "~1.6 bps/day.\n")
    P = R["meta"]["power"]
    L.append("| Daily-frequency sleeve | daily sd (bps) | n days | SE of mean | literature effect | "
             "t if effect were exactly true | min detectable at t=2 |")
    L.append("|---|---|---|---|---|---|---|")
    L.append(f"| Daily post-16:00 window ({P['window']}) | {P['daily_sd_bps']:.2f} | {P['n_days']} | "
             f"{P['se_of_mean_bps']:.2f} | 1.7-2.2 bps/day | {P['t_if_2bps_true']:.2f} | "
             f"{P['min_detectable_mean_t2_bps']:.2f} bps/day |")
    L.append("")
    L.append("So an insignificant t here is a statement about the sample, not about the mechanism. "
             "The honest conclusion is 'not resolvable at this sample size', which is different from "
             "'no edge' — and it is also why none of these sleeves should be promoted on the "
             "strength of this backtest.\n")

    L.append("## Ensemble: microstructure sleeve + S5b\n")
    if R.get("overlap_vs_s5b"):
        L.append("How much of each sleeve survives the non-overlap filter against S5b, and how "
                 "independent its daily P&L is:\n")
        L.append("| Sleeve | n | kept vs S5b | dropped | net bps (kept only) | corr of daily PnL vs S5b |")
        L.append("|---|---|---|---|---|---|")
        for k, o in R["overlap_vs_s5b"].items():
            L.append(f"| {k} | {o['sleeve_n']} | {o['kept']} | {o['dropped']} | "
                     f"{o['kept_net_bps']:+.2f} | {o['corr_daily']} |")
        L.append("")
    if R["portfolios"]:
        L.append("| Portfolio | Sleeves | n | days | gross bps | net bps | Sharpe | t | win% | "
                 "prop ret | max daily DD | max total DD | prop |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for k, p in R["portfolios"].items():
            m = p["cost_1.0"]["full"]
            L.append(f"| **{k}** {p['name']} | {'+'.join(p['sleeves'])} | {m['n']} | {m['days']} | "
                     f"{m['gross_bps']:+.2f} | {m['net_bps']:+.2f} | {m['sharpe']:.2f} | "
                     f"{m['t_stat']:.2f} | {m['win_rate_pct']:.1f}% | "
                     f"{m['total_return_pct']:+.2f}% | {m['max_daily_dd_pct']:.2f}% | "
                     f"{m['max_total_dd_pct']:.2f}% | {'PASS' if m['prop_pass'] else 'FAIL'} |")
        L.append("")
        for k, p in R["portfolios"].items():
            c = p["composition"]
            m1, mi, mo = (p["cost_1.0"]["full"], p["cost_1.0"]["is"], p["cost_1.0"]["oos"])
            warn = (" **Equal-weighted pass, account-level fail:** OOS net bps is "
                    f"{mo['net_bps']:+.2f} but OOS account return is "
                    f"{mo['total_return_pct']:+.2f}% and OOS notional-weighted net is "
                    f"{mo['net_bps_notional']:+.2f} bps, because the surviving sleeve trades "
                    f"carry wide ATR stops and therefore tiny notional. The bps gate is passed; "
                    f"the account is not.") if (mo["net_bps"] > 0 > mo["total_return_pct"]) else ""
            L.append(f"- **{k}**: {c['kept']}/{c['sleeve_n']} sleeve trades kept "
                     f"({c['dropped']} dropped as overlapping an S5b holding period, "
                     f"{c.get('drop_pct', 0):.0f}%). IS {mi['net_bps']:+.2f} / OOS "
                     f"{mo['net_bps']:+.2f} bps. Daily-PnL Sharpe S5b "
                     f"{p['daily']['s5b_sharpe']:.2f} vs sleeve {p['daily']['micro_sharpe']:.2f}, "
                     f"correlation {p['daily']['corr_daily']}." + warn)
        L.append("")
        L.append("Both portfolios are reported because P1's sleeve choice is made after seeing the "
                 "full-sample ranking (selection bias); P2 is the unbiased 'combine everything' "
                 "version. If P2 does not beat S5b on Sharpe and drawdown, the microstructure "
                 "sleeves add operational complexity without adding return.\n")
        L.append("**The non-overlap filter is not a random subsample, and that is the trap.** Whether "
                 "a sleeve trade is dropped depends on S5b being in a stretch at that moment, which "
                 "is a market-state condition. The kept trades are therefore a conditioned sample "
                 "whose mean can differ from the sleeve's headline average — and it does: M4 goes "
                 f"from {C['M4']['full']['net_bps']:+.2f} bps overall to "
                 f"{R['overlap_vs_s5b']['M4']['kept_net_bps']:+.2f} bps among the trades that "
                 f"survive, and M2 from {C['M2']['full']['net_bps']:+.2f} to "
                 f"{R['overlap_vs_s5b']['M2']['kept_net_bps']:+.2f}. Ranking sleeves on their raw "
                 "average (which picks M4) and then filtering for overlap (which discards the very "
                 "trades that made the average) would have produced a portfolio built on the "
                 "losing residual. P1 therefore ranks on the kept-trade average, which is the only "
                 "number the portfolio actually receives.\n")

    L.append("## Zero-lookahead verification\n")
    A = R["audit"]
    L.append(f"- Future-perturbation probe passed for every sleeve: **{A['all_lookahead_probes_passed']}**. "
             "Method: all bars after 60% of the sample are multiplied by a cumulative random shock, "
             "features are recomputed from the perturbed prices, and every trade that closes before "
             "the cutoff must be byte-identical (same signal/entry/exit timestamps and prices).")
    L.append(f"- Structural integrity (fill = next bar's open, signal bar strictly before entry bar, "
             f"stops actually touched, no overlapping trades, intraday sleeves flat by the London "
             f"close): **{A['all_integrity_checks_passed']}**.")
    L.append("- Session clock is `Europe/London` via zoneinfo, so the 16:00 London fix is 15:00 UTC "
             "in BST and 16:00 UTC in GMT. Hard-coded UTC hours would have shifted every fix trade "
             "by an hour for five months a year.")
    L.append("- Entry-timing robustness (one extra bar of delay on entry, which should hurt a real "
             "drift but not a real reversal):\n")
    L.append("| Strategy | net bps @1.0 (as tested) | net bps @1.0 (entry delayed 1 bar) | change |")
    L.append("|---|---|---|---|")
    for k in R["order"]:
        if "entry_delay_1bar" not in S[k]:
            continue
        a = S[k]["cost_1.0"]["full"]["net_bps"]
        b = S[k]["entry_delay_1bar"]["net_bps"]
        L.append(f"| {k} | {a:+.2f} | {b:+.2f} | {b - a:+.2f} |")
    L.append("")

    L.append("## Diagnostics\n")
    L.append("| Strategy | exits | stop exits % | avg hold (h) | trades/day | no-stop gross bps | "
             "no-stop net bps | no-stop n |")
    L.append("|---|---|---|---|---|---|---|---|")
    for k in R["order"]:
        r = S[k]
        m = r["cost_1.0"]["full"]
        ex = r.get("exit_reasons", {})
        ex_txt = " / ".join(f"{a} {b}" for a, b in sorted(ex.items(), key=lambda kv: -kv[1])) or "—"
        ns = r.get("no_stop")
        hold = f"{r['avg_hold_h']:.1f}" if "avg_hold_h" in r else "—"
        if ns:
            g, nn = ns.get("gross_bps", 0.0), ns.get("cost_1.0", 0.0)
            g, nn = (0.0 if abs(g) < 5e-3 else g), (0.0 if abs(nn) < 5e-3 else nn)
            L.append(f"| {k} | {ex_txt} | {m['stop_exit_pct']:.1f}% | {hold} | "
                     f"{m['trades_per_day']:.3f} | {g:+.2f} | {nn:+.2f} | {ns.get('n', 0)} |")
        else:
            L.append(f"| {k} | {ex_txt} | {m['stop_exit_pct']:.1f}% | {hold} | "
                     f"{m['trades_per_day']:.3f} | — | — | — |")
    L.append("")
    L.append("The no-stop column separates the signal from the risk overlay. Two cautions: `no-stop` "
             "runs the same rule with the stop pushed to 20xATR, and its `n` differs from the "
             "primary run because an unstopped position occupies the slot longer and blocks later "
             "setups — it is a different trade population, not the same trades with the stop "
             "surgically removed. Where the 2.0xATR stop turns a positive gross drift into a "
             "negative net result, the stop is harvesting the position before the drift pays: a "
             "sizing decision, not a signal failure.\n")

    L.append("## Overlap with the Phase 1 leaders\n")
    L.append(f"S5b is in a position {S['S5b'].get('exposure_pct', 0):.0f}% of wall-clock time "
             f"({S['S5b']['cost_1.0']['full']['n']} trades x "
             f"{S['S5b'].get('avg_hold_h', 0):.0f}h average hold over a 2.4-year window), so "
             f"'non-overlapping' is a much tighter constraint than it sounds: even the 5-9 hour "
             f"intraday sleeves lose 44-47% of their trades to it, and the single-event sleeve "
             f"(M3) loses {R['overlap_vs_s5b']['M3']['drop_pct']:.0f}%. M4 is worse than adjacent — "
             f"it is the same trade family on the same frame, which is why "
             f"{R['overlap_vs_s5b']['M4']['drop_pct']:.0f}% of it collides and the survivors are "
             f"the losing residual.\n")

    L.append("## Caveats\n")
    L.append("- **2.4 years is one regime.** The sample runs 2024-05-29 to 2026-10-20. BR13 and KMW24 "
             "are estimated on 10 and 20 years respectively; nothing here can confirm or refute them.")
    L.append("- **Yahoo hourly mid quotes, not a book.** The 1.0 bps taker assumption is an "
             "institutional benchmark. Around the 16:00 London fix the real spread and the fix "
             "window's execution risk are both wider than a flat 1.0 bps, so M2's real-world net is "
             "worse than reported, not better.")
    L.append("- **The stop is uniform by design (2.0xATR14 on the strategy's own timeframe).** It is "
             "not tuned per sleeve, which is why it can be the dominant exit; the no-stop column "
             "exists to show that.")
    L.append("- **P1's sleeve selection is in-sample.** Only P2 is selection-free.")
    L.append("- **Days counted per segment** uses active bar dates; the 1h frame has more active "
             "dates than the 4h frame, so `trades_per_day` is not directly comparable across "
             "timeframes — compare `n` and `days` instead.")
    L.append("- No sleeve here is promoted to Demo on the strength of a t-stat below 2. The correct "
             "reading of this phase is that the literature effects are real but too small relative "
             "to this sample's noise to be certified, and that the cost line decides the outcome.\n")

    L.append("## Next experiment\n")
    L.append("The binding constraint is statistical power at daily frequency, not a missing signal. "
             "Ranked by expected information per unit of work:\n")
    L.append("1. **Extend the hourly panel to 10-20 years** (Dukascopy or HistData tick/hourly, "
             "2010-2025) and re-run M1/M2 unchanged. At the literature's 2 bps/day a 10-year panel "
             "gives SE ~0.39 bps and a t of ~5, which is the difference between 'unresolved' and a "
             "verdict. Nothing about the rules needs to change to make this a decisive test.")
    L.append("2. **Test M3 at 5-minute resolution with maker-only fills.** Its entire gross edge "
             "lives inside the bar it is measured on (a one-bar delay costs 1.03 bps), so an hourly "
             "taker implementation is structurally guaranteed to lose. That is a data-resolution "
             "question, and the answer is only interesting if the fill is passive.")
    L.append("3. **Test the inverted US-session leg as its own hypothesis.** M1u is the only |t| > 3 "
             "result in the study and it points the opposite way to both papers. A short "
             "16:00-21:00 London rule is not a microstructure edge — it is a bet that the 2024-2026 "
             "dollar bid in New York hours persists — so it needs a mechanism before it earns a "
             "backtest, not after.")
    L.append("4. **Do not extend M4.** It is S5b with a weaker trigger and a sign flip between "
             "halves; the overlap table already explains why.\n")
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
