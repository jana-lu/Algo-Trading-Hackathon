Names: Jana Berghoff & Kevin Wang

# Algo-Trading-Hackathon: Multi-Signal Momentum Strategy
Trading strategy for 15 anonymised financial assets (A01–A15). Using open data, the strategy is developed and tested. Final performance is evaluated on an unseen future dataset, with the objective of achieving the highest Sharpe ratio among all participants.


# README.md

## 1. Idea

Our strategy combines **time-series momentum** and **cross-sectional momentum** to identify trends across 15 anonymized financial assets (A01–A15). The goal is to generate diversified positions that capture persistent price movements while controlling risk and limiting unnecessary trading.

The strategy uses two equally weighted signal components.

### 1.1 Time-Series Momentum

The first component measures how each asset's current price relates to its recent trading range.

We use five lookback windows:

- 20 trading days
- 40 trading days
- 80 trading days
- 160 trading days
- 320 trading days

For each window, we calculate the position of the current price within its rolling high-low range:

\[
Signal = 2\frac{Price-Low}{High-Low}-1
\]

This produces a signal between -1 and +1:

- Positive values indicate that the price is closer to its recent high.
- Negative values indicate that the price is closer to its recent low.
- Values around zero indicate that the price is near the middle of its range.

The five signals are averaged to combine short- and long-term price information.

We also apply a volatility brake. It adjusts the signal according to the ratio between short-term and longer-term volatility, limiting the influence of unusually high short-term volatility.

### 1.2 Cross-Sectional Momentum

The second component compares the performance of different assets.

We calculate volatility-adjusted momentum over three lookback periods:

- 126 trading days
- 252 trading days
- 504 trading days

The momentum values are ranked across all assets on each date. The ranks are centered so that assets with relatively strong momentum receive positive signals, while assets with relatively weak momentum receive negative signals.

The three momentum signals are averaged to produce one cross-sectional signal per asset.

### 1.3 Combining the Signals

The two signal families receive equal weight:

\[
CombinedSignal = 0.5 \cdot TS + 0.5 \cdot XS
\]

This combines information about an asset's own trend with information about its performance relative to other assets.

### 1.4 Portfolio Construction and Risk Management

After combining the signals, we apply several risk-management steps.

**Correlation adjustment**

We estimate correlations using a rolling 252-day window, with a minimum of 60 observations. The correlation matrix is shrunk 50% towards the identity matrix to reduce the influence of noisy estimates.

We then use the estimated correlations to adjust asset weights. Assets that are highly correlated with other assets receive less weight, encouraging diversification.

**Gross exposure normalization**

We normalize the portfolio's gross exposure using a rolling median of historical gross exposure. This helps prevent the overall portfolio exposure from becoming excessively large.

**Deadband**

We apply a deadband of 0.02 to reduce unnecessary position changes. Small changes in the target signal do not automatically trigger a new position.

**Volatility scaling**

Finally, signals are converted into position units using an exponentially weighted estimate of each asset's daily price-difference volatility, with a span of 32 days.

This makes position sizes smaller for assets with higher recent price volatility and larger for assets with lower volatility.

---

## 2. How We Tested It

We follow a chronological testing process to reduce the risk of look-ahead bias and evaluate how the strategy performs on data that was not used to develop it.

### 2.1 Data

The competition provides historical price data for 15 anonymized assets.

Our implementation uses the available price history to calculate momentum, rolling price ranges, volatility and correlations.

The strategy is designed to work using price data only and does not require external market information.

### 2.2 Training and Validation

We use the following datasets:

- **Training data (2015–2022):** Used for developing and evaluating the strategy.
- **Open validation data (2023):** Used to examine performance on a later period.

We concatenate the training and open validation data when calculating rolling indicators. This allows the strategy to use historical information from the training period when generating positions during validation.

### 2.3 Avoiding Look-Ahead Bias

All signals are calculated using information available up to the date on which the signal is generated.

The competition's evaluation framework applies a two-day execution lag: positions generated on a given date are shifted before returns are calculated.

Our testing therefore uses the provided evaluation framework so that the simulated execution timing matches the competition rules.

---

## 3. When It Might Fail

Although the strategy combines several signals and risk controls, it is not expected to perform well in every market environment.

### 3.1 Sudden Market Reversals

Momentum strategies rely on trends persisting. If an asset suddenly reverses direction, the strategy may continue holding a position based on the previous trend and experience losses before the signals adjust.

### 3.2 Sideways and Choppy Markets

When prices move repeatedly up and down without a clear trend, momentum signals can generate false indications. This may lead to repeated position changes and weaker risk-adjusted performance.

### 3.3 Changing Correlations

The correlation adjustment is based on historical relationships between assets. During market stress, correlations can change quickly, making historical estimates less representative of current market conditions.

The rolling correlation estimate may therefore fail to provide sufficient diversification when it is needed most.

### 3.4 Transaction Costs and Slippage

Frequent position changes can reduce performance through transaction costs and slippage.

The deadband is intended to limit unnecessary trading, but it cannot eliminate these costs. In volatile markets, execution costs may be higher than expected.

### 3.5 Limited Historical Data

Longer momentum windows require substantial historical data. When the available history is limited, estimates may be less reliable and the strategy may behave differently during the early part of the dataset.

### 3.6 Parameter Sensitivity

The strategy depends on several parameter choices, including momentum lookbacks, volatility windows, correlation windows and the deadband threshold.

If performance depends too heavily on these particular settings, it may indicate overfitting. A strategy that performs well on historical data may not generalize to unseen future data.

### 3.7 Delayed Reaction to New Market Conditions

The use of rolling windows and exponentially weighted volatility estimates makes the strategy relatively stable, but also means that it may react slowly to sudden changes in market conditions.

This can result in positions that are no longer appropriate for the current environment.

---

## Conclusion

Our strategy combines time-series momentum and cross-sectional momentum with correlation-based diversification and volatility scaling.

The main idea is to capture persistent trends while controlling portfolio risk and avoiding unnecessary trading. We use multiple lookback periods to reduce dependence on a single investment horizon and evaluate the strategy using the competition's evaluation framework.

Its main weaknesses are the possibility of trend reversals, choppy markets, changing correlations, transaction costs and sensitivity to parameter choices. Ultimately, its performance on unseen future data will determine whether the approach generalizes beyond the historical testing period.
