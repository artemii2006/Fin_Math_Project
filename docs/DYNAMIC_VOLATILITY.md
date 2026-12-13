# Dynamic Historical Volatility

The shared loop estimates historical volatility from completed closing marks
and passes an immutable estimate to the option adapter. This is a historical
Black–Scholes input, not implied volatility inferred from an option trade.

## Estimator

For a window of n completed intervals:

```text
r_k = log(p_k) - log(p_(k-1))
mean_return = sum(r_k) / n
raw_sigma = sqrt(sum((r_k - mean_return)^2) / (n - 1)) / sqrt(step_years)
pricing_sigma = max(floor, raw_sigma)
```

Defaults are `window=30`, annualised `initial=0.5`, and `floor=0.0001`.
The estimator uses exactly 30 returns once available, requiring 31 known
prices. Before that, it reports source `bootstrap`, input sigma 0.5, and
`raw_annualized=None`. Once ready, source is `rolling`. A flat window produces
raw zero, while a positive pricing floor is applied and flagged separately.
Zero-return intervals remain in the window. No upper clipping is imposed.
The three settings are assumptions, not estimated BTC parameters.

Known initial price history can contribute to early windows. In the standard
preset it contains five synthetic returns, so the first full estimate is
available after 25 simulated closes. Burn-in removes reported analysis rows;
it does not reset estimator or portfolio state.

## Timing within a step

1. At entry to interval j, the estimate uses completed marks through its opening.
2. Ordinary agents trade; hedgers then observe the provisional current price.
3. The option adapter prices at that provisional price and current maturity,
   using the lagged historical sigma from step entry. It does not recompute
   sigma from the still-unfinished current interval.
4. Hedges execute and the final close is determined.
5. The estimator incorporates this close. The updated value becomes the next
   interval's decision sigma, not a retroactive input to the current orders.

Thus `record.volatility.last_price == record.opening_spot`, and
`record.closing_volatility == next_record.volatility`.
For flow-reference marking, the estimator uses final reference marks;
for last-trade marking, it uses step-closing transaction prices.

## Configuration

```python
from dataclasses import replace
from finmath.demo_integrated import integrated_config
from finmath.simulation import run
from finmath.volatility import RollingVolatilityConfig

config = replace(integrated_config(), volatility_config=RollingVolatilityConfig(
    window=30, initial=0.5, floor=0.0001,
))
result = run(config, seed=7)
record = result.analysis_records[0]
report = record.hedge_reports[0]
print(record.volatility.annualized)
print(report.decision.option_book.positions[0].current_iv)
```

`OptionBookHedger` defaults to parameter `volatility_source="market"`.
It reads executed ledger positions when an option market is connected, or
supplied positions otherwise, and copies each with current market sigma for pricing and
Greeks, without changing its contract or quantity. The original position input
is retained. In explicit `"fixed"` mode, the position's supplied `current_iv`
is used instead; market estimates are still calculated and logged.

All positions in market mode use the same historical sigma. Individual
disagreement forecasts are handled separately by the option market valuation
demand rule. Historical sigma itself is never relabelled as market IV.

## Logged observations

`StepRecord.volatility`, `HedgeContext.volatility`, and
`HedgeReport.decision_volatility` identify the decision input. The post-close
estimate appears in `StepRecord.closing_volatility` and `HedgeReport.closing_volatility`.
Each estimate includes annualised value, raw value, number of observed returns,
window length, bootstrap/rolling source, floor flag, and last input price.

The hedge CSV adds `market_volatility`, `raw_market_volatility`,
`volatility_source`, `volatility_observations`, `volatility_floored`,
`closing_market_volatility`, and `option_volatility_source`.
Per-position snapshots record the actual sigma used for prices and Greeks.
`SimulationResult.realized_volatility` remains the separate final sample SD
of all retained returns, not the moving input used during trading.

## Short walkthrough

```bash
python3 -m finmath.demo_volatility
```

This debug example uses a three-return window, two known initial returns,
one ordinary trader, one dealer, and one hedge account. On step 0, input sigma
is the bootstrap 50%; closing sigma becomes approximately 57.13%. Step 1 uses
57.13% and computes approximately 37.80% for the following step. Actual price
and maturity also change, so the trace is not a controlled estimate of the
isolated effect of sigma. It is not a research-scale experiment.

Tests verify the estimator formula, rolling-window boundaries, annualisation,
bootstrap and floor behaviour, absence of future information, transmission
to option prices and delta, preservation of partial-fill accounting, explicit
fixed mode, and consistency across run horizons and burn-in choices.
