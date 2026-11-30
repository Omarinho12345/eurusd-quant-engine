"""
EUR/USD Quant & Prop-Firm Backtest Engine -- Phase 1 data pipeline.

Pulls 730d of 1h bars from the Yahoo Finance chart API for:
    EURUSD=X  (EUR/USD spot)
    DX-Y.NYB  (US Dollar Index)
    GC=F      (Gold futures)
    ^VIX      (CBOE Volatility Index)
    ^TNX      (US 10Y Treasury yield index)

Design rules (from systematic-trading-research):
  * Pull ONE resolution (1h) and aggregate upward. Never mix sources across timeframes.
  * Yahoo timestamps are in SECONDS -> divide/convert before any time arithmetic.
  * Zero lookahead: a macro bar stamped 15:00 is not knowable until 16:00, so every
    cross-asset feature is given an explicit availability timestamp (bar_start + bar_duration)
    and attached to EURUSD with merge_asof(direction='backward') on that availability time.
  * Common sample window: all symbols' first timestamps are intersected so every strategy in
    Phase 1 is measured on identical bars (DXY/GC only start 2024-05-29).

Outputs (data/):
    <sym>_1h.csv            raw cached bars per symbol
    eurusd_1h_features.csv  EURUSD 1h bars + own features + aligned macro features
    eurusd_4h_features.csv  EURUSD 4h bars aggregated from 1h + aligned macro features
    manifest.json           fetch metadata + alignment audit
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0"}

SYMBOLS = {
    "EURUSD=X": "eurusd",
    "DX-Y.NYB": "dxy",
    "GC=F": "gold",
    "^VIX": "vix",
    "^TNX": "tnx",
}

# A macro quote older than this is treated as missing rather than carried forward.
# The FX weekend gap (Fri 21:00 UTC -> Sun 22:00 UTC) is ~73h, so 96h only kills real outages.
MAX_STALENESS_H = 96.0

BAR = pd.Timedelta(hours=1)


# ----------------------------------------------------------------------------- fetch
def fetch_yahoo(symbol: str, rng: str = "730d", interval: str = "1h",
                retries: int = 4) -> pd.DataFrame:
    """Download one symbol and return a clean UTC hourly OHLC frame.

    Timestamps come back in seconds and are not always exactly on the hour (Yahoo emits a
    few :30/:54 bars and one partial final bar), so they are rounded to the nearest hour and
    the still-forming final bar is discarded.
    """
    last_err: Exception | None = None
    payload = None
    for attempt in range(retries):
        try:
            r = requests.get(YAHOO_URL.format(symbol=symbol),
                             params={"range": rng, "interval": interval},
                             headers=HEADERS, timeout=60)
            r.raise_for_status()
            payload = r.json()
            break
        except Exception as exc:  # noqa: BLE001 - network flakiness is expected
            last_err = exc
            time.sleep(2 * (attempt + 1))
    if payload is None:
        raise RuntimeError(f"Yahoo fetch failed for {symbol}: {last_err}")

    chart = payload.get("chart", {})
    if chart.get("error"):
        raise RuntimeError(f"Yahoo error for {symbol}: {chart['error']}")
    result = chart["result"][0]
    quote = result["indicators"]["quote"][0]

    raw_ts = pd.to_datetime(result["timestamp"], unit="s", utc=True)
    df = pd.DataFrame({
        "ts": raw_ts.round("h"),
        "open": quote["open"],
        "high": quote["high"],
        "low": quote["low"],
        "close": quote["close"],
    })
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[df["close"] > 0]
    # rounding can collide a stray :30 bar with a real one -> keep the first (on-the-hour) bar
    df = df.sort_values("ts").drop_duplicates("ts", keep="first")

    # discard the still-forming final bar: a bar is only complete once ts + 1h has passed
    now = pd.Timestamp.now('UTC')
    df = df[df["ts"] + BAR <= now].reset_index(drop=True)
    return df


def cache_path(key: str) -> Path:
    return DATA_DIR / f"{key}_1h.csv"


def load_or_fetch(symbol: str, key: str, force: bool = False) -> pd.DataFrame:
    path = cache_path(key)
    if path.exists() and not force:
        df = pd.read_csv(path, parse_dates=["ts"])
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
        return df
    df = fetch_yahoo(symbol)
    df.to_csv(path, index=False)
    return df


# ----------------------------------------------------------------------------- helpers
def resample_ohlc(df: pd.DataFrame, rule: str = "4h", min_bars: int = 3,
                  max_span_h: float = 5.0) -> pd.DataFrame:
    """Aggregate 1h bars into clean 4h bars (or any rule) without inventing data.

    * Bins are anchored on the UTC clock (00:00, 04:00, ...).
    * A bin is kept only if it contains at least `min_bars` real hourly bars, so partial bins
      at the week boundary cannot produce a phantom 4h candle.
    * A bin is dropped if its first->last hourly bar spans more than `max_span_h`, which
      catches 4h bins that straddle the weekend / holiday gap.
    """
    idx = df["ts"].dt.floor(rule)
    grp = df.groupby(idx, sort=True)
    out = pd.DataFrame({
        "open": grp["open"].first(),
        "high": grp["high"].max(),
        "low": grp["low"].min(),
        "close": grp["close"].last(),
        "bar_count": grp["close"].size(),
        "span_h": (grp["ts"].last() - grp["ts"].first()).dt.total_seconds() / 3600.0,
    })
    out.index.name = "ts"
    out = out[(out["bar_count"] >= min_bars) & (out["span_h"] <= max_span_h)]
    out["ts_end"] = out.index + pd.Timedelta(rule)
    return out.reset_index()


def add_own_features(df: pd.DataFrame, atr_window: int = 14, z_window: int = 20,
                     er_window: int = 20, vol_window: int = 250) -> pd.DataFrame:
    """Bar-intrinsic features. All are computed from data available AT that bar's close."""
    out = df.copy()
    close = out["close"]

    prev_close = close.shift(1)
    tr = pd.concat([
        out["high"] - out["low"],
        (out["high"] - prev_close).abs(),
        (out["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    out["atr14"] = tr.rolling(atr_window, min_periods=atr_window).mean()

    mean = close.rolling(z_window, min_periods=z_window).mean()
    std = close.rolling(z_window, min_periods=z_window).std(ddof=1)
    out["z20"] = (close - mean) / std.replace(0.0, np.nan)

    # Efficiency ratio: |net move| / sum(|bar moves|). ~0 = chop, 1 = clean trend.
    net = (close - close.shift(er_window)).abs()
    path = close.diff().abs().rolling(er_window, min_periods=er_window).sum()
    out["er20"] = (net / path.replace(0.0, np.nan)).clip(0, 1)

    out["ret1_bps"] = close.pct_change() * 1e4
    out["atr_pct"] = out["atr14"] / close
    out["vol_rank"] = (out["atr_pct"].rolling(vol_window, min_periods=max(50, vol_window // 3))
                       .rank(pct=True))
    out["hour"] = out["ts"].dt.hour
    out["dow"] = out["ts"].dt.dayofweek
    return out


def macro_features(df: pd.DataFrame, key: str, bar_delta: pd.Timedelta = BAR) -> pd.DataFrame:
    """Z-score / change features for one macro symbol, plus an explicit availability time.

    `bar_delta` MUST match the bar size of `df`: a 4h bar stamped 08:00 is only knowable at
    12:00, not at 09:00. Getting this wrong silently injects bar_delta hours of lookahead.
    """
    out = pd.DataFrame({"ts": df["ts"], "close": df["close"]})
    out[f"{key}_close"] = out["close"]
    m = out["close"].rolling(20, min_periods=20).mean()
    s = out["close"].rolling(20, min_periods=20).std(ddof=1)
    cols = {"z": (out["close"] - m) / s.replace(0.0, np.nan)}
    cols["chg20"] = out["close"] - out["close"].shift(20)
    cols["ret5"] = out["close"].pct_change(5)
    feat = pd.DataFrame({f"{key}_{name}": series for name, series in cols.items()})
    feat.insert(0, "ts_avail", out["ts"] + bar_delta)  # close is knowable only at bar end
    return feat.dropna(subset=[f"{key}_z"])


def align_asof(target_ts: pd.Series, feat: pd.DataFrame, prefix: str) -> pd.DataFrame:
    """Attach macro features to EURUSD timestamps using backward as-of joins only.

    `feat` is keyed on ts_avail (bar_end), `target_ts` is the EURUSD timestamp of interest
    (its own bar end). A feature is used only if it was already knowable at that instant.
    """
    left = pd.DataFrame({"ts_key": pd.to_datetime(target_ts, utc=True)}).sort_values("ts_key")
    right = feat.sort_values("ts_avail")
    merged = pd.merge_asof(left, right, left_on="ts_key", right_on="ts_avail",
                           direction="backward", allow_exact_matches=True)
    age_h = (merged["ts_key"] - merged["ts_avail"]).dt.total_seconds() / 3600.0
    merged[f"{prefix}_age_h"] = age_h
    value_cols = [c for c in feat.columns if c.startswith(f"{prefix}_") and c != "ts_avail"]
    stale = age_h > MAX_STALENESS_H
    merged.loc[stale, value_cols] = np.nan
    return merged.drop(columns=["ts_key"])


# ----------------------------------------------------------------------------- build
def build(force: bool = False) -> dict:
    raw: dict[str, pd.DataFrame] = {}
    meta: dict[str, dict] = {}

    for symbol, key in SYMBOLS.items():
        df = load_or_fetch(symbol, key, force=force)
        raw[key] = df
        meta[key] = {
            "symbol": symbol,
            "bars": int(len(df)),
            "first": str(df["ts"].min()),
            "last": str(df["ts"].max()),
            "dates": int(df["ts"].dt.date.nunique()),
        }
        print(f"  {symbol:<10} {len(df):>6} bars  {df['ts'].min()} -> {df['ts'].max()}")

    # ---- common window -------------------------------------------------------------
    # Every strategy in Phase 1 must be scored on identical bars, so the sample starts at
    # the latest first-timestamp across symbols (currently DXY/GC: 2024-05-29).
    common_start = max(df["ts"].min() for df in raw.values())
    common_end = min(df["ts"].max() for df in raw.values())
    for key in raw:
        raw[key] = raw[key][(raw[key]["ts"] >= common_start) & (raw[key]["ts"] <= common_end)]
    print(f"\n  common window: {common_start} -> {common_end}")

    # ---- 1h EURUSD ----------------------------------------------------------------
    eur1 = add_own_features(raw["eurusd"])
    eur1["ts_end"] = eur1["ts"] + BAR
    # macro features are computed on the SAME timeframe as the base strategy so a "20-bar"
    # z-score means 20 bars of that timeframe, not 20 hours for a 4h strategy.
    macro_1h = {k: macro_features(raw[k], k) for k in ("dxy", "gold", "vix", "tnx")}
    macro_cols_1h = ["dxy_z", "dxy_chg20", "gold_z", "vix_z", "vix_close", "tnx_z", "tnx_chg20"]
    eur1 = eur1.sort_values("ts").reset_index(drop=True)
    aligned = align_asof(eur1["ts"] + BAR, macro_1h["dxy"], "dxy")[["ts_avail", "dxy_z", "dxy_chg20", "dxy_age_h"]]
    for key in ("gold", "vix", "tnx"):
        part = align_asof(eur1["ts"] + BAR, macro_1h[key], key)
        keep = [c for c in part.columns if c.startswith(key)]
        aligned = pd.concat([aligned, part[keep]], axis=1)
    eur1 = pd.concat([eur1, aligned.drop(columns=["ts_avail"])], axis=1)

    # ---- 4h EURUSD ----------------------------------------------------------------
    eur4 = resample_ohlc(raw["eurusd"], "4h", min_bars=3, max_span_h=5.0)
    eur4 = add_own_features(eur4, vol_window=250)
    macro_4h = {k: macro_features(resample_ohlc(raw[k], "4h", min_bars=3, max_span_h=5.0), k,
                                  bar_delta=pd.Timedelta(hours=4))
                for k in ("dxy", "gold", "vix", "tnx")}
    aligned4 = align_asof(eur4["ts_end"], macro_4h["dxy"], "dxy")[["dxy_z", "dxy_chg20", "dxy_age_h"]]
    for key in ("gold", "vix", "tnx"):
        part = align_asof(eur4["ts_end"], macro_4h[key], key)
        aligned4 = pd.concat([aligned4, part[[c for c in part.columns if c.startswith(key)]]], axis=1)
    eur4 = eur4.drop(columns=[c for c in aligned4.columns if c in eur4.columns], errors="ignore")
    eur4 = pd.concat([eur4.reset_index(drop=True), aligned4.reset_index(drop=True)], axis=1)

    eur1.to_csv(DATA_DIR / "eurusd_1h_features.csv", index=False)
    eur4.to_csv(DATA_DIR / "eurusd_4h_features.csv", index=False)

    # ---- audit --------------------------------------------------------------------
    def audit(df: pd.DataFrame, label: str) -> dict:
        return {
            "rows": int(len(df)),
            "first": str(df["ts"].min()),
            "last": str(df["ts"].max()),
            "active_dates": int(df["ts"].dt.date.nunique()),
            "calendar_days": int((df["ts"].max() - df["ts"].min()).days) + 1,
            "nan_dxy_z": int(df["dxy_z"].isna().sum()),
            "median_dxy_age_h": float(df["dxy_age_h"].median()),
            "p99_dxy_age_h": float(df["dxy_age_h"].quantile(0.99)),
            "nan_vix_z": int(df["vix_z"].isna().sum()),
            "nan_tnx_z": int(df["tnx_z"].isna().sum()),
            "nan_gold_z": int(df["gold_z"].isna().sum()),
        }

    manifest = {
        "fetched_at_utc": str(pd.Timestamp.now('UTC')),
        "source": YAHOO_URL.format(symbol="{SYMBOL}") + "?range=730d&interval=1h",
        "timestamp_units": "seconds (converted to UTC, rounded to hour, forming bar dropped)",
        "alignment": "merge_asof(direction='backward') on macro bar_end (bar_start + 1h); "
                     f"staleness cap {MAX_STALENESS_H}h",
        "common_window": {"start": str(common_start), "end": str(common_end)},
        "symbols": meta,
        "eurusd_1h": audit(eur1, "1h"),
        "eurusd_4h": audit(eur4, "4h"),
    }
    (DATA_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    force = "--force" in sys.argv
    print("EUR/USD Phase 1 data pipeline")
    manifest = build(force=force)
    print("\n1h rows:", manifest["eurusd_1h"]["rows"],
          "| 4h rows:", manifest["eurusd_4h"]["rows"])
    print("1h span:", manifest["eurusd_1h"]["first"], "->", manifest["eurusd_1h"]["last"])
    print("4h span:", manifest["eurusd_4h"]["first"], "->", manifest["eurusd_4h"]["last"])
    print("wrote:", DATA_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
