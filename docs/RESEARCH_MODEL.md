# Shared research model

`finmath.research_model` is the model adapter used by combined BTC calibration,
validation, and the option experiment runner. It exports the two agreed entry
points: `build_config(steps, burn_in, disagreement, liquidity)` and
`option_quote_snapshots(result)`.

## Population and funding

| Economic group | Accounts | Initial cash per account | Initial BTC per account |
|---|---:|---:|---:|
| Fundamental BTC traders | 35 | 1000 | 1 |
| Trend BTC traders | 25 | 1000 | 1 |
| Option investors | 40 | 1000 | 0 |
| BTC dealers | 19 | 1000 | 5 |
| Hedging option dealer | 1 | 10000 | 0.1 |

There are 120 accounts with unique identifiers. The twenty market makers in
the protocol comprise nineteen BTC dealers and one option dealer. The four
economic groups have shares 29.17%, 20.83%, 33.33%, and 16.67%. There are no
noise traders in the research configuration. The 135-account demo is a separate
technical example and is not the configuration of the final experiment grid.

## Forecasts and pricing

Every option investor uses a forecast fixed for that replication:

```text
raw_i = exp(D * z_i - D**2 / 2)
factor_i = raw_i / mean(raw)
sigma_i = 0.50 * factor_i
```

The cross-sectional mean is 0.50 at every step for every factor combination,
within 1e-10 numerical tolerance. D changes dispersion rather than the common
mean. The local component seed determines both forecast draws and shuffled
investor execution priority. The dealer's Black–Scholes quotes and hedge Greeks
use the lagged historical sigma from the shared simulation. Dealer sigma can
therefore change while the mean investor forecast remains fixed. No quote rule
contains D. The existing demonstration's default forecast baseline follows
historical sigma; research explicitly selects `forecast_volatility_source="fixed"`.

Each step records actual forecast count, mean, population standard deviation,
minimum, baseline, and input source in `StepRecord.option_forecasts`.
The adapter checks that all forty forecasts use the fixed research mean.
The run metrics contain `forecast_mean`, `forecast_std`, `forecast_min`, and
`forecast_mean_max_abs_error`, calculated from retained steps.

The quoted baseline size is 0.1 contracts per side per listing; L scales this
size before the maker's bid funding limit. Investors request at most 0.01
contracts per interval. Contract multiplier is 1 BTC, rate/carry are zero, the
symmetric quote markup is 5%, and the option premium buyer pays a 1% fee.
Calls are listed at 95%, 100%, and 105% of spot at issuance. The original
expiry is 30 days after issuance. Listings are renewed when no eligible
25–35-day contract is within 1% of spot. Old positions retain their original
terms and settle at expiry. See [quote mechanics](ROLLING_OPTIONS.md).

BTC dealers, ordinary strategies, mark/reference rules, fee rules, forecast
baseline, and contract schedule are held fixed across D and L. The public-news
volatility coefficient is chosen by combined-model calibration at D = 0.25,
L = 1.00 and then held fixed across the experiment grid.

## Metrics adapter

The adapter reads the actual immutable pre-execution quotes from each step.
It does not synthesize quotes from trades or a future BTC close. It converts
quantity to BTC equivalent using the contract multiplier and reports total
posted bid plus ask depth. Every interval contributes a snapshot, including
intervals without option executions. Maturity is rounded to ten decimal places
in days to remove floating-point noise around the 25-day endpoint.

The collector selects expiry nearest 30 days within 25–35 days and then the
call nearest spot by absolute log-moneyness, with maximum distance 0.02 and
the protocol's tie breaks. This metric tolerance is distinct from the 1%
listing-renewal threshold. Positive bid and ask depth and `0 < bid < ask` are
required. IV comes from the quote midpoint; executions supply volume separately.

## Run the workflow

```bash
python3 -m pip install -e ".[diagnostics]"
python3 -m finmath.check_disagreement_forecasts --integrated
python3 -m finmath.assess_combined_btc_model --model finmath.research_model --workers 4
python3 -m finmath.run_option_experiments --model finmath.research_model \
  --assessment output/combined_btc_assessment/assessment.json --workers 4 --check \
  --output output/option_experiment_checks_final
python3 -m finmath.run_option_experiments --model finmath.research_model \
  --assessment output/combined_btc_assessment/assessment.json --workers 4
python3 -m finmath.analyze_option_experiments \
  output/option_experiments/option_run_metrics.csv
```

The assessment fits seven news-volatility levels with five seeds each and
validates the selected value with thirty new seeds. Calibration contributes
1095 daily returns after burn-in; validation contributes 365, matching the
historical comparison periods. Final factorial runs have 1500 steps with 300
discarded and 1200 retained. The 15 integration checks use reserved seeds
501–515; the final 450 seeds remain 1001–1450. A quick assessment is a technical
check and is not accepted as a completed research assessment.

Assessment and experiment manifests record the source hash and configuration.
If Python model sources change, rerun the assessment before final experiments;
use a separate output directory when changing an existing experiment. Repeating
the same batch command reuses saved completed journals. Failed simulations are
recorded explicitly. Do not mix the spot-only calibration numbers with combined
model results or interpret one-seed integration checks as hypothesis evidence.

Compressed per-run journals are saved locally under the experiment output
folder and excluded from Git in the default directories. Manifests, calibration
results, and summary CSV files remain reviewable. Preserve or share the raw
journals separately when another machine needs to resume or reanalyse the same
executions; otherwise it can reproduce them using the recorded configuration
and seeds.

## Saved combined assessment

The full assessment selects news volatility zero: median calibration volatility
55.14% against 54.37% in 2022–2024. Thirty new validation seeds give median
volatility 48.54% versus 41.67% in 2025, and Pearson kurtosis 5.748 versus
5.289. Return ACF at lag one is −0.741 versus −0.077, and absolute-return ACF
is 0.746 versus 0.175. These dependence discrepancies remain model limitations;
a successful accounting or integration check does not remove them.
[Assessment results and figure](COMBINED_BTC_RESULTS.md).

## Saved factorial integration checks

All 15 reserved integration runs completed without failure and met the ATM IV
coverage threshold. Observed quote depth rises with L at every D level. The
actual fixed-mean forecast diagnostics also pass in these runs.
[Per-cell integration results](RESEARCH_INTEGRATION_CHECKS.md).

## Completed main experiments

The completed factorial experiment uses all 450 planned runs, thirty independent seeds per cell, with full 1200-step ATM IV coverage and no failed simulations. At baseline option depth, high disagreement reduces mean ATM IV by 9.350 percentage points (95% CI −10.526 to −8.175), so H1's proposed increase is not supported. Executed option volume rises by 0.05867 BTC per step (95% CI 0.05626 to 0.06109), supporting H2 after Holm correction. The H3 depth contrast is −2.099 IV percentage points per 0.25 increase in L, with a 95% CI of −2.516 to −1.681. All five IV differences are negative: this is an amplification of a negative effect on average, not confirmation of attenuation of a positive premium. These findings are conditional on prescribed historical-volatility dealer quotes, constrained shared-market hedging, and the model's excessive alternating-return dependence.

[Full experiment results](OPTION_EXPERIMENT_RESULTS.md).
