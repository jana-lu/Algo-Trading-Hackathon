# Algo-Trading-Hackathon: Multi-Signal Momentum Strategy
Trading strategy for 15 anonymised financial assets (A01–A15). Using open data, the strategy is developed and tested. Final performance is evaluated on an unseen future dataset, with the objective of achieving the highest Sharpe ratio among all participants.


# 1. The idea
The strategy trades 15 assets (A01 to A15) using only daily closing prices. It is built on momentum: the tendency of price trends to continue for some time. It buys assets that have been strong and sells short assets that have been weak.
Two signals, weighted 50/50
- Time-series breakout compares each asset with its own history. It measures where today’s price lies between the lowest and highest price of the past 20, 40, 80, 160 and 320 days. A price at the top of the range gives +1 and a price at the bottom gives -1. The five readings are averaged, so both short and long trends count.
This signal is then adjusted by a volatility brake. It divides the signal by the ratio of 21-day to 100-day volatility, limited to between 0.5 and 2. An unusually volatile asset gets a smaller signal and an unusually calm one a larger signal.
- Cross-sectional momentum compares the assets with each other. It ranks them by volatility-adjusted return over 126, 252 and 504 days and averages the rankings. Stronger assets receive positive scores and weaker assets negative scores.

From signals to positions
1.  Diversification: assets that are positively correlated with many others receive less weight. Correlations are estimated over 252 days, shrunk by half to reduce noise, and updated every 21 days.
2.  Exposure control: the weights are normalised by total signal strength. When signals are weaker than their median over the past 252 days, the strategy holds smaller positions.
3.  Trading buffer: a target weight is only updated if it moves by more than 0.02, which limits unnecessary trading.
4.  Risk scaling: each weight is divided by the asset’s recent price volatility to give the number of units to hold.

# 2. How it was tested
The strategy was backtested with the provided evaluation script on two datasets:
• Training data: used to run and assess the strategy.
• Open validation data: performance is measured on this later period, with the training data serving as price history for the rolling calculations.
The strategy is causal: a position dated day t uses only information available up to day t, and is traded at the close of day t+2. This prevents it from using future prices.
These tests have limits. We did not carry out walk-forward testing, a systematic check of how sensitive results are to the parameters, or a separate evaluation of each signal. The open validation data is also not fully unseen if it influenced design choices. Past performance therefore does not show how the strategy will perform on new data.

# 3. When it might fail
• Sideways, choppy markets: prices repeatedly reverse, so the strategy tends to buy near highs and sell near lows.
• Sharp reversals: the longer lookback windows react slowly, so positions can remain in the old direction after the market has turned.
• Similar signals: both signals rely on momentum and may lose money at the same time.
• Weak signals: holding smaller positions limits exposure but does not prevent losses.
• Correlation spikes: in a crisis, assets often start moving together faster than the correlation estimate can adjust.
• Very quiet or stale prices: volatility close to zero can lead to very large positions, as there is no fixed position limit.
• Overfitting: the windows and thresholds may suit the historical data better than future markets.
