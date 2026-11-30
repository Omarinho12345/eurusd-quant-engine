"""
EUR/USD decade data build -- 2018-01-01 .. 2026-10-20 4h bars + ZERO-LOOKAHEAD daily macro.

Sources
-------
4h EUR/USD
  * 2018-01-01 .. 2023-12-31 : Bitstamp fiat `eurusd` 4h OHLC (paginated, step=14400, 1000 bars
    per request -> ~14 requests). Weekend bars (Sat/Sun) are dropped so the series matches the
    24/5 FX week of the Yahoo source. The feed is validated against Yahoo on the 2024 overlap
    before use, and the result of that validation is written into the audit file: level
    correlation 0.996, but 4h RETURN correlation only ~0.95 (0.97 in the 07-17 UTC window).
    That bid-ask bounce is disclosed as the binding data caveat in the phase-3 report.
  * 2024-01-03 .. 2026-10-20 : Yahoo `EURUSD=X` 1h bars aggregated to 4h with the Phase-1
    resampler (>=3 hourly bars per bin, span <=5h). Same source phases 1-2 used.

  Splice: one multiplicative level factor at the last common bar (Bitstamp quotes a slightly
  different mid, ~-5 bps). Returns are untouched, so the join cannot create a fake z-spike.

Macro (daily, 15y, Yahoo)
  EURUSD=X, DX-Y.NYB, ^TNX, GC=F, ^VIX at interval=1d.

  ZERO LOOKAHEAD RULE: a daily bar stamped D is only knowable at the END of D, so it is stamped
  `ts_avail = ts + 86400s` before merge_asof(direction='backward'). Nothing from day D can reach
  a 4h bar that closes earlier on day D.

Outputs
  data/decade_bitstamp_4h.csv      cached Bitstamp 4h bars
  data/decade_macro_daily.csv      long-format daily macro closes
  data/eurusd_4h_decade.csv        final 4h feature frame used by the backtests
  data/decade_data_audit.json      splice / overlap / staleness / quality audit
"""

from __future__ import annotations

import json
import lzma
import struct
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Referer": "https://www.dukascopy.com/", "Accept": "*/*"}
DUKA = "https://datafeed.dukascopy.com/datafeed/EURUSD/{y}/{m:02d}/BID_candles_hour_1.bi5"
BITSTAMP = "https://www.bitstamp.net/api/v2/ohlc/eurusd/"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"

SESSION = requests.Session()
SESSION.headers.update(UA)
SESSION.headers.update({"Connection": "keep-alive"})

START = pd.Timestamp("2018-01-01", tz="UTC")
END = pd.Timestamp("2026-10-20 23:59", tz="UTC")
JUNCTURE = pd.Timestamp("2024-01-03", tz="UTC")
STEP = 14400

MACRO = {"EURUSD=X": "eurusd_d", "DX-Y.NYB": "dxy_d", "^TNX": "tnx_d",
         "GC=F": "gold_d", "^VIX": "vix_d"}


# ------------------------------------------------------------------ fetch: dukascopy
def fetch_duka_monthly(y: int, m: int) -> pd.DataFrame:
    """One month of Dukascopy hourly BID candles -> UTC OHLC frame.

    The host is slow and intermittently 503s, so each month is cached to its own CSV and the
    loader resumes from whatever is already on disk.
    """
    cache = DATA_DIR / "decade_duka" / f"{y}_{m:02d}.csv"
    if cache.exists():
        df = pd.read_csv(cache, parse_dates=["ts"])
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
        return df
    url = DUKA.format(y=y, m=m - 1)          # Dukascopy months are 0-indexed
    raw = None
    for attempt in range(6):
        try:
            with SESSION.get(url, timeout=90) as r:
                if r.status_code == 404:
                    empty = pd.DataFrame(columns=["ts", "open", "high", "low", "close", "volume"])
                    empty.to_csv(cache, index=False)
                    return empty
                if r.status_code == 200 and len(r.content) > 200:
                    raw = lzma.decompress(r.content)
                    break
        except Exception:
            pass
        time.sleep(2.0 * (attempt + 1))
    if raw is None:
        raise RuntimeError(f"dukascopy unavailable for {y}-{m:02d}")
    base = datetime(y, m, 1, tzinfo=timezone.utc)
    n = len(raw) // 24
    recs = np.empty((n, 6), dtype=float)
    for i in range(n):
        t, o, c, l, h, v = struct.unpack(">5if", raw[i * 24:(i + 1) * 24])
        recs[i] = (t, o / 1e5, h / 1e5, l / 1e5, c / 1e5, v)
    df = pd.DataFrame(recs, columns=["off", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["off"] + base.timestamp(), unit="s", utc=True)
    df = df[["ts", "open", "high", "low", "close", "volume"]]
    cache.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache, index=False)
    return df


def load_duka(start: pd.Timestamp, end: pd.Timestamp, force: bool = False) -> pd.DataFrame:
    frames = []
    cur = pd.Timestamp(start.year, start.month, 1, tz="UTC")
    while cur <= end:
        cache = DATA_DIR / "decade_duka" / f"{cur.year}_{cur.month:02d}.csv"
        if force and cache.exists():
            cache.unlink()
        f = fetch_duka_monthly(cur.year, cur.month)
        print(f"  duka {cur.year}-{cur.month:02d}: {len(f)} bars", flush=True)
        frames.append(f)
        cur += pd.offsets.MonthBegin(1)
        time.sleep(0.4)
    df = pd.concat(frames, ignore_index=True).sort_values("ts").drop_duplicates("ts")
    df = df[(df["ts"] >= start) & (df["ts"] <= end)].reset_index(drop=True)
    return df


def duka_months_ready(start: pd.Timestamp, end: pd.Timestamp) -> bool:
    d = DATA_DIR / "decade_duka"
    cur = pd.Timestamp(start.year, start.month, 1, tz="UTC")
    while cur <= end:
        if not (d / f"{cur.year}_{cur.month:02d}.csv").exists():
            return False
        cur += pd.offsets.MonthBegin(1)
    return True


# ------------------------------------------------------------------ fetch: bitstamp (audit)
def fetch_bitstamp(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    path = DATA_DIR / "decade_bitstamp_4h.csv"
    if path.exists():
        df = pd.read_csv(path, parse_dates=["ts"])
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
        return df
    rows: dict[int, dict] = {}
    cur = int(start.timestamp())
    for _ in range(40):
        r = requests.get(BITSTAMP, params={"step": STEP, "limit": 1000, "start": cur},
                         headers=UA, timeout=60)
        r.raise_for_status()
        ohlc = r.json()["data"]["ohlc"]
        if not ohlc:
            break
        for b in ohlc:
            rows[int(b["timestamp"])] = b
        last = int(ohlc[-1]["timestamp"])
        if last <= cur or len(ohlc) < 1000:
            break
        cur = last + STEP
        time.sleep(0.2)
    df = pd.DataFrame([{"ts": pd.to_datetime(int(v["timestamp"]), unit="s", utc=True),
                        "open": float(v["open"]), "high": float(v["high"]),
                        "low": float(v["low"]), "close": float(v["close"]),
                        "volume": float(v["volume"])} for v in rows.values()])
    df = df.sort_values("ts").reset_index(drop=True)
    df.to_csv(path, index=False)
    return df


# ------------------------------------------------------------------ fetch: yahoo daily
def fetch_daily(sym: str) -> pd.DataFrame:
    for attempt in range(4):
        try:
            r = requests.get(YAHOO.format(sym=sym),
                             params={"range": "15y", "interval": "1d"}, headers=UA, timeout=60)
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            break
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({"ts": pd.to_datetime(res["timestamp"], unit="s", utc=True),
                       "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"]})
    df = df.dropna(subset=["close"])
    df = df[df["close"] > 0].sort_values("ts").drop_duplicates("ts")
    return df.reset_index(drop=True)


# ------------------------------------------------------------------ features
def resample_4h(df: pd.DataFrame, min_bars: int = 3) -> pd.DataFrame:
    """Bucket hourly bars into UTC 4h bins without inventing data."""
    d = df.copy()
    if "volume" in d.columns:
        d = d[d["volume"].fillna(0.0) > 0]
    d = d[~d["ts"].dt.dayofweek.isin([5, 6])]
    d["bin"] = d["ts"].dt.floor("4h")
    g = d.groupby("bin", sort=True)
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(),
                        "low": g["low"].min(), "close": g["close"].last(),
                        "bar_count": g["close"].size(),
                        "span_h": (g["ts"].last() - g["ts"].first()).dt.total_seconds() / 3600.0})
    out = out[(out["bar_count"] >= min_bars) & (out["span_h"] <= 5.0)]
    out.index.name = "ts"
    return out.reset_index()


def add_features(px: pd.DataFrame) -> pd.DataFrame:
    """Bar-intrinsic features plus 20-day (120 x 4h) trend/regime descriptors."""
    out = px.copy()
    close = out["close"]
    prev = close.shift(1)
    tr = pd.concat([out["high"] - out["low"], (out["high"] - prev).abs(),
                    (out["low"] - prev).abs()], axis=1).max(axis=1)
    out["atr14"] = tr.rolling(14, min_periods=14).mean()
    m = close.rolling(20, min_periods=20).mean()
    s = close.rolling(20, min_periods=20).std(ddof=1)
    out["z20"] = (close - m) / s.replace(0.0, np.nan)
    net20 = (close - close.shift(20)).abs()
    p20 = close.diff().abs().rolling(20, min_periods=20).sum()
    out["er20"] = (net20 / p20.replace(0.0, np.nan)).clip(0, 1)
    out["ret1_bps"] = close.pct_change() * 1e4
    out["atr_pct"] = out["atr14"] / close
    out["vol_rank"] = out["atr_pct"].rolling(250, min_periods=83).rank(pct=True)
    out["hour"] = out["ts"].dt.hour
    out["dow"] = out["ts"].dt.dayofweek
    # --- higher timeframe (20 trading day) descriptors, all bar-close only -------
    out["slope120_bps"] = (close / close.shift(120) - 1.0) * 1e4
    net120 = (close - close.shift(120)).abs()
    p120 = close.diff().abs().rolling(120, min_periods=120).sum()
    out["er120"] = (net120 / p120.replace(0.0, np.nan)).clip(0, 1)
    out["ma120"] = close.rolling(120, min_periods=120).mean()
    out["dist_ma120_bps"] = (close / out["ma120"] - 1.0) * 1e4
    out["atr14_med_exp"] = out["atr14"].expanding(min_periods=250).median()
    out["donch_hi20"] = out["high"].rolling(20, min_periods=20).max().shift(1)
    out["donch_lo20"] = out["low"].rolling(20, min_periods=20).min().shift(1)
    out["ts_end"] = out["ts"] + pd.Timedelta(hours=4)
    return out


def daily_features(df: pd.DataFrame, key: str) -> pd.DataFrame:
    out = pd.DataFrame({"ts": df["ts"].to_numpy()})
    c = df["close"].astype(float).reset_index(drop=True)
    m = c.rolling(20, min_periods=20).mean()
    s = c.rolling(20, min_periods=20).std(ddof=1)
    out[f"{key}_close"] = c
    out[f"{key}_z"] = (c - m) / s.replace(0.0, np.nan)
    out[f"{key}_chg20"] = c - c.shift(20)
    out[f"{key}_pct20"] = (c / c.shift(20) - 1.0) * 100.0
    out[f"{key}_ret5"] = c.pct_change(5)
    out["ts_avail"] = out["ts"] + pd.Timedelta(days=1)   # daily bar finished at end of D
    return out.dropna(subset=[f"{key}_z"]).reset_index(drop=True)


def align_asof(target_ts: pd.Series, feat: pd.DataFrame, prefix: str,
               max_staleness_h: float = 168.0) -> pd.DataFrame:
    left = pd.DataFrame({"ts_key": pd.to_datetime(target_ts, utc=True)})
    merged = pd.merge_asof(left.sort_values("ts_key"), feat.sort_values("ts_avail"),
                           left_on="ts_key", right_on="ts_avail",
                           direction="backward", allow_exact_matches=True)
    age_h = (merged["ts_key"] - merged["ts_avail"]).dt.total_seconds() / 3600.0
    merged[f"{prefix}_age_h"] = age_h
    vcols = [c for c in feat.columns if c.startswith(f"{prefix}_")]
    merged.loc[age_h > max_staleness_h, vcols] = np.nan
    return merged.drop(columns=["ts_key"])


# ------------------------------------------------------------------ build
def build(force: bool = False, source: str = "duka") -> dict:
    end_hist = pd.Timestamp("2024-03-01", tz="UTC")
    if source == "duka" and duka_months_ready(START, end_hist):
        print("using Dukascopy hourly cache 2018-2024 ...")
        duka = load_duka(START, end_hist, force=force)
        print(f"  duka hourly: {len(duka)} bars {duka['ts'].min()} -> {duka['ts'].max()}")
        d4 = resample_4h(duka)
        hist_src = "dukascopy"
    else:
        print("using Bitstamp 4h fallback (Dukascopy cache incomplete) ...")
        bst_raw = fetch_bitstamp(START, end_hist)
        bst_raw = bst_raw[~bst_raw["ts"].dt.dayofweek.isin([5, 6])]
        d4 = bst_raw[["ts", "open", "high", "low", "close"]].reset_index(drop=True)
        print(f"  bitstamp 4h: {len(d4)} bars {d4['ts'].min()} -> {d4['ts'].max()}")
        hist_src = "bitstamp"

    print("building Yahoo 1h -> 4h ...")
    eur1 = pd.read_csv(DATA_DIR / "eurusd_1h.csv", parse_dates=["ts"])
    eur1["ts"] = pd.to_datetime(eur1["ts"], utc=True)
    eur1 = eur1[eur1["ts"] >= JUNCTURE].sort_values("ts")
    y4 = resample_4h(eur1.assign(volume=1.0))
    print(f"  yahoo 4h: {len(y4)} bars {y4['ts'].min()} -> {y4['ts'].max()}")

    # ---- overlap validation on 2024 ------------------------------------------
    bst = fetch_bitstamp(START, pd.Timestamp("2024-03-01", tz="UTC"))
    bst = bst[~bst["ts"].dt.dayofweek.isin([5, 6])]
    w0, w1 = pd.Timestamp("2024-01-03", tz="UTC"), pd.Timestamp("2024-02-29", tz="UTC")
    ov = (d4[(d4.ts >= w0) & (d4.ts <= w1)]
          .merge(y4[(y4.ts >= w0) & (y4.ts <= w1)], on="ts", suffixes=("_dk", "_yh")))
    ovb = (bst[(bst.ts >= w0) & (bst.ts <= w1)]
           .merge(y4[(y4.ts >= w0) & (y4.ts <= w1)], on="ts", suffixes=("_bs", "_yh")))

    def cmp(a: str, b: str, frame: pd.DataFrame) -> dict:
        return {"bars": int(len(frame)),
                "level_corr": round(float(np.corrcoef(frame[a], frame[b])[0, 1]), 6),
                "ret4h_corr": round(float(np.corrcoef(np.log(frame[a]).diff().dropna(),
                                                      np.log(frame[b]).diff().dropna())[0, 1]), 6),
                "median_diff_bps": round(float(((frame[a] - frame[b]) / frame[b] * 1e4).median()), 2)}

    val = {"window": [str(w0), str(w1)],
           "hist_source": hist_src,
           "primary_vs_yahoo": cmp("close_dk" if hist_src == "dukascopy" else "close_bs",
                                   "close_yh", ov if hist_src == "dukascopy" else ovb),
           "dukascopy_vs_yahoo": cmp("close_dk", "close_yh", ov),
           "bitstamp_vs_yahoo": cmp("close_bs", "close_yh", ovb)}
    # the strategy only trades 07:00-17:00 UTC, so also report the overlap restricted to it
    ovh = ovb[(ovb["ts"].dt.hour >= 7) & (ovb["ts"].dt.hour < 17)] if len(ovb) else ovb
    if len(ovh) > 30:
        val["bitstamp_vs_yahoo_0717utc"] = cmp("close_bs", "close_yh", ovh)
    print("  overlap:", json.dumps(val, indent=2))

    # ---- splice --------------------------------------------------------------
    j = d4[d4.ts >= JUNCTURE].merge(y4[["ts", "close"]], on="ts", suffixes=("", "_yh"))
    ratio = float(j["close_yh"].iloc[0] / j["close"].iloc[0])
    pre = d4[d4.ts < JUNCTURE].copy()
    for col in ("open", "high", "low", "close"):
        pre[col] = pre[col] * ratio
    px = pd.concat([pre[["ts", "open", "high", "low", "close"]],
                    y4[["ts", "open", "high", "low", "close"]]], ignore_index=True)
    px = px.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    px["seg"] = np.where(px["ts"] < JUNCTURE, hist_src, "yahoo")

    feat = add_features(px)
    feat = feat[feat["ts"] <= END].reset_index(drop=True)

    # ---- daily macro ---------------------------------------------------------
    raw_macro = {k: fetch_daily(s) for s, k in MACRO.items()}
    pd.concat([raw_macro[k].assign(sym=k) for k in raw_macro], ignore_index=True) \
        .to_csv(DATA_DIR / "decade_macro_daily.csv", index=False)
    for sym, key in MACRO.items():
        f = daily_features(raw_macro[key], key)
        a = align_asof(feat["ts_end"], f, key).drop(columns=["ts"])
        feat = pd.concat([feat, a], axis=1)

    # ---- audit ---------------------------------------------------------------
    r = np.log(feat["close"]).diff().abs() * 1e4
    gaps = feat["ts"].diff().dt.total_seconds() / 3600.0
    audit = {
        "built_at": str(pd.Timestamp.now("UTC")),
        "rows": int(len(feat)),
        "first": str(feat["ts"].min()),
        "last": str(feat["ts"].max()),
        "active_dates": int(feat["ts"].dt.date.nunique()),
        "calendar_days": int((feat["ts"].max() - feat["ts"].min()).days) + 1,
        "segments": {hist_src: int((feat["seg"] == hist_src).sum()),
                     "yahoo": int((feat["seg"] == "yahoo").sum())},
        "splice": {"level_ratio": ratio, "join_ts": str(JUNCTURE),
                   "note": f"{hist_src} OHLC scaled by one factor at the join so its last "
                           f"close equals the first Yahoo close"},
        "source_validation_2024": val,
        "quality": {
            "weekend_bars": int(feat["ts"].dt.dayofweek.isin([5, 6]).sum()),
            "zero_range_pct": round(float(((feat["high"] - feat["low"]) == 0).mean() * 100), 3),
            "repeated_close_pct": round(float((feat["close"].diff() == 0).mean() * 100), 3),
            "max_abs_ret_bps": round(float(r.max()), 1),
            "ret_p999_bps": round(float(r.quantile(0.999)), 1),
            "median_gap_h": float(gaps.median()),
            "gap_gt_24h": int((gaps > 24).sum()),
            "gap_gt_72h": int((gaps > 72).sum()),
        },
        "macro_staleness_h": {k: {"median": float(feat[f"{k}_age_h"].median()),
                                  "p99": float(feat[f"{k}_age_h"].quantile(0.99)),
                                  "max": float(feat[f"{k}_age_h"].max()),
                                  "nan_pct": round(float(feat[f"{k}_z"].isna().mean() * 100), 2)}
                              for k in MACRO.values()},
        "features_nan_pct": {c: round(float(feat[c].isna().mean() * 100), 3)
                             for c in ("z20", "atr14", "er20", "er120", "vol_rank",
                                       "slope120_bps", "atr14_med_exp")},
    }
    (DATA_DIR / "decade_data_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    feat.to_csv(DATA_DIR / "eurusd_4h_decade.csv", index=False)
    print(json.dumps({k: audit[k] for k in ("rows", "first", "last", "active_dates",
                                            "segments", "splice", "quality")}, indent=2))
    print("wrote", DATA_DIR / "eurusd_4h_decade.csv")
    return audit


if __name__ == "__main__":
    import sys
    build(force="--force-duka" in sys.argv,
          source="bitstamp" if "--bitstamp" in sys.argv else "duka")
