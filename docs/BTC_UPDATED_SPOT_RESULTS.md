# Validation of the Updated BTC Spot Model

The check uses engine revision `fccedcb`. The `liquidity_config` scenario uses relative quotes, a reference price driven by executed order flow, a smoothed response from trend traders, and random changes in fundamental valuations. It contains 35 fundamental traders, 35 trend traders, 20 noise traders, and 30 dealers. The option experiments specify a separate population. [Scenario definition](../finmath/presets.py) · [Price mechanism](SPOT_DYNAMICS.md)

## Calibration and validation data

The fitted parameter, `news_volatility`, is the annualized scale of random news shocks that change fundamental traders' valuations. Seven values from 0% to 75% were tested with five runs each, using seeds 601–605. All other parameters come from `liquidity_config(public_news=True, smooth_trends=True)`.

The target is **54.37%** annualized volatility, estimated from 1,095 daily BTCUSDT returns for 2022–2024. Each model run uses 1,095 steps after burn-in for comparison. We choose the `news_volatility` value whose median annualized last-trade volatility comes closest to the historical target. On a step without trades, the return series uses the latest known execution price. [Data passport](BTC_DATA_PASSPORT.md)

The chosen configuration is checked using 365 daily BTCUSDT returns for 2025 and 30 fresh runs with seeds 701–730. Each run has 300 burn-in steps and 365 analysis steps. We examine two model series, the last execution price and the flow-based closing mark. The comparison with Binance closing prices uses the last execution price as its primary series. The full historical period was previously used in project diagnostics.

The primary check is absolute-return autocorrelation at lags of 1, 5, and 20 days. We compare the historical values with the model median and the 5th–95th percentile range across runs. Return autocorrelation, Pearson kurtosis, and annualized volatility supplement the comparison.

## Results

The calibration selected **75%** news volatility, the highest value on the tested grid. Median last-trade volatility was **53.94%** against a target of **54.37%**, an absolute gap of **0.43 percentage points**. [Comparison of the seven values](../output/updated_spot_assessment/news_volatility_grid.csv) · [35 calibration runs](../output/updated_spot_assessment/calibration_runs.csv)

For the selected configuration and the same five calibration seeds, median volatility across successive 365-step windows was **71.81%, 48.97%, and 31.99%**. The scale of price moves changes over the simulation. The result over all 1,095 steps conceals higher volatility in the first window, which has the same length as the 2025 validation window. [Volatility by window](../output/updated_spot_assessment/calibration_runs.csv)

| Metric for 2025 | BTCUSDT | Median based on execution prices | Median based on model closing marks |
| --- | ---: | ---: | ---: |
| Annualized volatility | 41.67% | 70.96% | 71.25% |
| Absolute-return ACF, lag 1 | 0.175 | 0.056 | 0.057 |
| Absolute-return ACF, lag 5 | 0.082 | 0.013 | 0.019 |
| Absolute-return ACF, lag 20 | −0.042 | 0.016 | 0.014 |
| Return ACF, lag 1 | −0.077 | 0.097 | 0.087 |
| Pearson kurtosis | 5.289 | 2.970 | 2.946 |

Lag-one absolute-return autocorrelation is positive in 28 of 30 runs based on execution prices. The historical value of 0.175 falls within the model's 5th–95th percentile range of −0.010 to 0.257, with a median of 0.056. The model captures the positive sign of the short-term association. Its typical magnitude is lower than observed. The model overstates annualized volatility in 2025 and understates kurtosis. These findings describe the diagnostic scenario at the fitted parameter value. Final validation uses the model with option trading and the research population. [Data-versus-model comparison](../output/updated_spot_assessment/data_vs_model.csv) · [30 validation runs](../output/updated_spot_assessment/validation_runs.csv)

## Technical check of hedge execution

In the existing test scenario, an ordinary purchase consumes 0.15 BTC of the 0.40 BTC available. The hedge requests 0.4561 BTC and fills the remaining 0.25 BTC. The journal records 0.2061 BTC unfilled, and the BTC position increases from 0.10 to 0.35 BTC. Repeating the run with the same seed gives the same result. This check covers hedge execution for a supplied option position. [Integrated demonstration](../finmath/demo_integrated.py) · [Partial-fill journal](../output/integrated_partial/hedge_journal.csv)

## Forecast diagnostics before the experiments

We checked 40 forecasts at each level of `D` on seeds 521–530, with a common base volatility of 50%. Dispersion increased in all ten checks. The mean differed from the base in all 20 cases with positive `D`. The median absolute deviation was 0.71 percentage points at `D = 0.25` and 1.54 percentage points at `D = 0.50`. Repeat this check with the integrated forecast mechanism before the experiments. [Forecast diagnostics table](../output/disagreement_diagnostics/forecasts.csv)

## Reproduction

Run these commands from the project root.

```bash
python3 -m finmath.assess_btc_spot_dynamics
python3 -m finmath.check_disagreement_forecasts
```
