# BTC Data, Model Validation, and Experimental Design

## Purpose and Scope

This section documents the empirical BTC data, the preliminary calibration and validation of the spot model, and the design of the option experiments. The spot calibration brought simulated volatility within 0.43 percentage points of the 2022–2024 target. The fitted scenario substantially overstated volatility in the 2025 comparison. Separate combined-model calibration, thirty-seed validation, and all 450 option experiment runs are reported below.

## Empirical Data and Return Characteristics

The empirical sample uses Binance spot BTC/USDT daily candles from 1 January 2022 through 31 December 2025. It contains 1,461 closing prices and 1,460 close-to-close log returns. The data were assembled from 48 monthly archives. Their checksums were verified, and the daily series was checked for missing dates and duplicates. Hotta et al. (2025) also use daily BTC/USDT closing prices from Binance and document heavy tails and weak linear dependence in returns over a different period.

Observed prices are quoted in USDT per BTC. The simulation uses a normalized model currency. We compare dimensionless log returns rather than assume that its price level is a real BTC dollar price. The observations represent one spot pair on one venue.

The daily log return is `ln(P_t / P_(t−1))`. Annualized volatility is the sample standard deviation of daily returns multiplied by `sqrt(365)`. In the full sample, annualized volatility was 51.48% and Pearson kurtosis was 7.33. Lag-one autocorrelation was −0.024 for returns and 0.167 for absolute returns. Tang et al. (2025) examine volatility clustering through the autocorrelation of absolute intraday Bitcoin returns. We use absolute-return autocorrelation as a validation metric and reserve annualized volatility for calibration.

## Preliminary Calibration of the Spot Model

The calibration target was 54.37% annualized volatility, estimated from 1,095 daily Binance BTC/USDT returns for 2022–2024. The initial analysis varied the dealer half-spread in the legacy scenario. The closest value, 0.90 model currency units/BTC, produced median annualized volatility of 13.40%. At a half-spread of 1.20 model currency units/BTC, no trades occurred after burn-in in any of the five runs at that setting.

The updated spot scenario uses relative quotes, a reference price driven by executed order flow, and a smoothed trend response. It contains 35 fundamental traders, 35 trend traders, 20 noise traders, and 30 dealers. We selected one parameter, `news_volatility`, which controls the annualized scale of shocks to fundamental traders’ valuations. The other scenario settings were held fixed. Seven values from 0.00 to 0.75 were examined with five runs per value, using seeds 601–605. Each run contributed 1,095 returns after a 300-step burn-in. We chose the value that minimized the absolute gap between the median annualized volatility of last-execution prices and the historical target.

| Calibration comparison | Selected setting | Median annualized volatility | Gap from target, percentage points |
| --- | ---: | ---: | ---: |
| Legacy spot scenario | Half-spread of 0.90 model currency units/BTC | 13.40% | 40.97 |
| Updated spot scenario | `news_volatility` of 0.75 | 53.94% | 0.43 |
| Binance BTC/USDT target | 2022–2024 | 54.37% | — |

*Table 1. Preliminary calibration results for two distinct spot configurations, compared with the same historical target. The configurations differ in their market dynamics as well as in the fitted parameter.*

The selected news-volatility parameter was the upper endpoint of the tested grid. Across three successive 365-step windows in the five selected calibration runs, median annualized volatility was 71.81%, 48.97%, and 31.99%. The fit over 1,095 steps therefore conceals a substantial change in volatility across the simulated path.

## Development Validation Against 2025 Data

The fitted scenario was compared with 365 daily BTC/USDT returns for 2025 using 30 new simulation seeds, 701–730. Each simulation used 300 burn-in steps and 365 analysis steps. The fit used the 2022–2024 target, with 2025 used for this comparison. The full historical series had already been examined in project diagnostics. The runs in this section are development checks of the spot configuration. The final research design uses 1,500 steps per run and the integrated option market.

For comparability with observed closing prices, the primary simulated series uses the latest actual execution price at the end of each step. The flow-based closing mark is retained as a secondary comparison. The 5th–95th percentile ranges below describe variation between simulation seeds.

| Metric | BTC/USDT, 2025 | Model median | Model 5th–95th percentiles |
| --- | ---: | ---: | ---: |
| Annualized volatility | 41.67% | 70.96% | 45.87% to 75.11% |
| Absolute-return autocorrelation, lag 1 | 0.175 | 0.056 | −0.010 to 0.257 |
| Absolute-return autocorrelation, lag 5 | 0.082 | 0.013 | −0.048 to 0.233 |
| Absolute-return autocorrelation, lag 20 | −0.042 | 0.016 | −0.069 to 0.175 |
| Return autocorrelation, lag 1 | −0.077 | 0.097 | 0.016 to 0.273 |
| Pearson kurtosis | 5.289 | 2.970 | 2.611 to 4.156 |

*Table 2. Observed BTC/USDT returns and simulated returns based on last execution prices under the fitted spot configuration. Lag lengths are measured in days.*

Lag-one absolute-return autocorrelation was positive in 28 of 30 runs. The observed value of 0.175 lies within the model's interpercentile range, and the model median of 0.056 indicates weaker typical clustering. Median annualized volatility exceeds the 2025 observation by 29.29 percentage points, and the model shows lower kurtosis. The flow-based closing mark gives similar results, with annualized volatility of 71.25% and lag-one absolute-return autocorrelation of 0.057. The fitted spot configuration therefore captures the positive short-lag association qualitatively. Its volatility scale and tail behaviour remain materially different in the 2025 comparison.

## Technical and Forecast Checks

We verified partial hedge execution using the existing controlled scenario with a supplied option position. An ordinary BTC purchase consumed 0.15 BTC of the 0.40 BTC available. The hedge requested 0.4561 BTC and filled 0.25 BTC. The execution journal recorded the 0.2061 BTC remainder. This verifies that the hedge uses actual remaining depth and that the recorded position reflects the fill.

An earlier forecast diagnostic used the generator before the option market added cross-sectional normalization. For each of ten seeds we generated 40 forecasts at each of the three planned disagreement levels, with a baseline volatility of 50%. Dispersion increased in the expected order for all ten seeds. The sample mean shifted away from the baseline in all 20 checks with positive disagreement. The median absolute shift was 0.71 percentage points at `D = 0.25` and 1.54 percentage points at `D = 0.50`.

## Integrated Option Market

The implemented research adapter is `finmath.research_model`, used consistently by combined calibration, validation, and factorial runs. Its 120 accounts are 35 fundamental traders, 25 trend traders, 40 option investors, 19 BTC dealers, and one hedging option dealer. The protocol's twenty market makers include the two dealer groups. The forty investor forecasts have a fixed cross-sectional mean of 50% at every step; dealer quotes and hedge Greeks use dynamic historical sigma. Actual pre-execution bid/ask prices and depth, including no-trade steps, feed the run-level collector. [Research configuration](RESEARCH_MODEL.md).

The shared simulation executes option trades after ordinary BTC trading. Executed option trades transfer premiums and update both counterparties’ positions. The market maker computes its BTC hedge from those positions and trades against the remaining BTC depth. At expiry, the engine uses the interval’s final BTC mark to settle expired positions in cash. It checks the funding of all payments before applying them. The journal records option trades, actual BTC hedge fills, and expiry payments.

The integrated valuation mode divides each investor’s forecast factor by the cross-sectional mean. The factors therefore have mean one, while the disagreement parameter changes their dispersion. The research baseline multiplies them by a fixed 0.50; the original demonstration instead follows historical sigma. Research investors compare their own Black–Scholes valuations with the dealer’s two-sided quotes and can buy at ask or sell at bid. The demonstration uses a single contract and records implied volatility from the ask at execution. The research protocol defines its ATM measure from two-sided quotes on near-30-day contracts so it can also include steps with valid quotes and no trades.

## Calibration and Validation Protocol for the Combined Model

The calibration objective is the absolute gap between the model’s median annualized BTC volatility and the 54.37% historical target for 2022–2024. The protocol uses independent simulation seeds for calibration, validation, and the main experiments. With the calibration settings fixed, the validation compares model-implied BTC returns with the 2025 sample. Lag-one autocorrelation of absolute returns is the main check on volatility clustering and is outside the calibration objective. Annualized volatility and Pearson kurtosis provide additional comparisons of return scale and tail behaviour.

## Saved Assessment of the Combined Research Model

The 120-account research configuration has its own completed calibration and validation, separate from the preliminary spot-only results above. The selected news-shock scale is zero. Median calibration volatility is 55.14% against the 54.37% 2022–2024 target. On thirty validation seeds, median 2025-window volatility is 48.54% against 41.67%, and Pearson kurtosis is 5.748 against 5.289. Lag-one return ACF is −0.741 against −0.077, and absolute-return ACF is 0.746 against 0.175. Tail weight is reproduced qualitatively, while dependence remains materially distorted. [Combined assessment, data and figure](COMBINED_BTC_RESULTS.md).

## Option Experiment Design

The implemented experimental design crosses three disagreement levels, `D = 0.00, 0.25, 0.50`, with five option quote-depth multipliers, `L = 0.50, 0.75, 1.00, 1.25, 1.50`. Each combination has 30 independent runs, for **450 seed assignments** with distinct seeds from 1001 through 1450. Each run has 1,500 steps. The first 300 are burn-in and the remaining 1,200 contribute to the run-level outcomes. The research population comprises 35 fundamental traders, 25 trend traders, 40 option investors, and 20 market makers (19 BTC dealers and one hedging option dealer).

The first outcome is mean annualized at-the-money implied volatility (ATM IV). At each eligible step, IV is inferred from the bid–ask midpoint of the selected near-30-day ATM call. Woebbeking (2021) likewise uses a 30-day ATM benchmark to measure cryptocurrency implied volatility. The second outcome is executed option volume in BTC equivalent per step. Every run contributes one observation to each analysis for which it has sufficient data. A run must provide at least 960 valid ATM IV observations to enter the primary IV analysis. The volume analysis retains completed runs with zero option trades.

Buraschi and Jiltsov (2006) study how heterogeneous beliefs affect option prices and volume. We examine whether differences in volatility forecasts produce related effects in the BTC simulation and whether quote depth changes the response of ATM IV.

| Hypothesis | Test |
| --- | --- |
| Greater forecast disagreement raises ATM IV | Compare high and low disagreement at baseline depth using a one-sided Welch test. |
| Greater forecast disagreement raises executed option volume | Compare high and low disagreement at baseline depth using a one-sided Welch test. |
| Greater option quote depth weakens the positive effect of disagreement on ATM IV | Test a planned contrast of the high-minus-low disagreement effects across the five depth levels using a regression with a categorical interaction and HC3 standard errors. |

The analysis plan specifies effect sizes, pointwise 95% confidence intervals, and raw and Holm-adjusted p-values for the three primary tests. The sensitivity analysis compares the ATM IV effect across the five quote-depth levels. The run-level table pairs each seed and factor combination with mean ATM IV, executed option volume, and ATM IV coverage. Coverage is tracked by configuration because differences in quote availability affect which steps contribute to the IV comparison.

## Completed Option Experiments

The completed factorial experiment uses all 450 planned runs, thirty independent seeds per cell, with full 1200-step ATM IV coverage and no failed simulations. At baseline option depth, high disagreement reduces mean ATM IV by 9.350 percentage points (95% CI −10.526 to −8.175), so H1's proposed increase is not supported. Executed option volume rises by 0.05867 BTC per step (95% CI 0.05626 to 0.06109), supporting H2 after Holm correction. The H3 depth contrast is −2.099 IV percentage points per 0.25 increase in L, with a 95% CI of −2.516 to −1.681. All five IV differences are negative: this is an amplification of a negative effect on average, not confirmation of attenuation of a positive premium. These findings are conditional on prescribed historical-volatility dealer quotes, constrained shared-market hedging, and the model's excessive alternating-return dependence.

[Full results, confidence intervals, Holm-adjusted tests, and figures](OPTION_EXPERIMENT_RESULTS.md).

## Reproduction and Supporting Material

- Data provenance and cleaning checks. [BTC data passport](BTC_DATA_PASSPORT.md)
- Calibration and validation results, with links to the underlying output tables. [Legacy calibration](BTC_SPOT_CALIBRATION.md) · [Updated spot assessment](BTC_UPDATED_SPOT_RESULTS.md)
- Order execution, ledger-based hedging, and cash settlement. [Option-market implementation](OPTION_MARKET_CONTRACT.md)
- Run plan, metric definitions, and analysis commands. [Option experiment workflow](OPTION_EXPERIMENT_WORKFLOW.md)

## References for This Section

Buraschi, A., & Jiltsov, A. (2006). Model uncertainty and option markets with heterogeneous beliefs. *The Journal of Finance, 61*(6), 2841–2897. [DOI](https://doi.org/10.1111/j.1540-6261.2006.01006.x)

Hotta, L. K., Trucíos, C., Valls Pereira, P. L., & Zevallos, M. (2025). Forecasting Bitcoin and Ethereum risk measures through MSGARCH models: Does the specification matter? *Brazilian Review of Finance, 23*(1), e202503. [DOI](https://doi.org/10.12660/rbfin.v23n1.2025.92777)

Tang, Y., Arias-Calluari, K., Najafi, M. N., Harré, M. S., & Alonso-Marroquin, F. (2025). Stylized facts of high-frequency Bitcoin time series. *Fractal and Fractional, 9*(10), 635. [DOI](https://doi.org/10.3390/fractalfract9100635)

Woebbeking, F. (2021). Cryptocurrency volatility markets. *Digital Finance, 3*, 273–298. [DOI](https://doi.org/10.1007/s42521-021-00037-3)

**Data source** — [Binance Public Data, monthly BTC/USDT spot archives with daily candles](https://data.binance.vision/?prefix=data/spot/monthly/klines/BTCUSDT/1d/).
