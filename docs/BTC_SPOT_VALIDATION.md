# Validation of the Legacy BTC Spot Model

The check examines volatility clustering, the tendency for large price movements to follow large movements and small movements to follow small movements. The main metric is the autocorrelation of absolute daily returns at lags of 1, 5, and 20 days. Lag-one return autocorrelation and Pearson kurtosis provide additional comparisons. Annualized volatility measures the scale of price moves.

## Data and configuration

The historical sample contains 365 Binance BTCUSDT daily returns for 2025. The December 31, 2024 close provides the starting price for the January 1 return. The preliminary calibration target was estimated over 2022–2024. The full historical series has previously been examined in project diagnostics. [Data passport](BTC_DATA_PASSPORT.md)

The mixed spot scenario uses the half-spread of **0.90 USD/BTC** selected during preliminary calibration. We ran **30 simulations** with seeds **201–230**, separate from calibration seeds 101–105. Each simulation has 300 burn-in steps followed by 365 analysis steps, matching the length of the observed return series. [Preliminary calibration](BTC_SPOT_CALIBRATION.md)

Each historical value is compared with the model median and the 5th–95th percentile range across runs. This range describes variation between seeds. A correlation is undefined when either series in the comparison is constant. The comparison table gives the number of runs with a defined estimate.

## Results

| Metric | BTCUSDT, 2025 | Model median | Model 5th–95th percentiles |
| --- | ---: | ---: | ---: |
| Absolute-return ACF, lag 1 | 0.175 | 0.994 | 0.614 to 1.000 |
| Absolute-return ACF, lag 5 | 0.082 | 0.961 | 0.358 to 1.000 |
| Absolute-return ACF, lag 20 | −0.042 | 0.811 | −0.222 to 1.000 |
| Return ACF, lag 1 | −0.077 | 0.323 | 0.139 to 1.000 |
| Pearson kurtosis | 5.289 | 1.274 | 1.005 to 8.364 |
| Annualized volatility | 41.67% | 15.80% | 1.75% to 17.31% |

Absolute-return correlations at lags 1 and 5 are positive in the data and in all 30 runs. The correlations are much stronger in the model. At lag 20 the historical value is close to zero, while the model median remains high. Among the 29 runs with trades at every step, median lag-one absolute-return ACF is still **0.993**. The excessive persistence therefore also appears when trading continues throughout the run.

Quantitative validation of clustering remains open. The combined model will be checked once option trades, hedging, and expiry are available within a single simulation cycle.

See the [data-versus-model comparison](../output/btc_validation/data_vs_model.csv) and [metrics for all 30 runs](../output/btc_validation/simulation_metrics.csv).

## Reproduction

Run the following command from the project root.

```bash
python3 -m finmath.validate_btc_spot_model
```
