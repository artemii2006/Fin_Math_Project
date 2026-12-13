# Calibration and Experiment Guide

Start with [project status](PROJECT_STATUS.md). Calibration infrastructure can
use the existing spot engine immediately. Final option hypotheses require a
frozen, integrated option-market model.

The [candidate spot dynamics](SPOT_DYNAMICS.md) are available through
`finmath.presets.liquidity_config`. Relative parameters have different units
from absolute-price parameters. Record `price_mark`, the information process,
and all optional mechanisms in the calibration protocol.

## Configuration and results

```python
from dataclasses import replace
from finmath.diagnostics import comparison_configs
from finmath.simulation import run

config = comparison_configs(steps=1500, burn_in=300)["mixed"]
p = config.participants[0]
new_strategy = replace(p.strategy, aggressiveness=0.003)
new_agent = replace(p, strategy=new_strategy)
config = replace(config, participants=(new_agent,) + config.participants[1:])
result = run(config, seed=7)
```

`comparison_configs` provides illustrative scenarios, not a calibrated baseline.
Specify which agents receive each parameter change. In absolute mode, spreads
and inventory shifts use currency per BTC, and fundamentalist coefficients
convert price gaps into BTC demand. Moving parameters from a price near 100 to
an actual BTC price without rescaling changes their economic meaning.

| Result field | Content |
|---|---|
| `prices` | Initial price and all closes; length `steps + 1` |
| `records` | Complete history, including burn-in |
| `analysis_records` | Steps with index at least `burn_in` |
| `analysis_log_returns` | `steps - burn_in` retained returns |
| `analysis_prices` | Retained prices plus the boundary price |
| `initial_accounts` | Initial account snapshots |
| `realized_volatility` | Retained sample SD divided by `sqrt(step_years)` |

The step-level rolling estimate is distinct from this final realised-volatility
statistic. `volatility_config` specifies its return window, startup value, and
positive pricing floor. `StepRecord.volatility` uses completed prior intervals;
`closing_volatility` includes the new close. Estimator state is not reset at
burn-in. Include the input mode (`market` or `fixed`) and estimator settings
when comparing configurations. Historical spot-only prices are unaffected by
logging sigma; integrated hedge feedback can change the price path.

Each step records quotes, orders, trades, accounts, prices, return, cumulative
fees, and selected price/valuation mechanisms. No-trade observations remain
in the series. Hedge orders and trades are included in the shared execution log.
`hedge_reports` contains actual fills and decision-time residual delta. With
the option-book adapter, `decision.option_book` contains prices and Greeks;
these are model observations, not market option prices or an option trading volume.

Save both serializable `config.hedgers` and `result.hedge_plugins`, which records
derived seeds and factory hashes. Total population is
`len(config.participants) + len(config.hedgers)`. The batch manifest stores
plugin information for each run.

## Independent replications

```bash
python3 -m finmath.batch
python3 -m finmath.batch --replications 3 --steps 50 --burn-in 10
```

The default is 30 seeds, 1,500 steps, and burn-in 300. Output is
`output/batch/replications.csv` (one row per run) and `manifest.json`.
The short command is an interface check, not a research result. The exporter
also records requested, filled, and unfilled hedges and mean absolute residual
delta at decision time when hedgers are configured through the Python API.

Seeds are independent within a configuration. Reusing the same seed labels
across configurations does not guarantee identical execution queues or
independence between configurations. Declare pairing and test design before
final runs. Do not treat time steps within one run as independent replications.

## Empirical data

`data/btcusdt_daily/btcusdt_daily.csv` contains Binance spot BTCUSDT daily
candles in UTC, 2022-01-01 through 2025-12-31: 1,461 prices and 1,460 returns.
The downloader checked 48 ZIP checksums, OHLC consistency, and calendar continuity.
Raw archives, units, source details, and the cleaned CSV hash are retained.

```python
from pathlib import Path
from finmath.btc_data import load_daily
rows, source = load_daily(Path("data/btcusdt_daily"))
```

USDT is not identical to USD. The entire four-year series has already been
examined during diagnostics and must not be described as untouched holdout data.
Real option quotes are not included; their instrument, source, and period
must be selected separately if used.

## Research protocol

1. Fix the instrument, currency, sampling frequency, and model interval length.
2. State calibration and validation targets/periods, acknowledging prior exploration.
   Record the origin of every parameter: data, literature, or assumption.
3. Begin with a small number of interpretable fitting targets. Matching a fitting
   target is not independent validation.
4. Check trading activity, resource constraints, and return ACF, then at least
   one real stylized fact reserved for validation.
5. Do not remove inactive or failed runs without a predefined rule. Log failures,
   unavailable quotes, and inactivity reasons.
6. Freeze the model and three hypotheses with metrics, H0/H1, directions, alpha,
   assumptions, and estimators before final experiments.
7. Use at least 30 independent runs per tested configuration, discard burn-in
   before every final metric, and test run-level statistics rather than time steps.
8. Report at least three tests of two different types, effect sizes and confidence
   intervals, Holm/Bonferroni correction, and sensitivity at five or more values.

The diagnostic 5th–95th percentile bands are between-run variation, not effect
confidence intervals. Neither a single positive absolute-return ACF nor a
visually plausible path validates the model.

## Dependencies of final experiments

Final work requires a justified price mechanism, parameterised strategies,
option trading and settlement rules, a disagreement measure, option valuation
conventions, failure handling for IV inversion, and definitions of comparable
ATM contracts and maturity. Freeze population proportions and parameter
sources before producing the final batch.
