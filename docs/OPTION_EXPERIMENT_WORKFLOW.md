# BTC Option Experiment Workflow

The workflow fits and validates the combined model, runs the option experiment grid, and analyzes the saved metrics. Run the commands from the project root. [Experiment protocol](EXPERIMENT_PROTOCOL.md)

## Combined-model calibration and validation

Use the team's integrated demonstration for a technical check of the assessment code.

```bash
python3 -m finmath.assess_combined_btc_model --demo --quick
python3 -m finmath.check_disagreement_forecasts --integrated
```

The assessment selects the news-volatility parameter using 2022–2024 and compares annualized volatility, absolute-return autocorrelation, and tail behaviour with the observed 2025 returns. It uses the mid-level disagreement setting and baseline depth, and reports last-trade returns and returns based on the closing mark. The technical assessment goes to `output/combined_btc_check/`. It uses the demonstration's original population and single-contract market.

## Research model interface

The implemented research adapter is `finmath.research_model`. It uses 35 fundamental traders, 25 trend traders, 40 option investors, nineteen BTC dealers, and one hedging option dealer: 120 accounts in total. The twenty market makers are the two dealer groups combined. It supplies two-sided renewable option quotes, L-scaled depth, a fixed 50% mean investor forecast, and the actual pre-execution snapshots. Dealer quotes and hedge Greeks use dynamic historical sigma. The single-contract demonstration remains a separate technical control. [Research configuration](RESEARCH_MODEL.md)

- `build_config(steps, burn_in, disagreement, liquidity)` returns a daily `SimulationConfig` with active option trading and hedging. Use the same research configuration across stages and vary the factors named in the protocol.
- `option_quote_snapshots(result)` returns one pre-execution snapshot per step, in step order, including steps with no trades. Use an empty list of active contracts when none are available. The runner reads actual fills, BTC hedge volume and expiry payments directly from the simulation records.

## Source of the metrics

The collector excludes 300 burn-in steps and uses the remaining 1,200 steps. Forecast mean, standard deviation, minimum, and maximum mean-preservation error are recorded in the run-level table. The quote snapshots provide the fields below. [Run-level metrics code](../finmath/collect_option_run_metrics.py)

| Field | Required input |
| --- | --- |
| `step`, `spot`, `rate`, `carry` | Step index from 0 to 1499, spot at the option quote snapshot, and the annualized rate and carry as decimals |
| `contracts` | Active contracts with `id`, `option_type`, `strike`, `days_to_expiry`, `multiplier_btc`, `bid`, `ask`, `bid_quantity`, and `ask_quantity`. Use the best prices from one pre-execution snapshot and represent a missing side as `None`. Express time to expiry in calendar days, including fractional days |
| `option_quote_depth_btc` | Total posted option quote depth across both sides, in BTC equivalent, at the same quote snapshot |

Store `mean_atm_iv` as a fraction of annualized volatility. For example, `0.50` represents 50%. `atm_iv_valid_steps` counts the steps with available IV. `mean_option_volume_btc` is executed option volume per step in BTC equivalent. When no valid IV is available, leave `mean_atm_iv` blank and set the observation count to zero. Missing values are classified as an unavailable contract, an invalid quote, or an inversion failure. BTC hedges and expiry payments are recorded in their respective journals.

## Run the experiment grid

Use the same `finmath.research_model` adapter at every stage. Review the validation comparison and the 15 integration checks before starting the final series.

```bash
python3 -m finmath.assess_combined_btc_model --model finmath.research_model --workers 4
python3 -m finmath.run_option_experiments --model finmath.research_model --assessment output/combined_btc_assessment/assessment.json --workers 4 --check --output output/option_experiment_checks_final
python3 -m finmath.run_option_experiments --model finmath.research_model --assessment output/combined_btc_assessment/assessment.json --workers 4
```

The final command uses 30 seeds per combination, for 450 runs. It writes one row per planned seed to `output/option_experiments/option_run_metrics.csv` and saves the configuration, plan, protocol, and compressed journals. A simulation failure has status `failed` and an error message. Running the same command again reuses completed journals and retries runs with no saved journal. Give each separate configuration or source version its own output directory.

## Analyze the completed table

The analysis requires NumPy, SciPy, and Matplotlib.

```bash
python3 -m finmath.analyze_option_experiments output/option_experiments/option_run_metrics.csv
```

The command writes five files to `output/option_experiments/`.

- `cell_summary.csv` shows means for the 15 combinations, completed-run counts, ATM IV coverage, option volume, and quote depth.
- `hypothesis_tests.csv` reports the two Welch tests and the `D × L` interaction contrast with HC3 standard errors, effect estimates, intervals, raw and adjusted p-values, and robustness checks.
- `liquidity_sensitivity.csv` reports the difference between high and low `D` at each liquidity level. The row at `L = 1` uses the primary-family result. The other four levels have a separate Holm adjustment.
- `option_outcomes.png` plots ATM IV and option volume by `D`. `liquidity_sensitivity.png` plots the disagreement effect at each level of `L`.

The primary ATM IV analysis includes runs with at least 960 valid observations out of 1,200. Where too few runs meet this threshold, the result is reported as descriptive. The option-volume analysis includes every completed run. `effect_with_any_iv` shows sensitivity to including all runs with at least one valid ATM IV observation. The H3 contrast uses the means from the 15 combinations. Its robustness interval comes from resampling entire runs within each combination. [Analysis code](../finmath/analyze_option_experiments.py) · [Statistical tests](../finmath/option_experiment_statistics.py)

## Saved checks for the shared research adapter

The full combined assessment is saved in `output/combined_btc_assessment/` and
all fifteen reserved integration checks are in `output/option_experiment_checks/`.
The assessment hash must match the current Python sources before final runs.
[Combined validation](COMBINED_BTC_RESULTS.md) · [Integration results](RESEARCH_INTEGRATION_CHECKS.md).
The 450 final seeds are separate from these checks.

The earlier `finmath.option_experiment_model` import is retained as a
compatibility alias for the shared configuration. Use `finmath.research_model`
consistently to keep assessment model identifiers equal. A quick research
assessment can feed `--check`; the 450-run command requires the full assessment.
The original calls-and-puts, historical-mean adapter is superseded by the
fixed-mean calls-only protocol.

## Parallel execution and checkpoints

Use `--workers 4` to execute four independent seeded runs simultaneously.
Parallelism changes scheduling, not model parameters or the seed-to-output
mapping. The parent saves the metrics table atomically after every completed
run, in planned seed order. Completed journals can be reused after interruption.
The final-version integration checks use `output/option_experiment_checks_final/`
to preserve the earlier checked source version in the original directory.

## Saved main experiment results

All 450 main runs are saved in `output/option_experiments/option_run_metrics.csv`,
with their manifest, frozen protocol, statistical tables, and plots. There were
no failures and every run supplied 1200 valid ATM IV observations. The analysis
supports higher volume, while the proposed positive IV effect is not supported.
The negative depth contrast does not establish attenuation of a positive effect
because the high-minus-low IV differences are negative at all five depths.
[Results and interpretation](OPTION_EXPERIMENT_RESULTS.md).
