# Integrated Option-Book and BTC Simulation

Option calculations are connected to the shared simulation through
`run(config, seed)`. No separate BTC simulation is needed.

## Run

```bash
python3 -m finmath.demo_integrated
python3 -m finmath.demo_integrated --partial-fill-demo --output output/integrated_partial
```

The default demonstration uses 1,500 steps, burn-in 300, and seed 7. It adds one
option account with a supplied short call position to 120 spot agents.
A research population must separately satisfy required agent-type proportions;
one demonstration option account does not ensure that. The default option
expires after the run. All parameters are illustrative.

The partial-fill demonstration runs one step with an ordinary trader and one
dealer. An ask initially contains 0.4 BTC, ordinary trading consumes 0.15 BTC,
and the actual delta hedge receives only the remaining 0.25 BTC. The remainder
is recorded rather than replaced by an assumed fill fraction.

## Step sequence

1. Ordinary BTC agents decide and trade.
2. `OptionBookHedger` receives provisional spot, time in years, actual cash/BTC,
   and the shared market's remaining quotes.
3. The loop supplies historical volatility from completed intervals. Pricing
   and position modules calculate Black–Scholes values, Greeks, and
   aggregate delta with signed quantities, multipliers, and remaining maturity.
4. `plan_hedge` calculates target `-option_delta_btc` minus actual BTC holdings.
   `compute_limit_price` and `to_order_args` produce order parameters.
5. The shared `run` executes through the same `Market.execute`, checking
   remaining depth, cash, BTC, and limit prices.
6. `HedgeReport` records actual trades and balances; the next step replans
   from actual holdings, including partial fills.

All hedgers decide before the first hedge execution; execution priority is
shuffled using a separate RNG. In order-flow mode, actual hedges enter final
flow exactly once. Final marking is unknown at decision time; option snapshots
refer to the decision-time spot.

## Supply a portfolio

```python
from dataclasses import replace
import json
from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.presets import liquidity_config
from finmath.simulation import run

parameters = {
    "volatility_source": "market",
    "rate": 0.0,
    "carry": 0.0,
    "slippage_bps": 200.0,
    "min_change_btc": 0.0001,
    "positions": [{
        "contract": {
            "id": "call-100", "option_type": "call", "strike": 100.0,
            "expiry_years": 5.0, "multiplier": 1.0,
        },
        "quantity": -1.0,
        "current_iv": 0.5,
    }],
}
config = replace(liquidity_config(public_news=True), hedgers=(HedgeSpec(
    "option_account", "finmath.options.integration:make_hedger",
    initial_cash=1000.0, initial_btc=0.1,
    parameters_json=json.dumps(parameters),
),))
result = run(config, seed=7)
rows = hedge_journal_rows(result.analysis_records)
```

`expiry_years` is absolute time since simulation start, not time remaining.
The first hedge phase is at `step_years`, then `(step + 1) * step_years`.
Strike and spot must share price units. In default `"market"` mode, the
adapter replaces each position's input volatility with
`context.volatility.annualized` for that decision. The value comes from the
last 30 completed returns, with an explicit initial value until the window
is full. `current_iv` remains a stored position parameter for the optional
`"fixed"` control mode; it is not inferred market IV. Neither mode uses future
prices. See [DYNAMIC_VOLATILITY.md](DYNAMIC_VOLATILITY.md) for exact timing.
Every run creates a fresh agent.

## Journal

- `result.records[t].hedge_reports` contains immutable reports, each submitted
  order, and its actual trades.
- `requested_btc`, `filled_btc`, and `unfilled_btc` are absolute quantities
  summed over orders for an agent in a step.
- `signed_filled_btc` is the actual BTC balance change; sales are negative.
- `report.decision.option_book` contains prices, signed values, delta, gamma,
  vega, theta, and rho, scaled by position quantities and contract multipliers.
- `residual_delta_at_decision` combines decision-time option delta with actual
  post-fill BTC. It is not a Greek recalculated at the final mark.
- `market_volatility` and `closing_market_volatility` identify sigma available
  for the decision and the updated value for the next step. Startup source,
  raw estimate, return count, and any pricing floor are recorded.

`hedge_journal_rows(result.records)` returns CSV-ready rows, including steps
without orders or fills. `analysis_records` excludes burn-in. The CLI writes
`hedge_journal.csv`, detailed `option_observations.json`, and `manifest.json`
with configuration, seeds, and source hashes. Printed statistics exclude burn-in.

## Scope

Positions are supplied at launch and do not change through option trades.
This supplied-book demonstration does not create premiums, counterparties,
or cash settlement. The complete trading chain is available separately through
`python3 -m finmath.demo_option_market`; collateral/liquidation is not modelled.
Expired positions are marked `expired` and excluded from valuation/hedging;
a zero value means inactive, not that an expiry payoff has been settled.
Full option PnL and total wealth cannot be inferred from this journal.
`AccountSnapshot.equity` remains cash plus BTC, excluding option positions.

The supplied-book example does not test disagreement. The separate option
market supports valuation-based demand with normalised forecast dispersion;
its economic calibration and statistical hypotheses still require experiments.
