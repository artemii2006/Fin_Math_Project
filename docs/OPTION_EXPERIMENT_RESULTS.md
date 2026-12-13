# BTC Option Experiment Results

## Option Experiment Results

The main experiment attempted all 450 planned seeds, 1001–1450: 450 runs completed and 0 failed. The fifteen cells combine three disagreement levels and five option quote-depth levels, with thirty independent seed assignments per cell. Every run has 1500 daily steps and discards the first 300; the remaining 1200 determine the outcomes. Calibration, integration-check, and final-experiment seeds are disjoint. The fixed 120-account research population and news-volatility coefficient zero are identical across cells; only D and L change.

Among completed runs, ATM IV coverage ranges from 1200 to 1200 of 1200 retained intervals. The largest absolute deviation of the realized mean investor forecast from its fixed 0.50 baseline is 1.11e-16. Each observation in the tests is a run-level mean, not an individual step. Trade volume counts actual executions once, in BTC equivalent. Quotes are observed before option execution, including intervals without trades.

| D | L | Completed runs | IV-eligible runs | Mean ATM IV (%) | Mean volume (BTC/step) | Mean posted depth (BTC) |
|---|---|---:|---:|---:|---:|---:|
| 0.0 | 0.5 | 30 | 30 | 27.500 | 0.04941 | 0.2054 |
| 0.25 | 0.5 | 30 | 30 | 25.916 | 0.05845 | 0.2045 |
| 0.5 | 0.5 | 30 | 30 | 23.527 | 0.07587 | 0.2014 |
| 0.0 | 0.75 | 30 | 30 | 41.870 | 0.07053 | 0.3259 |
| 0.25 | 0.75 | 30 | 30 | 39.381 | 0.10354 | 0.3210 |
| 0.5 | 0.75 | 30 | 30 | 32.983 | 0.11936 | 0.3115 |
| 0.0 | 1.0 | 30 | 30 | 51.445 | 0.09474 | 0.4465 |
| 0.25 | 1.0 | 30 | 30 | 48.844 | 0.12643 | 0.4408 |
| 0.5 | 1.0 | 30 | 30 | 42.095 | 0.15342 | 0.4301 |
| 0.0 | 1.25 | 30 | 30 | 63.613 | 0.12186 | 0.5536 |
| 0.25 | 1.25 | 30 | 30 | 57.524 | 0.14698 | 0.5558 |
| 0.5 | 1.25 | 30 | 30 | 49.571 | 0.17915 | 0.5474 |
| 0.0 | 1.5 | 30 | 30 | 68.630 | 0.14525 | 0.6587 |
| 0.25 | 1.5 | 30 | 30 | 65.310 | 0.17088 | 0.6589 |
| 0.5 | 1.5 | 30 | 30 | 56.742 | 0.19972 | 0.6598 |

**Table 3. Factorial option outcomes.** IV eligibility requires at least 960 valid observations per run. Mean IV is reported as annualized percentage volatility; volume is the average executed BTC-equivalent notional per retained step. Posted depth sums available bid and ask notional across listings at the pre-execution snapshot. The final inference eligibility and failure counts follow the frozen protocol.

![Option implied volatility and volume across disagreement and depth](../output/option_experiments/option_outcomes.png)

**Figure 4. Mean option outcomes across the factorial grid.** Each point is the mean of the eligible independent replications in a D-by-L cell. Left: annualized ATM IV from pre-execution bid–ask midpoints. Right: actual executed option volume in BTC equivalent per retained step. Lines identify the five quote-depth multipliers. Each run has 1500 steps with 300 discarded; point estimates are not confidence bands. Source: saved final experiment journals and `cell_summary.csv`.

### Primary hypothesis tests

H1 compares high versus low D in ATM IV at L = 1; H2 compares option volume at the same depth. Both use one-sided Welch tests. H3 uses the categorical D-by-L regression contrast with HC3 standard errors. Its effect is the change in the high-minus-low IV difference per 0.25 increase in L. The primary family contains these three tests; Holm-adjusted p-values determine rejection at 0.05. Confidence intervals are two-sided, pointwise 95% intervals without multiplicity adjustment.

| Test | Effect | Pointwise 95% CI | Statistic | Raw p | Holm p | Directional null rejected? |
|---|---:|---|---:|---:|---:|---|
| H1 | -9.3501 | [-10.5256, -8.1746] | -16.193 | 1.0000 | 1.0000 | No |
| H2 | 0.0587 | [0.0563, 0.0611] | 49.667 | 3.11e-30 | 9.34e-30 | Yes |
| H3 | -2.0985 | [-2.5160, -1.6810] | -9.879 | 3.35e-21 | 6.70e-21 | Yes |

H1 effects use ATM IV percentage points, H2 uses BTC per step, and H3 uses ATM IV percentage points per 0.25 increase in L. A failure to reject a directional null is not evidence that the effect is exactly zero.

H1 does not support the specified proposition that greater disagreement raises ATM IV after the primary-family Holm correction. H2 supports the specified proposition that greater disagreement increases executed option volume after the primary-family Holm correction. H3 supports the specified proposition that the high-minus-low disagreement effect decreases with greater option depth after the primary-family Holm correction. All five estimated high-minus-low IV effects are negative. Consequently, the significant negative H3 contrast indicates that the negative disagreement effect becomes more pronounced on average as depth rises. It does not confirm the original economic interpretation of weakening a positive disagreement premium. The five-point response is not strictly monotonic. The signed estimates and intervals describe the direction and magnitude within this simulation; they do not establish corresponding effects in observed BTC option markets.

### Sensitivity and robustness

| L | High-minus-low ATM IV effect (pp) | Pointwise 95% CI | Adjusted p | Holm family |
|---|---:|---|---:|---|
| 0.5 | -3.9731 | [-4.5432, -3.4031] | 1.0000 | additional depth levels |
| 0.75 | -8.8868 | [-9.7760, -7.9976] | 1.0000 | additional depth levels |
| 1.0 | -9.3501 | [-10.5256, -8.1746] | 1.0000 | primary |
| 1.25 | -14.0418 | [-15.5370, -12.5467] | 1.0000 | additional depth levels |
| 1.5 | -11.8882 | [-13.7395, -10.0369] | 1.0000 | additional depth levels |

The L = 1 comparison belongs to the primary three-test family. The other four depths have their own secondary Holm family. The intermediate D = 0.25 cells enter the regression and outcome plots. The interaction slope must be read with the signed high-minus-low effect at all five depths: a negative slope alone does not establish that a positive effect is being weakened if that effect is negative throughout.

![Sensitivity of the disagreement effect to quote depth](../output/option_experiments/liquidity_sensitivity.png)

**Figure 5. Quote-depth sensitivity.** Points show mean ATM IV at D = 0.50 minus mean ATM IV at D = 0.00, in annualized percentage points, at each of five depth levels. Vertical lines are pointwise 95% Welch confidence intervals across independent run-level observations. The horizontal line marks zero. The primary and secondary p-value corrections are stated separately in the sensitivity table. Source: `liquidity_sensitivity.csv`; seeds 1001–1450 with 1500 steps and 300 discarded per replication.

The studentized permutation robustness p-value for H1 is 1.0000. The studentized permutation robustness p-value for H2 is 0.0001. The run-resampling 95% bootstrap interval for the H3 contrast is [-2.4964, -1.6946]. These robustness calculations use 9999 resamples and the fixed protocol seeds; their intervals and p-values are supplementary to the primary family.

The economic mechanism remains heterogeneous investor values, executed positions, constrained BTC hedging, and subsequent historical-volatility feedback. D is absent from the dealer's quote formula. The midpoint is centered on the historical-volatility Black–Scholes value; disagreement affects later IV through BTC hedge flow and subsequent realized-volatility feedback, rather than a within-step option auction. L changes quoted size before funding constraints. Model-generated effects are conditional on this mechanism, a single option dealer, long-only BTC, and the absence of collateral/liquidation. The strong alternating-return pattern identified in combined-model validation remains an empirical limitation even when hypothesis estimates are precise.

Reproduction: `python3 -m finmath.analyze_option_experiments output/option_experiments/option_run_metrics.csv`, then `python3 scripts/build_option_results_section.py` to generate the report section and the shared-legend figure. Run configuration, source version, calibration assessment, and the frozen protocol are stored in `experiment_manifest.json`; raw compressed journals are retained locally and excluded from Git. Tables and plots are generated from the saved final metrics, without replacing missing IV with zero or using integration-check seeds as hypothesis replications.
