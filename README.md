# Investor Disagreement and Bitcoin Option Pricing

An agent-based BTC spot market with reproducible simulation, finite dealer
liquidity, portfolio accounting, option valuation, and shared-market delta hedging.
Option trading, premium transfers, ledger-based hedging, and funded cash
settlement are integrated. Combined-model calibration and the 450-run factorial experiment are complete.
Collateral and liquidation remain outside the model.

Run the complete chain with `python3 -m finmath.demo_option_market`. It uses
135 funded accounts and exports option trades, generic/ATM IV observations,
settlement records, hedge fills, and cash reconciliation including both fee accounts.

Renewable two-sided 25–35 day option quotes are available in the shared loop:

```bash
python3 -m finmath.demo_option_market --rolling --D 0.50 --L 1.25 --seed 7
```

This mode saves pre-execution quotes at every step, including steps without
trades, in `output/rolling_options/option_quotes.json`. `D` controls forecast
dispersion and `L` scales both sides' posted depth, subject to funding.
See [rolling option quotes](docs/ROLLING_OPTIONS.md) for the interface,
contract renewal, journal schema, and constraints.

The experiment adapter is `finmath.research_model`: 120 accounts with the
protocol population, a fixed 50% mean investor forecast, and the quote schema
required by calibration and batch analysis. See [research configuration](docs/RESEARCH_MODEL.md)
and [experiment commands](docs/OPTION_EXPERIMENT_WORKFLOW.md).

The completed 450-run factorial experiment and three primary tests are saved
in [option experiment results](docs/OPTION_EXPERIMENT_RESULTS.md). All runs
completed with full retained ATM IV coverage. Higher disagreement lowers IV
and raises volume in this model; the depth contrast requires the signed-effect
interpretation documented in the report.

## Installation and tests

Python 3.11 or newer is required. Simulation and option calculations use the
standard library. Install the optional diagnostics dependencies for plots and
the complete test suite:

```bash
python3 -m pip install -e ".[diagnostics]"
python3 -m unittest discover -s tests -v
```

Run commands from the repository root when using the source checkout.

## Integrated simulation

```bash
python3 -m finmath.demo_integrated
python3 -m finmath.demo_integrated --partial-fill-demo --output output/integrated_partial
```

The first command runs 1,500 steps, including a 300-step burn-in. At each step,
the supplied option book is repriced, its Greeks and aggregate delta are
calculated, and hedge orders execute against the same BTC liquidity as ordinary
orders. The second command demonstrates a partial hedge fill after ordinary
trading consumes part of the dealer's depth.

Outputs are `hedge_journal.csv`, `option_observations.json`, and `manifest.json`.
The CSV contains requested, filled, and unfilled quantities, actual balances,
and residual delta evaluated using decision-time option delta. These are
integration demonstrations, not calibrated research configurations.

See [integrated options](docs/INTEGRATED_OPTIONS.md) and
[the hedge API](docs/HEDGING_API.md).

## Runnable modules

All runnable workflows are inside the `finmath` package:

| Module | Purpose |
|---|---|
| `finmath.demo_agents` | Individual trading decisions and order execution |
| `finmath.demo_dealer` | Inventory effects on dealer quotes |
| `finmath.demo_simulation` | A short simulation with step-by-step output |
| `finmath.demo_price_feedback` | Isolate last-trade reference feedback |
| `finmath.demo_hedge` | Shared BTC execution with illustrative fixed option delta |
| `finmath.demo_options` | Standalone pricing, Greeks, IV, positions, and hedge planning |
| `finmath.demo_option_market` | Actual option trades, ledger-based hedging, and expiry settlement |
| `finmath.demo_integrated` | Option-book repricing and actual shared-market hedging |
| `finmath.demo_volatility` | Step-by-step historical sigma, option valuation, and hedge fills |
| `finmath.batch` | One metrics row per independent simulation run |
| `finmath.diagnostics` | Market composition and inactivity diagnostics |
| `finmath.btc_data` | Download and validate public BTCUSDT data |
| `finmath.btc_comparison` | Compare simulated and empirical returns |
| `finmath.cycle_experiments` | Exploratory controls for regular price cycles |
| `finmath.spot_validation` | Compare optional spot dynamics with legacy mechanics |

For example:

```bash
python3 -m finmath.demo_hedge
python3 -m finmath.demo_options
python3 -m finmath.demo_volatility
python3 -m finmath.batch --replications 3 --steps 50 --burn-in 10
```

The standalone options demonstration uses an illustrative fill fraction.
`demo_hedge` and `demo_integrated` use actual executions returned by `Market`.

## Project layout

```text
finmath/
  market.py             # BTC accounts, orders, quotes, and executions
  agents.py             # Fundamentalists, trend followers, noise traders, dealers
  simulation.py         # Shared run(config, seed) loop and immutable records
  presets.py            # Explicit, uncalibrated candidate configurations
  hedging.py            # External agent lifecycle and execution journal
  options/              # Pricing, IV, Greeks, positions, disagreement, integration
  demo_*.py             # Runnable demonstrations
  batch.py              # Independent replications and metric export
  diagnostics.py        # Trading activity and market composition
  btc_data.py           # Public data acquisition and validation
  btc_comparison.py     # Empirical return statistics
  cycle_experiments.py  # Mechanism controls
  spot_validation.py    # Development-stage comparison
scripts/build_bundle.py  # Verified local project archive
tests/                   # Accounting, timing, pricing, and integration checks
docs/                    # Model documentation, research guides, and report
data/btcusdt_daily/       # Raw archives, cleaned candles, and provenance
output/                  # Saved diagnostic results and manifests
```

## Reproducible simulation

```python
from finmath.presets import liquidity_config
from finmath.simulation import run

config = liquidity_config(public_news=True, smooth_trends=True)
result = run(config, seed=101)
print(result.realized_volatility)
```

This candidate contains 35 fundamentalists, 35 trend followers, 20 noise traders,
and 30 dealers. It uses relative signals and quotes, a flow-based reference,
and optionally a public-information process. Parameters are illustrative.
The legacy defaults in `SimulationConfig` remain available; results from
different price mechanisms must not be mixed without identifying the configuration.

`Participant(strategy, initial_cash, initial_btc)` describes a market agent's
initial state. `initial_history` contains only known prices, oldest first; its
last value is the initial spot. Earlier values support strategy lookbacks and
are not simulation output. `steps` counts new intervals, and `step_years` gives
their duration in years. See [spot dynamics](docs/SPOT_DYNAMICS.md) for formulas.

Each step freezes known information, refreshes dealer quotes, collects ordinary
orders, executes them in random order, collects hedge decisions, and executes
hedges on the remaining depth. Final marking and immutable records follow.
Dealer quotes do not refresh within the step. Local random generators isolate
scheduling, noise, news, and hedge execution. Identical configurations and seeds
reproduce a run under the same code and environment; different seeds need not
produce different outcomes when order priority is immaterial.

| Result field | Meaning |
|---|---|
| `prices` | Initial price plus one closing price per step |
| `initial_accounts` | Initial portfolio snapshots |
| `records` | All steps, including burn-in |
| `analysis_records` | Records after discarding the first `burn_in` steps |
| `analysis_log_returns` | Retained log returns |
| `analysis_prices` | Retained prices plus one return boundary price |
| `realized_volatility` | Post-burn-in sample SD divided by `sqrt(step_years)` |
| `hedge_plugins` | Factory specifications, parameters, derived seeds, source hashes |

Burn-in does not restart portfolios. Use `analysis_records` for final metrics.
Volatility is `None` when fewer than two returns remain. A no-trade step retains
its price and zero return rather than being dropped.

## Dynamic historical volatility

The loop calculates annualised sample volatility over the last 30 completed
log returns. Until a full window is available it uses a labelled initial value
of 0.5; a floor of 0.0001 keeps Black–Scholes inputs positive. These are
explicit modelling settings, not calibrated values.

`StepRecord.volatility` is the estimate available before the step's trades;
`closing_volatility` incorporates its final closing mark and is passed to the
next step. `HedgeContext.volatility` supplies the first estimate to option
agents. The default option adapter uses `volatility_source="market"`; explicit
`"fixed"` mode retains each position's supplied volatility as a control.
See [dynamic volatility](docs/DYNAMIC_VOLATILITY.md) for formulas and timing.

## Matching and accounting

`Market.begin_step(quotes)` replaces previous dealer quotes.
`Market.execute(order)` matches incoming price-limited IOC orders against the
best available opposite quotes, preserving submission priority at equal prices.
Execution is constrained by order remainder, quote remainder, seller BTC,
and buyer cash. The taker pays the fee; collected fees are tracked separately.
Unfilled incoming quantities are cancelled. Self-trades and quote-to-quote
matching are excluded. This is a dealer market, not a full continuous LOB.

Cash is denominated in model currency units (USD conventions in the API),
quantities in BTC, prices in currency units per BTC, and time in years.
The initial price of 100 is a modelling scale, not a real BTC price.
`Trade.price` is always an execution price. A flow-based closing mark is a
separate valuation reference and never creates a cash transfer.

Borrowing, short BTC, interest accrual, margin, liquidations, and collateral
reservation are not implemented. `AccountSnapshot.equity` contains cash and
marked BTC only. Option values are logged separately; full option PnL requires
premiums, counterparties, and settlement accounting.

## Diagnostics and public data

```bash
python3 -m finmath.diagnostics --steps 1500 --burn-in 300 --seed 7
python3 -m finmath.btc_data
python3 -m finmath.btc_comparison --replications 30 --first-seed 7 --burn-in 300
python3 -m finmath.cycle_experiments --replications 30 --workers 2
python3 -m finmath.spot_validation
```

The downloader uses official [Binance public data](https://github.com/binance/binance-public-data)
for spot BTCUSDT daily candles, UTC, 2022-01-01 through 2025-12-31. It preserves
48 monthly ZIP files and published checksums, validates SHA-256, OHLC ordering,
dates, duplicates, and the 2025 timestamp change from milliseconds to microseconds.
Missing days are not filled. Local loading checks the cleaned-file hash and
calendar. These data are quoted in USDT, not USD; stablecoin deviations are not
modelled. Network access is needed for the initial download, not local comparisons.

The dataset contains 1,461 closes and 1,460 close-to-close log returns. The first
return corresponds to 2022-01-02. Historical dates on comparison plots align
sample lengths and do not imply forecasts of specific past events. The full
period has already been explored and is not an untouched validation sample.

Return metrics use sample SD (`ddof=1`), annualisation by `sqrt(365)`, Pearson
kurtosis `m4/m2**2` (normal = 3), skewness `m3/m2**1.5`, and lagged Pearson
correlations with separate centring of each overlapping segment. Undefined
constant-series moments and correlations remain missing. Rolling volatility
uses 30 retained returns; distribution plots standardise each series separately.

Historical outputs include paths, activity, inventory, spreads, ACF, spectra,
run-level metrics, summaries, and manifests. The 5th–95th percentile bands show
variation across seeds, not confidence intervals for effects. No formal
hypothesis tests or final calibration are implied by these diagnostics.
Detailed definitions and cycle controls are in [market diagnostics](docs/MARKET_DIAGNOSTICS.md).

## Documentation and packaging

- [Project status and remaining work](docs/PROJECT_STATUS.md)
- [Spot dynamics](docs/SPOT_DYNAMICS.md)
- [Options integration guide](docs/OPTIONS_GUIDE.md)
- [Hedge API](docs/HEDGING_API.md)
- [Integrated simulation](docs/INTEGRATED_OPTIONS.md)
- [Dynamic historical volatility](docs/DYNAMIC_VOLATILITY.md)
- [Calibration and experiment guide](docs/CALIBRATION_GUIDE.md)
- [Literature notes](docs/LITERATURE.md)
- [Report section](docs/REPORT.md)

Create and verify a local archive:

```bash
python3 scripts/build_bundle.py
```

This writes `output/bundle/project_bundle.zip`, `BUNDLE_MANIFEST.json`, and a
SHA-256 file. Source, tests, documentation, data, and selected outputs are
included; Git metadata, environments, caches, and the bundle directory are
excluded. Historical result manifests preserve the source hashes from their
original runs. Packaging does not publish or push the project.
