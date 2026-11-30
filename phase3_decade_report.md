# EUR/USD Phase 3 — Decade (2018–2026) Static vs Dynamic-Regime 4h Strategies

_Generated 2026-10-20 17:20:32.680775+00:00 · 13,663 4h bars · 2,296 trading days · 2018-01-01 00:00:00+00:00 → 2026-10-20 12:00:00+00:00_

## Verdict

- **3 of 4 structures are net-positive over 9 years at 1.0 bps**; 0 clears t ≥ 2.0.
- Best full-sample: **S7a_Dynamic_Dir** at +0.95 bps/trade net (gross +1.95, cost 1.0), Sharpe 0.13, t 0.40, n=581, +8.5% on $100k at native risk.
- Net-positive in the 2022–2026 out-of-sample half: S5b_Decade, S6_Decade, S7a_Dynamic_Dir, S7b_Dynamic_Dual.
- Dynamic-regime adaptation: best dynamic (S7a_Dynamic_Dir) is +0.41 bps/trade vs the best static (S5b_Decade) over the full sample.
- **No structure survives both halves.** In-sample 2018–2021 is negative for all four (S5b -6.26, S7a -8.02 bps/trade); the positive full-sample means are carried entirely by 2022–2026 (S7a OOS +8.84, t 2.50). 0 structure(s) are positive in the first half.

## Data

- 4h EUR/USD: Bitstamp fiat OHLC 2018-01-01→2023-12-31 (9,402 bars), Yahoo `EURUSD=X` 1h → 4h for 2024-01-03→2026-10-20 (4,261 bars), spliced at one level factor (1.000749) so the join creates no artificial z-spike.
- Source validation on the 2024-01/02 overlap (247 bars): level corr 0.99618, 4h return corr 0.9518, median level offset -5.73 bps. **The level correlation passes 0.99 but the 4h return correlation does not** — Bitstamp prints carry bid-ask bounce that cleaner institutional feeds do not. That noise biases reversion results *upward* on the 2018–2024 leg and is the single biggest caveat in this report.
- Restricted to the 07:00–17:00 UTC window the strategies actually trade, the Bitstamp/Yahoo 4h return correlation is 0.9715 (123 bars).
- Daily macro (EURUSD=X, DXY, ^TNX, GC=F, ^VIX) stamped `ts_avail = ts + 86400s` and merged with `merge_asof(direction='backward')`; median staleness 15.0h, max 95.0h.
- Quality: 0 weekend bars, 1.41% zero-range, median gap 4h, 0 gaps > 72h (holidays), max |4h return| 230 bps (p99.9 130 bps).

## Full 9-year sample — 1.0 bps round trip (ECN market order)

| Strategy | n | gross | net | cost/gross | Sharpe | t | win% | prop ret | maxDD day | maxDD tot |
|---|---|---|---|---|---|---|---|---|---|---|
| **S5b_Decade** | 664 | 1.54 | 0.54 | 65% | 0.08 | 0.24 | 57.5% | 7.4% | 1.0% | 10.3% |
| **S6_Decade** | 664 | 1.54 | 0.54 | 65% | 0.08 | 0.24 | 57.5% | 16.8% | 2.3% | 17.5% |
| **S7a_Dynamic_Dir** | 581 | 1.95 | 0.95 | 51% | 0.13 | 0.40 | 57.1% | 8.5% | 1.0% | 11.0% |
| **S7b_Dynamic_Dual** | 581 | 0.32 | -0.68 | 312% | -0.09 | -0.28 | 54.6% | 4.4% | 2.3% | 26.5% |

## Full 9-year sample — 0.5 bps round trip (passive / maker)

| Strategy | n | gross | net | cost/gross | Sharpe | t | win% | prop ret | maxDD day | maxDD tot |
|---|---|---|---|---|---|---|---|---|---|---|
| **S5b_Decade** | 664 | 1.54 | 1.04 | 32% | 0.15 | 0.47 | 57.5% | 10.0% | 1.0% | 9.5% |
| **S6_Decade** | 664 | 1.54 | 1.04 | 32% | 0.15 | 0.47 | 57.5% | 22.7% | 2.3% | 16.5% |
| **S7a_Dynamic_Dir** | 581 | 1.95 | 1.45 | 26% | 0.20 | 0.60 | 57.1% | 10.8% | 1.0% | 10.5% |
| **S7b_Dynamic_Dual** | 581 | 0.32 | -0.18 | 156% | -0.02 | -0.07 | 54.6% | 9.0% | 2.3% | 25.4% |

## In-sample (2018–2021) vs out-of-sample (2022–2026), 1.0 bps

| Strategy | n | gross | net | cost/gross | Sharpe | t | win% | prop ret | maxDD day | maxDD tot |
|---|---|---|---|---|---|---|---|---|---|---|
| **S5b_Decade** IS | 301 | -5.26 | -6.26 | n/a | -1.04 | -2.13 | 52.8% | -8.5% | 1.0% | 10.1% |
| S5b_Decade OOS | 363 | 7.18 | 6.18 | 14% | 0.85 | 1.90 | 61.4% | 17.3% | 1.0% | 4.5% |
| **S6_Decade** IS | 301 | -5.26 | -6.26 | n/a | -1.04 | -2.13 | 52.8% | -14.0% | 2.3% | 17.5% |
| S6_Decade OOS | 363 | 7.18 | 6.18 | 14% | 0.85 | 1.90 | 61.4% | 35.9% | 2.1% | 10.0% |
| **S7a_Dynamic_Dir** IS | 272 | -7.02 | -8.02 | n/a | -1.28 | -2.60 | 50.7% | -9.5% | 1.0% | 11.0% |
| S7a_Dynamic_Dir OOS | 309 | 9.84 | 8.84 | 10% | 1.12 | 2.50 | 62.8% | 19.9% | 1.0% | 3.4% |
| **S7b_Dynamic_Dual** IS | 272 | -9.51 | -10.51 | n/a | -1.66 | -3.39 | 48.2% | -24.5% | 2.3% | 26.4% |
| S7b_Dynamic_Dual OOS | 309 | 8.97 | 7.97 | 11% | 0.97 | 2.17 | 60.2% | 38.3% | 2.3% | 8.4% |

## Crisis / trend windows, 1.0 bps

| Strategy | n | gross | net | cost/gross | Sharpe | t | win% | prop ret | maxDD day | maxDD tot |
|---|---|---|---|---|---|---|---|---|---|---|
| **COVID shock 2020-02→05** | | | | | | | | | | |
| S5b_Decade | 18 | -9.87 | -10.87 | n/a | -1.37 | -0.75 | 55.6% | -0.5% | 0.5% | 1.0% |
| S6_Decade | 18 | -9.87 | -10.87 | n/a | -1.37 | -0.75 | 55.6% | -0.8% | 1.1% | 1.6% |
| S7a_Dynamic_Dir | 17 | -12.47 | -13.47 | n/a | -1.63 | -0.89 | 52.9% | -0.6% | 0.5% | 1.2% |
| S7b_Dynamic_Dual | 17 | -12.47 | -13.47 | n/a | -1.63 | -0.89 | 52.9% | -1.0% | 1.1% | 1.8% |
| **Parity bear 2022** | | | | | | | | | | |
| S5b_Decade | 77 | 9.32 | 8.32 | 11% | 0.77 | 0.79 | 58.4% | 3.3% | 1.0% | 3.5% |
| S6_Decade | 77 | 9.32 | 8.32 | 11% | 0.77 | 0.79 | 58.4% | 6.3% | 2.1% | 6.9% |
| S7a_Dynamic_Dir | 66 | 17.56 | 16.56 | 6% | 1.44 | 1.46 | 62.1% | 5.2% | 1.0% | 1.7% |
| S7b_Dynamic_Dual | 67 | 20.35 | 19.35 | 5% | 1.60 | 1.63 | 61.2% | 10.8% | 2.1% | 4.2% |
| **Modern 2024–2026** | | | | | | | | | | |
| S5b_Decade | 209 | 8.21 | 7.21 | 12% | 1.21 | 2.07 | 64.1% | 14.0% | 0.8% | 3.6% |
| S6_Decade | 209 | 8.21 | 7.21 | 12% | 1.21 | 2.07 | 64.1% | 30.9% | 1.7% | 8.0% |
| S7a_Dynamic_Dir | 175 | 7.57 | 6.57 | 13% | 1.01 | 1.73 | 62.9% | 10.7% | 0.8% | 3.4% |
| S7b_Dynamic_Dual | 174 | 7.02 | 6.02 | 14% | 0.89 | 1.52 | 60.9% | 27.0% | 2.3% | 7.3% |

## Data-seam split (is the edge an artefact of the noisier Bitstamp leg?), 1.0 bps

| Strategy | n | gross | net | cost/gross | Sharpe | t | win% | prop ret | maxDD day | maxDD tot |
|---|---|---|---|---|---|---|---|---|---|---|
| **S5b_Decade** Bitstamp 2018–2023 | 455 | -1.52 | -2.52 | n/a | -0.36 | -0.89 | 54.5% | -5.8% | 1.0% | 10.3% |
| S5b_Decade Yahoo 2024–2026 | 209 | 8.21 | 7.21 | 12% | 1.22 | 2.07 | 64.1% | 14.0% | 0.8% | 3.6% |
| **S6_Decade** Bitstamp 2018–2023 | 455 | -1.52 | -2.52 | n/a | -0.36 | -0.89 | 54.5% | -10.8% | 2.3% | 17.5% |
| S6_Decade Yahoo 2024–2026 | 209 | 8.21 | 7.21 | 12% | 1.22 | 2.07 | 64.1% | 30.9% | 1.7% | 8.0% |
| **S7a_Dynamic_Dir** Bitstamp 2018–2023 | 406 | -0.48 | -1.48 | n/a | -0.20 | -0.49 | 54.7% | -1.9% | 1.0% | 11.0% |
| S7a_Dynamic_Dir Yahoo 2024–2026 | 175 | 7.57 | 6.57 | 13% | 1.02 | 1.73 | 62.9% | 10.7% | 0.8% | 3.4% |
| **S7b_Dynamic_Dual** Bitstamp 2018–2023 | 407 | -2.55 | -3.55 | n/a | -0.46 | -1.15 | 51.8% | -17.8% | 2.3% | 26.5% |
| S7b_Dynamic_Dual Yahoo 2024–2026 | 174 | 7.02 | 6.02 | 14% | 0.89 | 1.52 | 60.9% | 27.0% | 2.3% | 7.3% |

## Regime coverage (bar-close classification)

| Regime | bars | % of bars | trading days |
|---|---|---|---|
| range | 10,995 | 80.5% | 1,975 |
| bear_crisis | 1,619 | 11.8% | 362 |
| bull | 1,049 | 7.7% | 248 |

| Year | range | bear_crisis | bull |
|---|---|---|---|
| 2018 | 1,421 | 145 | 0 |
| 2019 | 1,549 | 17 | 0 |
| 2020 | 1,336 | 31 | 205 |
| 2021 | 1,204 | 314 | 48 |
| 2022 | 1,171 | 295 | 94 |
| 2023 | 1,180 | 218 | 162 |
| 2024 | 1,135 | 234 | 168 |
| 2025 | 1,118 | 92 | 313 |
| 2026 | 881 | 273 | 59 |

## Year by year, 1.0 bps (net bps/trade · n)

| Year | S5b_Decade | S6_Decade | S7a_Dynamic_Dir | S7b_Dynamic_Dual |
|---|---|---|---|---|
| 2018 | -12.82 · 63 | -12.82 · 63 | -16.49 · 57 | -17.07 · 58 |
| 2019 | -4.26 · 85 | -4.26 · 85 | -5.08 · 84 | -5.08 · 84 |
| 2020 | -7.18 · 77 | -7.18 · 77 | -7.49 · 67 | -10.02 · 65 |
| 2021 | -2.14 · 76 | -2.14 · 76 | -4.87 · 64 | -12.16 · 65 |
| 2022 | +8.32 · 77 | +8.32 · 77 | +16.56 · 66 | +19.34 · 67 |
| 2023 | +1.27 · 77 | +1.27 · 77 | +7.18 · 68 | +1.75 · 68 |
| 2024 | +11.42 · 73 | +11.42 · 73 | +11.04 · 65 | +13.48 · 63 |
| 2025 | +5.46 · 80 | +5.46 · 80 | +4.29 · 69 | +2.09 · 64 |
| 2026 | +4.23 · 56 | +4.23 · 56 | +3.34 · 41 | +1.39 · 47 |

## Long vs short attribution, 1.0 bps (net bps/trade · n)

| Strategy | Window | long net · n | short net · n | long win% | short win% |
|---|---|---|---|---|---|
| S5b_Decade | full | +1.55 · 345 | -0.55 · 319 | 58% | 57% |
| S5b_Decade | 2022 bear | +8.39 · 43 | +8.22 · 34 | 56% | 62% |
| S5b_Decade | COVID | -31.84 · 5 | -2.80 · 13 | 20% | 69% |
| S5b_Decade | 2024–26 | +6.17 · 100 | +8.16 · 109 | 64% | 64% |
| S6_Decade | full | +1.55 · 345 | -0.55 · 319 | 58% | 57% |
| S6_Decade | 2022 bear | +8.39 · 43 | +8.22 · 34 | 56% | 62% |
| S6_Decade | COVID | -31.84 · 5 | -2.80 · 13 | 20% | 69% |
| S6_Decade | 2024–26 | +6.17 · 100 | +8.16 · 109 | 64% | 64% |
| S7a_Dynamic_Dir | full | +0.00 · 289 | +1.89 · 292 | 57% | 58% |
| S7a_Dynamic_Dir | 2022 bear | +14.98 · 34 | +18.23 · 32 | 59% | 66% |
| S7a_Dynamic_Dir | COVID | -48.15 · 4 | -2.80 · 13 | 0% | 69% |
| S7a_Dynamic_Dir | 2024–26 | +4.82 · 81 | +8.08 · 94 | 63% | 63% |
| S7b_Dynamic_Dual | full | -0.25 · 285 | -1.10 · 296 | 56% | 53% |
| S7b_Dynamic_Dual | 2022 bear | +17.69 · 34 | +21.05 · 33 | 59% | 64% |
| S7b_Dynamic_Dual | COVID | -48.15 · 4 | -2.80 · 13 | 0% | 69% |
| S7b_Dynamic_Dual | 2024–26 | +4.72 · 78 | +7.08 · 96 | 62% | 60% |

## Performance by regime at entry, 1.0 bps

| Strategy | Regime | n | long net · n | short net · n | all net |
|---|---|---|---|---|---|
| S5b_Decade | range | 527 | +0.66 · 263 | +0.13 · 264 | +0.40 |
| S5b_Decade | bear_crisis | 78 | +5.76 · 66 | +4.40 · 12 | +5.55 |
| S5b_Decade | bull | 59 | -1.19 · 16 | -6.12 · 43 | -4.78 |
| S6_Decade | range | 527 | +0.66 · 263 | +0.13 · 264 | +0.40 |
| S6_Decade | bear_crisis | 78 | +5.76 · 66 | +4.40 · 12 | +5.55 |
| S6_Decade | bull | 59 | -1.19 · 16 | -6.12 · 43 | -4.78 |
| S7a_Dynamic_Dir | range | 534 | -0.05 · 265 | +0.23 · 269 | +0.09 |
| S7a_Dynamic_Dir | bear_crisis | 23 | +0.00 · 0 | +21.19 · 23 | +21.19 |
| S7a_Dynamic_Dir | bull | 24 | +0.59 · 24 | +0.00 · 0 | +0.59 |
| S7b_Dynamic_Dual | range | 547 | +1.43 · 274 | +1.38 · 273 | +1.40 |
| S7b_Dynamic_Dual | bear_crisis | 23 | +0.00 · 0 | -30.51 · 23 | -30.51 |
| S7b_Dynamic_Dual | bull | 11 | -41.92 · 11 | +0.00 · 0 | -41.92 |

## Sizing: native vs equal-risk $100k simulation (1.0 bps)

Native = each structure's own risk rule (S5b/S7a fixed 0.5%; S6/S7b 0.75% base, median-ATR scaled, capped at 1.15%). Equal-risk = every structure at 0.5% per trade, so signal quality is compared without a sizing advantage.

| Strategy | avg risk/trade | native ret | native maxDD | equal-risk ret | equal-risk maxDD |
|---|---|---|---|---|---|
| S5b_Decade | 0.50% | +7.4% | 10.3% | +7.4% | 10.3% |
| S6_Decade | 0.96% | +16.8% | 17.5% | +7.4% | 10.3% |
| S7a_Dynamic_Dir | 0.50% | +8.5% | 11.0% | +8.5% | 11.0% |
| S7b_Dynamic_Dual | 0.96% | +4.4% | 26.5% | +1.3% | 15.2% |

## Verification audit

| Check | Result |
|---|---|
| Zero-lookahead perturbation probe (prefix signals unchanged) | PASS |
| Probe actually moved post-cut signals (non-vacuous) | PASS |
| All entries filled at next bar open | PASS |
| Every entry strictly after its signal bar | PASS |
| No overlapping positions | PASS |
| Every stop exit had price actually touch the stop | PASS |
| No trade exceeded its max hold | PASS |
| Stop distance == stop_atr x ATR at signal | PASS |
| Prop $100k DD limits — S5b_Decade | FAIL (daily 1.04% / total 10.30%) |
| Prop $100k DD limits — S6_Decade | FAIL (daily 2.33% / total 17.46%) |
| Prop $100k DD limits — S7a_Dynamic_Dir | FAIL (daily 1.04% / total 11.04%) |
| Prop $100k DD limits — S7b_Dynamic_Dual | FAIL (daily 2.33% / total 26.48%) |

## Placebo: same engine, same exits, random entry bars

| Strategy | strategy net bps | placebo net bps (5 seeds) | placebo sd | verdict |
|---|---|---|---|---|
| S5b_Decade | +0.54 | -2.44 | 1.16 | beats placebo |
| S6_Decade | +0.54 | -2.44 | 1.16 | beats placebo |
| S7a_Dynamic_Dir | +0.95 | -2.27 | 1.45 | beats placebo |
| S7b_Dynamic_Dual | -0.68 | -2.27 | 1.45 | beats placebo |

## Structure definitions (fixed a priori)

- **S5b_Decade — Static two-sided 4h reversion**. |z20|>1.25, exit |z20|<0.30, 2.5xATR14, 07:00-17:00 UTC, vol_rank 15-85%, 12-bar max hold, fixed 0.5% risk.
- **S6_Decade — S5b + expanding median-ATR sizing + macro conviction**. Same entries as S5b. Risk = 0.75% x clip(medianATR/ATR,0.75,1.5) x 1.25 when ^TNX and GC=F 20d z agree with the fade; hard cap 1.15% of equity at the stop.
- **S7a_Dynamic_Dir — Regime-aligned reversion (dynamic direction)**. Range: both sides |z|>1.25. Bear/Crisis: shorts only, relaxed z>+0.90. Bull: longs only, relaxed z<-0.90.
- **S7b_Dynamic_Dual — Dual-regime switcher (reversion in range, breakout in trend)**. Range: S6 reversion. Bull/Bear: 20-bar Donchian breakout in the regime direction, 2.5xATR stop, exit on regime loss / 30-bar max hold.

## Regime rule

- `slope120_bps` = 20-trading-day EUR/USD return; `er120` = 20-day efficiency ratio.
- BULL: slope ≥ +150 bps AND er120 ≥ 0.15. BEAR: slope ≤ −150 bps AND er120 ≥ 0.15. CRISIS (folds into BEAR): vix_z ≥ 1.5 AND DXY 20d ≥ +1.0% AND slope < 0. Otherwise RANGE.

## Caveats

- **Data quality is the binding caveat.** The 2018–2023 leg is Bitstamp fiat 4h OHLC: level correlation vs Yahoo is 0.996 but 4h *return* correlation is 0.952 (0.972 inside the 07:00–17:00 UTC window). Bid-ask bounce in that feed can manufacture reversion. The mitigating evidence is in the data-seam table: the Bitstamp years are the **losing** half for every structure, so the noise is not what is producing the positive numbers.
- Because only one position is held at a time, trade sets are path-dependent. Regime attribution (e.g. 'bull-regime shorts cost 6 bps') explains direction, it does not sum to the total.
- 1.0/0.5 bps round trip is institutional/maker territory. A retail EUR/USD spread is ~2.0–2.5 bps round trip; every row gets worse, none gets better. At 2.5 bps even the best structure is negative.
- Sub-30-trade cells (COVID, by-regime splits) are noise and are shown for direction, not for significance.
- Prop DD is measured on realised trade PnL by exit date; intraday open-trade equity swings are larger than what is reported. Every structure breaches the 10% total-DD limit at its native risk because the 2018–2021 drawdown is deeper than 10% of peak equity. Re-sized to 0.4% per trade, S5b comes in at 8.31% total DD (+5.94% return) and S7a at 8.92% (+6.84%) — both pass, with returns cut by roughly a fifth.
- `net bps` is equal-weighted per trade; the $100k column is what the account earns after ATR-based sizing. When the two disagree, the account number is the real one.
