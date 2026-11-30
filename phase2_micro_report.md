# EUR/USD Quant Engine — Phase 2A: Institutional FX Microstructure & Time-of-Day

_Generated 2026-10-20 16:36:55.406037+00:00_

## Verdict

**No microstructure sleeve advances, and the ensemble makes the book worse.** 1 of 4 is net-positive at 1.0 bps on the full sample, none is net-positive in BOTH halves, and the best full-sample sleeve (M4) earns +0.35 bps/trade at t=0.09 on n=199. S5b stands at +4.45 bps (Sharpe 0.75, prop return +5.81%, DD 0.82%/3.62%). Adding the best non-overlapping sleeve (P1 = S5b + M3) returns +2.75% with DD 1.10%/7.98% — roughly half the return for twice the drawdown, so the sleeve consumes risk budget without buying independence. The t-stats are not evidence that the effects are zero; they are evidence that a 2.4-year sample cannot resolve a 2 bps/day edge (power calculation below). The correct conclusion is 'unresolved', and no sleeve is promoted.

No sleeve reaches |t| >= 2 at 1.0 bps on the full sample; nothing here is individually distinguishable from noise.

## What was tested and why

- **M1 — Breedon-Ranaldo session drift (short EUR EU hours, long US hours)** (1h, BR13). Short 07:00->16:00 London, long 16:00->21:00 London, every trading day, 2.0xATR14 stop, flat overnight.
- **M2 — London-fix conditional reversal (fade the pre-fix hour)** (1h, KMW24). At the 16:00 London fix, take the opposite sign of the 15:00-16:00 return when |r|>=1.0 bps; hold to 21:00 London; 2.0xATR14 stop.
- **M3 — Asian-range sweep fade at the London open** (1h, ASR). 00:00-07:00 London range; a 07:00-11:00 bar that pierces a range edge but closes back inside is faded; target = range mid, flat by 20:00, max 10 bars.
- **M4 — Multi-day dealer-inventory reversion (5-day path z-score)** (4h, INV). 30-bar (5-day) cumulative return z-score vs its trailing 60 values; fade |z|>=1.25, exit |z|<0.30 or 18 bars; 2.0xATR14 stop.

The four structures come from three literatures, not from a search over our own data:

- **[BR13]** Breedon & Ranaldo (2013, JMCB 45(5) 953-965) show a currency depreciates in its own business hours because local customers are net buyers of foreign currency then — a dealer-inventory/portfolio-balance effect, explicitly not information. Their EUR/USD morning-short / afternoon-long pair reports pre-cost Sharpe 1.3 and 0.9.
- **[KMW24]** Krohn, Mueller & Whelan (2024, JF 79(1) 541-578) document a W-shaped 24h path: the USD appreciates into the Tokyo (09:55), ECB (14:15) and London (16:00) fixes and depreciates afterwards, ~1.7-2.2 bps/day per leg, with EUR appreciating 7.22%/yr after the London fix alone. Their tradeable claim is conditional — the last hour before a fix predicts the next window with a negative sign — and they report a post-cost Sharpe of 0.65 for EUR around the London fix.
- **[ASR]/[INV]** The Asian-range liquidity sweep and multi-day inventory unwinding are tested as mechanisms rather than citations: the sweep story is contested (a 6,442-event MNQ study found both fading and following the grab lost money net of friction), and the inventory story is the same channel as BR13 at a longer horizon.

## Results — 1.0 bps round-trip (ECN taker)

| Strategy | n | days | gross bps | cost bps | net bps | net bps (notional) | cost/gross | Sharpe | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S5** full · 4h | 210 | 624 | 2.96 | 1.0 | 1.96 | 1.63 | 33.8% | 0.38 | 0.59 | 57.6% | 3.90% | 1.03% | 5.72% | PASS |
| S5 in-sample | 106 | 312 | 2.74 | 1.0 | 1.74 | 1.57 | 36.5% | 0.30 | 0.34 | 57.5% | 1.66% | 1.03% | 3.36% | PASS |
| S5 out-of-sample | 104 | 312 | 3.18 | 1.0 | 2.18 | 1.69 | 31.5% | 0.47 | 0.53 | 57.7% | 2.20% | 0.52% | 5.72% | PASS |
| **S5b** full · 4h | 177 | 624 | 5.45 | 1.0 | 4.45 | 3.45 | 18.3% | 0.75 | 1.18 | 61.6% | 5.81% | 0.82% | 3.62% | PASS |
| S5b in-sample | 87 | 312 | 5.22 | 1.0 | 4.22 | 2.83 | 19.1% | 0.64 | 0.71 | 60.9% | 2.03% | 0.82% | 3.62% | PASS |
| S5b out-of-sample | 90 | 312 | 5.68 | 1.0 | 4.68 | 3.93 | 17.6% | 0.89 | 0.99 | 62.2% | 3.70% | 0.51% | 3.34% | PASS |
| **M1** full · 1h | 1242 | 705 | -0.56 | 1.0 | -1.56 | -0.92 | n/a | -1.56 | -2.60 | 40.7% | -30.11% | 1.21% | 38.24% | FAIL |
| M1 in-sample | 619 | 352 | -1.19 | 1.0 | -2.19 | -1.19 | n/a | -1.98 | -2.35 | 40.1% | -18.75% | 1.21% | 32.59% | FAIL |
| M1 out-of-sample | 623 | 353 | 0.07 | 1.0 | -0.93 | -0.70 | 1391.1% | -1.05 | -1.24 | 41.2% | -13.99% | 1.18% | 20.08% | FAIL |
| **M2** full · 1h | 599 | 705 | 0.18 | 1.0 | -0.82 | -0.59 | 569.3% | -0.68 | -1.13 | 48.8% | -8.43% | 1.28% | 13.89% | FAIL |
| M2 in-sample | 302 | 352 | -0.36 | 1.0 | -1.36 | -1.39 | n/a | -1.05 | -1.24 | 47.7% | -8.59% | 0.54% | 13.89% | FAIL |
| M2 out-of-sample | 297 | 353 | 0.72 | 1.0 | -0.28 | 0.06 | 137.9% | -0.24 | -0.29 | 49.8% | 0.18% | 1.28% | 5.97% | PASS |
| **M3** full · 1h | 366 | 705 | 0.45 | 1.0 | -0.55 | -0.95 | 220.3% | -0.43 | -0.72 | 59.6% | -11.43% | 1.10% | 12.45% | FAIL |
| M3 in-sample | 186 | 352 | 0.75 | 1.0 | -0.25 | -0.77 | 132.7% | -0.17 | -0.20 | 57.5% | -4.65% | 1.04% | 8.77% | PASS |
| M3 out-of-sample | 180 | 353 | 0.14 | 1.0 | -0.86 | -1.12 | 694.2% | -0.81 | -0.96 | 61.7% | -7.10% | 1.10% | 8.70% | PASS |
| **M4** full · 4h | 199 | 624 | 1.35 | 1.0 | 0.35 | -0.32 | 74.3% | 0.06 | 0.09 | 49.2% | -1.00% | 1.38% | 6.77% | PASS |
| M4 in-sample | 95 | 312 | -0.52 | 1.0 | -1.52 | -2.96 | n/a | -0.21 | -0.24 | 45.3% | -2.98% | 1.38% | 6.77% | PASS |
| M4 out-of-sample | 104 | 312 | 3.05 | 1.0 | 2.05 | 1.58 | 32.8% | 0.47 | 0.52 | 52.9% | 2.03% | 1.03% | 3.97% | PASS |
| **M1e** full · 1h | 622 | 705 | 0.25 | 1.0 | -0.75 | -0.14 | 395.0% | -0.47 | -0.78 | 36.8% | -4.68% | 0.68% | 21.58% | FAIL |
| M1e in-sample | 310 | 352 | -0.64 | 1.0 | -1.64 | -0.80 | n/a | -0.92 | -1.09 | 33.9% | -8.46% | 0.68% | 21.58% | FAIL |
| M1e out-of-sample | 312 | 353 | 1.14 | 1.0 | 0.14 | 0.42 | 87.8% | 0.10 | 0.12 | 39.7% | 4.13% | 0.57% | 9.85% | PASS |
| **M1u** full · 1h | 620 | 705 | -1.37 | 1.0 | -2.37 | -2.07 | n/a | -1.99 | -3.33 | 44.5% | -26.68% | 1.28% | 27.71% | FAIL |
| M1u in-sample | 309 | 352 | -1.74 | 1.0 | -2.74 | -1.79 | n/a | -2.11 | -2.50 | 46.3% | -11.24% | 0.54% | 15.85% | FAIL |
| M1u out-of-sample | 311 | 353 | -1.00 | 1.0 | -2.00 | -2.29 | n/a | -1.86 | -2.20 | 42.8% | -17.40% | 1.28% | 17.52% | FAIL |
| **M3x** full · 1h | 389 | 705 | -0.29 | 1.0 | -1.29 | -0.90 | n/a | -1.40 | -2.35 | 51.2% | -11.43% | 1.08% | 15.11% | FAIL |
| M3x in-sample | 201 | 352 | 0.61 | 1.0 | -0.39 | -0.14 | 165.2% | -0.42 | -0.49 | 55.7% | -1.01% | 1.08% | 3.94% | PASS |
| M3x out-of-sample | 188 | 353 | -1.25 | 1.0 | -2.25 | -1.61 | n/a | -2.56 | -3.03 | 46.3% | -10.53% | 0.75% | 12.70% | FAIL |

**Advancement gate** (applied to M1-M4; S5/S5b are Phase 1 benchmarks, shown for scale): net > 0 in BOTH in-sample and out-of-sample at 1.0 bps AND prop limits inside <5% daily / <10% total drawdown. A sleeve that passes only on the full sample is a sign flip between halves, not an edge. Result: M1=False, M2=False, M3=False, M4=False.

## Results — 0.5 bps round-trip (passive maker)

| Strategy | n | days | gross bps | cost bps | net bps | net bps (notional) | cost/gross | Sharpe | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S5** full · 4h | 210 | 624 | 2.96 | 0.5 | 2.46 | 2.13 | 16.9% | 0.47 | 0.74 | 57.6% | 5.22% | 1.03% | 5.55% | PASS |
| S5 in-sample | 106 | 312 | 2.74 | 0.5 | 2.24 | 2.07 | 18.3% | 0.39 | 0.43 | 57.5% | 2.25% | 1.03% | 3.29% | PASS |
| S5 out-of-sample | 104 | 312 | 3.18 | 0.5 | 2.68 | 2.19 | 15.7% | 0.58 | 0.65 | 57.7% | 2.91% | 0.51% | 5.55% | PASS |
| **S5b** full · 4h | 177 | 624 | 5.45 | 0.5 | 4.95 | 3.95 | 9.2% | 0.84 | 1.32 | 61.6% | 6.71% | 0.82% | 3.53% | PASS |
| S5b in-sample | 87 | 312 | 5.22 | 0.5 | 4.72 | 3.33 | 9.6% | 0.72 | 0.80 | 60.9% | 2.41% | 0.82% | 3.53% | PASS |
| S5b out-of-sample | 90 | 312 | 5.68 | 0.5 | 5.18 | 4.43 | 8.8% | 0.99 | 1.10 | 62.2% | 4.20% | 0.51% | 3.20% | PASS |
| **M1** full · 1h | 1242 | 705 | -0.56 | 0.5 | -1.06 | -0.42 | n/a | -1.06 | -1.77 | 40.7% | -16.16% | 1.17% | 27.87% | FAIL |
| M1 in-sample | 619 | 352 | -1.19 | 0.5 | -1.69 | -0.69 | n/a | -1.53 | -1.81 | 40.1% | -11.76% | 1.17% | 27.87% | FAIL |
| M1 out-of-sample | 623 | 353 | 0.07 | 0.5 | -0.43 | -0.20 | 695.6% | -0.48 | -0.57 | 41.2% | -5.00% | 1.15% | 14.97% | FAIL |
| **M2** full · 1h | 599 | 705 | 0.18 | 0.5 | -0.32 | -0.09 | 284.6% | -0.27 | -0.45 | 48.8% | -1.70% | 1.26% | 11.84% | FAIL |
| M2 in-sample | 302 | 352 | -0.36 | 0.5 | -0.86 | -0.89 | n/a | -0.67 | -0.79 | 47.7% | -5.65% | 0.52% | 11.84% | FAIL |
| M2 out-of-sample | 297 | 353 | 0.72 | 0.5 | 0.22 | 0.56 | 69.0% | 0.20 | 0.24 | 49.8% | 4.18% | 1.26% | 4.08% | PASS |
| **M3** full · 1h | 366 | 705 | 0.45 | 0.5 | -0.05 | -0.45 | 110.2% | -0.04 | -0.06 | 59.6% | -5.74% | 1.05% | 8.04% | PASS |
| M3 in-sample | 186 | 352 | 0.75 | 0.5 | 0.25 | -0.27 | 66.3% | 0.18 | 0.21 | 57.5% | -1.76% | 1.02% | 7.08% | PASS |
| M3 out-of-sample | 180 | 353 | 0.14 | 0.5 | -0.36 | -0.62 | 347.1% | -0.34 | -0.40 | 61.7% | -4.05% | 1.05% | 8.04% | PASS |
| **M4** full · 4h | 199 | 624 | 1.35 | 0.5 | 0.85 | 0.18 | 37.2% | 0.15 | 0.23 | 49.2% | 0.15% | 1.37% | 6.60% | PASS |
| M4 in-sample | 95 | 312 | -0.52 | 0.5 | -1.02 | -2.46 | n/a | -0.14 | -0.16 | 45.3% | -2.50% | 1.37% | 6.60% | PASS |
| M4 out-of-sample | 104 | 312 | 3.05 | 0.5 | 2.55 | 2.08 | 16.4% | 0.58 | 0.64 | 52.9% | 2.73% | 1.02% | 3.76% | PASS |
| **M1e** full · 1h | 622 | 705 | 0.25 | 0.5 | -0.25 | 0.36 | 197.5% | -0.15 | -0.26 | 36.8% | 6.19% | 0.65% | 18.29% | FAIL |
| M1e in-sample | 310 | 352 | -0.64 | 0.5 | -1.14 | -0.30 | n/a | -0.64 | -0.75 | 33.9% | -3.78% | 0.65% | 18.29% | FAIL |
| M1e out-of-sample | 312 | 353 | 1.14 | 0.5 | 0.64 | 0.92 | 43.9% | 0.46 | 0.54 | 39.7% | 10.36% | 0.55% | 9.04% | PASS |
| **M1u** full · 1h | 620 | 705 | -1.37 | 0.5 | -1.87 | -1.57 | n/a | -1.57 | -2.63 | 44.5% | -21.05% | 1.26% | 22.58% | FAIL |
| M1u in-sample | 309 | 352 | -1.74 | 0.5 | -2.24 | -1.29 | n/a | -1.73 | -2.04 | 46.3% | -8.29% | 0.52% | 13.77% | FAIL |
| M1u out-of-sample | 311 | 353 | -1.00 | 0.5 | -1.50 | -1.79 | n/a | -1.39 | -1.65 | 42.8% | -13.92% | 1.26% | 14.12% | FAIL |
| **M3x** full · 1h | 389 | 705 | -0.29 | 0.5 | -0.79 | -0.40 | n/a | -0.86 | -1.44 | 51.2% | -5.40% | 1.06% | 12.09% | FAIL |
| M3x in-sample | 201 | 352 | 0.61 | 0.5 | 0.11 | 0.36 | 82.6% | 0.11 | 0.13 | 55.7% | 2.18% | 1.06% | 3.41% | PASS |
| M3x out-of-sample | 188 | 353 | -1.25 | 0.5 | -1.75 | -1.11 | n/a | -1.99 | -2.36 | 46.3% | -7.42% | 0.69% | 10.51% | FAIL |

## Cost drag is the whole story

| Strategy | gross bps | cost 1.0 | net @1.0 | cost @0.5 | net @0.5 | sensitivity: net gained per 0.5 bps of cost saved |
|---|---|---|---|---|---|---|
| S5 | +2.96 | 1.0 | +1.96 | 0.5 | +2.46 | +0.50 |
| S5b | +5.45 | 1.0 | +4.45 | 0.5 | +4.95 | +0.50 |
| M1 | -0.56 | 1.0 | -1.56 | 0.5 | -1.06 | +0.50 |
| M2 | +0.18 | 1.0 | -0.82 | 0.5 | -0.32 | +0.50 |
| M3 | +0.45 | 1.0 | -0.55 | 0.5 | -0.05 | +0.50 |
| M4 | +1.35 | 1.0 | +0.35 | 0.5 | +0.85 | +0.50 |
| M1e | +0.25 | 1.0 | -0.75 | 0.5 | -0.25 | +0.50 |
| M1u | -1.37 | 1.0 | -2.37 | 0.5 | -1.87 | +0.50 |
| M3x | -0.29 | 1.0 | -1.29 | 0.5 | -0.79 | +0.50 |

Every sleeve's net edge moves exactly 0.5 bps between the two execution assumptions, which is the point: at these gross edges the execution model, not the signal, decides the sign. A sleeve with gross < 1.0 bps cannot be rescued by anything except maker fills.

## Why each sleeve failed

- **M1 (BR13 session drift) — gross -0.56 bps, t -2.60.** The loss sits entirely in the US leg. The European short alone (M1e) is +0.25 bps gross; the US long alone (M1u) is -1.37 bps gross at t -3.33, negative in both halves. That US leg is simultaneously BR13's afternoon long and KMW24's post-London-fix leg, so this sample contradicts both papers' unconditional claim: EUR/USD fell, not rose, between 16:00 and 21:00 London. It is the only result here with |t| > 3, which makes it the one finding worth carrying forward as a regime hypothesis rather than dismissing as noise. Two round trips a day cost 2.0 bps against a gross that is already negative.
- **M2 (KMW24 conditional reversal) — gross +0.18 bps.** The conditional mechanism is absent at hourly resolution: corr(pre-fix hour, post-fix window) = 0.0267, beta = 0.0385, and the post-fix window returns -1.827 bps after a bottom-quintile pre-fix hour versus -2.023 bps after a top-quintile one — conditioning adds nothing, and the window itself drifts -1.487 bps. KMW estimate the conditional effect on 5-minute returns in the final hour; an hourly bar averages away exactly the variation they trade.
- **M3 (Asian sweep fade) — gross +0.45 bps.** The mechanism is directionally visible: fading the sweep beats following it by 0.74 bps (M3 +0.45 vs control M3x -0.29). But 0.45 < 1.0 cost, and one extra bar of entry delay moves M3 to -1.57 bps net, so the entire gross edge is a single-bar bounce that a taker fill cannot reach. Cleanest 'right idea, wrong horizon' result in the study.
- **M4 (multi-day inventory) — gross +1.35 bps, but IS -1.52 / OOS +2.05.** The sign flip between halves fails the gate on its own. Worse, 128 of its 199 trades overlap an S5b holding period and the 71 survivors average -5.05 bps: M4 is not an independent sleeve, it is a less selective S5b whose profitable trades are the ones S5b already takes.

## Statistical power — read this before the t-stats

The sample is ~620 London trading days. A daily-frequency effect of the size the literature reports (1.7-2.2 bps/day) against a 19-20 bps daily standard deviation has a standard error of ~0.8 bps, so the best attainable t-stat is ~2.6 over the whole sample even if the effect is exactly true. The minimum detectable mean at t=2 is ~1.6 bps/day.

| Daily-frequency sleeve | daily sd (bps) | n days | SE of mean | literature effect | t if effect were exactly true | min detectable at t=2 |
|---|---|---|---|---|---|---|
| Daily post-16:00 window (16:00 -> 21:00 London close-to-close) | 19.45 | 620 | 0.78 | 1.7-2.2 bps/day | 2.56 | 1.56 bps/day |

So an insignificant t here is a statement about the sample, not about the mechanism. The honest conclusion is 'not resolvable at this sample size', which is different from 'no edge' — and it is also why none of these sleeves should be promoted on the strength of this backtest.

## Ensemble: microstructure sleeve + S5b

How much of each sleeve survives the non-overlap filter against S5b, and how independent its daily P&L is:

| Sleeve | n | kept vs S5b | dropped | net bps (kept only) | corr of daily PnL vs S5b |
|---|---|---|---|---|---|
| M1 | 1242 | 698 | 544 | -2.33 | -0.0835 |
| M2 | 599 | 317 | 282 | -3.10 | 0.0841 |
| M3 | 366 | 239 | 127 | +0.06 | 0.3394 |
| M4 | 199 | 71 | 128 | -5.05 | 0.2036 |

| Portfolio | Sleeves | n | days | gross bps | net bps | Sharpe | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **P1** S5b + M3 (best sleeve, non-overlapping) | M3 | 416 | 705 | +2.93 | +1.93 | 0.68 | 1.14 | 61.8% | +2.75% | 1.10% | 7.98% | PASS |
| **P2** S5b + all four micro sleeves (non-overlapping) | M1+M2+M3+M4 | 1502 | 705 | -0.44 | -1.44 | -1.22 | -2.04 | 46.9% | -41.54% | 2.36% | 47.81% | FAIL |

- **P1**: 239/366 sleeve trades kept (127 dropped as overlapping an S5b holding period, 35%). IS +2.24 / OOS +1.62 bps. Daily-PnL Sharpe S5b 1.09 vs sleeve -0.52, correlation 0.3394. **Equal-weighted pass, account-level fail:** OOS net bps is +1.62 but OOS account return is -0.83% and OOS notional-weighted net is -0.13 bps, because the surviving sleeve trades carry wide ATR stops and therefore tiny notional. The bps gate is passed; the account is not.
- **P2**: 1325/2406 sleeve trades kept (1081 dropped as overlapping an S5b holding period, 45%). IS -2.39 / OOS -0.48 bps. Daily-PnL Sharpe S5b 1.09 vs sleeve -2.47, correlation 0.0353.

Both portfolios are reported because P1's sleeve choice is made after seeing the full-sample ranking (selection bias); P2 is the unbiased 'combine everything' version. If P2 does not beat S5b on Sharpe and drawdown, the microstructure sleeves add operational complexity without adding return.

**The non-overlap filter is not a random subsample, and that is the trap.** Whether a sleeve trade is dropped depends on S5b being in a stretch at that moment, which is a market-state condition. The kept trades are therefore a conditioned sample whose mean can differ from the sleeve's headline average — and it does: M4 goes from +0.35 bps overall to -5.05 bps among the trades that survive, and M2 from -0.82 to -3.10. Ranking sleeves on their raw average (which picks M4) and then filtering for overlap (which discards the very trades that made the average) would have produced a portfolio built on the losing residual. P1 therefore ranks on the kept-trade average, which is the only number the portfolio actually receives.

## Zero-lookahead verification

- Future-perturbation probe passed for every sleeve: **True**. Method: all bars after 60% of the sample are multiplied by a cumulative random shock, features are recomputed from the perturbed prices, and every trade that closes before the cutoff must be byte-identical (same signal/entry/exit timestamps and prices).
- Structural integrity (fill = next bar's open, signal bar strictly before entry bar, stops actually touched, no overlapping trades, intraday sleeves flat by the London close): **True**.
- Session clock is `Europe/London` via zoneinfo, so the 16:00 London fix is 15:00 UTC in BST and 16:00 UTC in GMT. Hard-coded UTC hours would have shifted every fix trade by an hour for five months a year.
- Entry-timing robustness (one extra bar of delay on entry, which should hurt a real drift but not a real reversal):

| Strategy | net bps @1.0 (as tested) | net bps @1.0 (entry delayed 1 bar) | change |
|---|---|---|---|
| M1 | -1.56 | -2.33 | -0.78 |
| M2 | -0.82 | -1.36 | -0.53 |
| M3 | -0.55 | -1.57 | -1.03 |
| M4 | +0.35 | +1.33 | +0.99 |
| M1e | -0.75 | -2.57 | -1.82 |
| M1u | -2.37 | -2.09 | +0.27 |
| M3x | -1.29 | -2.95 | -1.66 |

## Diagnostics

| Strategy | exits | stop exits % | avg hold (h) | trades/day | no-stop gross bps | no-stop net bps | no-stop n |
|---|---|---|---|---|---|---|---|
| S5 | revert 101 / stop 80 / maxhold 28 / stop_gap 1 | 38.6% | 41.4 | 0.337 | — | — | — |
| S5b | revert 96 / stop 47 / maxhold 33 / stop_gap 1 | 27.1% | 45.3 | 0.284 | — | — | — |
| M1 | target 782 / stop 446 / stop_gap 13 / eod 1 | 37.0% | 5.1 | 1.762 | -1.41 | -2.41 | 1242 |
| M2 | target 486 / stop 110 / stop_gap 2 / eod 1 | 18.7% | 4.4 | 0.850 | +0.00 | -1.00 | 599 |
| M3 | target 235 / stop 131 | 35.8% | 2.6 | 0.519 | -1.08 | -2.08 | 360 |
| M4 | target 91 / stop 75 / maxhold 28 / stop_gap 4 / eod 1 | 39.7% | 55.7 | 0.319 | +0.70 | -0.30 | 149 |
| M1e | stop 331 / target 282 / stop_gap 9 | 54.7% | 5.9 | 0.882 | -1.31 | -2.31 | 622 |
| M1u | target 500 / stop 115 / stop_gap 4 / eod 1 | 19.2% | 4.4 | 0.879 | -1.51 | -2.51 | 620 |
| M3x | target 320 / stop 67 / stop_gap 2 | 17.7% | 1.4 | 0.552 | -0.26 | -1.26 | 386 |

The no-stop column separates the signal from the risk overlay. Two cautions: `no-stop` runs the same rule with the stop pushed to 20xATR, and its `n` differs from the primary run because an unstopped position occupies the slot longer and blocks later setups — it is a different trade population, not the same trades with the stop surgically removed. Where the 2.0xATR stop turns a positive gross drift into a negative net result, the stop is harvesting the position before the drift pays: a sizing decision, not a signal failure.

## Overlap with the Phase 1 leaders

S5b is in a position 38% of wall-clock time (177 trades x 45h average hold over a 2.4-year window), so 'non-overlapping' is a much tighter constraint than it sounds: even the 5-9 hour intraday sleeves lose 44-47% of their trades to it, and the single-event sleeve (M3) loses 35%. M4 is worse than adjacent — it is the same trade family on the same frame, which is why 64% of it collides and the survivors are the losing residual.

## Caveats

- **2.4 years is one regime.** The sample runs 2024-05-29 to 2026-10-20. BR13 and KMW24 are estimated on 10 and 20 years respectively; nothing here can confirm or refute them.
- **Yahoo hourly mid quotes, not a book.** The 1.0 bps taker assumption is an institutional benchmark. Around the 16:00 London fix the real spread and the fix window's execution risk are both wider than a flat 1.0 bps, so M2's real-world net is worse than reported, not better.
- **The stop is uniform by design (2.0xATR14 on the strategy's own timeframe).** It is not tuned per sleeve, which is why it can be the dominant exit; the no-stop column exists to show that.
- **P1's sleeve selection is in-sample.** Only P2 is selection-free.
- **Days counted per segment** uses active bar dates; the 1h frame has more active dates than the 4h frame, so `trades_per_day` is not directly comparable across timeframes — compare `n` and `days` instead.
- No sleeve here is promoted to Demo on the strength of a t-stat below 2. The correct reading of this phase is that the literature effects are real but too small relative to this sample's noise to be certified, and that the cost line decides the outcome.

## Next experiment

The binding constraint is statistical power at daily frequency, not a missing signal. Ranked by expected information per unit of work:

1. **Extend the hourly panel to 10-20 years** (Dukascopy or HistData tick/hourly, 2010-2025) and re-run M1/M2 unchanged. At the literature's 2 bps/day a 10-year panel gives SE ~0.39 bps and a t of ~5, which is the difference between 'unresolved' and a verdict. Nothing about the rules needs to change to make this a decisive test.
2. **Test M3 at 5-minute resolution with maker-only fills.** Its entire gross edge lives inside the bar it is measured on (a one-bar delay costs 1.03 bps), so an hourly taker implementation is structurally guaranteed to lose. That is a data-resolution question, and the answer is only interesting if the fill is passive.
3. **Test the inverted US-session leg as its own hypothesis.** M1u is the only |t| > 3 result in the study and it points the opposite way to both papers. A short 16:00-21:00 London rule is not a microstructure edge — it is a bet that the 2024-2026 dollar bid in New York hours persists — so it needs a mechanism before it earns a backtest, not after.
4. **Do not extend M4.** It is S5b with a weaker trigger and a sign flip between halves; the overlap table already explains why.
