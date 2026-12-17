# The idea

The strategy trades 15 assets using only closing prices. It buys what has been going up and shorts what has been going down, blending two momentum signals:

- Time-series breakout: where is each asset within its own high-low range over 20 to 320 days? This signal is reduced when the asset's volatility is unusually high, and increased when it is low.
- Cross-sectional momentum: how does each asset rank against the others over 126, 252 and 504 days, adjusted for volatility?

Assets that move with many others get less weight, small weight changes are ignored to limit trading, and more volatile assets get fewer units.

Our improvement: when total signal strength is below its one-year median, the strategy now holds smaller positions instead of staying fully invested.

# How it was tested

We backtested it on the training data and the open validation data, using the training data as history for the latter. Positions use only information available up to that day and are traded two days later.

The new rule improved the Sharpe ratio by about 1%. We also considered a minimum volatility level to prevent oversized positions, but it made no difference to the results.

# When it might fail
- Choppy markets: it repeatedly buys near highs and sells near lows.
- Sharp reversals: it is slow to change direction.
- Weak signals: it now holds less, but can still lose money on the positions it keeps.
- Correlation spikes: its correlation estimate reacts with a delay.
- Quiet or stale prices: very low volatility can still lead to large positions.
- Both signals together: both rely on momentum, so they may fail at the same time.
