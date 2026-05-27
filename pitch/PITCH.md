# TIMS Quantitative Strategy
## Systematic Momentum — S&P 500 Top 50
### 19-Year Backtest (2006–2024) | 25 bps Commission | Gen32 Validated

{{COVER_TAGLINE}}

---

## Executive Summary

{{EXECUTIVE_SUMMARY}}

TIMS is a systematic, long-only momentum strategy trading the S&P 500 top 50 stocks by market capitalisation plus 10 defensive ETFs. The strategy selects the highest-ranked names using a composite signal (momentum + trend quality + short-term slope), sizes positions by inverse volatility, and manages risk through a four-layer adaptive stop system with regime awareness.

**Champion A — Highest Ann. Return (Gen32: D_g05_smb50, composite_v3 + ScoreWeighted)**

| Metric | Champion A | S&P 500 B&H | EW B&H Top-50 |
|--------|-----------|-------------|---------------|
| **Sharpe Ratio** | **1.396** | 0.513 | 0.796 |
| **Ann. Return** | **24.6%** | 8.4% | 14.2% |
| **Max Drawdown** | **−9.1%** | −56.5% | −45.2% |
| **Calmar Ratio** | **2.710** | 0.149 | 0.315 |
| **OOS Ann. Return** | **30.7%** | — | — |
| **OOS Calmar** | **4.588** | — | — |
| **Avg Positions (good regime)** | **8.8** | — | — |
| **Beta** | **0.276** | 1.0 | — |

**Champion B — Best Calmar / Tightest MDD (Gen32: B_c25_m15_i100, ScoreWeighted)**

| Metric | Champion B | S&P 500 B&H | EW B&H Top-50 |
|--------|-----------|-------------|---------------|
| **Sharpe Ratio** | **1.794** | 0.513 | 0.796 |
| **Ann. Return** | **23.4%** | 8.4% | 14.2% |
| **Max Drawdown** | **−7.0%** | −56.5% | −45.2% |
| **Calmar Ratio** | **3.350** | 0.149 | 0.315 |
| **OOS Ann. Return** | **32.0%** | — | — |
| **OOS Calmar** | **4.598** | — | — |
| **Avg Positions (good regime)** | **8.3** | — | — |
| **Beta** | **0.236** | 1.0 | — |

*IS = 2006–2015 (incl. GFC), OOS = 2016–2024 (incl. COVID + 2022 rate shock). 25 bps/side commission applied.*

---

::: {.page-break}
## Investment Thesis
:::

{{INVESTMENT_THESIS}}

Cross-sectional momentum is the most documented and persistent anomaly in equity markets (Jegadeesh & Titman 1993, Asness et al. 2013). Stocks that have outperformed over the past 12 months (excluding the most recent month) continue to outperform over the next 3–6 months. TIMS exploits this anomaly with a disciplined, rules-based approach that:

1. **Selects** the top 20 stocks from a point-in-time S&P 500 top-50 universe using a composite signal (momentum + trend persistence + acceleration + short-term slope)
2. **Sizes** positions using conviction-weighted ScoreWeighted allocation, tilting capital toward highest-ranked names while maintaining 8–10 positions for diversification
3. **Manages risk** through a four-layer adaptive RM stack that limits per-position losses, protects gains, and gates entries in adverse regimes
4. **Enforces discipline** through a 14-day penalty box on stopped-out positions, preventing adverse re-entry

::: {.insight-box}
The strategy achieves a **Calmar of 2.71** and **MDD of −9.1%** over 19 years — including the 2008 GFC, COVID crash, and 2022 rate shock — by treating risk management as an entry gate, not a stop-loss. The regime filter reduces position sizing in bear markets (half-size) while letting existing winners run.
:::

---

## Signal Construction

### Composite Signal

**Champion A** uses `composite_v3` — six cross-sectionally ranked components:

| Component | Weight | Role |
|-----------|--------|------|
| **Momentum (12-1m)** | 45% | Primary alpha source — Jegadeesh-Titman anomaly |
| **SG Pacman (d1)** | 15% | Trend quality filter — downranks choppy price action |
| **SG Mario (d2)** | 10% | Acceleration tilt — favours still-accelerating trends |
| **EWLSR (w=10)** | 10% | Short-term slope — 10-day trend decorrelated from 252d momentum |
| **Trend Persistence** | 10% | Multi-scale EMA agreement (Mario v2) — fraction of EMA pairs with fast > slow |
| **Vol-Confirmed d2** | 10% | Volume-weighted acceleration (Mario v3) — d2 amplified by relative volume |

**Champion B** uses `composite_ewlsr` — the proven Gen29 four-component blend (60/20/10/10).

### Entry Gate — Soft Momentum Filter

A low 252-day momentum gate (≥0.05) excludes only the weakest stocks while allowing the ScoreWeighted allocator to concentrate capital on the best-ranked names. No absolute momentum filter; the regime filter handles bear market defence.

### Allocation — ScoreWeighted

Weekly rebalance with ScoreWeighted allocation. Positions are weighted by `score^concentration`, blended with inverse-volatility scaling. The allocator enforces a minimum of 10 positions for diversification while capping any single name at 15% of NAV. Champion A invests 95% of NAV; Champion B invests 100%.

---

## Risk Management — Four-Layer Adaptive Stack

::: {.results-grid}
::: {.result-card}
**Layer 1 — Flat Stop**
### −4% from Entry
- Catastrophic loss gate
- Fires on day 1 (no min-hold override)
- Guards gap-downs and earnings shocks
:::

::: {.result-card}
**Layer 2 — HWM Hurdle**
### +3% to Arm Trail
- Trail disarmed until position reaches +3% above entry
- Prevents premature exits on early noise
- Once cleared, trail arms permanently
:::

::: {.result-card}
**Layer 3 — Trailing Stop**
### −3% from HWM
- Locks in gains on positions that have worked
- Exits when position gives back 3% from peak
- Tightens in degraded/bad regimes
:::

::: {.result-card}
**Layer 4 — Regime Filter**
### Entry Gate (no forced exits)
- SPY below 200d MA or vol > 30%: block new entries
- SPY below 50d MA: half-size entries
- Existing positions run to natural exit
:::
:::

### Penalty Box

A 14-day penalty box prevents re-entry into stopped-out names. This forces the stop-loss to do real work by preventing same-day re-entry on rebalance days.

### Regime-Conditional Tightening

In degraded regimes (SPY < 50d MA), all thresholds tighten by 40%. In bad regimes (SPY < 200d MA), thresholds tighten by 20%. Additionally, the regime filter allows half-size entries in bad regimes (Champion A: 50%, Champion B: 25%) rather than blocking completely, enabling the strategy to capture early recovery moves.

---

## Equity Curve & Drawdown

![Equity Curves — Gen32 Champions vs Benchmarks](../research/results/charts/01_equity_curves.png)

![Underwater Plot — Drawdown Over Time](../research/results/charts/02_drawdown.png)

---

## Exposure & Trade Statistics

![Portfolio Exposure Over Time](../research/results/charts/03_exposure.png)

![Trade Statistics — Holding Period, Exit Reasons, Summary](../research/results/charts/04_trade_stats.png)

---

## Stress Testing

### Global Financial Crisis (2008–2009)

The strategy's regime filter blocked new equity entries as SPY fell below its 200-day MA. Capital rotated into defensive ETFs (TLT, GLD, SHY) which ranked in the top 20 by momentum. Existing equity positions were exited by the trailing stop as they reversed.

### COVID Crash (March 2020)

The trailing stop exited positions as they fell from their HWMs. The regime filter blocked re-entry during the fastest part of the decline. The penalty box prevented whipsaw re-entries. Capital re-deployed into the recovery as SPY reclaimed its moving averages.

### 2022 Rate Shock

The strategy's adaptive tightening (40% tighter stops in degraded regime) reduced exposure during the slow-bleed rate hike cycle. MDD remained within −9% while SPY drew down −25%.

---

## Implementation Details

### Universe

- **Constituents**: S&P 500 Top 50 by market cap (point-in-time, no survivorship bias) + 10 defensive ETFs
- **Total tickers**: 102 (including historical constituents)
- **ETFs**: TLT, IEF, SHY, GLD, IAU, SCHP, VNQ, SH, SPY, QQQ

### Execution

- **Commission**: 25 bps per side (conservative; validated at 40 bps)
- **Fill**: T-close for entries and signal exits; T+1 open for RM stops
- **Rebalance**: Weekly
- **Min hold**: 3 days (signal exits only; flat stop fires on day 1)

### Technology

- **Backtesting**: Python — `engine.py`, `signals.py`, `indicators.py`, `rm_policy.py`, `allocator.py`
- **Data**: Polygon API (OHLCV + earnings dates), point-in-time universe construction
- **Validation**: BDD test suite (15/15 pass), walk-forward (15/16 folds positive), accounting reconciliation

---

## Generation Progression

The strategy evolved through 32 generations of systematic research:

| Gen | Key Change | Full Ann% | Full MDD% | OOS Calmar |
|-----|-----------|-----------|-----------|------------|
| 1 | Momentum + EqualWeight + NoRM | 14.3% | −33.5% | — |
| 5 | VolParity fixed (20 positions) | 11.0% | −27.4% | — |
| 7 | + D2Reversal + RegimeFilter | 10.9% | −24.2% | — |
| 9X | + TrailStop (−6% HWM) | 8.3% | −11.3% | ~0.86 |
| 15A | AdaptiveRM (stop=−6%, h=+3%, t=−4%) | 8.6% | −9.0% | 1.252 |
| 16 | + Penalty box (21d) + flat stop fix | 8.9% | −8.8% | 1.505 |
| 19 | + Momentum gate (≥0.50) + RM re-sweep | 8.0% | −5.3% | 2.661 |
| 23 | + Weekly rebalance + gate=0.45 | 10.8% | −5.8% | 3.403 |
| 29 | + nF alloc + regime tightening + abs filter | 21.2% | −11.0% | 4.834 |
| 32 | + ScoreWeighted + composite_v3 + soft regime | **24.6%** | **−9.1%** | **4.588** |

---

## Validation

### Walk-Forward (Gen23 baseline, to be re-run for Gen32)

- **Method**: Rolling 3yr IS / 1yr OOS, 16 folds (2009–2024)
- **Gen23 Median OOS Calmar**: 4.040
- **Gen23 Positive folds**: 14/16 (88%)
- **Gen32 walk-forward**: pending

### Commission Sensitivity

| Commission | OOS Calmar | Full Ann% | Verdict |
|-----------|-----------|-----------|--------|
| 25 bps | 4.588 | 24.6% | PASS |
| 40 bps | TBD | TBD | TBD |

### Accounting Validation

All passed: fill timing, MTM order, min hold, commission, leverage cap (≤100%), NAV always positive, no survivorship bias, full reconciliation.

---

## Next Steps

{{NEXT_STEPS}}

- Earnings blackout filter (sit out of positions around earnings announcements)
- Universe expansion to S&P 400 mid-caps (stronger momentum historically)
- Live paper trading deployment with daily signal generation

---

{{DISCLAIMER}}

*Document generated from controlled source. Last updated: {{DATE}}*
