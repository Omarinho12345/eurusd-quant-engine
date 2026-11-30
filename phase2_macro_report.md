# EUR/USD Quant Engine — Phase 2B: Macro-Yield Divergence, Volatility-Managed Sizing & Regime-Switched Filters

_Generated 2026-10-20 16:31:08.426201+00:00_

Sample: 3,640 4h bars, 624 sessions, 2024-05-29 → 2026-10-20. Every rule is evaluated at bar close `t` and filled at the open of `t+1`.

## Verdict

**No Phase 2B enhancement beats the unchanged S5b benchmark.** 9 rule set(s) technically clear the advance test (net-positive in both halves at 1.0 bps with prop limits intact), but every one of them earns less per trade than S5b's 4.45 bps on n=177. The gates are genuinely selective (32–82% pass rates; the veto fires on 18–68% of stretches, none near the 99% tautology of the old DXY filter) — they simply remove trades that were above-average, not below.

S5b stands at 4.45 bps net (gross 5.45 vs 1.0 bps cost, 18% of gross), Sharpe 0.75, t 1.18, 5.81% on a $100k prop account, max DD 0.82%/3.62%. S5 is the weaker benchmark at 1.96 bps / t 0.59 but has a larger drawdown (5.72%). The Phase 2B conclusion is a **rejection**, not an improvement: at the 4h horizon the macro-yield divergence, HTF-trend and volatility-management mechanisms all reduce net edge on this sample.

_The one economically interesting result is the sign of the information._ Trades the M1 gate vetoes earned **more** than the ones it keeps (10.68 vs 2.97 bps at 1.0 bps, n=34). Macro-confirmed 4h overshoots revert harder, not less — the opposite of the Evans–Lyons persistence prediction at the daily+ horizon. That is a hypothesis for Phase 3, on a larger sample, not a result: 34 blocked trades at t=1.56 cannot support a strategy._

## What was tested, and the literature it comes from

| ID | Mechanism | Source | Rule at bar close `t` |
|---|---|---|---|
| **M1** | Yield / Gold divergence veto | Evans & Lyons (2002, *JPE* 110:170): Δs = β₁Δ(i−i*) + β₂·orderflow + v. The public rate increment is impounded immediately; flow carries the rest. Clarida, Galí & Gertler (1998) and Clarida & Taylor (2003) for the rate-differential anchor. | Veto the fade when the 20-bar `^TNX` change **and** the 20-bar `GC=F` change both confirm the stretched direction at |rolling z| ≥ 0.5. Two independent anchors agreeing = macro repricing rather than flow dislocation. |
| **M2** | HTF trend veto + macro-shock filter | Kaufman (1995) efficiency ratio: |net move| / path length, 1 = clean trend, 0 = chop. Regime-switch literature: fade range, stand aside in efficient trend. | Block a fade *aligned* with an efficient 36-bar (6-day) trend (ER36 ≥ 0.30); block entries during a ≥1.5σ 20-bar TNX repricing or a ≥25% 5-bar VIX spike. |
| **M3** | Moreira–Muir vol-managed sizing + dynamic ATR stop/target | Moreira & Muir (2017, *JF* 72(4):1611): scale exposure by inverse conditional variance; Cederburg, O'Doherty, Wang & Yan (2020) for the leverage-cap critique and the out-of-sample decay. | `size = clip((median ATR%/ATR%)² / trailing mean, 0.5–2.5)`, renormalised to unit average exposure; stop = `2.5·√(ATR relative)` in [2.0, 3.5] ATR; target 2.0 ATR. |
| **M4** | Combined | — | S5b + M1 + M2 + M3. M4n is the same without the ATR target. |

M1 is deliberately **not** built on DXY. DXY is 57.6% EUR by construction, so "DXY confirms EUR/USD" is close to reading one series twice; Phase 1 measured 99.3% pass-through and the gate was a no-op. `^TNX` and `GC=F` are separate instruments with their own order flow, and the gate is a *veto* (blocking a subset), not a *requirement* to trade only when two signals agree — which is what makes the pass rate fall below 90% rather than sitting at 99%.

Position sizing is the one place where M3 differs mechanically from the Phase 1 rules: it changes the *dollars* at risk per trade, not the entry or exit. To keep the comparison honest, the tables report both `sharpe` (per-trade bps, Phase 1-comparable) and `sharpe(R)` (account-level R-multiples, the series MM17 is supposed to improve), and the prop table reports `avg size_mult` so the reader can see whether a return difference is a risk difference.

## Lookahead & integrity audit

| Check | Result |
|---|---|
| Macro availability age ≥ 0 on every bar | PASS (min 0h; median TNX staleness 8.0h, VIX 0.0h) |
| Price perturbation — all bars after the 60% cut rescaled by a random walk, pre-cut entry decisions must be unchanged | PASS (16/16) |
| Macro perturbation — every TNX/Gold/VIX/DXY column after the 60% cut rescaled ×0.3–3.0, pre-cut decisions must be unchanged | PASS (16/16) |
| Trade audit: next-open fills, fade direction, gate true at signal bar, stop/target touchable by the bar's high/low, no overlapping positions, hold ≤ maxhold+1, size multiplier applied | PASS |
| Engine reproduces Phase 1 S5 / S5b trade-for-trade (same n, entries, exits) | PASS |

The macro-perturbation probe is the check the Phase 1 engine skipped: it returned `True` unconditionally for any strategy with a macro or vol gate, which is precisely where a mis-specified as-of join would hide. Here, if a TNX bar stamped 12:00 had been attached to the 08:00 EUR/USD bar, rescaling later TNX values would move earlier entry decisions. It does not.

## Complete comparison vs S5 and S5b — 1.0 bps round-trip — ECN taker

_`sharpe` is per-trade net-bps Sharpe (Phase 1-comparable); `sharpe(R)` is the account-level Sharpe of R-multiples after the M3 size multiplier; `prop` applies the 5% daily / 10% total drawdown limits._

| Segment | n | days | gross bps | cost bps | net bps | net bps (notional) | cost/gross | Sharpe | Sharpe(R) | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S5** full | 210 | 624 | 2.96 | 1.0 | 1.96 | 1.63 | 34% | 0.38 | 0.34 | 0.59 | 57.6% | 3.90% | 1.03% | 5.72% | PASS |
| S5 in-sample | 106 | 312 | 2.74 | 1.0 | 1.74 | 1.57 | 37% | 0.30 | 0.29 | 0.34 | 57.5% | 1.66% | 1.03% | 3.36% | PASS |
| S5 out-of-sample | 104 | 312 | 3.18 | 1.0 | 2.18 | 1.69 | 31% | 0.47 | 0.38 | 0.53 | 57.7% | 2.20% | 0.52% | 5.72% | PASS |
| **S5b** full | 177 | 624 | 5.45 | 1.0 | 4.45 | 3.45 | 18% | 0.75 | 0.61 | 1.18 | 61.6% | 5.81% | 0.82% | 3.62% | PASS |
| S5b in-sample | 87 | 312 | 5.22 | 1.0 | 4.22 | 2.83 | 19% | 0.64 | 0.45 | 0.71 | 60.9% | 2.03% | 0.82% | 3.62% | PASS |
| S5b out-of-sample | 90 | 312 | 5.68 | 1.0 | 4.68 | 3.93 | 18% | 0.89 | 0.77 | 0.99 | 62.2% | 3.70% | 0.51% | 3.34% | PASS |
| **M1** full | 152 | 624 | 4.18 | 1.0 | 3.18 | 3.22 | 24% | 0.48 | 0.52 | 0.76 | 61.2% | 4.62% | 0.82% | 2.91% | PASS |
| M1 in-sample | 74 | 312 | 2.80 | 1.0 | 1.80 | 1.84 | 36% | 0.24 | 0.26 | 0.27 | 59.5% | 1.08% | 0.82% | 2.91% | PASS |
| M1 out-of-sample | 78 | 312 | 5.49 | 1.0 | 4.49 | 4.26 | 18% | 0.78 | 0.76 | 0.87 | 62.8% | 3.51% | 0.51% | 2.42% | PASS |
| **M2** full | 119 | 624 | 4.79 | 1.0 | 3.79 | 3.76 | 21% | 0.50 | 0.52 | 0.79 | 61.3% | 4.22% | 0.82% | 2.96% | PASS |
| M2 in-sample | 57 | 312 | 1.29 | 1.0 | 0.29 | 0.72 | 78% | 0.03 | 0.09 | 0.04 | 56.1% | 0.28% | 0.82% | 2.70% | PASS |
| M2 out-of-sample | 62 | 312 | 8.02 | 1.0 | 7.02 | 5.99 | 12% | 1.08 | 0.94 | 1.20 | 66.1% | 3.92% | 0.51% | 2.96% | PASS |
| **M3** full | 187 | 624 | 1.97 | 1.0 | 0.97 | -1.02 | 51% | 0.19 | -0.21 | 0.30 | 62.0% | -1.85% | 1.29% | 6.17% | PASS |
| M3 in-sample | 91 | 312 | -0.57 | 1.0 | -1.57 | -4.56 | n/a | -0.27 | -0.83 | -0.30 | 60.4% | -3.37% | 1.29% | 5.87% | PASS |
| M3 out-of-sample | 96 | 312 | 4.38 | 1.0 | 3.38 | 1.72 | 23% | 0.79 | 0.38 | 0.88 | 63.5% | 1.57% | 1.05% | 4.41% | PASS |
| **M4** full | 111 | 624 | -0.43 | 1.0 | -1.43 | -0.86 | n/a | -0.22 | -0.14 | -0.34 | 62.2% | -0.97% | 1.05% | 3.49% | PASS |
| M4 in-sample | 51 | 312 | -8.88 | 1.0 | -9.88 | -5.41 | n/a | -1.25 | -0.74 | -1.39 | 54.9% | -2.13% | 0.73% | 3.03% | PASS |
| M4 out-of-sample | 60 | 312 | 6.76 | 1.0 | 5.76 | 1.92 | 15% | 1.09 | 0.34 | 1.21 | 68.3% | 1.19% | 1.05% | 3.22% | PASS |
| **M4n** full | 106 | 624 | 2.29 | 1.0 | 1.29 | 3.56 | 44% | 0.15 | 0.39 | 0.24 | 60.4% | 3.46% | 1.05% | 3.07% | PASS |
| M4n in-sample | 49 | 312 | -4.34 | 1.0 | -5.34 | -0.43 | n/a | -0.54 | -0.05 | -0.60 | 53.1% | -0.21% | 0.62% | 1.93% | PASS |
| M4n out-of-sample | 57 | 312 | 7.99 | 1.0 | 6.99 | 5.98 | 13% | 1.00 | 0.69 | 1.11 | 66.7% | 3.67% | 1.05% | 3.07% | PASS |

## Same comparison, passive/maker execution — 0.5 bps round-trip — passive maker

| Segment | n | days | gross bps | cost bps | net bps | net bps (notional) | cost/gross | Sharpe | Sharpe(R) | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **S5** full | 210 | 624 | 2.96 | 0.5 | 2.46 | 2.13 | 17% | 0.47 | 0.44 | 0.74 | 57.6% | 5.22% | 1.03% | 5.55% | PASS |
| S5 in-sample | 106 | 312 | 2.74 | 0.5 | 2.24 | 2.07 | 18% | 0.39 | 0.38 | 0.43 | 57.5% | 2.25% | 1.03% | 3.29% | PASS |
| S5 out-of-sample | 104 | 312 | 3.18 | 0.5 | 2.68 | 2.19 | 16% | 0.58 | 0.50 | 0.65 | 57.7% | 2.91% | 0.51% | 5.55% | PASS |
| **S5b** full | 177 | 624 | 5.45 | 0.5 | 4.95 | 3.95 | 9% | 0.84 | 0.70 | 1.32 | 61.6% | 6.71% | 0.82% | 3.53% | PASS |
| S5b in-sample | 87 | 312 | 5.22 | 0.5 | 4.72 | 3.33 | 10% | 0.72 | 0.53 | 0.80 | 60.9% | 2.41% | 0.82% | 3.53% | PASS |
| S5b out-of-sample | 90 | 312 | 5.68 | 0.5 | 5.18 | 4.43 | 9% | 0.99 | 0.87 | 1.10 | 62.2% | 4.20% | 0.51% | 3.20% | PASS |
| **M1** full | 152 | 624 | 4.18 | 0.5 | 3.68 | 3.72 | 12% | 0.56 | 0.60 | 0.88 | 61.2% | 5.39% | 0.82% | 2.70% | PASS |
| M1 in-sample | 74 | 312 | 2.80 | 0.5 | 2.30 | 2.34 | 18% | 0.31 | 0.33 | 0.34 | 59.5% | 1.39% | 0.82% | 2.70% | PASS |
| M1 out-of-sample | 78 | 312 | 5.49 | 0.5 | 4.99 | 4.76 | 9% | 0.87 | 0.85 | 0.96 | 62.8% | 3.94% | 0.51% | 2.29% | PASS |
| **M2** full | 119 | 624 | 4.79 | 0.5 | 4.29 | 4.26 | 10% | 0.57 | 0.59 | 0.90 | 61.3% | 4.81% | 0.82% | 2.87% | PASS |
| M2 in-sample | 57 | 312 | 1.29 | 0.5 | 0.79 | 1.22 | 39% | 0.09 | 0.15 | 0.10 | 56.1% | 0.53% | 0.82% | 2.60% | PASS |
| M2 out-of-sample | 62 | 312 | 8.02 | 0.5 | 7.52 | 6.49 | 6% | 1.16 | 1.02 | 1.29 | 66.1% | 4.26% | 0.51% | 2.87% | PASS |
| **M3** full | 187 | 624 | 1.97 | 0.5 | 1.47 | -0.52 | 25% | 0.29 | -0.11 | 0.46 | 62.0% | -1.02% | 1.28% | 5.71% | PASS |
| M3 in-sample | 91 | 312 | -0.57 | 0.5 | -1.07 | -4.06 | n/a | -0.19 | -0.74 | -0.21 | 60.4% | -3.01% | 1.28% | 5.71% | PASS |
| M3 out-of-sample | 96 | 312 | 4.38 | 0.5 | 3.88 | 2.22 | 11% | 0.91 | 0.49 | 1.01 | 63.5% | 2.06% | 1.03% | 4.22% | PASS |
| **M4** full | 111 | 624 | -0.43 | 0.5 | -0.93 | -0.36 | n/a | -0.14 | -0.06 | -0.22 | 62.2% | -0.45% | 1.03% | 3.15% | PASS |
| M4 in-sample | 51 | 312 | -8.88 | 0.5 | -9.38 | -4.91 | n/a | -1.18 | -0.67 | -1.32 | 54.9% | -1.94% | 0.72% | 2.88% | PASS |
| M4 out-of-sample | 60 | 312 | 6.76 | 0.5 | 6.26 | 2.42 | 7% | 1.18 | 0.43 | 1.31 | 68.3% | 1.51% | 1.03% | 3.10% | PASS |
| **M4n** full | 106 | 624 | 2.29 | 0.5 | 1.79 | 4.06 | 22% | 0.21 | 0.45 | 0.34 | 60.4% | 3.97% | 1.03% | 2.99% | PASS |
| M4n in-sample | 49 | 312 | -4.34 | 0.5 | -4.84 | 0.07 | n/a | -0.49 | 0.01 | -0.54 | 53.1% | -0.02% | 0.61% | 1.85% | PASS |
| M4n out-of-sample | 57 | 312 | 7.99 | 0.5 | 7.49 | 6.48 | 6% | 1.07 | 0.75 | 1.19 | 66.7% | 4.00% | 1.03% | 2.99% | PASS |

## Appendix — attribution and sensitivity variants (1.0 bps) — 1.0 bps round-trip — ECN taker

_These rows decompose the effects and show that the thresholds were not selected: every variant is reported, not just the winner._

| Segment | n | days | gross bps | cost bps | net bps | net bps (notional) | cost/gross | Sharpe | Sharpe(R) | t | win% | prop ret | max daily DD | max total DD | prop |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **M2a** full | 143 | 624 | 4.62 | 1.0 | 3.62 | 2.98 | 22% | 0.53 | 0.46 | 0.83 | 60.8% | 3.95% | 0.82% | 3.65% | PASS |
| M2a in-sample | 69 | 312 | 3.84 | 1.0 | 2.84 | 2.45 | 26% | 0.37 | 0.33 | 0.41 | 59.4% | 1.34% | 0.82% | 2.29% | PASS |
| M2a out-of-sample | 74 | 312 | 5.36 | 1.0 | 4.36 | 3.38 | 19% | 0.73 | 0.57 | 0.81 | 62.2% | 2.57% | 0.51% | 3.65% | PASS |
| **M2b** full | 147 | 624 | 4.83 | 1.0 | 3.83 | 3.07 | 21% | 0.58 | 0.50 | 0.92 | 61.2% | 4.27% | 0.82% | 4.03% | PASS |
| M2b in-sample | 74 | 312 | 3.00 | 1.0 | 2.00 | 0.80 | 33% | 0.27 | 0.12 | 0.30 | 58.1% | 0.43% | 0.82% | 4.03% | PASS |
| M2b out-of-sample | 73 | 312 | 6.67 | 1.0 | 5.67 | 4.96 | 15% | 0.99 | 0.88 | 1.10 | 64.4% | 3.82% | 0.51% | 2.65% | PASS |
| **M3s** full | 177 | 624 | 5.45 | 1.0 | 4.45 | 1.99 | 18% | 0.75 | 0.31 | 1.18 | 61.6% | 2.98% | 1.29% | 5.04% | PASS |
| M3s in-sample | 87 | 312 | 5.22 | 1.0 | 4.22 | -0.37 | 19% | 0.64 | -0.06 | 0.71 | 60.9% | -0.34% | 1.29% | 5.04% | PASS |
| M3s out-of-sample | 90 | 312 | 5.68 | 1.0 | 4.68 | 3.91 | 18% | 0.89 | 0.61 | 0.99 | 62.2% | 3.33% | 1.04% | 3.77% | PASS |
| **M3d** full | 187 | 624 | 1.97 | 1.0 | 0.97 | 0.13 | 51% | 0.19 | 0.03 | 0.30 | 62.0% | 0.09% | 0.76% | 4.63% | PASS |
| M3d in-sample | 91 | 312 | -0.57 | 1.0 | -1.57 | -2.71 | n/a | -0.27 | -0.52 | -0.30 | 60.4% | -2.10% | 0.76% | 4.30% | PASS |
| M3d out-of-sample | 96 | 312 | 4.38 | 1.0 | 3.38 | 2.24 | 23% | 0.79 | 0.56 | 0.88 | 63.5% | 2.24% | 0.51% | 4.07% | PASS |
| **M3e** full | 178 | 624 | 5.02 | 1.0 | 4.02 | 3.07 | 20% | 0.67 | 0.55 | 1.05 | 61.8% | 5.18% | 0.76% | 3.62% | PASS |
| M3e in-sample | 88 | 312 | 3.85 | 1.0 | 2.85 | 1.22 | 26% | 0.42 | 0.19 | 0.47 | 60.2% | 0.82% | 0.76% | 3.62% | PASS |
| M3e out-of-sample | 90 | 312 | 6.16 | 1.0 | 5.16 | 4.48 | 16% | 0.99 | 0.88 | 1.10 | 63.3% | 4.33% | 0.51% | 3.48% | PASS |
| **M1x** full | 71 | 624 | 4.55 | 1.0 | 3.55 | 4.72 | 22% | 0.37 | 0.53 | 0.58 | 63.4% | 3.21% | 0.82% | 3.15% | PASS |
| M1x in-sample | 35 | 312 | -1.24 | 1.0 | -2.24 | 0.43 | n/a | -0.19 | 0.04 | -0.21 | 51.4% | 0.08% | 0.82% | 3.15% | PASS |
| M1x out-of-sample | 36 | 312 | 10.18 | 1.0 | 9.18 | 8.11 | 10% | 1.41 | 1.26 | 1.57 | 75.0% | 3.13% | 0.51% | 1.36% | PASS |
| **M3t15** full | 192 | 624 | 2.59 | 1.0 | 1.59 | -1.18 | 39% | 0.36 | -0.26 | 0.56 | 65.6% | -2.15% | 1.29% | 6.89% | PASS |
| M3t15 in-sample | 92 | 312 | 0.78 | 1.0 | -0.22 | -4.19 | 127% | -0.04 | -0.81 | -0.05 | 64.1% | -3.11% | 1.29% | 6.25% | PASS |
| M3t15 out-of-sample | 100 | 312 | 4.26 | 1.0 | 3.26 | 1.06 | 23% | 0.85 | 0.26 | 0.94 | 67.0% | 0.99% | 1.05% | 4.40% | PASS |
| **M3t30** full | 183 | 624 | 2.96 | 1.0 | 1.96 | -0.50 | 34% | 0.37 | -0.10 | 0.58 | 61.8% | -0.97% | 1.29% | 5.74% | PASS |
| M3t30 in-sample | 89 | 312 | -0.21 | 1.0 | -1.22 | -4.71 | n/a | -0.20 | -0.82 | -0.22 | 59.5% | -3.44% | 1.29% | 5.57% | PASS |
| M3t30 out-of-sample | 94 | 312 | 5.96 | 1.0 | 4.96 | 2.78 | 17% | 1.09 | 0.59 | 1.21 | 63.8% | 2.56% | 1.05% | 4.27% | PASS |
| **M3t40** full | 181 | 624 | 2.91 | 1.0 | 1.91 | -0.64 | 34% | 0.35 | -0.12 | 0.54 | 61.3% | -1.20% | 1.29% | 5.85% | PASS |
| M3t40 in-sample | 89 | 312 | 1.36 | 1.0 | 0.36 | -3.66 | 74% | 0.06 | -0.61 | 0.06 | 59.5% | -2.70% | 1.29% | 5.35% | PASS |
| M3t40 out-of-sample | 92 | 312 | 4.41 | 1.0 | 3.41 | 1.75 | 23% | 0.74 | 0.35 | 0.82 | 63.0% | 1.54% | 1.05% | 5.06% | PASS |

## Gate selectivity — the Phase 1 failure mode

Pass rate is measured on the raw `|z| > z_entry` stretch population, i.e. the population the gate is meant to filter, not on post-cooldown entries. ≥85% is treated as a no-op; the old DXY gate ran at 99.3%.

| Rule | stretch bars | tradeable bars | TNX confirms | Gold confirms | M1 veto fires | HTF veto fires | shock veto fires | pass on stretch | pass on tradeable | selective |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 | 1464 | 504 | 39.4% | 47.3% | 18.1% | 0.0% | 0.0% | 81.9% | 80.2% | YES |
| M2 | 1464 | 504 | 0.0% | 0.0% | 0.0% | 26.8% | 21.2% | 59.2% | 57.5% | YES |
| M4 | 1464 | 504 | 39.4% | 47.3% | 18.1% | 26.8% | 21.2% | 51.4% | 49.2% | YES |
| M4n | 1464 | 504 | 39.4% | 47.3% | 18.1% | 26.8% | 21.2% | 51.4% | 49.2% | YES |
| M2a | 1464 | 504 | 0.0% | 0.0% | 0.0% | 26.8% | 0.0% | 73.2% | 71.4% | YES |
| M2b | 1464 | 504 | 0.0% | 0.0% | 0.0% | 0.0% | 21.2% | 78.8% | 78.8% | YES |
| M1x | 1464 | 504 | 39.4% | 47.3% | 68.4% | 0.0% | 0.0% | 31.6% | 28.8% | YES |

Reading the M1 row: of all 1464 stretch bars, 39.4% have rates confirming the stretch, 47.3% have gold confirming, and 18.1% have **both** — that intersection is the veto, and it leaves 81.9% of stretches tradeable. Compare with the Phase 1 DXY gate at 99.3% pass-through, which filtered nothing. The selectivity problem is solved; the profitability problem is not.

M1x (either anchor confirms) is the strict reading at 31.6% pass — genuinely selective, but it cuts n to 71, at which point the per-trade mean is noise: IS -2.24 vs OOS 9.18 bps is a sign flip, not a finding.

## Attribution — what each filter actually removed

Measured ex post on the S5b trade set at 1.0 bps: `blocked` is the subset of S5b trades a rule would have skipped. This is the mechanism's fingerprint, not out-of-sample evidence, because the same sample was used to specify it.

| Rule | kept n | kept net bps | kept win% | blocked n | blocked net bps | blocked win% | verdict |
|---|---|---|---|---|---|---|---|
| M1 | 143 | 2.97 | 60.8% | 34 | 10.68 | 64.7% | removes WINNERS |
| M2 | 110 | 4.23 | 60.9% | 67 | 4.82 | 62.7% | neutral |
| M4 | 92 | 3.45 | 60.9% | 85 | 5.54 | 62.4% | removes WINNERS |
| M4n | 92 | 3.45 | 60.9% | 85 | 5.54 | 62.4% | removes WINNERS |
| M2a | 136 | 3.41 | 60.3% | 41 | 7.92 | 65.9% | removes WINNERS |
| M2b | 141 | 4.62 | 61.7% | 36 | 3.82 | 61.1% | neutral |
| M1x | 56 | 6.77 | 64.3% | 121 | 3.38 | 60.3% | removes losers |

Every veto gate except the strict M1x variant removes trades that were **better** than the ones it kept. The M1 veto is the starkest: the 34 macro-confirmed stretches it blocks averaged 10.68 bps net against 2.97 for the 143 it keeps, with a higher win rate (64.7% vs 60.8%). A macro-confirmed 4h overshoot — the case Evans–Lyons says should persist because it is public rate information — is exactly the case that reverts hardest in this sample. The HTF-trend veto behaves the same way: trend-aligned fades returned 7.92 bps vs 3.41 for the rest. The macro-shock veto is the only near-neutral one (3.82 vs 4.62 bps).
Two readings are consistent with this. Either the divergence hypothesis is inverted at 4h (macro-confirmed overshoots are the best fades), or the veto is selecting high-volatility bars where the ATR stop sits furthest away and the reversion distance in bps is largest. This attribution cannot separate the two, and with 34 blocked trades neither claim is statistically established — it is a Phase 3 hypothesis, not a Phase 2 conclusion.

## Why the Moreira–Muir sizing did not work here

MM17 works because variance is forecastable while expected returns are *not* proportionally higher in high-variance states, so de-levering high-variance periods raises the Sharpe ratio. That mechanism requires the per-unit-of-risk edge to fall when volatility rises. On S5b it does not:

`corr(ATR relative at entry, net bps) = +0.089` — edge does not fall as volatility rises -> inverse-variance sizing de-levers the paying trades.

| ATR-rel quintile | mean ATR rel | n | net bps | win% | t |
|---|---|---|---|---|---|
| 1 | 0.82 | 36 | -2.37 | 58.3% | -0.37 |
| 2 | 0.93 | 35 | 6.67 | 60.0% | 0.71 |
| 3 | 1.02 | 35 | 4.91 | 62.9% | 0.65 |
| 4 | 1.10 | 35 | -0.21 | 60.0% | -0.02 |
| 5 | 1.26 | 36 | 13.23 | 66.7% | 1.33 |

The relation is noisy rather than cleanly monotone (linear correlation +0.089), but the extremes are ordered the wrong way for the rule: the lowest-ATR quintile earns -2.37 bps at a 58.3% win rate while the highest earns 13.23 bps at 66.7% — and inverse-variance sizing puts its largest multiplier on the former, not the latter.

The sizing-only row makes the consequence explicit: entries and exits are untouched, so net bps is identical to S5b (4.45), but the $100k return falls from 5.81% to 2.98% and `sharpe(R)` falls from 0.61 to 0.31. Inverse-variance sizing puts less money on the high-ATR trades, and on this strategy the high-ATR trades are where the edge lives — a mean-reversion trade in a high-vol regime travels further in bps, the opposite of the buy-and-hold factor case MM17 studied.

Average exposure after normalisation is 0.93×, so roughly 7% of the $ gap is simply less money at risk. The rest is real: `sharpe(R)` — which is already per unit of risk — falls from 0.61 to 0.31.

## M3 target sweep — was the ATR target the problem?

A 2.0 ATR target against a 2.5 ATR stop is close to 1:1 reward:risk, which is structurally breakeven before costs. The sweep shows the target is the destructive component at every multiple tested, not just at 2.0:

| Target | n | gross bps | net bps | tp exits % | Sharpe(R) | prop ret | max total DD |
|---|---|---|---|---|---|---|---|
| no target | 177 | 5.45 | 4.45 | 0% | 0.61 | 5.81% | 3.62% |
| 1.5 ATR | 192 | 2.59 | 1.59 | 44% | -0.26 | -2.15% | 6.89% |
| 2.0 ATR | 187 | 1.97 | 0.97 | 26% | -0.21 | -1.85% | 6.17% |
| 3.0 ATR | 183 | 2.96 | 1.96 | 10% | -0.10 | -0.97% | 5.74% |
| 4.0 ATR | 181 | 2.91 | 1.91 | 7% | -0.12 | -1.20% | 5.85% |

Gross bps falls at every multiple, and not monotonically — 1.5 ATR (2.59) beats 2.0 ATR (1.97), and 3.0/4.0 ATR settle near 2.9 — but all of them sit far below the same dynamic stop with no target (M3e: 5.02 gross, 4.02 net). The exit mix shows why: the strategy's winners are produced by *waiting for the z-score to cross back through 0.3*, and any ATR target fires before that on exactly the trades that would have run furthest. At 4.0 ATR the 12 trades that hit the target averaged +90.9 bps, and the maxhold bucket they vacated fell from +28.2 to −13.5 bps per trade. The dynamic stop on its own costs only 0.43 bps of gross (M3e 5.02 vs S5b 5.45), so the damage is the target, not the stop.

## Prop-firm simulation — $100,000, 0.5% risk per trade (1.0 bps)

`units = equity × 0.5% × size_mult / stop_distance`, identical to Phase 1 when `size_mult = 1`.

| Rule | Final equity | Total return | Max daily DD | Max total DD | avg size_mult | realized risk/trade | PASS |
|---|---|---|---|---|---|---|---|
| S5 | $103,904 | 3.90% | 1.03% | 5.72% | 1.00 | 0.446% | PASS |
| S5b | $105,810 | 5.81% | 0.82% | 3.62% | 1.00 | 0.560% | PASS |
| M1 | $104,624 | 4.62% | 0.82% | 2.91% | 1.00 | 0.557% | PASS |
| M2 | $104,219 | 4.22% | 0.82% | 2.96% | 1.00 | 0.560% | PASS |
| M3 | $98,151 | -1.85% | 1.29% | 6.17% | 0.93 | 0.520% | PASS |
| M4 | $99,034 | -0.97% | 1.05% | 3.49% | 0.95 | 0.530% | PASS |
| M4n | $103,456 | 3.46% | 1.05% | 3.07% | 0.95 | 0.521% | PASS |
| M2a | $103,949 | 3.95% | 0.82% | 3.65% | 1.00 | 0.564% | PASS |
| M2b | $104,272 | 4.27% | 0.82% | 4.03% | 1.00 | 0.559% | PASS |
| M3s | $102,984 | 2.98% | 1.29% | 5.04% | 0.93 | 0.513% | PASS |
| M3d | $100,094 | 0.09% | 0.76% | 4.63% | 1.00 | 0.578% | PASS |
| M3e | $105,183 | 5.18% | 0.76% | 3.62% | 1.00 | 0.573% | PASS |
| M1x | $103,210 | 3.21% | 0.82% | 3.15% | 1.00 | 0.553% | PASS |
| M3t15 | $97,854 | -2.15% | 1.29% | 6.89% | 0.92 | 0.518% | PASS |
| M3t30 | $99,030 | -0.97% | 1.29% | 5.74% | 0.93 | 0.521% | PASS |
| M3t40 | $98,799 | -1.20% | 1.29% | 5.85% | 0.93 | 0.518% | PASS |

## M4 — does the combined strategy hit the stated targets?

| Target | S5b (benchmark) | M4 (all three) | M4n (no ATR target) | M4 meets it? |
|---|---|---|---|---|
| Net bps/trade | 4.45 | -1.43 | 1.29 | NO |
| Net Sharpe (trade bps) | 0.75 | -0.22 | 0.15 | NO |
| Account Sharpe(R) | 0.61 | -0.14 | 0.39 | NO |
| t-stat | 1.18 | -0.34 | 0.24 | NO |
| $100k prop return | 5.81% | -0.97% | 3.46% | NO |
| Max total DD < 6% | 3.62% | 3.49% | 3.07% | YES |
| n trades | 177 | 111 | 106 | — |

M4 keeps the drawdown target comfortably (3.49% < 6%) but fails every edge target: net bps -1.43 vs 4.45, t -0.34 vs 1.18, prop return -0.97% vs 5.81%. Dropping the ATR target (M4n) recovers most of the gross edge (2.29 vs -0.43) but still trails the unmodified benchmark, because the two macro vetoes remove the better half of the trade set. **The combined strategy does not lift Sharpe, t-stat or prop return; it lowers all three.**

## Independent verification (`phase2_verify.py`)

A separate script re-derives every rule from the raw feature file without importing the simulation or metric code, and re-runs the feature pipeline on truncated frames. Result: **OVERALL PASS** on S5, S5b, M1, M2, M3, M4, M4n, M3s.

| Check | What it proves |
|---|---|
| Replay: entry price == open of the bar after the signal bar; direction fades `z`; `\|z\| > z_entry` | fills are next-open, never inside the signal bar |
| Future-blind recomputation on 25 signal bars per rule: the frame is truncated at the signal bar and the whole feature layer is rebuilt from scratch | the decision survives without any row after `t`, so no feature can depend on one |
| Local future perturbation on the same 25 bars: every row after `t` is rescaled and the signal-bar feature values are compared | `z20`, `er36`, `atr14`, `tnx_chg20_z`, `gold_chg20_z`, `vix_ret5` are bit-identical (Δ < 1e-9) |
| Metrics recomputed from the trade list: mean net bps, Sharpe, win rate, notional-weighted net bps, $100k total return, max daily DD, max total DD | the reported numbers are reproducible from the trades alone |
| Gate liveness: M1 fires on 18.1% of stretches, pass rate 81.9% < 85%, and M1's trade count differs from S5b's | the gate is not a tautology |

## Caveats

- **Multiple comparisons.** Sixteen specifications (fourteen new rule sets plus the two Phase 1 baselines) are reported on one 3,640-bar sample. At 16 tests a 5% family-wise error rate needs |t| ≈ 3.0; nothing here clears even the unadjusted 2.0. The tables rank *hypotheses about mechanism*, not discovered edges, which is the main reason the verdict is a rejection rather than a promotion.
- **Sample size is the binding constraint, and every veto makes it worse.** S5b has 177 trades over 29 months; M1 keeps 152, M2 keeps 119, M4 keeps 111. Removing 10 trades widens the confidence interval on the mean by roughly 8%, so a filter that lifts the mean while cutting `n` by 40% can easily reduce confidence.
- **TNX and VIX staleness.** `^TNX` prints ~12:00–19:00 UTC (8 bars/day; median 8h, max 112h stale here) and `^VIX` ~07:00–21:00 (median 7.5h). M1 therefore acts on a rates print that is on average two 4h bars old. No lookahead, but it weakens the divergence measure: some of what looks like "no rate backing" is "no rate print yet".
- **Gold is not an independent anchor.** `GC=F` is USD-quoted and correlates +0.35 with EUR/USD at 20 bars, so "gold confirms" partly re-measures the same dollar factor. That is why the AND-veto fires on 18% of stretches while the OR version fires on 68%.
- **The M1 test is a sign test, not a fair-value model.** The textbook version regresses EUR/USD on the rate differential with a rolling beta; with ~600 sessions and 20-bar windows a 250-bar beta would rest on ~12 non-overlapping observations. The sign test is the robust choice at this sample size, and it is also the weaker test.
- **Dynamic stop and sizing interact.** `size_mult` shrinks in high ATR while the dynamic stop widens with √(ATR relative), so realised risk per trade is not exactly constant — the `realized risk/trade` column gives the actual figure.
- **Yahoo indicative mids, not a tradeable book.** The 0.5 bps row assumes passive fills at the touch. At a 2.5 bps retail spread every row deteriorates and the ranking can reorder, because high-n rules lose more to cost than low-n ones.
- **Prop DD is realised-PnL DD.** Equity is marked only at exits; intraday open-trade excursions — what actually breaches a 5% daily limit — are larger.
- **M1/M2 thresholds were set from the feature distribution, not from P&L.**

## Next experiment

1. **Do not promote any Phase 2B variant to Demo.** The unchanged S5b remains the best net-of-cost rule on this sample, and it is still t = 1.18.
2. **Extend the sample before adding mechanisms.** S5b's 177 trades are the ceiling on every conclusion here. Five years of 4h EUR/USD (2019–2024) would roughly double `n` and is worth more than any filter in this file.
3. **Test the M1 sign reversal properly, out of sample.** Macro-confirmed stretches reverted harder here (10.68 vs 2.97 bps). Build the *conditional* version — fade only when both anchors confirm — and score it on a held-out period with a pre-registered threshold. It needs n ≥ 100 on its own.
4. **Drop the ATR target.** Exit at `|z| < 0.3` is already the best target; no ATR multiple in the sweep beats it.
5. **Re-test S5b at 2.5 bps and with one-bar-later entries** — if it dies there, the remaining edge is a market-access artefact and Phase 3 should not be built on it.
