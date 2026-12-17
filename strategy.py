"""Algo trading hackathon: Multi-Signal Trend + Cross-Sectional Momentum Rank.

Combines two low-correlation, close-price-only signal families across A01-A15:
  1. Time-Series Breakout with VolBrake (50% weight):
       Multi-speed Donchian channel breakout over (20, 40, 80, 160, 320) days,
       divided per asset by clip(vol_pct_21 / vol_pct_100, 0.5, 2.0).
  2. Cross-Sectional Momentum Rank (50% weight):
       Equal-weighted average over available lookbacks (126, 252, 504) days of
       cross-sectionally centered percentile ranks of volatility-adjusted log returns.
  3. Shrunk correlation-cluster risk weighting (252d rolling window, refreshed every 21d).
  4. Daily gross-risk normalization + 0.02 deadband to control turnover and slippage.
  5. Inverse EWM(32) dollar-diff volatility scaling.

Strictly causal: positions dated day t use only data up to and including day t
(traded on the close of day t + 2 per evaluation.py).
"""

from pathlib import Path

import numpy as np
import polars as pl

import evaluation as ev

DATE = ev.DATE  # "AsOfDate"

# Strategy parameters
BREAKOUT_LOOKBACKS = (20, 40, 80, 160, 320)
XSMOM_LOOKBACKS = (126, 252, 504)
TS_WEIGHT = 0.50          # 50% Time-Series Breakout+VolBrake / 50% Cross-Sectional Momentum Rank
VB_FAST_WINDOW = 21       # Fast % vol window for VolBrake
VB_SLOW_WINDOW = 100      # Baseline % vol window for VolBrake & XSMOM vol scaling
VB_CLIP = (0.5, 2.0)
CORR_WINDOW = 252
CORR_MIN_SAMPLES = 60
CORR_START_DAY = 120
CORR_REBAL_EVERY = 21
CORR_SHRINK = 0.50
DEADBAND = 0.02
EWM_VOL_SPAN = 32


def load_prices(path: str) -> pl.DataFrame:
    """Reads a long csv (date, asset, open, high, low, close, volume) and returns
    the format evaluation.py wants: AsOfDate + one close-price column per asset."""
    bars = pl.read_csv(path, try_parse_dates=True)
    prices = bars.pivot(on="asset", index="date", values="close").rename({"date": DATE})
    return prices.with_columns(pl.col(DATE).cast(pl.Date)).sort(DATE)


def _centered_percentile_rank(scores: np.ndarray) -> np.ndarray:
    """Cross-sectional centered percentile rank per row in (-1, 1) with average ties.

    For n_valid finite values in a row, maps rank r in [1, n_valid] to
    (2 * r - (n_valid + 1)) / n_valid, which has exact zero cross-sectional mean.
    Returns NaN where input is non-finite or when fewer than 2 assets are valid.
    """
    n_rows, n_cols = scores.shape
    out = np.full((n_rows, n_cols), np.nan, dtype=float)
    for t in range(n_rows):
        row = scores[t]
        valid = np.isfinite(row)
        n_valid = int(valid.sum())
        if n_valid < 2:
            continue
        vals = row[valid]
        order = np.argsort(vals, kind="mergesort")
        sorted_vals = vals[order]
        ranks = np.empty(n_valid, dtype=float)
        i = 0
        while i < n_valid:
            j = i + 1
            while j < n_valid and sorted_vals[j] == sorted_vals[i]:
                j += 1
            avg_rank = 0.5 * (i + 1 + j)  # 1-based average rank for ties
            ranks[order[i:j]] = avg_rank
            i = j
        out[t, valid] = (2.0 * ranks - (n_valid + 1.0)) / float(n_valid)
    return out


def _compute_positions_numpy(
    P: np.ndarray,
    R: np.ndarray,
    vol_diff_ewm: np.ndarray,
    vol_pct_100: np.ndarray,
    vol_pct_21: np.ndarray,
    brk_hi_list: list[np.ndarray],
    brk_lo_list: list[np.ndarray],
) -> np.ndarray:
    """Core strictly causal signal & portfolio construction on aligned NumPy arrays."""
    n_rows, n_cols = P.shape
    if n_rows == 0 or n_cols == 0:
        return np.zeros((n_rows, n_cols), dtype=float)

    # 1a. Multi-speed Donchian breakout signal in [-1, 1]
    brk_sum = np.zeros((n_rows, n_cols), dtype=float)
    for hi, lo in zip(brk_hi_list, brk_lo_list):
        span = np.where((hi - lo) > 1e-12, hi - lo, np.nan)
        b = 2.0 * (P - lo) / span - 1.0
        brk_sum += np.nan_to_num(b, nan=0.0)
    brk_sig = brk_sum / len(BREAKOUT_LOOKBACKS)

    # 1b. Per-asset VolBrake applied to the breakout sleeve
    vol_ratio = np.divide(
        vol_pct_21,
        vol_pct_100,
        out=np.ones_like(vol_pct_100),
        where=np.isfinite(vol_pct_100) & (vol_pct_100 > 1e-12),
    )
    vol_ratio = np.clip(np.nan_to_num(vol_ratio, nan=1.0), VB_CLIP[0], VB_CLIP[1])
    ts_sig = brk_sig / vol_ratio

    # 2. Multi-horizon Cross-Sectional Momentum Rank (126, 252, 504d)
    # Averages across available lookbacks per day so shorter horizons activate first.
    xs_sum = np.zeros((n_rows, n_cols), dtype=float)
    xs_cnt = np.zeros((n_rows, n_cols), dtype=float)
    for h in XSMOM_LOOKBACKS:
        if n_rows <= h:
            continue
        p_now = P[h:]
        p_lag = P[:-h]
        valid_px = np.isfinite(p_now) & np.isfinite(p_lag) & (p_now > 0.0) & (p_lag > 0.0)
        log_ret = np.full((n_rows, n_cols), np.nan, dtype=float)
        safe_ratio = np.where(valid_px, p_now / np.where(valid_px, p_lag, 1.0), 1.0)
        log_ret[h:] = np.where(valid_px, np.log(safe_ratio), np.nan)

        denom = vol_pct_100 * np.sqrt(float(h))
        score = np.divide(
            log_ret,
            denom,
            out=np.full_like(log_ret, np.nan),
            where=np.isfinite(denom) & (denom > 1e-12),
        )
        ranked = _centered_percentile_rank(score)
        finite_r = np.isfinite(ranked)
        xs_sum += np.where(finite_r, ranked, 0.0)
        xs_cnt += finite_r.astype(float)

    xs_sig = np.divide(xs_sum, xs_cnt, out=np.zeros_like(xs_sum), where=xs_cnt > 0.0)

    # Combine sleeves (50% Time-Series Breakout+VolBrake, 50% Cross-Sectional Momentum Rank)
    raw_sig = TS_WEIGHT * ts_sig + (1.0 - TS_WEIGHT) * xs_sig

    # 3. Shrunk correlation-cluster risk weighting (recomputed every 21 trading days)
    div_w = np.ones((n_rows, n_cols), dtype=float)
    last_w = np.ones(n_cols, dtype=float)
    if n_cols > 1:
        for t in range(n_rows):
            if t >= CORR_START_DAY and (t % CORR_REBAL_EVERY == 0):
                win = R[max(1, t - CORR_WINDOW + 1) : t + 1]
                win = win[np.all(np.isfinite(win), axis=1)]
                if len(win) >= CORR_MIN_SAMPLES:
                    stds = np.std(win, axis=0)
                    if np.all(stds > 1e-12):
                        corr = np.nan_to_num(np.corrcoef(win, rowvar=False), nan=0.0)
                    else:
                        corr = np.eye(n_cols, dtype=float)
                        active = stds > 1e-12
                        if active.sum() >= 2:
                            sub = np.nan_to_num(np.corrcoef(win[:, active], rowvar=False), nan=0.0)
                            idx = np.where(active)[0]
                            corr[np.ix_(idx, idx)] = sub
                    corr_s = CORR_SHRINK * corr + (1.0 - CORR_SHRINK) * np.eye(n_cols)
                    eff_n = np.maximum(corr_s, 0.0).sum(axis=1)
                    last_w = 1.0 / np.sqrt(np.maximum(eff_n, 1e-6))
            div_w[t] = last_w

    # 4. Daily gross-risk normalization + deadband buffer
    target_risk = raw_sig * div_w
    gross_risk = np.nansum(np.abs(target_risk), axis=1, keepdims=True)

    typical = pl.Series(gross_risk[:, 0]).rolling_median(252, min_samples=20).to_numpy()
    denom = np.fmax(gross_risk, typical[:, None])
    norm_risk = np.divide(
        target_risk,
        denom,
        out=np.zeros_like(target_risk),
        where=denom > 1e-12,)
        
    """norm_risk = np.divide(
        target_risk,
        gross_risk,
        out=np.zeros_like(target_risk),
        where=gross_risk > 1e-12,
    )"""

    buffered = np.zeros_like(norm_risk)
    buffered[0] = norm_risk[0]
    for t in range(1, n_rows):
        move = np.abs(norm_risk[t] - buffered[t - 1]) > DEADBAND
        buffered[t] = np.where(move, norm_risk[t], buffered[t - 1])

    # 5. Inverse EWM(32) dollar-diff volatility scaling
    #vol_diff_ewm = np.fmax(vol_diff_ewm, 0.5 * vol_pct_100 * np.abs(P))
    safe_vol = np.where(np.isfinite(vol_diff_ewm) & (vol_diff_ewm > 1e-12), vol_diff_ewm, np.nan)
    positions = np.divide(buffered, safe_vol, out=np.zeros_like(buffered), where=~np.isnan(safe_vol))
    positions = np.nan_to_num(positions, nan=0.0, posinf=0.0, neginf=0.0)
    return positions


def my_strategy(prices: pl.DataFrame) -> pl.DataFrame:
    """Returns positions: AsOfDate + one column per asset, the number of units to hold each day.

    A position dated day t is traded on the close of day t+2, so only use data up to day t
    (rolling windows and shift(+n) are fine, shift(-n) looks into the future).
    """
    prices = prices.with_columns(pl.col(DATE).cast(pl.Date)).sort(DATE)
    assets = [c for c in prices.columns if c != DATE]

    px = prices.select(
        pl.col(c).cast(pl.Float64).fill_nan(None).fill_null(strategy="forward").alias(c)
        for c in assets
    )
    diff = px.select(pl.col(assets).diff())
    pct = px.select((pl.col(c).diff() / pl.col(c).shift(1)).alias(c) for c in assets)

    P = px.to_numpy().astype(float)
    R = pct.to_numpy().astype(float)

    vol_diff_ewm = (
        diff.select(pl.col(assets).ewm_std(span=EWM_VOL_SPAN, min_samples=10).fill_null(strategy="forward"))
        .to_numpy()
        .astype(float)
    )
    vol_pct_100 = (
        pct.select(pl.col(assets).rolling_std(VB_SLOW_WINDOW, min_samples=10).fill_null(strategy="forward"))
        .to_numpy()
        .astype(float)
    )
    vol_pct_21 = (
        pct.select(
            pl.col(assets)
            .rolling_std(VB_FAST_WINDOW, min_samples=max(5, VB_FAST_WINDOW // 2))
            .fill_null(strategy="forward")
        )
        .to_numpy()
        .astype(float)
    )

    brk_hi_list: list[np.ndarray] = []
    brk_lo_list: list[np.ndarray] = []
    for lb in BREAKOUT_LOOKBACKS:
        min_p = max(5, lb // 2)
        brk_hi_list.append(px.select(pl.col(assets).rolling_max(lb, min_samples=min_p)).to_numpy().astype(float))
        brk_lo_list.append(px.select(pl.col(assets).rolling_min(lb, min_samples=min_p)).to_numpy().astype(float))

    positions = _compute_positions_numpy(
        P=P,
        R=R,
        vol_diff_ewm=vol_diff_ewm,
        vol_pct_100=vol_pct_100,
        vol_pct_21=vol_pct_21,
        brk_hi_list=brk_hi_list,
        brk_lo_list=brk_lo_list,
    )

    return prices.select(
        DATE,
        *(pl.Series(asset, positions[:, i]) for i, asset in enumerate(assets)),
    )


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    train = load_prices(str(here / "train.csv"))
    val = load_prices(str(here / "open_validation.csv"))
    full = pl.concat([train, val])  # train is history for the rolling windows in validation
    val_start = val[DATE][0]

    print("Train:", ev.calc_key_figures(my_strategy(train), train))

    val_positions = my_strategy(full).filter(pl.col(DATE) >= val_start)
    print("Open validation:", ev.calc_key_figures(val_positions, full))

    # Optional: save the evaluation dashboard
    # ev.plot_key_figures(val_positions, full).savefig(here / "dashboard.png")