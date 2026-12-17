# Algo-Trading-Hackathon
Trading strategy for 15 anonymised financial assets (A01–A15). Using open data, the strategy is developed and tested. Final performance is evaluated on an unseen future dataset, with the objective of achieving the highest Sharpe ratio among all participants.

# Algo Trading Hackathon — Multi-Signal Trend & Cross-Sectional Momentum

A strictly causal, close-price-only systematic trading strategy for the 15 anonymised assets (`A01`–`A15`), built for `evaluation.py` (where positions dated day `t` are executed on the close of day `t + 2` with trading cost `-0.02` daily standard deviations per unit traded).

## 1. Strategy Idea

Rather than relying on a single signal family or fitting asset-specific parameters, the strategy combines two distinct, low-correlation return drivers in an equal **50 / 50** split, paired with risk-parity-style portfolio construction and turnover control:

1. **Time-Series Breakout + Volatility Brake (50% weight):**
   * Computes normalized Donchian channel breakout signals in `[-1, +1]` across five horizons (`20, 40, 80, 160, 320` trading days) and averages them equally to capture short-, medium-, and long-term trends without tuning a single lookback.
   * Applies a per-asset **VolBrake** by dividing the breakout signal by `clip(vol_pct_21 / vol_pct_100, 0.5, 2.0)`. This automatically dampens exposure when short-term volatility spikes above its 100-day baseline.

2. **Cross-Sectional Momentum Rank (50% weight):**
   * Computes volatility-adjusted log returns `ln(P_t / P_{t-h}) / (vol_pct_100 * sqrt(h))` over `126, 252, 504` trading days, averaging over whichever lookbacks are available on day `t`.
   * Converts daily scores into **cross-sectionally centered percentile ranks** in `(-1, +1)` with an exact zero mean. Using ranks instead of raw z-scores makes this sleeve approximately market-neutral (low correlation to the standalone trend sleeve, ~`0.32`) and bounds outlier signals, cutting tail kurtosis substantially.

3. **Portfolio Construction, Cost Control & Sizing:**
   * **Shrunk correlation-cluster weighting:** Every 21 trading days (after an initial 120-day warmup), estimates the trailing 252-day return correlation matrix `C`, shrinks it halfway toward the identity matrix (`0.5 * I + 0.5 * C`), and weights each asset by `1 / sqrt(sum_j max(C_shrunk_ij, 0))`. Highly correlated clusters share risk rather than dominating the portfolio.
   * **Gross-risk normalization + `0.02` deadband:** Normalizes daily target risk weights so gross risk sums to `1.0`, then only updates an asset's target weight when it moves by more than `0.02`. This eliminates small daily churn that would otherwise be eaten by slippage.
   * **Inverse `EWM(32)` volatility sizing:** Converts buffered risk weights into traded units by dividing by each asset's adaptive `EWM(32)` dollar-difference volatility, matching the additive dollar-return structure of `evaluation.py`.

## 2. How It Was Tested

* **Train / Validation discipline:** Signal families, horizon sets, rank vs. z-score normalization, hard single-asset weight caps, and volatility floors were designed and compared on `train.csv` (2015–2022) first before checking `open_validation.csv` (2023). No per-asset rules or validation-period parameter tuning were used.
* **Key figures (`evaluation.py`, `costs = -0.02`, 2-day execution lag):**

| Period | Sharpe | Adj. Sharpe | 1d-Lag Sharpe | Avg. Holding | Position Bias | Skew | Kurtosis | Max DD |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Train (2015–2022) | **+1.10** | +0.82 | +0.86 | 12.0d | +0.20 | -0.41 | 6.48 | -11.60 |
| Open Validation (2023, `ev` filtered) | **+0.66** | +0.64 | +0.78 | 13.6d | -0.01 | -0.19 | 3.07 | -6.13 |
| Open Validation (2023, continuous) | **+0.53** | — | — | — | — | — | — | — |
| Full (2015–2023) | **+1.04** | +0.81 | +0.85 | 12.1d | +0.17 | -0.40 | 6.32 | -11.60 |

* **Ablations & robustness checks:**
  * *Why ranks instead of z-scores:* Cross-sectional z-scores produced heavy tail risk (Train kurtosis ~`13–15`); switching to centered percentile ranks reduced kurtosis to `6.48` on Train (`3.07` on 2023) without losing Sharpe.
  * *Why combine sleeves:* Adding the cross-sectional rank sleeve lengthened average holding time from `~9d` to `12.0d`, improved `1d-lag` resilience (`+0.86` on Train), reduced Train max drawdown (`-11.60`), and lowered dependence on pure directional trend regimes.
  * *Slippage stress test:* At `3×` the default trading cost (`costs = -0.06`), the strategy retains `+0.86` Train Sharpe (`+0.80` over 2015–2023).
  * *Strict causality & edge-case tests:* Randomly perturbing all prices after multiple cutoff dates (`2017-06-01`, `2020-03-02`, `2023-06-01`) produces `0.0` change in all positions on or before the cutoff. Verified finite outputs on short histories (1–130 rows), constant-price series, missing-value gaps, and single-asset inputs.

## 3. When It Might Fail

* **Low-volatility / single-asset concentration (`A11`):** On `train.csv`, removing `A11` (annualized volatility ~4.5%, low correlation to the main cluster) reduces portfolio Sharpe from `+1.10` to `+0.57`. Because inverse-volatility sizing and correlation-cluster weighting allocate large unit positions to low-volatility diversifiers, a prolonged reversal or rate-shock regime in `A11` would disproportionately hurt performance.
* **Sharp V-shaped reversals & choppy range-bound markets:** Both multi-speed Donchian breakouts and 6–24 month cross-sectional momentum lose money during violent trend reversals or whipsaw sideways regimes (e.g., 2018, the strategy's only negative calendar year in the open data at `-0.05`).
* **Sudden volatility spikes before `EWM(32)` adapts:** Because positions are traded at `t + 2` and sized by trailing `EWM(32)` volatility, an abrupt gap move out of a calm period can cause an outsized one-day loss before the volatility estimate and VolBrake scale risk down.
* **Higher-than-modeled trading costs or illiquidity:** While the `0.02` deadband and ~12-day holding period limit turnover, extreme spread widening or liquidity freezes would erode net Sharpe.
* **Low effective diversification & small-sample variance:** Pairwise correlations across the 15 assets average `0.357` (the first principal component explains `44.8%` of variance, leaving ~`4.3` effective independent bets). Over a single hidden test year, statistical noise alone gives a Sharpe standard error of roughly `±1.0`.

## Running the Strategy

1. Place `train.csv`, `open_validation.csv`, `evaluation.py`, and `strategy.py` in the same folder (data files are excluded from this repository).
2. Install dependencies:
   ```bash
   pip install polars numpy matplotlib
