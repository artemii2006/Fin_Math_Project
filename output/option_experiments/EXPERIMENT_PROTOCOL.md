# BTC Option Experiment Protocol

The shared simulation executes option trades, transfers premiums, hedges actual option positions on the BTC market, and settles expired positions in cash. The research configuration in `finmath.research_model` supplies two-sided option quotes at the specified depth levels and renewable contracts for the 30-day ATM measure. Freeze the configuration, code version, and integration parameters before the final runs. [Option-market implementation](OPTION_MARKET_CONTRACT.md) · [Experiment workflow](OPTION_EXPERIMENT_WORKFLOW.md) · [Research configuration](RESEARCH_MODEL.md)

## Research question and design

We examine how disagreement about volatility forecasts affects implied volatility and BTC option trading volume, and how the first effect depends on option quote depth.

| Item | Design |
| --- | --- |
| Agents | 120 agents — 35 fundamental BTC traders, 25 trend BTC traders, 40 option investors, and 20 market makers (19 BTC dealers plus one hedging option dealer) |
| Run length | 1,500 steps, including 300 burn-in steps. All final metrics use the next 1,200 steps, carrying forward market and portfolio state |
| Time scale | Daily steps and a 365-day year. Freeze the expiry schedule and contract replacement rule in the configuration |
| Factors | Three disagreement levels `D` × five quote depth levels `L` |
| Replications | 30 distinct seeds in each of 15 combinations, for 450 runs |
| Unit of analysis | One run, represented by one row of metrics |

**Factor levels.** `D = 0.00 / 0.25 / 0.50` represents low, medium, and high disagreement on the current generator's log scale. `L = 0.50 / 0.75 / 1.00 / 1.25 / 1.50` multiplies the baseline size of each option market maker's bid and ask before capital and risk limits are applied. `L = 1.00` is the reference level for the first two primary comparisons. Freeze the baseline size and limits in the configuration. Only `D` and `L` vary across combinations. Spot depth, fees, and pricing rules use a common configuration. Record the actual posted option depth to verify that capital and risk limits preserve differences between levels of `L`. [Forecast generator](../finmath/options/disagreement.py)

For the shared run, freeze the BTC price definition (`price_mark`), dealer reference rule (`dealer_anchor`), news process, and absolute or relative quote convention. With `flow_reference`, retain both the last execution price and the model closing mark when comparing with Binance closes. The diagnostic `liquidity_config` includes noise traders and is used to study spot dynamics. The table above specifies the research population. [Spot dynamics](SPOT_DYNAMICS.md) · [Diagnostic configuration](../finmath/presets.py)

Assign one fixed seed to each run. Index `L` in ascending order with `j = 0…4`, `D` with `i = 0…2`, and the replication with `r = 1…30`. The run seed is `1000 + 30 × (3j + i) + r`, yielding 1001–1450 with no duplicates. Reserve 501–515 for the integration check, 301–399 for combined-model calibration, and 401–499 for combined-model validation. The forecast diagnostics use 521–530. The updated spot scenario uses 601–605 for calibration and 701–730 for validation. Earlier spot studies used 101–130 and 201–230. [Updated spot assessment](BTC_UPDATED_SPOT_RESULTS.md)

## Factor checks

All 40 option investors share the same baseline annualized forecast, `base_vol`. The research configuration fixes `base_vol = 0.50` in every combination. Investor forecasts remain fixed within a run; dealer quotes and hedge Greeks separately use changing historical volatility. At every step, the mean of the 40 individual forecasts must match the baseline within an absolute tolerance of `1e-10` in annualized volatility units expressed as fractions. At `D = 0`, all forecasts coincide. In a check using the same random deviations across disagreement levels, verify that the forecast standard deviation rises with `D`. Save the mean, standard deviation, and minimum forecast for each run.

The standalone forecast generator targets the theoretical mean. The integrated demonstration normalizes its realized forecast factors to have a cross-sectional mean of one. Use `python3 -m finmath.check_disagreement_forecasts --integrated` to check the normalized forecasts. For the research configuration, verify that `D` changes individual valuations and orders while the spread, price markup, and IV rules are held fixed. [Forecast generator](../finmath/options/disagreement.py) · [Diagnostic script](../finmath/check_disagreement_forecasts.py)

## Run-level metrics

**Mean ATM IV.** At each analysis step, select one European call after quotes are posted and before orders are executed. Select the active expiry closest to 30 calendar days within the 25–35 day range. Break a tie in favor of the shorter expiry. Within that expiry, select the strike closest to spot by `|ln(K/S)|`, with a maximum distance of 0.02. Break ties by choosing the lower strike and then the first identifier in lexicographic order. Select the contract before checking its quotes.

The market price used to infer IV is the midpoint of the selected contract's best bid and ask, with positive remaining sizes and `0 < bid < ask`. Use the spot price, time to expiry, rate, and other Black–Scholes inputs at the snapshot time. Invert the midpoint to obtain annualized IV. Repricing with the inferred volatility must recover the midpoint within an absolute tolerance of `1e-8 × max(1, price)`. Record a missing value and its reason if the contract or a valid two-sided quote is unavailable, the price falls outside its bounds, or inversion fails. A step without trades can still provide IV from valid two-sided quotes. Take the equal-weight average of available observations and record how many of the 1,200 steps contributed. Report effects in percentage points of annualized IV. [IV inversion](../finmath/options/pricing.py) · [Woebbeking (2021), 30-day ATM volatility in cryptocurrency options](https://link.springer.com/article/10.1007/s42521-021-00037-3)

**Mean executed option volume.** Sum the executed sizes of all call and put trades after burn-in and divide by 1,200. Count each trade once. Use contract multipliers to convert quantities to BTC equivalent. A step with no trades contributes zero, and partial fills contribute their executed size. Record BTC hedges and expiry payments in separate diagnostic fields.

**Run data.** Save the configuration, code version, seed, both outcome metrics, ATM IV coverage, reasons for missing values, available quote depth, and the number of steps without trades. The option journal needs `step`, spot at the quote snapshot, contract identifier, strike, expiry, multiplier, bid and ask prices and sizes, actual option executions, and expiry payments. For BTC hedges, `hedge_reports` are available per step, and `hedge_plugins` provides parameters, derived seeds, and source hashes. Calculate market ATM IV from quotes at the current step's snapshot and read option volume from the execution journal. [Batch runner](../finmath/run_option_experiments.py) · [Hedge journal](INTEGRATED_OPTIONS.md#journal)

## Hypotheses and analysis

In the table, `Δ(L)` is the difference in mean ATM IV between high and low `D` at quote depth `L`. All three tests are one-sided. Use Holm adjustment at 0.05 for the primary family. Report the estimated effect in the original units, a two-sided pointwise 95% confidence interval, the test statistic, and the raw and adjusted p-values. The pointwise intervals are unadjusted for multiplicity. [Welch (1947)](https://doi.org/10.1093/biomet/34.1-2.28) · [Holm (1979)](https://www.jstor.org/stable/4615733)

| Test | Effect and direction | Method |
| --- | --- | --- |
| 1. Greater disagreement increases ATM IV | `Δ(1.00)` in percentage points. `H₀: Δ ≤ 0`, `H₁: Δ > 0` | Welch's t-test for two independent groups at `L = 1.00` |
| 2. Greater disagreement increases option volume | Mean volume at high `D` minus mean volume at low `D`, in BTC per step. `H₀: ΔV ≤ 0`, `H₁: ΔV > 0` | Welch's t-test for two independent groups at `L = 1.00` |
| 3. Greater quote depth weakens the effect of disagreement on ATM IV | Slope of `Δ(L)` across depth levels, in percentage points per 0.25 increase in `L`. `H₀: β ≥ 0`, `H₁: β < 0` | Regression with categorical `D × L` interaction and HC3 standard errors |

The third test fits a separate mean for each of the 15 combinations. The planned contrast is a weighted sum of the five `Δ(L)` estimates, with weights `−2/10`, `−1/10`, `0`, `1/10`, and `2/10` in order of increasing depth. It estimates the average change in the effect per step in depth. Inference uses the contrast's HC3 standard error and a t-distribution with the residual degrees of freedom. When interpreting a weakening of a positive effect, report the sign of `Δ(L)` at all five depths. [MacKinnon and White (1985)](https://doi.org/10.1016/0304-4076(85)90158-7)

**Assumptions and robustness.** Before testing, check seed independence, group sizes, zero volumes, missing observations, the distribution of run-level metrics, and individual extreme observations. Retain observations regardless of effect size. For the two comparisons of means, run a studentized permutation test with 9,999 permutations and seed 9001 as a robustness check for skewness or different distribution shapes. For the regression contrast, compute a bootstrap interval by resampling entire runs within each `D × L` combination with replacement, using 9,999 resamples and seed 9002. The primary p-values come from the methods in the table. If the results disagree, report the effect and both results together with the limits of interpretation. If the standard error is zero or the contrast is inestimable, report the result descriptively. For Holm adjustment only, retain that test in the family with `p = 1`. [Chung and Romano (2013)](https://arxiv.org/abs/1304.5939)

**Coverage and failures.** A run enters the primary ATM IV analysis with at least 960 valid observations out of 1,200. Report the number of eligible runs and the coverage distribution for every combination. If any relevant combination has fewer than 24 eligible runs out of 30, report the ATM IV test descriptively. This rule applies to hypotheses 1 and 3 and the additional comparisons of ATM IV by depth. Also compare estimates using all runs with at least one valid ATM IV observation. Both analyses use steps with available quotes. Interpret any systematic differences in coverage between configurations. The option-volume analysis includes every completed run regardless of ATM IV coverage, and zero trades yield zero volume.

Log infrastructure failures and repeat the run with the same seed after addressing the issue. Changes to rules shared by the simulations require rerunning all 450 runs. If only a metric calculation changes, reuse saved logs that contain all required fields. Repeat affected runs with their original seeds when the necessary fields are missing.

**Sensitivity to quote depth.** Plot `Δ(L)` with its 95% confidence interval at all five levels. The comparison at `L = 1.00` is in the primary family. For the other four levels, use the same one-sided Welch test and apply Holm adjustment within a separate secondary family. The middle level of `D` enters the regression and the plots of all configurations. The additional pairwise tests compare the high and low levels.

## Motivation for the hypotheses

- The ATM IV hypothesis draws on the effect of demand pressure on option prices when hedging capacity is limited. Holding other inputs fixed, a higher price raises implied volatility. The direction of the disagreement effect is a question for the experiment. [Gârleanu, Pedersen, and Poteshman (2009)](https://doi.org/10.1093/rfs/hhp005)
- The volume hypothesis draws on models in which differences in beliefs lead to differences in valuations and are associated with option trading. [Buraschi and Jiltsov (2006)](https://doi.org/10.1111/j.1540-6261.2006.01006.x)
- The depth hypothesis draws on the idea that available quote size changes how the market responds to order flow. Research on option illiquidity premia motivates measuring liquidity separately from price outcomes. The simulation determines the sign of the interaction between depth and disagreement. [Christoffersen, Goyenko, Jacobs, and Karoui (2018)](https://doi.org/10.1093/rfs/hhx113)

## Requirements before running the 450 simulations

1. Check the full sequence in `run(config, seed)`, from option execution and position updates to actual BTC hedge fills, expiry, and payment. Confirm that option quotes and fills appear in the journal. BTC hedge execution for a supplied option book already has a separate check.
2. The shared research adapter fixes the 50% investor mean forecast, 0.1-contract quote size per side at `L = 1`, 0.01-contract investor requests, 30-day issuance, and the 95%/100%/105% strike grid. It logs fixed-mean forecast diagnostics alongside the pre-execution quotes. Use technical runs to check forecast mean preservation across `D`, actual posted option depth across `L`, and ATM IV coverage in all 15 combinations. Keep the final seeds reserved.
3. Complete final calibration and check at least one empirical return characteristic outside the fitting objective. In the updated spot scenario, volatility on the calibration period was 53.94% against a target of 54.37%. On the 2025 validation period, it was 70.96% in the model and 41.67% in the data. The separate combined-model calibration and 30-seed validation are saved in `output/combined_btc_assessment/`; their results belong to the 120-account research configuration. [Combined assessment](RESEARCH_MODEL.md). [Updated spot assessment](BTC_UPDATED_SPOT_RESULTS.md)
4. Save the code version, final configuration, protocol, and seeds before the first final run. Prepare a single table of all 450 runs, a table of the three primary tests, plots of ATM IV and volume by `D`, and a plot of the five `Δ(L)` estimates with intervals.
