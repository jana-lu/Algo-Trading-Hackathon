
"""Algo trading hackathon: long-short momentum strategy.

Put this file in the same folder as evaluation.py, train.csv
and open_validation.csv.

Run:
    python strategy.py
"""

import polars as pl
import numpy as np

import evaluation as ev

DATE = ev.DATE  # "AsOfDate"


def load_prices(path: str) -> pl.DataFrame:
    """Load price data and convert it into the format expected by evaluation.py."""

    bars = pl.read_csv(path, try_parse_dates=True)

    prices = (
        bars
        .pivot(on="asset", index="date", values="close")
        .rename({"date": DATE})
    )

    return (
        prices
        .with_columns(pl.col(DATE).cast(pl.Date))
        .sort(DATE)
    )


def my_strategy(prices: pl.DataFrame) -> pl.DataFrame:
    """20-day cross-sectional long-short momentum strategy.

    Each day:
    - Long the 3 assets with the strongest 20-day momentum.
    - Short the 3 assets with the weakest 20-day momentum.
    - Hold no position in the remaining assets.

    Positions are dated at signal date t.
    evaluation.py applies the t+2 execution delay.
    """

    assets = [c for c in prices.columns if c != DATE]

    # Strategy parameters
    lookback = 20
    n_long = 3
    n_short = 3

    # Extract closing prices as a NumPy array
    price_values = prices.select(assets).to_numpy()

    n_dates, n_assets = price_values.shape

    # Calculate trailing 20-day percentage returns
    momentum = np.full((n_dates, n_assets), np.nan)

    momentum[lookback:] = (
        price_values[lookback:] / price_values[:-lookback] - 1
    )

    # Initialise all positions at zero
    positions = np.zeros((n_dates, n_assets))

    # Calculate positions for each date
    for i in range(lookback, n_dates):

        row = momentum[i]

        # Identify assets with valid momentum values
        valid_assets = np.flatnonzero(np.isfinite(row))

        if len(valid_assets) < n_long + n_short:
            continue

        # Sort assets from weakest to strongest momentum
        ranked = valid_assets[np.argsort(row[valid_assets])]

        # Select the weakest and strongest assets
        short_assets = ranked[:n_short]
        long_assets = ranked[-n_long:]

        # Assign equal position sizes
        positions[i, long_assets] = 1 / (n_long + n_short)
        positions[i, short_assets] = -1 / (n_long + n_short)

    # Convert positions into a Polars DataFrame
    position_data = {
        DATE: prices[DATE]
    }

    for j, asset in enumerate(assets):
        position_data[asset] = positions[:, j]

    return pl.DataFrame(position_data)


if __name__ == "__main__":

    # Load training and validation data
    train = load_prices("train.csv")
    val = load_prices("open_validation.csv")

    # Combine both datasets so validation has access to historical prices
    full = pl.concat([train, val])

    val_start = val[DATE][0]

    # Evaluate on training data
    train_positions = my_strategy(train)

    print("\nTRAIN RESULTS")
    print(ev.calc_key_figures(train_positions, train))

    # Evaluate on open validation data
    val_positions = my_strategy(full).filter(pl.col(DATE) >= val_start)

    print("\nVALIDATION RESULTS")
    print(ev.calc_key_figures(val_positions, full))

    # Optional: save evaluation dashboard
    # ev.plot_key_figures(val_positions, full).savefig("dashboard.png")


