# Preliminary Calibration of the BTC Spot Market

The target annualized volatility is **54.37%**, calculated from 1,095 Binance BTCUSDT daily returns for 2022–2024. The [data passport](BTC_DATA_PASSPORT.md) reports **51.48%** for the full 2022–2025 period. The 2025 observations are reserved for later comparison. The full historical series has already been examined in project diagnostics.

## Parameters and provenance

| Parameter | Value and provenance |
| --- | --- |
| Annualized BTC volatility | 54.37%, calculated from Binance BTCUSDT daily closes for 2022–2024 |
| Spot dealer half-spread (`half_spread`) | Fitted to volatility on a grid of 0.05, 0.10, 0.20, 0.35, 0.50, 0.70, 0.90, and 1.20 USD/BTC. The original mixed scenario uses 0.10 USD/BTC |
| Price scale | Initial price of 100 USD/BTC, inherited from the diagnostic `mixed` scenario |
| Dealers | The `mixed` scenario supplies a target inventory of 5 BTC, quote inventory sensitivity of 0.02, level sizes of 0.1 and 0.2 BTC, and level spacing of 0.1 USD/BTC |
| Fundamental traders | The `mixed` scenario supplies valuations of 99–101 USD/BTC, a response coefficient of 0.005, and a maximum order size of 0.05 BTC |
| Trend traders | The `mixed` scenario supplies an order size of 0.01 BTC, a lookback of five steps, and a 1% limit on price deviation |
| Population and execution settings | The `mixed` scenario contains 45 fundamental traders, 45 trend traders, and 30 dealers. Initial accounts, the 0.1% fee, and the dealer reference based on the last execution price are inherited from this scenario |
| Run length and seeds | 1,500 steps, including 300 burn-in steps, with seeds 101–105. One step represents one calendar day |

At the target inventory, the half-spread gives the distance between the dealer's reference price and either side of the quote. The grid changes the half-spread for all dealers and holds the remaining parameters fixed. It includes the starting value and values around 1% of the initial model price, where the trend traders' price limits can reduce trading activity.

## Comparison criterion

Each grid point uses five simulations with the same set of seeds. The comparison uses median annualized volatility after burn-in. The error is the absolute distance from the target in percentage points. The share of steps without trades indicates whether volatility changes coincide with interruptions in trading. Return ACF, absolute-return ACF, and kurtosis are reserved for validation.

## Results

| Half-spread, USD/BTC | Median annualized volatility | Error, percentage points | Median share of steps without trades |
| ---: | ---: | ---: | ---: |
| 0.10 | 1.88% | 52.49 | 0% |
| 0.90 | 13.40% | 40.97 | 0% |
| 1.20 | 0.00% | 54.37 | 100% |

Of the eight candidates, **0.90 USD/BTC** came closest to the target. Volatility ranged from **1.99% to 17.25%** across the five runs, below the historical target of **54.37%**. At a half-spread of **1.20 USD/BTC**, trading stopped in all five runs. At the starting price of 100, the best bid and ask of 98.80 and 101.20 fell outside the prices agents would accept. Fitting the half-spread alone on this grid leaves a substantial gap from historical volatility.

See the [full grid comparison](../output/btc_calibration/spread_comparison.csv) and [metrics for all 40 runs](../output/btc_calibration/simulation_metrics.csv).

## Reproduction

Run the following command from the project root.

```bash
python3 -m finmath.calibrate_btc_volatility
```
