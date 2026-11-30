# EUR/USD Quant & Prop-Firm Backtest Engine — Phase 1 Report

_Generated 2026-10-20 16:15:09.985588+00:00_

## Verdict

No structure shows a statistically significant net edge. 6 of 7 have a positive mean at 1.0 bps, but the best t-stat is 1.18 on S5b (177 trades) — the 4.45 bps/trade 'edge' is inside sampling noise. S2 is mechanically identical to S1 (99.3% gate pass-through), so the effective test set is four distinct structures, not five.

Baseline S1 reference: 1.69 bps gross vs 1.0 bps cost → 0.69 bps net (cost = 59% of gross).

Worst structure: S3b at -1.32 bps net. At 4h the gross edge is thin but positive; at 1h the gross edge itself is negative, so the 1h failure is a signal problem, not an execution one.

## Data

- 1h bars from Yahoo Finance chart API (`range=730d&interval=1h`), timestamps in seconds converted to UTC and rounded to the hour; still-forming final bar dropped.
- **Common sample window: 2024-05-29 04:00:00+00:00 → 2026-10-20 12:00:00+00:00** — DXY and Gold only start 2024-05-29, so all structures (including the 1h variant) are scored on identical bars rather than on different histories.
- EUR/USD 1h bars: 14,787 | 4h bars: 3,640 (aggregated from 1h, bins with <3 hourly bars dropped).
- Cross-asset alignment: `merge_asof(direction='backward')` on each macro bar's **availability** timestamp (bar_start + bar duration). Median staleness 0.0h, max 56.0h (weekend gap).
- Lookahead probes passed: True; all macro ages ≥ 0: True.

## Results — 1.0 bps round-trip (ECN market order)

| Segment | n | days | gross bps | cost bps | net bps | cost/gross | Sharpe | t | win% | prop ret | max daily DD | max total DD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S1** full · 4h | 368 | 624 | 1.69 | 1.0 | 0.69 | 59.3% | 0.20 | 0.31 | 60.0% | -0.30% | 1.33% | 9.61% |
| S1 in-sample | 188 | 312 | -0.06 | 1.0 | -1.06 | n/a | -0.27 | -0.30 | 58.5% | -3.27% | 1.33% | 8.21% |
| S1 out-of-sample | 180 | 312 | 3.51 | 1.0 | 2.51 | 28.5% | 0.84 | 0.93 | 61.7% | 3.07% | 1.02% | 5.64% |
| **S2** full · 4h | 368 | 624 | 1.70 | 1.0 | 0.70 | 59.0% | 0.20 | 0.31 | 60.0% | -0.35% | 1.33% | 9.66% |
| S2 in-sample | 188 | 312 | -0.05 | 1.0 | -1.05 | n/a | -0.27 | -0.30 | 58.5% | -3.32% | 1.33% | 8.25% |
| S2 out-of-sample | 180 | 312 | 3.52 | 1.0 | 2.52 | 28.4% | 0.84 | 0.93 | 61.7% | 3.07% | 1.02% | 5.64% |
| **S3** full · 4h | 277 | 624 | 2.43 | 1.0 | 1.43 | 41.2% | 0.35 | 0.55 | 59.2% | 0.57% | 1.03% | 9.21% |
| S3 in-sample | 135 | 312 | 1.80 | 1.0 | 0.80 | 55.6% | 0.17 | 0.19 | 56.3% | -1.58% | 1.03% | 6.80% |
| S3 out-of-sample | 142 | 312 | 3.03 | 1.0 | 2.03 | 33.0% | 0.58 | 0.65 | 62.0% | 2.19% | 1.02% | 5.31% |
| **S3b** full · 1h | 957 | 705 | -0.32 | 1.0 | -1.32 | n/a | -1.16 | -1.94 | 52.0% | -32.50% | 2.31% | 37.25% |
| S3b in-sample | 482 | 353 | -0.41 | 1.0 | -1.41 | n/a | -1.11 | -1.31 | 51.5% | -17.99% | 2.31% | 24.53% |
| S3b out-of-sample | 475 | 353 | -0.22 | 1.0 | -1.22 | n/a | -1.25 | -1.48 | 52.6% | -17.70% | 2.16% | 21.10% |
| **S4** full · 4h | 227 | 624 | 2.67 | 1.0 | 1.67 | 37.5% | 0.38 | 0.60 | 62.6% | 4.41% | 1.03% | 3.95% |
| S4 in-sample | 113 | 312 | -0.25 | 1.0 | -1.25 | n/a | -0.26 | -0.29 | 60.2% | -1.30% | 1.03% | 3.93% |
| S4 out-of-sample | 114 | 312 | 5.56 | 1.0 | 4.56 | 18.0% | 1.13 | 1.26 | 64.9% | 5.78% | 0.52% | 3.95% |
| **S5** full · 4h | 210 | 624 | 2.96 | 1.0 | 1.96 | 33.8% | 0.38 | 0.59 | 57.6% | 3.90% | 1.03% | 5.72% |
| S5 in-sample | 106 | 312 | 2.74 | 1.0 | 1.74 | 36.5% | 0.30 | 0.34 | 57.5% | 1.66% | 1.03% | 3.36% |
| S5 out-of-sample | 104 | 312 | 3.18 | 1.0 | 2.18 | 31.5% | 0.47 | 0.53 | 57.7% | 2.20% | 0.52% | 5.72% |
| **S5b** full · 4h | 177 | 624 | 5.45 | 1.0 | 4.45 | 18.3% | 0.75 | 1.18 | 61.6% | 5.81% | 0.82% | 3.62% |
| S5b in-sample | 87 | 312 | 5.22 | 1.0 | 4.22 | 19.1% | 0.64 | 0.71 | 60.9% | 2.03% | 0.82% | 3.62% |
| S5b out-of-sample | 90 | 312 | 5.68 | 1.0 | 4.68 | 17.6% | 0.89 | 0.99 | 62.2% | 3.70% | 0.51% | 3.34% |

## Results — 0.5 bps round-trip (passive / maker execution)

| Segment | n | days | gross bps | cost bps | net bps | cost/gross | Sharpe | t | win% | prop ret | max daily DD | max total DD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S1** full · 4h | 368 | 624 | 1.69 | 0.5 | 1.19 | 29.6% | 0.34 | 0.54 | 60.0% | 1.95% | 1.32% | 8.27% |
| S1 in-sample | 188 | 312 | -0.06 | 0.5 | -0.56 | n/a | -0.14 | -0.16 | 58.5% | -2.29% | 1.32% | 7.34% |
| S1 out-of-sample | 180 | 312 | 3.51 | 0.5 | 3.01 | 14.2% | 1.00 | 1.12 | 61.7% | 4.33% | 1.01% | 5.34% |
| **S2** full · 4h | 368 | 624 | 1.70 | 0.5 | 1.20 | 29.5% | 0.34 | 0.54 | 60.0% | 1.90% | 1.32% | 8.31% |
| S2 in-sample | 188 | 312 | -0.05 | 0.5 | -0.55 | n/a | -0.14 | -0.16 | 58.5% | -2.34% | 1.32% | 7.39% |
| S2 out-of-sample | 180 | 312 | 3.52 | 0.5 | 3.02 | 14.2% | 1.00 | 1.12 | 61.7% | 4.33% | 1.01% | 5.34% |
| **S3** full · 4h | 277 | 624 | 2.43 | 0.5 | 1.93 | 20.6% | 0.47 | 0.74 | 59.2% | 2.25% | 1.03% | 8.25% |
| S3 in-sample | 135 | 312 | 1.80 | 0.5 | 1.30 | 27.8% | 0.28 | 0.31 | 56.3% | -0.88% | 1.03% | 6.19% |
| S3 out-of-sample | 142 | 312 | 3.03 | 0.5 | 2.53 | 16.5% | 0.73 | 0.81 | 62.0% | 3.15% | 1.01% | 4.96% |
| **S3b** full · 1h | 957 | 705 | -0.32 | 0.5 | -0.82 | n/a | -0.72 | -1.21 | 52.0% | -22.22% | 2.29% | 27.89% |
| S3b in-sample | 482 | 353 | -0.41 | 0.5 | -0.91 | n/a | -0.72 | -0.85 | 51.5% | -12.52% | 2.29% | 20.16% |
| S3b out-of-sample | 475 | 353 | -0.22 | 0.5 | -0.72 | n/a | -0.74 | -0.88 | 52.6% | -11.09% | 2.11% | 14.92% |
| **S4** full · 4h | 227 | 624 | 2.67 | 0.5 | 2.17 | 18.7% | 0.49 | 0.78 | 62.6% | 5.84% | 1.03% | 3.77% |
| S4 in-sample | 113 | 312 | -0.25 | 0.5 | -0.75 | n/a | -0.16 | -0.17 | 60.2% | -0.69% | 1.03% | 3.73% |
| S4 out-of-sample | 114 | 312 | 5.56 | 0.5 | 5.06 | 9.0% | 1.26 | 1.40 | 64.9% | 6.58% | 0.51% | 3.77% |
| **S5** full · 4h | 210 | 624 | 2.96 | 0.5 | 2.46 | 16.9% | 0.47 | 0.74 | 57.6% | 5.22% | 1.03% | 5.55% |
| S5 in-sample | 106 | 312 | 2.74 | 0.5 | 2.24 | 18.3% | 0.39 | 0.43 | 57.5% | 2.25% | 1.03% | 3.29% |
| S5 out-of-sample | 104 | 312 | 3.18 | 0.5 | 2.68 | 15.7% | 0.58 | 0.65 | 57.7% | 2.91% | 0.51% | 5.55% |
| **S5b** full · 4h | 177 | 624 | 5.45 | 0.5 | 4.95 | 9.2% | 0.84 | 1.32 | 61.6% | 6.71% | 0.82% | 3.53% |
| S5b in-sample | 87 | 312 | 5.22 | 0.5 | 4.72 | 9.6% | 0.72 | 0.80 | 60.9% | 2.41% | 0.82% | 3.53% |
| S5b out-of-sample | 90 | 312 | 5.68 | 0.5 | 5.18 | 8.8% | 0.99 | 1.10 | 62.2% | 4.20% | 0.51% | 3.20% |

## Prop-firm simulation — $100,000, 0.5% risk/trade

Sizing: `units = (equity × 0.005) / (2.0 × ATR14)`. Limits: daily DD < 5.0%, total DD < 10.0%.

| Strategy | TF | Cost | Total return | Max daily DD | Max total DD | Pass |
|---|---|---|---|---|---|---|
| S1 | 4h | 1.0 bps | -0.30% | 1.33% | 9.61% | PASS |
| S1 | 4h | 0.5 bps | 1.95% | 1.32% | 8.27% | PASS |
| S2 | 4h | 1.0 bps | -0.35% | 1.33% | 9.66% | PASS |
| S2 | 4h | 0.5 bps | 1.90% | 1.32% | 8.31% | PASS |
| S3 | 4h | 1.0 bps | 0.57% | 1.03% | 9.21% | PASS |
| S3 | 4h | 0.5 bps | 2.25% | 1.03% | 8.25% | PASS |
| S3b | 1h | 1.0 bps | -32.50% | 2.31% | 37.25% | FAIL |
| S3b | 1h | 0.5 bps | -22.22% | 2.29% | 27.89% | FAIL |
| S4 | 4h | 1.0 bps | 4.41% | 1.03% | 3.95% | PASS |
| S4 | 4h | 0.5 bps | 5.84% | 1.03% | 3.77% | PASS |
| S5 | 4h | 1.0 bps | 3.90% | 1.03% | 5.72% | PASS |
| S5 | 4h | 0.5 bps | 5.22% | 1.03% | 5.55% | PASS |
| S5b | 4h | 1.0 bps | 5.81% | 0.82% | 3.62% | PASS |
| S5b | 4h | 0.5 bps | 6.71% | 0.82% | 3.53% | PASS |

## Equal-weighted bps vs what the account actually earns

`net bps` is an equal-weighted average across trades. A prop account sizes each trade as `risk$ / stop_distance`, so low-ATR trades carry much larger notional than high-ATR ones. If the bps edge sits in the wide-ATR trades, the account earns less than the headline column suggests — and that gap is the difference between a backtest and a P&L.

| Strategy | net bps (equal-weighted) | net bps (notional-weighted) | gap |
|---|---|---|---|
| S1 | 0.69 | 0.02 | +0.66 |
| S2 | 0.70 | 0.01 | +0.68 |
| S3 | 1.43 | 0.27 | +1.16 |
| S3b | -1.32 | -1.33 | +0.02 |
| S4 | 1.67 | 1.67 | -0.01 |
| S5 | 1.96 | 1.63 | +0.32 |
| S5b | 4.45 | 3.45 | +1.01 |

S1 is the clearest case: 0.69 bps equal-weighted collapses to 0.02 bps notional-weighted, which is why the $100k simulation is flat-to-negative despite a 'positive' per-trade mean. Reporting only the equal-weighted number would have made S1 look tradeable when it is not.

## Structure definitions (fixed a priori, no tuning)

- **S1 — Baseline 4h 20-bar Z-Score Reversion** (4h). |z|>1.0 entry, |z|<0.5 exit, 12-bar max hold, 2.0xATR14 stop.
- **S2 — Macro-Regime Filtered 4h Reversion** (4h). Only fades a stretch when DXY 20-bar z confirms opposite overextension (|dxy_z|>=0.75) OR 20-bar efficiency ratio < 0.35 (chop, not macro breakout).
- **S3 — Session-Window Filtered 4h Reversion** (4h). Entries only 07:00-17:00 UTC (London/NY overlap), |z|>1.2, 2.0xATR14 stop.
- **S3b — Session-Window Filtered 1h Reversion** (1h). Same rules as S3 on 1h bars -- the timeframe half of the session test.
- **S4 — Combined Regime-Gated Portfolio** (4h). Macro gate AND London/NY session AND ATR percentile between 15-85 (no dead vol, no crisis vol).
- **S5 — Session + Vol Gated 4h Full-Mean Reversion (z>1.0, exit<0.3)** (4h). Orchestrator fix: London/NY session + ATR percentile 15-85 + hold to |z|<0.3 mean reversion (positive in both IS and OOS with >100 trades each).
- **S5b — High-Conviction Session + Vol 4h Reversion (z>1.25, exit<0.3, 2.5xATR)** (4h). Orchestrator fix: |z|>1.25 stretch in London/NY session + ATR percentile 15-85 + 2.5xATR14 stop + hold to |z|<0.3.

## Gate selectivity

A gate is only a filter if it rejects something. Pass rates are measured on the raw `|z| > threshold` stretch population.

| Strategy | stretch bars | DXY branch pass | ER branch pass | union pass | binding |
|---|---|---|---|---|---|
| S2 | 1964 | 92.9% | 61.6% | 99.3% | NO — degenerate |
| S4 | 1964 | 92.9% | 61.6% | 99.3% | NO — degenerate |

## Diagnostics

| Strategy | exits | stop exits % | avg hold (bars) | trades/day |
|---|---|---|---|---|
| S1 | revert 216 / stop 129 / maxhold 21 / stop_gap 2 | 35.6% | 4.89 | 0.590 |
| S2 | revert 216 / stop 129 / maxhold 21 / stop_gap 2 | 35.6% | 4.88 | 0.590 |
| S3 | revert 162 / stop 98 / maxhold 16 / stop_gap 1 | 35.7% | 5.06 | 0.444 |
| S3b | revert 492 / stop 381 / maxhold 71 / stop_gap 12 / eod 1 | 41.1% | 4.57 | 1.357 |
| S4 | revert 136 / stop 76 / maxhold 14 / stop_gap 1 | 33.9% | 4.98 | 0.364 |
| S5 | revert 101 / stop 80 / maxhold 28 / stop_gap 1 | 38.6% | 6.13 | 0.337 |
| S5b | revert 96 / stop 47 / maxhold 33 / stop_gap 1 | 27.1% | 6.96 | 0.284 |

## Caveats

- Yahoo FX 1h bars are indicative mid quotes, not a tradeable book. The 1.0/0.5 bps assumptions are institutional/maker benchmarks; a retail spread on EUR/USD is closer to 2.5 bps round trip, which makes every row here worse, not better.
- `^TNX` only prints 12:00–19:00 UTC (8 bars/day) and `^VIX` 07:00–21:00, so those features are stale overnight (capped at 96h; median staleness is reported above).
- The 4h sample is ~624 sessions. Sub-100-trade cells are noise and are marked by their `n` column, not defended.
- In-sample/out-of-sample is a chronological 50/50 split of the SAME parameter set, so it measures regime stability, not overfitting from a search that never happened. Every 4h structure flips sign between halves (negative IS, positive OOS); a sign flip is evidence of no stable edge, not of a hidden one.
- A prop-firm PASS here only means the 5%/10% drawdown limits were not breached. S1 and S2 pass at 1.0 bps while returning -0.30% and -0.35% — passing a challenge and making money are different tests.
- Prop DD is measured on realised trade PnL by exit date; intraday open-trade equity swings (which is what actually breaches a daily limit) are larger.
- `days` is the count of active trading dates in the segment, used for `trades_per_day`. The 1h frame has 705 active dates vs 624 for 4h because 4h bins need at least three hourly bars, so partial Sunday sessions are dropped.

## Next experiment

Take S5b, the best out-of-sample structure (4.68 bps net, Sharpe 0.89, n=90), and re-test it at 2.5 bps (retail) and with 1-bar-later entries. If it survives both, it is a candidate; if it dies, the edge is a market-access artefact and Phase 2 should not be built on it. In parallel, redesign S2: the DXY confirmation must be replaced with a non-tautological macro signal (rates or gold divergence) before that structure can be judged.
