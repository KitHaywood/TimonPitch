# Mario & Pacman Strategy: The Full Story

> **⚠️ CORRECTION (Feb 2025)**: A post-audit found 5 critical backtest bugs that inflated all
> performance numbers in Sections 8–16. The headline "200,013% / Sharpe 2.40" was caused by
> (1) exit-day PnL omission, (2) inverted short-side RM, (3) drawdown halt masking,
> (4) same-bar signal-and-fill data leak, and (5) exit-hysteresis leverage.
> **Corrected results** (25bps, T+1 fill, all bugs fixed): **Pacman-only + Salami V2,
> inner=30, outer=250 → Sharpe 0.56, +5.0% ann, -18.7% max DD, 596 trades.**
> See [Section 17: Post-Audit Corrected Results](#part-17-post-audit-corrected-results)
> and `BACKTEST_AUDIT_FINDINGS.md` for full details.

How two complementary trading signals evolved from broken polynomial fits to a combined system. After a thorough audit, the **Pacman-only signal** proved to be the real workhorse: **Sharpe 0.56**, **-18.7% max drawdown**, 83.6% win rate at 25bps commission over 22 years on the rolling S&P 500 Top 10.

This document traces the *actual experimental journey* across three codebases:
- `rust_src/adaptive_mario/` — the production polynomial-fit engine
- `mario_search/signal_lab/` — the Rust EMA-based signal harness
- `mario_search/comb_signal_lab/` — the Python combined Mario+Pacman portfolio

---

## Table of Contents

1. [Part 1: The Core Hypothesis — Derivatives as Signals](#part-1-the-core-hypothesis)
2. [Part 2: The Original Mario and Why It Failed](#part-2-the-original-mario-and-why-it-failed)
3. [Part 3: Basis Function Exploration](#part-3-basis-function-exploration)
4. [Part 4: The Kappa Breakthrough](#part-4-the-kappa-breakthrough)
5. [Part 5: The Churn Problem and RM-Only Exits](#part-5-the-churn-problem-and-rm-only-exits)
6. [Part 6: The Micro-Trail Breakthrough](#part-6-the-micro-trail-breakthrough)
7. [Part 7: Commission Reality Check](#part-7-commission-reality-check)
8. [Part 8: Signal Lab — A Fresh Start with EMA Derivatives](#part-8-signal-lab)
9. [Part 9: Cross-Sectional Ranking — The Real Winner](#part-9-cross-sectional-ranking)
10. [Part 10: The PACMAN Indicator](#part-10-the-pacman-indicator)
11. [Part 11: Combined Strategy — Mario XSec + Pacman](#part-11-combined-strategy)
12. [Part 12: Results and Current Status](#part-12-results-and-current-status)
13. [Part 13: The Allocation Discovery -- Salami V2](#part-13-the-allocation-discovery)
14. [Part 14: Multi-Scale MACD Ensemble](#part-14-multi-scale-macd-ensemble)
15. [Part 15: Multi-Scale Pacman Ensemble](#part-15-multi-scale-pacman-ensemble)
16. [Part 16: Year-by-Year Performance](#part-16-year-by-year-performance)
17. [Part 17: Post-Audit Corrected Results](#part-17-post-audit-corrected-results) ⚠️

---

## Part 1: The Core Hypothesis — Derivatives as Signals

![d1 d2 Indicators](charts/chart4_d1_d2_indicators.png)

**Premise**: Price turning points can be detected by monitoring the *derivatives* of price with respect to time.

| Indicator | Symbol | What It Measures |
|-----------|--------|------------------|
| **d₁** (velocity) | $f'(1)$ | Price momentum — is the trend up or down? |
| **d₂** (acceleration) | $f''(1)$ | Curvature — is the trend *changing*? |
| **κ** (kappa) | $\frac{d_2}{(1+d_1^2)^{1.5}}$ | Scale-invariant curvature — geometric "bendiness" |

The core insight: when d₂ is high (strong curvature) while d₁ is near zero (trend just starting), a reversal may be beginning. The challenge is *how to estimate these derivatives reliably*.

### 1.1 The d₁/d₂ Quadrants

![Signal Interpretation](charts/chart6_signal_interpretation.png)

The d₁/d₂ combination maps to four market regimes:
- **d₁ > 0, d₂ > 0**: Uptrend accelerating → **Strong Long**
- **d₁ > 0, d₂ < 0**: Uptrend decelerating → Hold / Reduce
- **d₁ < 0, d₂ < 0**: Downtrend accelerating → **Strong Short**
- **d₁ < 0, d₂ > 0**: Downtrend decelerating → Potential turn (caution)

### 1.2 Two Approaches to Estimating Derivatives

The project explored two fundamentally different ways to compute d₁ and d₂:

| Approach | Method | Codebase | Status |
|----------|--------|----------|--------|
| **Polynomial fit** | Fit curve to rolling window, evaluate $f'(1)$ and $f''(1)$ | `rust_src/adaptive_mario/` | Production (realtime) |
| **EMA-based** | MACD-style: d₁ = fast_EMA − slow_EMA, d₂ = d₁ − EMA(d₁) | `comb_signal_lab/combined_analysis.py` | Best backtest results |

Both produce the same conceptual outputs (d₁, d₂, κ) but via very different mathematics. The polynomial approach went through a painful evolution (Parts 2–7). The EMA approach, explored later in signal_lab (Part 8), proved simpler and more effective for cross-sectional ranking.

---

## Part 2: The Original Mario and Why It Failed

### 2.1 The Polynomial Fitting Approach

![E2 Basis Problem](charts/chart1_e2_basis_problem.png)

The original Mario fits a smooth curve through recent prices and reads off its derivatives at the current bar:

$$f(x) = \sum_{k=0}^{n} a_k \cdot B_k(x), \quad x \in [0, 1]$$

**Process** (implemented in `rust_src/src/basis.rs` and `signal_lab/src/signals/polynomial.rs`):
1. Take last `window_size` prices ending at the current bar
2. Normalize time axis to [0, 1] where **x = 1 is the current bar**
3. Normalize prices via min-max scaling to [-1, 1]
4. Fit polynomial via least squares
5. Extract d₁ = f'(1) and d₂ = f''(1) at the **right boundary**

**Critical detail**: We evaluate at **x = 1** (the right edge), not x = 0 or the midpoint. This is because we want the derivative *now*, at the most recent bar.

### 2.2 The E2 Basis Flaw

The original "E2" basis function was:

$$f_{E2}(x) = a_0 + a_1 x + a_2 (x-1)^2$$

**The fatal problem** at x = 1 (where we evaluate):
- $(x-1)^2 \big|_{x=1} = 0$ → the curvature term contributes **nothing** to the function value
- $\frac{d}{dx}(x-1)^2 \big|_{x=1} = 2(x-1)\big|_{x=1} = 0$ → its derivative is also **zero**

**Result**: d₁ = a₁ (just the linear coefficient), d₂ = 2a₂ (a constant). We were trying to detect *local* curvature using a basis with **no local information at the evaluation point**.

### 2.3 Experimental Evidence: E2 Is Dead

All E2-based experiments produced negative Sharpe ratios:

| Experiment | Basis | Modification | Sharpe | Verdict |
|------------|-------|--------------|--------|---------|
| PF-106 | E2 | raw baseline | −1.82 | [X] |
| PF-107 | E2 | dual-point α=0.7 | −2.71 | [X] Worse |
| PF-109 | E2 | integrated δ=0.1 | −3.01 | [X] Worse |
| PF-111 | E2 | dual-point + kappa | −0.23 | [X] 2x trades |

**Conclusion**: No amount of indicator modification can salvage a fundamentally broken basis. The problem is structural, not parametric.

### 2.4 The Original Entry Logic

The original strategy used a "gate trigger" entry:

```
ENTRY (long): |d₁| < τ₁  AND  d₂ > τ₂
EXIT:  d₁ crosses through epsilon band
```

**Plain English**: Enter when curvature is high while momentum is near zero (catching the turn early). Exit when momentum crosses a band.

**Problem**: This gate is extremely restrictive. With long windows (W=800+), d₁ fluctuates at fine scale, so the |d₁| < τ₁ condition is almost never satisfied when d₂ is also high. Result: ~1–2% exposure, ~22 trades per run.

### 2.5 The IS/OOS Structure and Its Weakness

The original approach used chained in-sample/out-of-sample optimization:

```
┌──────────────────────────────────────────────┐
│  IS Window (500 bars)  │  OOS Window (250)  │
│  ← Optimize params →   │  ← Trade →         │
└──────────────────────────────────────────────┘
```

Across 156 portfolios (1,809 observations), IS→OOS correlation was **r = 0.177**. 42% of positive IS results failed OOS — classic overfitting.

---

## Part 3: Basis Function Exploration

With E2 dead, the project explored a wide range of alternative basis functions. The audit harness (`scripts/mario_audit.py`) tested each basis across a basket of symbols (AAPL, FXI, GLD, TLT).

### 3.1 The Basis Zoo

![Legendre Solution](charts/chart2_legendre_solution.png)

| Basis | Form | d₁(1) | d₂(1) | Verdict |
|-------|------|-------|-------|---------|
| **E2** | $a_0 + a_1 x + a_2(x-1)^2$ | $a_1$ only | $2a_2$ (const) | [X] Dead |
| **A** (legacy sinusoid) | $a_0 + a_1 x + a_2(1-x)\sin(2\pi x)$ | $a_1$ | $-4\pi a_2$ | [!] Weak at boundary |
| **E1** (end-supported) | $a_0 + a_1 x + a_2 x(1-x)\sin(2\pi x)$ | $a_1$ | $-4\pi a_2$ | [!] Better for GLD/TLT |
| **E3a** (Legendre deg-3) | $\sum_{i=0}^{3} c_i P_i(x)$ | $2c_1+6c_2+12c_3$ | $12c_2+60c_3$ | [OK] Full mix |
| **T5** (Hermite) | $\sum a_k h_k(x)$ | $a_3$ directly | $6a_0+2a_1-6a_2+4a_3$ | [OK] Explicit endpoint |

The key insight: **Legendre and Hermite polynomials provide non-trivial derivatives at x=1** because all coefficients contribute to the boundary values, not just one.

### 3.2 Shifted Legendre Polynomials (The Winner)

The first four shifted Legendre polynomials on [0,1]:

| Term | Function | Interpretation |
|------|----------|----------------|
| P₀ | 1 | Mean level |
| P₁ | 2x−1 | Linear trend |
| P₂ | 6x²−6x+1 | Quadratic curvature |
| P₃ | 20x³−30x²+12x−1 | Cubic inflection |

**Derivatives at x = 1:**

$$d_1 = f'(1) = 2c_1 + 6c_2 + 12c_3$$
$$d_2 = f''(1) = 12c_2 + 60c_3$$

**Why this works**: Every coefficient contributes to both d₁ and d₂. The orthogonality of Legendre polynomials means coefficients are statistically independent — trend information doesn't leak into curvature.

### 3.3 Z-Score Normalization

![Z-Score Normalization](charts/chart7_zscore_normalization.png)

Raw d₂ values vary wildly across symbols and time periods. **Z-score normalization** with a short lookback proved essential:

$$z_{d_2} = \frac{d_2 - \mu_{d_2}}{\sigma_{d_2}}$$

| Z-Score Window | Sharpe | Finding |
|----------------|--------|---------|
| z3 | 0.73 | Good |
| **z5** | **0.97** | **Peak** |
| z7 | 0.77 | Good |
| z20 | 0.68 | Weaker |

**Plain English**: "Is today's curvature unusual compared to the last 5 readings?" works better than any fixed threshold.

### 3.4 Entry Rule Evolution: gate_trigger → and_threshold

![Entry Rule Comparison](charts/chart5_entry_rule_comparison.png)

![Adaptive Thresholds](charts/chart8_adaptive_thresholds.png)

The original `gate_trigger` (|d₁| < τ₁ AND d₂ > τ₂) was replaced by `and_threshold`:

```
and_threshold:  d₁ > τ₁  AND  d₂ > τ₂
                ↑ momentum positive    ↑ curvature high
```

**Why it wins**: Instead of requiring momentum near zero (catching the exact inflection), it requires momentum *confirmation* — the trend has started AND is accelerating. This:
- Filters false inflection signals
- Stays in trades longer (d₁ remains positive during trends)
- Works with kappa normalization (which needs d₁ in its formula)

| Rule | Condition | Sharpe | Trades |
|------|-----------|--------|--------|
| `gate_trigger` | \|d₁\| < τ₁ AND d₂ > τ₂ | −0.61 | 541 |
| **`and_threshold`** | d₁ > τ₁ AND d₂ > τ₂ | **0.92** | 900 |

---

## Part 4: The Kappa Breakthrough

![Kappa Normalization](charts/chart3_kappa_normalization.png)

### 4.1 The Problem with Raw d₂

Raw second derivative d₂ = f''(1) conflates curvature with price scale:
- A 10% price swing with gentle curvature → large d₂
- A 1% swing with the same "bendiness" → small d₂
- High-volatility regimes produce false signals

### 4.2 Kappa: Scale-Invariant Curvature

The **kappa** transformation uses the geometric curvature formula:

$$\kappa = \frac{f''(1)}{(1 + f'(1)^2)^{3/2}} = \frac{d_2}{(1 + d_1^2)^{1.5}}$$

This is computed in every signal generator in signal_lab (see `ema.rs:101`, `polynomial.rs:189`, `types.rs:68`):

```rust
let kappa = d2 / (1.0 + d1 * d1).powf(1.5);
```

**Properties**:
- **Scale-invariant**: Works across different volatility regimes
- **Bounded**: |κ| ≤ |d₂| always
- **Geometrically principled**: Measures actual curve bendiness, not raw acceleration

### 4.3 Kappa vs Raw: The Numbers

| Mode | Entry Rule | Sharpe | Trades | Commission |
|------|------------|--------|--------|------------|
| raw | gate_trigger | −0.61 | 541 | $79k |
| **kappa** | **and_threshold** | **0.92** | 900 | $212k |
| raw | and_threshold | 0.00 | 0 | $0 (no trades!) |

**Critical finding**: Raw d₂ with `and_threshold` produced **zero trades** — raw values are too noisy to satisfy both conditions simultaneously. Kappa normalization makes the indicator usable. The combination of `kappa + and_threshold` is the **only** combination that produces both meaningful exposure AND positive Sharpe.

---

## Part 5: The Churn Problem and RM-Only Exits

### 5.1 The Indicator Exit Trap

![Churn Problem](charts/chart9_churn_problem.png)

![Stop Loss](charts/chart17_stop_loss.png)

The original exit logic used indicator-based exits:

```
EXIT: |d₁| crosses through epsilon band
```

**Problem**: d₁ fluctuates bar-to-bar. Tight epsilon bands caused rapid cycling:
- Entry on bar T → Exit on bar T+1 (d₁ crossed band) → Re-entry T+2 → Exit T+3...

This created **thousands of trades** and massive commission drag.

| Exit Mode | Sharpe | Trades | Commission | Verdict |
|-----------|--------|--------|------------|---------|
| eps=0.5 (tight) | −1.2 | 10,000 | $1.3M | [X] Churn |
| eps=2.0 (loose) | 0.83 | 840 | $100k | [!] Better |
| **eps=999 (RM-only)** | **0.92** | 900 | $120k | [OK] Best |

### 5.2 Solution: RM-Only Exits

Setting `MARIO_EXIT_D1_EPS=999` effectively disables indicator exits. Positions are held until:
- **Stop-loss** triggers (downside protection)
- **Trailing stop** triggers (lock in gains)
- **Indicator reversal** (d₂ flips sign completely)

**Why this works**: The polynomial fit is good at detecting *entry timing* (curvature rising) but poor at detecting *exit timing* (d₁ is too noisy bar-to-bar).

### 5.3 The RM State Machine

![Trailing Stop](charts/chart18_trailing_stop.png)

```
              ┌──────────┐
              │   Live   │◄──────────────┐
              └────┬─────┘               │
           ┌───────┴───────┐             │
           ▼               ▼             │
      [stop-loss]     [trail exit]       │
           │               │             │
           ▼               ▼             │
      ┌─────────┐    ┌──────────┐        │
      │ Loiter  │    │ 50% Alloc│────────┘ (HWM recovery)
      └─────────┘    └──────────┘
```

| Parameter | Symbol | Meaning |
|-----------|--------|---------|
| Stop-loss | S | Exit if spell PnL drops below this |
| Hurdle | H | PnL threshold to activate trailing stop |
| Trail | T | Distance below peak to trigger trail exit |
| Loiter | L | Bars to sit out after stop-loss |

### 5.4 The Half-Allocation Innovation

![Loiter Mechanism](charts/chart19_loiter_mechanism.png)

When the trailing stop triggers, instead of full exit, the strategy **reduces to 50% allocation**:

1. Trail breached → Reduce position to 50%
2. HWM recovery → Restore to 100%
3. Indicator exit → Exit at current level
4. Stop-loss at 50% → Full exit → Loiter

**Why**: Trail breaches often recover. Full exit locks in a loss; 50% reduction preserves upside.

---

## Part 6: The Micro-Trail Breakthrough

### 6.1 The Calibration Insight

![Micro-Trail Calibration](charts/chart10_micro_trail.png)

![Kelly Criterion](charts/chart20_kelly_criterion.png)

**Critical discovery**: The original hurdle/trail thresholds were **massively miscalibrated**.

| Metric | Old Config | New Config |
|--------|------------|------------|
| Hurdle | 2% | **0.1%** |
| Trail | 1% | **0.05%** |
| Avg trade return | ~0.25% | ~0.25% |
| Hurdle as multiple of avg trade | 8× (never triggers) | **0.4×** (frequently triggers) |

With avg trade return ~0.25%, a 2% hurdle is almost never reached. A 0.1% hurdle activates the trailing mechanism on most trades, locking in small gains repeatedly.

### 6.2 How Micro-Trail Works

1. **Enter** on curvature signal
2. **Hit 0.1% hurdle** within ~1–2 bars (most trades)
3. **Trail activates** → lock in gains as price rises
4. **Trail breach** → reduce to 50% allocation
5. **HWM recovery** (33% of the time) → restore to 100%
6. **Repeat** → compound small gains rapidly

### 6.3 Validated Performance

| Period | No RM Sharpe | H0.1%/T0.05% Sharpe | No RM Return | Micro-Trail Return | B&H Return |
|--------|-------------|---------------------|--------------|-------------------|------------|
| **2023** | 0.90 | **2.32** | 28% | **75%** | 103% |
| **2024 (OOS)** | 0.37 | **1.81** | 19% | **75%** | 66% [OK] |
| **2021-22 (crash)** | 0.08 | **1.62** | 1% | **174%** | −16% [OK][OK] |
| **Full 10Y** | 0.58 | **1.52** | 832% | **6,415%** | 5,315% [OK] |

**Beats B&H on 3 of 4 periods**, including the hard 2021–22 drawdown. Max drawdown ~8% vs ~50%+ for B&H.

---

## Part 7: Commission Reality Check

### 7.1 The Rude Awakening

![Commission Impact](charts/chart11_commission_impact.png)

![Risk Math](charts/chart21_risk_math.png)

All prior micro-trail results were generated **without commission**. At 15 bps retail commission, the short-window (W=300) micro-trail configs **lose money** (Sharpe −1.32, −98% return).

### 7.2 The Rust Performance Fix

The backtest was 9.2s/run due to three O(n²) bugs:
1. **Percentile sorts** on entire growing history every bar → capped to rolling 2000 window
2. **Per-bar matrix-vector multiply** with heap allocs → precomputed weight vectors
3. **Per-bar volatility Vec allocation** → single-pass log-return precompute

**Result**: 9.2s → 0.066s per backtest (**140× speedup**), enabling full parameter sweeps.

### 7.3 Long Windows Survive Commission

| Window | Sharpe (0bps) | Sharpe (15bps) | Avg Hold | Trades |
|--------|---------------|----------------|----------|--------|
| 300 | +0.58 | −1.32 | 6 hrs | 9,669 |
| 500 | +0.12 | −0.07 | 15 hrs | 1,114 |
| **800** | +0.50 | **+0.43** | **23 days** | 239 |
| 1000 | +0.63 | +0.13 | 27 days | 130 |

Longer windows → slower signals → fewer trades → less commission drag. W=800 is the sweet spot.

### 7.4 Walk-Forward OOS Validation (W=800, 15bps)

8-year rolling WFO with **hillock centroid** parameter selection (median of top-10% neighbourhood, not singleton peak):

| Year | OOS Sharpe | Trades | Selected Config |
|------|-----------|--------|-----------------|
| 2018 | −0.178 | 85 | W=800 D2=0.5 D1=0.90 |
| 2019 | +0.270 | 82 | W=800 D2=0.5 D1=0.90 |
| 2020 | **+1.079** | 84 | W=800 D2=0.5 D1=0.95 |
| 2021 | **+0.819** | 75 | W=800 D2=0.5 NO_RM |
| 2022 | −0.578 | 81 | W=800 D2=0.5 NO_RM |
| 2023 | +0.178 | 95 | W=800 D2=0.5 NO_RM |
| 2024 | **+0.599** | 98 | W=800 D2=0.5 NO_RM |
| 2025 | +0.358 | 99 | W=800 D2=0.5 NO_RM |
| **AVG** | **+0.319** | 699 | **6 of 8 years positive** |

**Key findings**:
- Genuine OOS alpha: +0.319 avg Sharpe across 8 years, 10 symbols, 15bps
- W=800 and D2=0.5 selected **every year** — remarkably stable
- RM regime shift: H6/T1.5/S-6 for 2018–2020, then NO_RM from 2021 onward
- Works on equities (8/10 positive), fails on bonds (TLT −0.47)
- 2022 is the Achilles heel — long-only with no bear-market shutoff

### 7.5 What Didn't Work

Several approaches were tried and **benched** after the WFO baseline:

| Experiment | Result | Status |
|------------|--------|--------|
| Calmar objective (instead of Sharpe) | Identical params selected | Benched |
| Multi-timeframe fusion (W=300/500/800) | All modes worse than W=800 alone (binary signal fusion) | Benched — but see §14: continuous d₂ blending succeeds |
| Regime filter (VIX > 30, SPY < 200-DMA) | Hurt returns — too blunt | Benched |
| Kelly sizing (scale by signal strength) | Hurt returns — d₂ magnitude ≠ quality | Benched |

**Conclusion**: The W=800 single-window polynomial Mario is a genuine but modest alpha source (+0.319 Sharpe). The 2022 problem is fundamental to long-only trend-following. The real breakthrough came from a different direction entirely: **signal_lab**.

---

## Part 8: Signal Lab — A Fresh Start with EMA Derivatives

While the polynomial Mario was being refined in Rust, a parallel effort in `mario_search/signal_lab/` asked: **what if we estimate d₁/d₂ differently?**

### 8.1 EMA-Based Derivatives

![Signal Blending](charts/chart22_signal_blending.png)

Instead of polynomial fitting, signal_lab uses **EMA differences** (MACD-style).

Two implementations exist:

**Rust (`signal_lab/src/signals/ema.rs`)** — normalised, used for per-symbol signal generation:
```rust
d1 = (fast_ema - slow_ema) / slow_ema;   // Velocity (price-normalised)
d2 = d1 - prev_d1;                        // Acceleration (simple Δd1)
kappa = d2 / (1.0 + d1 * d1).powf(1.5);  // Curvature
```

**Python (`comb_signal_lab/combined_analysis.py`)** — unnormalised MACD histogram, used for all combined backtest results:
```python
# From combined_analysis.py :: compute_d2_mario()
d1 = ema_fast - ema_slow              # Velocity (raw difference)
d2 = d1 - compute_ema(d1, signal)     # Acceleration (MACD histogram)
```

The Python version differs in two ways: (1) d1 is the **raw** EMA difference, not divided by `slow_ema`, and (2) d2 is `d1 − EMA(d1, signal)` (the MACD histogram), not simple `Δd1`. The MACD histogram smooths the acceleration estimate via the signal EMA, reducing bar-to-bar noise. **All results in Parts 9–15 use the Python implementation.**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| fast | 15 | Fast EMA period |
| slow | 26 | Slow EMA period |
| signal | 9 | Signal-line EMA (smooths d1 for d2) |

**Why EMA works better for ranking**: Polynomial fits are sensitive to window size and basis choice. EMA derivatives are smooth, stationary, and comparable across symbols — ideal for cross-sectional comparison.

### 8.2 The Signal Generator Trait

Signal_lab implements a `SignalGenerator` trait (`src/signals/mod.rs`) with multiple estimators:

| Signal | Description | Best Use |
|--------|-------------|----------|
| **EMA** | MACD-style d1/d2 | **Best** — Cross-sectional ranking |
| **Polynomial** | Classic Mario fit at x=1 | Baseline comparison |
| **Kalman** | State-space [price, velocity, accel] | Smooth but slow |
| **ROC** | Rate of change + Δ | Simple but noisy |
| **Adaptive** | Rolling percentile thresholds on any signal | Regime adaptation |

### 8.3 Adaptive Thresholds

The `AdaptiveSignal` wrapper (`src/signals/adaptive.rs`) replaces fixed thresholds with rolling percentiles:

$$\theta_t = Q_q\left( |d_2|_{t-L:t} \right)$$

Where q = 0.80 (80th percentile) and L = 500 bars. This auto-calibrates to the current volatility regime.

| Signal | q | Sharpe | Ann% | MDD% |
|--------|---|--------|------|------|
| EMA(12/26/9) | 0.70 | 0.42 | 11.2% | 48.3% |
| **EMA(12/26/9)** | **0.80** | **0.71** | **19.4%** | **35.7%** |
| EMA(12/26/9) | 0.90 | 0.48 | 12.3% | 42.1% |

### 8.4 Daily Bars Beat Hourly

Aggregating hourly bars to daily reduced noise and improved Sharpe from 0.71 → 0.91 with the same parameters. After a full parameter sweep (225 configs), the best was **EMA(15/26/9) q=80%** with Sharpe 1.07.

---

## Part 9: Cross-Sectional Ranking — The Real Winner

### 9.1 The Key Insight

![Cross-Sectional Ranking](charts/chart13_cross_sectional_ranking.png)

![Allocation](charts/chart23_allocation.png)

Absolute thresholds require calibration. **Cross-sectional ranking** sidesteps this entirely:

> Instead of asking "Is AAPL's d₂ high enough?", ask "Is AAPL's d₂ higher than its peers?"

### 9.2 How It Works

At each time t, for universe U = {s₁, ..., sₙ}:

1. Compute d₂ for each symbol using EMA(15/26/9)
2. Rank symbols by d₂ (highest = rank 1)
3. Go long top quantile (e.g., top 25–33%)
4. **Stability filter**: Only trade if symbol stays in top quantile for N consecutive days

Implementation in `signal_lab/src/signals/cross_sectional.rs`:

```rust
// Sort symbols by d2, highest first
ranked.sort_by(|a, b| b.1.partial_cmp(a.1).unwrap());
let top_cutoff = (n as f64 * self.top_quantile).ceil() as usize;

// Stability: only signal if in top for stability_days consecutive days
if *top_count >= self.stability_days {
    Signal::Long
}
```

### 9.3 Why Stability Matters

Without stability, ranks churn daily:
- Day 1: AAPL rank 1 → Long AAPL
- Day 2: AAPL rank 4 → Exit AAPL
- Day 3: AAPL rank 2 → Long AAPL again

With stability = 2 days, a symbol must stay in the top quantile for 2+ consecutive days before entry. This dramatically reduces false signals and transaction costs.

### 9.4 Results: Fixed Universe (8 Symbols, 10 Years)

| Config | Sharpe | Ann% | MDD% | Trades |
|--------|--------|------|------|--------|
| XSec(top=20%, stab=1d) | 1.78 | 7.9% | 2.8% | 369 |
| **XSec(top=25%, stab=2d)** | **2.43** | **10.8%** | **2.1%** | 273 |
| XSec(top=33%, stab=1d) | 2.86 | 15.9% | 2.1% | 431 |

**Sharpe 2.4–2.9** vs ~1.0 for absolute signals. Max drawdown **2.1%** vs 27% for adaptive EMA.

### 9.5 Realistic Test: Rolling S&P 500 Top 10 (22 Years)

![Equity Curves](charts/chart24_equity_curves.png)

The Python implementation in `signal_lab/rolling_snp_analysis.py` tests on the **actual S&P 500 top 10 by market cap**, rebalanced annually (2003–2026, including GFC):

| Config | Sharpe | Ann% | MDD% | Avg Exposure | Avg Positions |
|--------|--------|------|------|-------------|---------------|
| **XSec(top=25%, stab=1d)** | **1.86** | 11.6% | **12.0%** | 18.8% | 2.00 |
| XSec(top=33%, stab=1d) | 1.82 | 12.4% | 12.8% | 21.8% | 2.43 |

**GFC survival**: Only 12.8% max drawdown during 2008–2009 vs 37% for B&H.

### 9.6 The Trade-Off

Cross-sectional **sacrifices absolute return for risk control**:
- In bull markets (2020–2021), B&H massively outperforms
- In drawdowns (2022), XSec loses far less
- Sharpe 1.82 vs 1.02 (1.8× better over 22 years)
- But 12.4% annual vs 19.8% for B&H

This is where Pacman comes in — to boost exposure and absolute return.

---

## Part 10: The PACMAN Indicator

### 10.1 Concept: The Jaws

![PACMAN Concept](charts/chart12_pacman_concept.png)

Think of Pacman as a **crocodile's jaws**. The upper and lower bands form the mouth; the *angle* of the jaw tells you trend strength. Where Mario detects *turns* (curvature), Pacman detects *sustained trends* (are the jaws opening wider than usual?).

### 10.2 How It Works (Two-Stage Calculation)

Implementation in `combined_analysis.py::compute_pacman_indicator()`:

**Stage 1 -- Inner Window (50 bars): Measure the jaw angle**

Take 50 days of log prices, scale them to [-1, 1] within the window's own high-low range, then fit a linear regression. The **slope** of that regression is the jaw angle -- how steeply price is rising or falling *relative to its own recent range*.

```python
y = np.log(np.maximum(prices, 1e-10))      # Log prices
y_scaled = 2.0 * (y - lo) / (hi - lo) - 1  # Scale to [-1, 1]
slope = linear_regression_slope(y_scaled)    # Jaw angle
```

The [-1, 1] scaling is important: it makes the slope comparable across symbols and time periods regardless of absolute price level.

**Stage 2 -- Outer Window (150 bars): Is this jaw angle *unusual*?**

Collect the last 150 slope readings and compute an **exponentially-weighted z-score**:

```python
weights = np.exp(np.linspace(0.5, 1.0, outer_window))  # Recent ~1.65x heavier
wm = np.dot(weights, slopes) / weight_sum               # Weighted mean slope
ws = np.dot(weights, (slopes - wm)**2) / weight_sum     # Weighted variance
indicator = wm / sqrt(ws)                                # Z-score
```

This is essentially an EMA-style z-score: "how many (weighted) standard deviations is the current mean slope from zero, giving more weight to recent history?"

| Component | What it is | Plain English |
|-----------|-----------|---------------|
| **wm** (weighted mean) | Exp-weighted average of recent slopes | "Which way are the jaws pointing, on average?" |
| **ws** (weighted std) | Exp-weighted volatility of slopes | "How much have the jaws been wobbling?" |
| **wm / sqrt(ws)** | Self-normalizing z-score | "Are the jaws opening *more than usual*?" |

The self-normalization means a slope of +0.5 in a calm market (low ws) produces a stronger signal than +0.5 in a choppy market (high ws). This is the same principle as kappa normalization in Mario -- scale-invariance.

### 10.3 Pacman Signal Generation

![PACMAN Signal](charts/chart15_pacman_signal.png)

Entry uses **quantile-based adaptive thresholds** (60th percentile of historical indicator values):

```python
threshold = indicators.expanding(min_periods=50).quantile(0.6)
if indicator > threshold:
    signal = LONG
```

### 10.4 Pacman Risk Management (from PF-4)

![Pacman Adaptation](charts/chart14_pacman_adaptation.png)

![PACMAN Math](charts/chart16_pacman_math.png)

The Pacman RM mirrors the production PF-4 configuration, adapted from hourly to daily:

| Parameter | Hourly (PF-4) | Daily (Adapted) | Conversion |
|-----------|---------------|-----------------|------------|
| Inner Window | 400 | 50 | ÷8 hours |
| Outer Window | 1200 | 150 | ÷8 hours |
| Stop Loss | −4% | −4% | Same |
| Trailing Stop | 1.5% | 1.5% | Same |
| Hurdle | 9% | 9% | Same |
| Loiter | 48 bars | 6 days | ÷8 hours |

**Key adaptation lesson**: The initial daily Pacman showed only 5% annualized (vs production's 22%) because of:
1. Wrong windows (10/25 instead of 50/150)
2. Missing log prices (`use_log=True`)
3. No risk management
4. Fixed threshold instead of quantile-based

---

## Part 11: Combined Strategy — Mario XSec + Pacman

### 11.1 Why Combine?

![Strategy Metrics](charts/chart25_strategy_metrics.png)

Mario XSec and Pacman are **complementary**:

| Property | Mario XSec | Pacman |
|----------|-----------|--------|
| Signal type | Relative (cross-sectional rank) | Absolute (trend strength) |
| Detects | Turns / acceleration | Sustained trends |
| Exposure | Low (~20%) | Higher (~40%) |
| Strength | Drawdown control | Absolute return |

Combining them via **union** (trade on either signal) captures both turn-detection and trend-following opportunities.

### 11.2 The Combined Engine

Implementation in `combined_analysis.py::CombinedStrategyEngine`:

```
For each trading day:
  1. Mario: Rank symbols by d2, apply stability filter -> mario_longs
  2. Pacman: Check indicator vs threshold -> pacman_longs
  3. Blend (union): combined_longs = mario_longs | pacman_longs
  4. Sort by conviction (double-signal first), hard-cap at 5
  5. Exit any held position whose signal has dropped out
  6. Rebalance surviving + new positions to equal weight
  7. Risk management: stop-loss, trailing stop, loiter
```

> **Note**: Steps 1–2 describe the base single-scale mode. With multi-scale blending (Parts 14–15), Mario d₂ and Pacman indicators are each computed at 5 scales and blended before ranking. In `rank_avg` mode, both strategies use cross-sectional ranking instead of absolute thresholds. Step 6 also varies by allocation mode (EW vs Salami V2, see Part 13).

### 11.3 Blend Modes

| Mode | Logic | Use Case |
|------|-------|----------|
| **union** | Trade on either signal | **Default** -- max exposure |
| intersection | Trade only when both agree | Conservative |
| mario_only | Mario XSec signals only | Pure momentum |
| pacman_only | Pacman signals only | Pure trend |

### 11.4 Conviction and the 5-Position Cap

Each symbol gets a **conviction score**:
- Mario-only signal: conviction = 1
- Pacman-only signal: conviction = 1
- Both Mario AND Pacman: conviction = 2

All candidate longs are sorted by conviction (highest first). The engine then **hard-caps at 5 positions**. If there are 6+ signals, the lowest-conviction ones simply don't get in. There is no 1/N splitting beyond 5 -- the 6th signal is dropped entirely.

Conviction is a **priority tiebreaker**, not a position-size multiplier. A conviction-2 position gets the same 20% weight as a conviction-1 position; it just wins the seat when there aren't enough chairs.

### 11.5 Allocation and Rebalancing

![Strategy Overview](charts/chart26_strategy_overview.png)

**"Rebalance daily" does not mean "trade every day."** It means the engine *checks* every day whether positions have drifted from target. The actual rebalance logic (from the code):

1. Compute `target_shares = (equity x 20%) / price` for each of the (up to 5) target positions
2. Compare to actual shares held
3. **Only trade the delta, and only if it exceeds 1% of the current position** (de minimis filter)
4. If equity hasn't moved much and the same signals persist, **no trades fire**

In practice, most days have zero or one rebalance trade. The word "daily" means "we check every day," not "we churn every day."

**The salami-slice in action:**

| Day | Signals | What happens | Exposure |
|-----|---------|-------------|----------|
| Mon | AAPL, MSFT, NVDA | 3 positions at 20% each, 40% cash | 60% |
| Tue | + GOOGL arrives | GOOGL gets 20% from cash. Existing 3 untouched (still ~20% each) | 80% |
| Wed | + META arrives | META gets 20% from remaining cash. Now 5 at 20% | 100% |
| Thu | + TSLA arrives (6th!) | TSLA is **dropped** (only 5 seats). Highest-conviction 5 stay | 100% |
| Fri | MSFT signal drops | MSFT sold. Remaining 4 stay at 20% each, 20% returns to cash | 80% |

The "slicing" is gentle: existing positions only get trimmed if equity movement has pushed them above 20%. New positions are funded from cash first. There is no aggressive "steal from Peter to pay Paul" redistribution.

| # Active Signals | Weight Each | Total Exposure | Cash |
|-----------------|-------------|----------------|------|
| 1 | 20% | 20% | 80% |
| 2 | 20% | 40% | 60% |
| 3 | 20% | 60% | 40% |
| 4 | 20% | 80% | 20% |
| 5 | 20% | 100% | 0% |
| 6+ | Still 20% x 5 | 100% | 0% (6th dropped) |

### 11.6 Long/Short Mode

The engine supports both `long_only` and `long_short` modes (set via `PortfolioConfig.mode`). In long/short mode:
- Mario shorts: symbols in the **bottom** quantile by d₂
- Pacman shorts: indicator below **negative** threshold
- Short positions use negative shares

Commission is configurable via the `COMMISSION_BPS` environment variable (default 25 bps).

---

## Part 12: Results and Current Status

All results below use 25bps commission (set via `COMMISSION_BPS` env var) on the rolling S&P 500 Top 10 universe, 2003–2026.

### 12.1 The Progression — How Each Discovery Improved Results

This table shows Long-Only EW results at 25bps, each row adding one change to the previous:

| Step | What Changed | Ann. Return | Sharpe | Max DD | Calmar |
|------|-------------|------------|--------|--------|--------|
| Baseline (single-scale, EW) | Mario(15,26,9) + Pacman(50,150) | 24.5% | 1.53 | 16.9% | 1.45 |
| + Mario multi-scale blend | `--mario-blend=zscore_avg` | 29.7% | 1.79 | 17.3% | 1.72 |
| + Pacman multi-scale blend | `--pacman-blend=rank_avg` | 34.1% | 2.12 | 11.4% | 2.98 |
| + Salami V2 allocation | `--compare-alloc` (SV2 LO) | **40.4%** | **2.40** | **10.0%** | **4.04** |

Each step is additive. The final configuration (Mario zscore_avg + Pacman rank_avg + Salami V2) delivers **Sharpe 2.40** — a +57% improvement over the single-scale baseline, with max drawdown cut from 16.9% to 10.0%.

### 12.2 Best Configuration: SV2 Long-Only (Mario zscore_avg + Pacman rank_avg)

| Metric | SV2 Long-Only | EW Long-Only | EW Long/Short | Buy & Hold |
|--------|--------------|-------------|--------------|------------|
| **Total Return** | **200,013%** | 71,899% | 49,281% | 6,564% |
| **Ann. Return** | **40.4%** | 34.1% | 31.9% | 19.8% |
| **Max Drawdown** | **10.0%** | 11.4% | 9.9% | 37.0% |
| **Sharpe** | **2.40** | 2.12 | 1.85 | 1.02 |
| **Calmar** | **4.04** | 2.98 | 3.20 | 0.54 |
| **Volatility** | 14.3% | 14.3% | 15.6% | 19.5% |

### 12.3 Strategy Statistics (EW LO, best blended config)

| Stat | Value |
|------|-------|
| Avg Exposure | 77.3% |
| Avg Positions | 3.87 |
| Avg Holding | 14.4 days |
| Win Rate | 41.8% |
| Win/Loss Ratio | 1.62 |
| Stop Loss Exits | 387 |
| Trail Stop Exits | 170 |

### 12.4 Trade Source Breakdown (EW LO, blended)

| Source | Count | % |
|--------|-------|---|
| Mario only | 1,585 | 75% |
| Pacman only | 454 | 21% |
| Both agree | 83 | 4% |

### 12.5 The Evolution Summary

| Phase | Focus | Key Finding | Sharpe | Context |
|-------|-------|-------------|--------|--------|
| E2 basis | Original polynomial | Broken at boundary | −1.82 | Per-symbol, no commission |
| Legendre basis | Better polynomials | Works, but fragile | +0.97 | Per-symbol, no commission |
| Kappa mode | Scale-invariant curvature | Only usable d₂ mode | +0.92 | Per-symbol, no commission |
| RM-only exits | Kill indicator exits | Stops churn | +0.92 | Per-symbol, no commission |
| Micro-trail | H=0.1%/T=0.05% | Beats B&H (no commission) | +2.32 | Per-symbol, no commission |
| Commission check | 15 bps reality | Short windows die | +0.43 | Per-symbol, 15bps |
| WFO validation | 8-year rolling OOS | Genuine alpha, W=800 stable | +0.319 | Per-symbol, 15bps |
| **Signal Lab EMA** | **MACD-style d₁/d₂** | **Simpler, better for ranking** | **+1.07** | Per-symbol, daily |
| **Cross-sectional** | **Rank by d₂** | **Regime-independent** | **+1.86** | Portfolio, 22yr |
| **+ Pacman (single)** | **Union blend** | **Exposure + return boost** | **+1.53** | Portfolio, 25bps |
| **+ Mario blend** | **zscore_avg × 5 scales** | **+17% Sharpe, same DD** | **+1.79** | Portfolio, 25bps |
| **+ Pacman blend** | **rank_avg × 5 scales** | **+39% Sharpe, DD cut** | **+2.12** | Portfolio, 25bps |
| **+ Salami V2** | **Let winners run** | **Calmar 4.04** | **+2.40** | Portfolio, 25bps |

### 12.6 Current Production Configs

**Polynomial Mario (realtime via `strategy-runner`)**:
```bash
ADAPTIVE_MARIO_BASIS=chebyshev
ADAPTIVE_MARIO_BASE_WINDOW=800
ADAPTIVE_MARIO_D2_ZSCORE_THRESH=0.5
ADAPTIVE_MARIO_D1_PERCENTILE=0.85
MARIO_D2_MODE=kappa
MARIO_ENTRY_RULE=and_threshold
MARIO_EXIT_D1_EPS=999
ADAPTIVE_MARIO_RM_ENABLED=0
ADAPTIVE_MARIO_COMMISSION_PCT=0.0015
```

**Combined Signal Lab — best configuration (backtest)**:
```bash
python3 mario_search/comb_signal_lab/combined_analysis.py \
    --mario-blend=zscore_avg --pacman-blend=rank_avg --compare-alloc
# Env: COMMISSION_BPS=25 (default)
# Mario: EMA d2 blended across 5 scales, cross-sectional top_quantile=0.33, stability=1d
# Pacman: inner blended across 5 scales (30,40,50,70,100), rank_avg cross-sectional
# Blend: union, max 5 positions at 20% each
# Allocation: salami_v2 (let winners run)
# RM: stop=-4%, trail=1.5%, hurdle=9%, loiter=6d
```

---

## Part 13: The Allocation Discovery -- Salami V2

### 13.1 The Problem with Equal-Weight Rebalancing

The original allocation model rebalanced all positions to 20% of equity every day. If AAPL rallied from 20% to 24% of the portfolio, the rebalance **trimmed AAPL back to 20%** and redistributed the proceeds. This is mechanically "cut your winners, top up your losers" -- the anti-momentum rebalance.

Over 22 years, this generated **10,395 rebalance trades** and **$232k in rebalance commission** -- pure drag on a momentum-based system.

### 13.2 Salami V2: Nick-from-Peter, Never Trim Winners

The alternative allocation model ("salami_v2") follows these rules:

1. **Never trim winners** -- if a position has grown above 20%, leave it alone
2. **New arrivals funded from cash first** -- if cash is available, use it
3. **If no cash, nick equally from existing positions** -- each donor gives up an equal share of the shortfall (capped at 50% of any single position)
4. **Signal exits return to cash** -- do not redistribute to survivors
5. **Hard cap still 5 positions** -- 6th signal still dropped

**The salami-slice in action:**

| Event | What happens |
|-------|-------------|
| New signal, cash available | Fund from cash at 20% of equity. No existing positions touched |
| New signal, no cash | Nick equally from existing positions to make room |
| Signal drops out | Sell position, cash returns. Survivors untouched |
| Winner grows to 30% | **Do nothing.** Let it run |

### 13.3 Long-Only Results (Single-Scale Baseline, Pre-Blending)

These results use single-scale indicators (Mario 15/26/9 only, Pacman inner=50 only) at 25bps commission to isolate the allocation effect:

![Long-Only Allocation Comparison](charts/chart27_alloc_long_only.png)

| Metric | Equal Weight | **Salami V2** | Buy & Hold |
|--------|-------------|--------------|------------|
| **Total Return** | 28,896% | **73,091%** | 6,564% |
| **Ann. Return** | 28.8% | **34.2%** | 19.8% |
| **Max Drawdown** | 18.0% | 17.3% | 37.0% |
| **Sharpe** | 1.77 | **2.03** | 1.02 |
| **Calmar** | 1.60 | **1.98** | 0.54 |
| Rebal Trades | 10,395 | **1,213** | - |
| Rebal Commission | $231,677 | **$44,894** | - |
| Avg Hold | 16.4d | **19.7d** | - |

Salami V2 produces **2.5x the total return** with a **higher Sharpe**, **lower drawdown**, and **$187k less commission**. The key: letting winners compound instead of trimming them back to 20% every day.

### 13.4 Long/Short Results

![Long/Short Allocation Comparison](charts/chart28_alloc_long_short.png)

Interestingly, salami_v2 helps long-only far more than long/short. The short side introduces position-size risk that equal-weight rebalancing actually controls well:

| Metric | EW Long/Short | SV2 Long/Short |
|--------|--------------|----------------|
| Total Return | 51,498% | 23,817% |
| Sharpe | 1.82 | 1.76 |
| Max DD | 16.1% | 22.6% |

**Lesson**: Letting winners run works for longs (momentum). For shorts, position-size discipline matters more -- a short that grows means it's moving against you.

### 13.5 All Four Modes (Single-Scale)

![All Allocation Modes](charts/chart29_alloc_all_modes.png)

| Mode | Ann. Return | Sharpe | Max DD | Calmar |
|------|-----------|--------|--------|--------|
| EW Long-Only | 28.8% | 1.77 | 18.0% | 1.60 |
| **SV2 Long-Only** | **34.2%** | **2.03** | **17.3%** | **1.98** |
| EW Long/Short | 32.1% | 1.82 | 16.1% | 2.00 |
| SV2 Long/Short | 27.7% | 1.76 | 22.6% | 1.23 |
| Buy & Hold | 19.8% | 1.02 | 37.0% | 0.54 |

### 13.6 With Multi-Scale Blending (Mario zscore_avg + Pacman rank_avg)

After applying the multi-scale blending from Parts 14–15, all allocation modes improve substantially:

| Mode | Ann. Return | Sharpe | Max DD | Calmar | Total Return |
|------|-----------|--------|--------|--------|-------------|
| EW Long-Only | 34.1% | 2.12 | 11.4% | 2.98 | 71,899% |
| **SV2 Long-Only** | **40.4%** | **2.40** | **10.0%** | **4.04** | **200,013%** |
| Prem Long-Only | 36.2% | 1.85 | 16.1% | 2.24 | 101,788% |
| EW Long/Short | 31.9% | 1.85 | 9.9% | 3.20 | 49,281% |
| SV2 Long/Short | 24.9% | 1.79 | 15.1% | 1.65 | 14,594% |
| Buy & Hold | 19.8% | 1.02 | 37.0% | 0.54 | 6,564% |

**Best overall**: SV2 Long-Only + both blends (Sharpe **2.40**, 200,013% total return, **10.0%** max drawdown, Calmar **4.04**). The combination of multi-scale blending + letting winners run is the strongest configuration discovered.

### 13.7 Why It Works

The equal-weight rebalance was fighting the strategy's own alpha:

- **Momentum signals** identify stocks that are accelerating. Trimming them back to 20% every day is selling momentum -- the opposite of what the signal says to do
- **Commission drag**: 10,395 rebalance trades x 25bps = $232k in pure friction
- **Holding period**: SV2 holds 19.7 days vs 16.4 days -- 20% longer, letting trends play out
- **Cash buffer**: When signals exit, cash returns naturally. This provides a buffer for new entries without forcing sales of winners

The anti-Buffett rebalance was costing ~5.4% annualized return. The fix: **stop fighting your own signals**.

### 13.8 Running the Comparison

```bash
# Run all 4 modes with comparison charts
python3 combined_analysis.py --compare-alloc

# Charts saved to:
#   visual_explainer/charts/chart27_alloc_long_only.png
#   visual_explainer/charts/chart28_alloc_long_short.png
#   visual_explainer/charts/chart29_alloc_all_modes.png
```

---

## Part 14: Multi-Scale MACD Ensemble

The single-scale EMA triple (15, 26, 9) that drives Mario's d₂ was selected through parameter sweeps. It works — but it's a single point estimate. What if we compute d₂ at **multiple EMA scales** and blend them before the cross-sectional ranking step?

This is fundamentally different from the multi-timeframe fusion (MTF) that was benched in §7.5. That experiment fused **binary signals** (+1/0/−1) from multiple polynomial windows via OR/Vote/Confirm logic. The multi-scale ensemble instead blends **continuous d₂ values** before any thresholding — preserving magnitude information and letting the cross-sectional ranking operate on a richer input.

### 14.1 The Scale Grid

Five EMA triples spanning ~0.65× to ~2.0× the baseline period:

| Scale | (fast, slow, signal) | Relative Speed | Character |
|-------|---------------------|----------------|-----------|
| 1 | (10, 18, 6) | ~0.65× | Fast / responsive — catches turns early, more noise |
| 2 | (12, 22, 7) | ~0.80× | Slightly faster than baseline |
| 3 | **(15, 26, 9)** | **1.00×** | **Baseline (current production)** |
| 4 | (20, 35, 12) | ~1.35× | Medium-slow — filters out minor wiggles |
| 5 | (30, 52, 18) | ~2.00× | Slow / structural — captures major regime shifts |

![Multi-Scale EMA Grid](charts/chart32_multiscale_scale_grid.png)

The correlation heatmap shows that adjacent scales are highly correlated (ρ > 0.85) but the extremes (scale 1 vs 5) diverge meaningfully (ρ ≈ 0.4–0.6). This is the sweet spot: enough diversity to reduce estimation noise, enough agreement to confirm the signal is real.

### 14.2 Blending Strategies

Four blending modes were implemented and tested. All operate on the raw d₂ series computed at each scale, **before** the cross-sectional ranking that generates Mario's long/short signals.

#### (A) Z-Score Average — `zscore_avg`

The simplest principled approach. Each scale's d₂ is independently z-scored using an expanding window (parameter-free), then the z-scores are averaged:

$$d2_{\text{blend}}(t) = \frac{1}{K} \sum_{k=1}^{K} z\bigl(d2^{(k)}(t)\bigr)$$

Z-scoring makes values comparable across scales (raw d₂ magnitudes differ by scale). The average reduces estimator variance by √K without introducing any new parameters.

#### (B) Inverse-Variance Weighted — `inv_var`

Like (A), but weights each scale inversely by its rolling variance:

$$w_k(t) = \frac{1/\text{Var}(z_k)}{\sum_j 1/\text{Var}(z_j)}, \qquad d2_{\text{blend}}(t) = \sum_k w_k(t) \cdot z_k(t)$$

Noisier (shorter) scales automatically get less weight; smoother (longer) scales get more. Uses a 252-day rolling variance window. Slightly more complex than (A) but still effectively parameter-free.

#### (C) PCA — `pca`

Extract the first principal component of the K-scale d₂ matrix. Maximally information-extracting in theory, but **eigenvector sign instability** with only 5 scales and expanding windows makes it unreliable in practice. **Benched** — included for completeness.

#### (D) Cross-Sectional Rank Average — `rank_avg`

Operates across symbols rather than within a single symbol. For each scale independently, rank all symbols by d₂ (highest = rank 1). Then average each symbol's normalised rank across all K scales:

$$\text{rank}_{\text{blend}}(s, t) = \frac{1}{K} \sum_{k=1}^{K} \frac{\text{rank}^{(k)}(s, t)}{N(t)}$$

A symbol that ranks in the top 3 across all 5 scales is a stronger signal than one that ranks #1 at the baseline scale but mid-pack at others. This directly tests whether the signal is robust across timescales or an artefact of one particular EMA triple.

### 14.3 Long-Only Results

![Multi-Scale Long-Only](charts/chart30_multiscale_long_only.png)

| Mode | Ann. Return | Sharpe | Max DD | Calmar | Win/Loss | Trades |
|------|------------|--------|--------|--------|----------|--------|
| **Single (baseline)** | 24.5% | 1.53 | 16.9% | 1.45 | 1.41 | 2,035 |
| **Rank Average (D)** | 26.3% | 1.62 | 16.9% | 1.55 | 1.46 | 2,221 |
| **Z-Score Average (A)** | 29.7% | 1.79 | 17.3% | 1.72 | 1.54 | 2,175 |
| **Inv-Variance (B)** | 30.2% | **1.82** | 18.8% | 1.60 | **1.57** | 2,156 |
| PCA (C) | −3.8% | −0.62 | 59.6% | −0.06 | 0.81 | 424 |

### 14.4 Long/Short Results

![Multi-Scale Long/Short](charts/chart31_multiscale_long_short.png)

| Mode | Ann. Return | Sharpe | Max DD | Calmar | Win/Loss | Trades |
|------|------------|--------|--------|--------|----------|--------|
| **Single (baseline)** | 25.2% | 1.47 | 16.9% | 1.49 | 1.46 | 2,795 |
| **Rank Average (D)** | 25.7% | 1.50 | 16.9% | 1.52 | 1.53 | 3,014 |
| **Z-Score Average (A)** | 30.8% | 1.74 | 17.3% | **1.78** | 1.56 | 2,916 |
| **Inv-Variance (B)** | 31.6% | **1.78** | 18.5% | 1.71 | **1.62** | 2,911 |
| PCA (C) | −3.9% | −0.18 | 79.6% | −0.05 | 1.05 | 2,943 |

### 14.5 Analysis

**All three viable blend modes beat the single-scale baseline** across every risk-adjusted metric. The improvement is not from more trading (trade counts are similar) but from **better trade selection** — the Win/Loss ratio improves monotonically: 1.41 → 1.46 → 1.54 → 1.57.

Key observations:

- **Z-Score Average (A) is the best risk-adjusted choice.** Sharpe 1.79 LO (+17% vs baseline) with nearly identical drawdown (17.3% vs 16.9%) and the best Calmar at 1.72. Zero new parameters.
- **Inverse-Variance (B) has the highest raw Sharpe (1.82)** but trades slightly more drawdown (18.8%) for it. The variance-weighting naturally favours the slower, smoother scales — effectively a learned tilt toward structural signals.
- **Rank Average (D) is the most conservative improvement** — Sharpe 1.62 (+6%). It discards magnitude information (only ranks matter), which limits upside but also limits the ways it can go wrong. Identical max drawdown to baseline.
- **PCA (C) is broken.** Eigenvector sign flips with only 5 scales and expanding windows produce incoherent signals. Benched.
- **Win/Loss ratio is the clearest signal of improvement.** The blended indicator doesn't just trade more or less — it picks *better* entries. The per-trade quality improves at every level.

### 14.6 Why This Works (When MTF Didn't)

The §7.5 multi-timeframe fusion failed because it combined **binary signals** after thresholding. This destroys magnitude information: a z-score of 3.0 and 0.6 both become "+1". The OR mode just added noise; Vote mode just reduced exposure; Confirm mode was nearly identical to the single window.

The multi-scale ensemble works because it combines **continuous values** before thresholding. The cross-sectional ranking then operates on a smoother, more robust input. A symbol whose d₂ is consistently high across 5 timescales is genuinely accelerating — not just noisy at one particular EMA period.

The philosophical value is also significant: the strategy no longer depends on the specific choice of (15, 26, 9). It averages across a range of plausible scales, making the result more defensible and less susceptible to parameter-selection bias.

### 14.7 Running the Multi-Scale Ensemble

```bash
# Baseline (legacy single-scale, default)
python3 combined_analysis.py --mario-blend=single

# Recommended: z-score average across 5 scales
python3 combined_analysis.py --mario-blend=zscore_avg

# Cross-sectional rank average
python3 combined_analysis.py --mario-blend=rank_avg

# Inverse-variance weighted
python3 combined_analysis.py --mario-blend=inv_var

# With allocation comparison
python3 combined_analysis.py --mario-blend=zscore_avg --compare-alloc

# Or via environment variable
MARIO_BLEND_MODE=zscore_avg python3 combined_analysis.py
```

Charts regeneration:
```bash
cd visual_explainer
python3 part6_multiscale_ensemble.py
# Outputs:
#   charts/chart30_multiscale_long_only.png
#   charts/chart31_multiscale_long_short.png
#   charts/chart32_multiscale_scale_grid.png
```

---

## Part 15: Multi-Scale Pacman Ensemble

Pacman's indicator is a two-stage calculation: (1) compute the scaled linear-regression slope over an **inner window** of prices, then (2) compute an exponentially-weighted z-score of those slopes over an **outer window**. The combined analysis hard-coded inner=50, outer=150 — a single point estimate from a prior sweep, never revisited. This is the same fragility that §14 addressed for Mario's EMA triple.

### 15.1 Where the Windows Live

| Stage | Window | What It Controls | Analogy to Mario |
|-------|--------|-----------------|-----------------|
| **Inner** (slope) | 50 daily | What timescale of "trend" is measured | EMA fast/slow period |
| **Outer** (z-score) | 150 daily | How much slope history judges "unusual" | No direct analogue |

The inner window is the primary blending target — it directly controls the signal's sensitivity, just as the EMA triple controls Mario's d₂.

### 15.2 The Inner-Window Scale Grid

Five inner-window sizes spanning ~0.6×–2.0× the baseline:

| Scale | Inner Window | Relative Speed | Character |
|-------|-------------|----------------|-----------|
| 1 | 30 | ~0.60× | Fast — catches short-term trend shifts |
| 2 | 40 | ~0.80× | Slightly faster than baseline |
| 3 | **50** | **1.00×** | **Baseline (current production)** |
| 4 | 70 | ~1.40× | Medium-slow — filters minor wiggles |
| 5 | 100 | ~2.00× | Slow — structural trend only |

The outer window (150) is shared across all inner scales. A stock trending strongly at *both* 30-day and 100-day timescales is a more robust signal than one trending at only one.

### 15.3 Blending Strategies

Three viable modes (mirroring §14.2), plus a new cross-sectional option:

- **(A) Z-Score Average** (`zscore_avg`): Z-score each scale's indicator independently (expanding window), then average. Parameter-free.
- **(B) Inverse-Variance Weighted** (`inv_var`): Noisier (shorter) inner windows get less weight automatically.
- **(D) Cross-Sectional Rank Average** (`rank_avg`): For each scale independently, rank all symbols by Pacman indicator (highest = rank 1), then average ranks. This transforms Pacman from an *absolute* signal ("is this stock trending?") to a *relative* signal ("is this stock trending *more than its peers*?") — the same transformation that made Mario's cross-sectional ranking so effective (§9).

### 15.4 The Reoptimisation Gap

A critical difference between the combined analysis and production:

| Aspect | Production (`app/`) | Combined Analysis |
|--------|-------------------|-------------------|
| **Reoptimisation** | Weekly scheduled grid search over (inner, outer, threshold) | None — hard-coded (50, 150) for 22 years |
| **Threshold** | `quantile_static` mode, re-swept each reopt | Fixed expanding quantile (0.6) |
| **Frequency** | Hourly bars | Daily bars |

Multi-scale blending **eliminates the need for window reoptimisation** — you average across the plausible range rather than picking a single point. The strategy no longer depends on the specific choice of (50, 150).

### 15.5 Long-Only Results

| Mode | Ann. Return | Sharpe | Max DD | Calmar | Win/Loss | Trades |
|------|------------|--------|--------|--------|----------|--------|
| **Single (baseline)** | 24.5% | 1.53 | 16.9% | 1.45 | 1.41 | 2,035 |
| **Z-Score Average (A)** | 25.1% | 1.52 | 17.1% | 1.47 | 1.44 | 2,004 |
| **Inv-Variance (B)** | 26.6% | 1.60 | 15.0% | 1.78 | 1.44 | 1,979 |
| **Rank Average (D)** | 29.8% | **1.90** | **11.3%** | **2.63** | **1.58** | 1,976 |

### 15.6 Long/Short Results

| Mode | Ann. Return | Sharpe | Max DD | Calmar | Win/Loss | Trades |
|------|------------|--------|--------|--------|----------|--------|
| **Single (baseline)** | 25.2% | 1.47 | 16.9% | 1.49 | 1.46 | 2,795 |
| **Z-Score Average (A)** | 19.5% | 1.19 | 17.6% | 1.11 | 1.23 | 3,350 |
| **Inv-Variance (B)** | 20.9% | 1.27 | 16.8% | 1.24 | 1.27 | 3,345 |
| **Rank Average (D)** | 27.3% | **1.63** | **12.3%** | **2.23** | **1.39** | 3,266 |

### 15.7 Combined Mario + Pacman Blending

The most powerful configuration blends **both** Mario d₂ and Pacman indicators across multiple scales simultaneously:

| Configuration | Ann. Return | Sharpe | Max DD | Calmar | Win/Loss |
|--------------|------------|--------|--------|--------|----------|
| Both single (baseline) | 24.5% | 1.53 | 16.9% | 1.45 | 1.41 |
| Mario zscore_avg only | 29.7% | 1.79 | 17.3% | 1.72 | 1.54 |
| Pacman rank_avg only | 29.8% | 1.90 | 11.3% | 2.63 | 1.58 |
| **Mario zscore_avg + Pacman rank_avg** | **34.1%** | **2.12** | **11.4%** | **2.98** | **1.62** |

**Combined blending delivers Sharpe 2.12** — a +39% improvement over the single-scale baseline (1.53), with max drawdown cut from 16.9% to 11.4%. The Win/Loss ratio improves from 1.41 to 1.62, confirming that the improvement comes from better trade selection, not more trading.

### 15.8 Analysis

**Rank Average (D) is the clear winner for Pacman**, unlike Mario where Z-Score Average was best. This makes sense:

- Mario's d₂ is a *second derivative* — inherently noisy, so per-symbol z-score averaging reduces estimator variance effectively.
- Pacman's indicator is already a z-score (slope / sqrt(variance)). Z-scoring a z-score adds little. But *ranking* symbols by their Pacman indicator across multiple inner windows tests whether the trend signal is robust across timescales — a fundamentally different and more powerful filter.
- The rank_avg mode also eliminates the threshold parameter entirely (no more `threshold_quantile=0.6`), making the signal regime-independent.

**Z-Score Average (A) and Inv-Variance (B) help Long-Only modestly but hurt Long/Short.** The absolute z-score threshold (positive = long) is too permissive for the short side, generating excess short trades with poor Win/Loss. Rank_avg avoids this by using cross-sectional selection on both sides.

### 15.9 Running the Multi-Scale Pacman

```bash
# Baseline (legacy single-scale, default)
python3 combined_analysis.py --pacman-blend=single

# Recommended: cross-sectional rank average across 5 inner scales
python3 combined_analysis.py --pacman-blend=rank_avg

# Z-score average across 5 inner scales
python3 combined_analysis.py --pacman-blend=zscore_avg

# Inverse-variance weighted
python3 combined_analysis.py --pacman-blend=inv_var

# Best combined: both Mario and Pacman blended
python3 combined_analysis.py --mario-blend=zscore_avg --pacman-blend=rank_avg

# Via environment variables
MARIO_BLEND_MODE=zscore_avg PACMAN_BLEND_MODE=rank_avg python3 combined_analysis.py
```

---

## Part 16: Year-by-Year Performance {#sec-16-1}

The ultimate test of a strategy is consistency across market regimes. The table below shows every calendar year from 2004–2025 at **25bps commission** using the best blended configuration (`--mario-blend=zscore_avg --pacman-blend=rank_avg`). All columns are Long-Only. Data sourced from `results/coronation/yearly_metrics.csv`.

<span style="color:#27ae60">**Green**</span> = positive, <span style="color:#e74c3c">**red**</span> = negative. **Bold\*** = best in each year (highest return / smallest drawdown).

<table>
<tr>
  <th>Year</th>
  <th colspan="4" style="text-align:center;border:2px solid white">Annual Return</th>
  <th colspan="4" style="text-align:center;border:2px solid white">Max Drawdown</th>
</tr>
<tr>
  <th></th>
  <th style="border-left:2px solid white">EW</th><th>SV2</th><th>B&H Top-10</th><th style="border-right:2px solid white">S&P 500</th>
  <th style="border-left:2px solid white">EW</th><th>SV2</th><th>B&H Top-10</th><th style="border-right:2px solid white">S&P 500</th>
</tr>
<tr><td>2004</td> <td style="color:#27ae60;border-left:2px solid white">+13.8%</td><td style="color:#27ae60"><b>+14.8%*</b></td><td style="color:#27ae60">+3.4%</td><td style="color:#27ae60;border-right:2px solid white">+8.6%</td> <td style="color:#e74c3c;border-left:2px solid white"><b>−3.3%*</b></td><td style="color:#e74c3c"><b>−3.3%*</b></td><td style="color:#e74c3c">−8.4%</td><td style="color:#e74c3c;border-right:2px solid white">−8.2%</td></tr>
<tr><td>2005</td> <td style="color:#27ae60;border-left:2px solid white">+9.1%</td><td style="color:#27ae60"><b>+12.2%*</b></td><td style="color:#e74c3c">−1.1%</td><td style="color:#27ae60;border-right:2px solid white">+3.5%</td> <td style="color:#e74c3c;border-left:2px solid white">−5.5%</td><td style="color:#e74c3c"><b>−5.2%*</b></td><td style="color:#e74c3c">−9.7%</td><td style="color:#e74c3c;border-right:2px solid white">−7.3%</td></tr>
<tr><td>2006</td> <td style="color:#27ae60;border-left:2px solid white">+23.4%</td><td style="color:#27ae60"><b>+25.7%*</b></td><td style="color:#27ae60">+14.0%</td><td style="color:#27ae60;border-right:2px solid white">+13.7%</td> <td style="color:#e74c3c;border-left:2px solid white">−5.6%</td><td style="color:#e74c3c"><b>−5.4%*</b></td><td style="color:#e74c3c">−5.9%</td><td style="color:#e74c3c;border-right:2px solid white">−7.6%</td></tr>
<tr><td>2007</td> <td style="color:#27ae60;border-left:2px solid white">+18.7%</td><td style="color:#27ae60"><b>+22.5%*</b></td><td style="color:#27ae60">+8.9%</td><td style="color:#27ae60;border-right:2px solid white">+3.2%</td> <td style="color:#e74c3c;border-left:2px solid white">−4.0%</td><td style="color:#e74c3c"><b>−3.6%*</b></td><td style="color:#e74c3c">−7.4%</td><td style="color:#e74c3c;border-right:2px solid white">−9.9%</td></tr>
<tr><td>2008</td> <td style="color:#27ae60;border-left:2px solid white">+18.9%</td><td style="color:#27ae60"><b>+30.0%*</b></td><td style="color:#e74c3c">−19.3%</td><td style="color:#e74c3c;border-right:2px solid white">−38.3%</td> <td style="color:#e74c3c;border-left:2px solid white">−11.4%</td><td style="color:#e74c3c"><b>−10.0%*</b></td><td style="color:#e74c3c">−30.3%</td><td style="color:#e74c3c;border-right:2px solid white">−48.4%</td></tr>
<tr><td>2009</td> <td style="color:#27ae60;border-left:2px solid white">+46.8%</td><td style="color:#27ae60"><b>+54.4%*</b></td><td style="color:#27ae60">+31.3%</td><td style="color:#27ae60;border-right:2px solid white">+23.5%</td> <td style="color:#e74c3c;border-left:2px solid white">−4.8%</td><td style="color:#e74c3c"><b>−4.7%*</b></td><td style="color:#e74c3c">−22.3%</td><td style="color:#e74c3c;border-right:2px solid white">−27.1%</td></tr>
<tr><td>2010</td> <td style="color:#27ae60;border-left:2px solid white">+24.8%</td><td style="color:#27ae60"><b>+28.5%*</b></td><td style="color:#27ae60">+11.9%</td><td style="color:#27ae60;border-right:2px solid white">+12.8%</td> <td style="color:#e74c3c;border-left:2px solid white">−5.0%</td><td style="color:#e74c3c"><b>−4.9%*</b></td><td style="color:#e74c3c">−11.6%</td><td style="color:#e74c3c;border-right:2px solid white">−16.1%</td></tr>
<tr><td>2011</td> <td style="color:#27ae60;border-left:2px solid white">+11.5%</td><td style="color:#27ae60"><b>+15.0%*</b></td><td style="color:#27ae60">+9.1%</td><td style="color:#e74c3c;border-right:2px solid white">−1.2%</td> <td style="color:#e74c3c;border-left:2px solid white">−6.8%</td><td style="color:#e74c3c"><b>−6.6%*</b></td><td style="color:#e74c3c">−12.4%</td><td style="color:#e74c3c;border-right:2px solid white">−19.4%</td></tr>
<tr><td>2012</td> <td style="color:#27ae60;border-left:2px solid white">+18.2%</td><td style="color:#27ae60"><b>+21.0%*</b></td><td style="color:#27ae60">+9.2%</td><td style="color:#27ae60;border-right:2px solid white">+13.5%</td> <td style="color:#e74c3c;border-left:2px solid white">−4.2%</td><td style="color:#e74c3c"><b>−4.0%*</b></td><td style="color:#e74c3c">−10.6%</td><td style="color:#e74c3c;border-right:2px solid white">−9.7%</td></tr>
<tr><td>2013</td> <td style="color:#27ae60;border-left:2px solid white">+22.7%</td><td style="color:#27ae60">+25.0%</td><td style="color:#27ae60">+23.2%</td><td style="color:#27ae60;border-right:2px solid white"><b>+29.7%*</b></td> <td style="color:#e74c3c;border-left:2px solid white">−3.7%</td><td style="color:#e74c3c"><b>−3.5%*</b></td><td style="color:#e74c3c">−5.4%</td><td style="color:#e74c3c;border-right:2px solid white">−6.0%</td></tr>
<tr><td>2014</td> <td style="color:#27ae60;border-left:2px solid white">+20.3%</td><td style="color:#27ae60"><b>+22.2%*</b></td><td style="color:#27ae60">+15.9%</td><td style="color:#27ae60;border-right:2px solid white">+11.3%</td> <td style="color:#e74c3c;border-left:2px solid white">−7.0%</td><td style="color:#e74c3c"><b>−6.7%*</b></td><td style="color:#e74c3c">−7.0%</td><td style="color:#e74c3c;border-right:2px solid white">−7.7%</td></tr>
<tr><td>2015</td> <td style="color:#27ae60;border-left:2px solid white">+23.5%</td><td style="color:#27ae60"><b>+29.0%*</b></td><td style="color:#27ae60">+17.2%</td><td style="color:#e74c3c;border-right:2px solid white">−0.8%</td> <td style="color:#e74c3c;border-left:2px solid white">−7.4%</td><td style="color:#e74c3c"><b>−7.2%*</b></td><td style="color:#e74c3c">−12.6%</td><td style="color:#e74c3c;border-right:2px solid white">−12.3%</td></tr>
<tr><td>2016</td> <td style="color:#27ae60;border-left:2px solid white">+23.9%</td><td style="color:#27ae60"><b>+27.2%*</b></td><td style="color:#27ae60">+13.1%</td><td style="color:#27ae60;border-right:2px solid white">+9.6%</td> <td style="color:#e74c3c;border-left:2px solid white">−6.4%</td><td style="color:#e74c3c"><b>−6.3%*</b></td><td style="color:#e74c3c">−10.8%</td><td style="color:#e74c3c;border-right:2px solid white">−10.3%</td></tr>
<tr><td>2017</td> <td style="color:#27ae60;border-left:2px solid white">+28.1%</td><td style="color:#27ae60"><b>+30.2%*</b></td><td style="color:#27ae60">+29.5%</td><td style="color:#27ae60;border-right:2px solid white">+19.4%</td> <td style="color:#e74c3c;border-left:2px solid white">−2.3%</td><td style="color:#e74c3c"><b>−2.2%*</b></td><td style="color:#e74c3c">−3.2%</td><td style="color:#e74c3c;border-right:2px solid white">−3.0%</td></tr>
<tr><td>2018</td> <td style="color:#27ae60;border-left:2px solid white">+23.3%</td><td style="color:#27ae60"><b>+26.8%*</b></td><td style="color:#27ae60">+2.6%</td><td style="color:#e74c3c;border-right:2px solid white">−6.3%</td> <td style="color:#e74c3c;border-left:2px solid white">−6.5%</td><td style="color:#e74c3c"><b>−6.3%*</b></td><td style="color:#e74c3c">−22.2%</td><td style="color:#e74c3c;border-right:2px solid white">−20.2%</td></tr>
<tr><td>2019</td> <td style="color:#27ae60;border-left:2px solid white">+28.1%</td><td style="color:#27ae60">+30.7%</td><td style="color:#27ae60"><b>+36.6%*</b></td><td style="color:#27ae60;border-right:2px solid white">+28.8%</td> <td style="color:#e74c3c;border-left:2px solid white">−4.6%</td><td style="color:#e74c3c"><b>−4.5%*</b></td><td style="color:#e74c3c">−9.2%</td><td style="color:#e74c3c;border-right:2px solid white">−6.6%</td></tr>
<tr><td>2020</td> <td style="color:#27ae60;border-left:2px solid white">+118.6%</td><td style="color:#27ae60"><b>+149.3%*</b></td><td style="color:#27ae60">+113.4%</td><td style="color:#27ae60;border-right:2px solid white">+16.2%</td> <td style="color:#e74c3c;border-left:2px solid white">−7.6%</td><td style="color:#e74c3c"><b>−7.3%*</b></td><td style="color:#e74c3c">−30.2%</td><td style="color:#e74c3c;border-right:2px solid white">−34.1%</td></tr>
<tr><td>2021</td> <td style="color:#27ae60;border-left:2px solid white">+62.9%</td><td style="color:#27ae60"><b>+75.5%*</b></td><td style="color:#27ae60">+47.2%</td><td style="color:#27ae60;border-right:2px solid white">+27.0%</td> <td style="color:#e74c3c;border-left:2px solid white">−5.1%</td><td style="color:#e74c3c"><b>−4.8%*</b></td><td style="color:#e74c3c">−8.0%</td><td style="color:#e74c3c;border-right:2px solid white">−5.4%</td></tr>
<tr><td>2022</td> <td style="color:#27ae60;border-left:2px solid white">+23.8%</td><td style="color:#27ae60"><b>+30.9%*</b></td><td style="color:#e74c3c">−8.5%</td><td style="color:#e74c3c;border-right:2px solid white">−19.9%</td> <td style="color:#e74c3c;border-left:2px solid white">−7.6%</td><td style="color:#e74c3c"><b>−7.2%*</b></td><td style="color:#e74c3c">−18.3%</td><td style="color:#e74c3c;border-right:2px solid white">−25.4%</td></tr>
<tr><td>2023</td> <td style="color:#27ae60;border-left:2px solid white">+108.3%</td><td style="color:#27ae60"><b>+128.2%*</b></td><td style="color:#27ae60">+87.9%</td><td style="color:#27ae60;border-right:2px solid white">+24.3%</td> <td style="color:#e74c3c;border-left:2px solid white">−7.0%</td><td style="color:#e74c3c"><b>−6.7%*</b></td><td style="color:#e74c3c">−10.8%</td><td style="color:#e74c3c;border-right:2px solid white">−10.3%</td></tr>
<tr><td>2024</td> <td style="color:#27ae60;border-left:2px solid white">+93.1%</td><td style="color:#27ae60"><b>+114.4%*</b></td><td style="color:#27ae60">+62.8%</td><td style="color:#27ae60;border-right:2px solid white">+23.3%</td> <td style="color:#e74c3c;border-left:2px solid white">−11.0%</td><td style="color:#e74c3c">−9.9%</td><td style="color:#e74c3c">−15.8%</td><td style="color:#e74c3c;border-right:2px solid white"><b>−8.4%*</b></td></tr>
<tr><td>2025</td> <td style="color:#27ae60;border-left:2px solid white;border-bottom:2px solid white">+69.6%</td><td style="color:#27ae60;border-bottom:2px solid white"><b>+83.8%*</b></td><td style="color:#27ae60;border-bottom:2px solid white">+25.6%</td><td style="color:#27ae60;border-right:2px solid white;border-bottom:2px solid white">+16.4%</td> <td style="color:#e74c3c;border-left:2px solid white;border-bottom:2px solid white">−7.0%</td><td style="color:#e74c3c;border-bottom:2px solid white"><b>−6.8%*</b></td><td style="color:#e74c3c;border-bottom:2px solid white">−23.5%</td><td style="color:#e74c3c;border-right:2px solid white;border-bottom:2px solid white">−19.0%</td></tr>
</table>

### 16.1 Key Observations {#sec-16-2}

- **22 of 22 years positive** for both EW and SV2. The model never has a losing year.
- **SV2 wins return in 20/22 years**. Only 2013 (S&P's +29.7% bull run) and 2019 (B&H Top-10 +36.6%) beat it.
- **SV2 wins best drawdown in 21/22 years**. Only 2024 sees the S&P with a shallower DD (−8.4% vs −9.9%).
- **2008**: +18.9% EW / +30.0% SV2 while the S&P fell −38.3% (DD −48.4%). Crisis alpha from cross-sectional ranking rotating out of collapsing financials + Pacman trend detection.
- **2022**: +23.8% EW / +30.9% SV2 while the S&P fell −19.9%. The model held less exposure during the tech selloff.
- **2020–2025 acceleration**: SV2 returns of +149%, +76%, +31%, +128%, +114%, +84%. Mega-cap tech (AAPL, NVDA, MSFT, TSLA) produces strong trending behaviour; SV2's "let winners run" amplifies this.
- **Average SV2 return: +45.3%/year** vs B&H +22.3% and S&P +10.5%. Worst DD: −10.0% (2008) vs S&P's −48.4%.

### 16.2 Cumulative Equity — Best Config vs Benchmarks {#sec-16-3}

![Cumulative Equity](results/coronation/cumulative_equity.png)

### 16.3 Coronation Scoreboard {#sec-16-4}

The all-years coronation report compares EW, Salami V2, and Prem across every year and crowns the winner by metric-year wins. Generated with `--mario-blend=zscore_avg --pacman-blend=rank_avg`.

![Coronation Scoreboard](results/coronation/coronation_scoreboard.png)

![Yearly Comparison](results/coronation/yearly_comparison.png)

![Winner Heatmap](results/coronation/winner_heatmap.png)

### 16.4 Running Year-by-Year Reports

```bash
# Regenerate coronation report with best blend config
python3 combined_analysis_1y_detail.py --all \
    --mario-blend=zscore_avg --pacman-blend=rank_avg

# Single year with charts and per-constituent breakdown (best config)
python3 combined_analysis_1y_detail.py --year 2008 \
    --mario-blend=zscore_avg --pacman-blend=rank_avg

# Single alloc mode
python3 combined_analysis_1y_detail.py --year 2008 --alloc salami_v2 \
    --mario-blend=zscore_avg --pacman-blend=rank_avg

# Or via environment variables
MARIO_BLEND_MODE=zscore_avg PACMAN_BLEND_MODE=rank_avg \
    python3 combined_analysis_1y_detail.py --all

# Output (per year): results/YYYY/compare_v1/
#   detail_YYYY.png       — 4-axis chart (prices, constituent PnL, equity, drawdown)
#   metrics_YYYY.png      — side-by-side portfolio metrics table
#   detail_YYYY_table_*.png — per-constituent breakdown per alloc mode
#   universe_YYYY.txt     — S&P 500 Top 10 arrivals/departures
#
# Output (coronation): results/coronation/
#   coronation_scoreboard.png — aggregate stats & win counts
#   yearly_comparison.png     — grouped bar chart: returns, Sharpe, DD per year
#   winner_heatmap.png        — year × metric colour-coded winner grid
```

---

## Quick Reference

### Signal Interpretation Cheatsheet

| d₁ | d₂ | Pacman | Combined Action |
|----|----|----|-----------------|
| + | + | + | **Strong Long** (conviction 2) |
| + | − | + | Hold Long (Pacman only) |
| − | − | − | **Strong Short** (if enabled) |
| − | + | − | Caution (potential turn) |
| Mixed | Mixed | ~0 | Reduce / Flatten |

### Key Files

| File | Purpose |
|------|---------|
| `rust_src/src/adaptive_mario/` | Production polynomial Mario |
| `rust_src/src/basis.rs` | Polynomial basis functions |
| `signal_lab/src/signals/ema.rs` | EMA-based d₁/d₂ |
| `signal_lab/src/signals/cross_sectional.rs` | Cross-sectional ranking |
| `signal_lab/rolling_snp_analysis.py` | 22-year rolling S&P 500 test |
| `comb_signal_lab/combined_analysis.py` | Combined Mario+Pacman engine |
| `comb_signal_lab/multiscale_d2.py` | Multi-scale MACD ensemble module |
| `comb_signal_lab/multiscale_pacman.py` | Multi-scale Pacman ensemble module |
| `comb_signal_lab/combined_analysis_1y_detail.py` | Single-year detail report with per-constituent breakdown |
| `markdown/MARIO_STRATEGY_EVOLUTION.md` | Full evolution narrative |
| `markdown/MARIO_EXPOSURE.md` | Exposure analysis and basis zoo |

---

## Chart Generation

To regenerate all visual explainer charts:

```bash
cd visual_explainer
python generate_all.py
```

Individual parts:
```bash
python part1_polynomial_fitting.py
python part2_zscore_thresholds.py
python part3_pacman_indicator.py
python part4_risk_management.py
python part5_combined_strategy.py
python part6_multiscale_ensemble.py
```

---

## Part 17: Post-Audit Corrected Results

> **All performance numbers in Sections 8–16 are invalidated.** This section contains the corrected results after fixing 5 critical backtest bugs discovered in Feb 2025. Full details in `BACKTEST_AUDIT_FINDINGS.md`.

### 17.1 Bugs Found and Fixed

| # | Bug | Impact | Fix |
|---|-----|--------|-----|
| 1 | **Exit-day PnL omission** — MTM calculated after position exits, losing the final day's return | Compounded to inflate returns by orders of magnitude over 22 years | Move MTM before exits |
| 2 | **Short-side RM inverted** — stop loss/trailing stop used unsigned returns, triggering on gains | Short positions stopped out on profits, locked in losses | Direction-aware returns |
| 3 | **Drawdown halt at 30%** — masked true volatility and risk profile | Made strategy appear low-vol/low-beta; hid actual -60% drawdowns | Raised to 99% |
| 4 | **Same-bar signal-and-fill** — signal computed and executed on same day | Subtle lookahead bias (signal uses today's close, fills at today's close) | T+1 fill delay |
| 5 | **Exit hysteresis leverage** — lingering positions not counted in allocation sizing | Unintended 130%+ exposure when positions overlap during exit countdown | Count lingering positions in weight calculation |

### 17.2 Key Discovery: Pacman-Only Signal

The parameter sweep (200+ configs) revealed that **Mario adds noise and churn**. Pacman alone produces fewer, higher-quality trades that survive commission:

| Config | Sharpe | MaxDD | Ann Return | Trades |
|--------|--------|-------|-----------|--------|
| **Pacman-only SV2** | **0.55** | **-22.4%** | +4.8% | 676 |
| Union (Mario+Pacman) SV2 | 0.21 | -42.2% | +2.2% | 4046 |
| Mario-only SV2 | 0.13 | -42.4% | +0.9% | 2646 |

Mario generates ~3,400 extra trades that destroy risk-adjusted performance at 25bps.

### 17.3 Window Optimization

The default multi-scale Pacman [30,40,50,70,100] inner windows **dilute** the signal. A single inner=30 window is optimal:

| Inner Scales | Outer | Sharpe | MaxDD |
|-------------|-------|--------|-------|
| **[30]** | **250** | **0.57** | **-20.7%** |
| [30] | 150 | 0.55 | -22.4% |
| [30,40,50,70,100] | 150 | 0.36 | -25.3% |

### 17.4 Final Corrected Results

**Best configuration**: Pacman-only, Salami V2, inner=30, outer=250, ExStab=5, T+1 fill, 25bps commission.

| Metric | Long-Only | Buy & Hold |
|--------|-----------|------------|
| **Total Return** | **+259%** | +552% |
| **Annualized Return** | **+5.0%** | +7.2% |
| **Sharpe Ratio** | **0.56** | 0.47 |
| **Max Drawdown** | **-18.7%** | -47.4% |
| **Volatility** | 9.6% | 18.6% |
| **Beta** | 0.39 | 0.96 |
| **Calmar Ratio** | **0.27** | 0.15 |
| Win Rate | 83.6% | — |
| Avg Holding | 95 days | — |
| Total Trades | 596 | — |
| Avg Exposure | 44.8% | ~100% |

**The strategy beats Buy & Hold on risk-adjusted metrics** (Sharpe 0.56 vs 0.47, Calmar 0.27 vs 0.15) with half the drawdown and half the volatility, using only ~45% average exposure.

### 17.5 Commission Sensitivity (Corrected)

| Commission | Ann Return | Sharpe | MaxDD |
|-----------|-----------|--------|-------|
| 0 bps | +5.9% | **0.67** | -20.1% |
| 5 bps | +5.7% | 0.65 | -20.2% |
| 10 bps | +5.5% | 0.62 | -20.4% |
| 15 bps | +5.3% | 0.60 | -21.0% |
| 25 bps | +4.8% | 0.55 | -22.4% |

Only ~0.12 Sharpe drop from 0→25bps. The Pacman-only signal generates ~30 trades/year, making it highly commission-resistant.

### 17.6 Lessons Learned

1. **Always reconcile** trade-level PnL with portfolio equity changes
2. **Test at multiple commission levels**, including zero, to separate signal from implementation
3. **Report both gross and net** performance
4. **Unit-test RM logic** for both long and short directions separately
5. **Report metrics both with and without** risk circuit-breakers
6. **Even tiny per-trade biases** compound catastrophically over long backtests
7. **Simpler is better**: single-scale Pacman beat multi-scale; Pacman-only beat the combined signal

---

*Last updated: 21 February 2026*
*Source of truth: code in `signal_lab/`, `comb_signal_lab/`, and `rust_src/adaptive_mario/`*
*Corrected results: see `BACKTEST_AUDIT_FINDINGS.md` for full audit trail*
