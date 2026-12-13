# External BTC Hedging API

The hedge phase is part of `run(config, seed)` and is enabled through
`SimulationConfig.hedgers`. It works with legacy and flow-based spot marking.
The interface does not itself execute option trades, premiums, collateral,
or expiry settlement.

For actual option-book calculations, use the factory
`finmath.options.integration:make_hedger`; see [integrated options](INTEGRATED_OPTIONS.md).
The fixed-delta factory below is an execution demonstration.

## Registration

```python
from dataclasses import replace
from finmath.hedging import HedgeSpec
from finmath.presets import liquidity_config
from finmath.simulation import run

config = replace(
    liquidity_config(steps=50, burn_in=10, public_news=True),
    hedgers=(HedgeSpec(
        trader_id="option_account",
        factory="finmath.demo_hedge:make_hedger",
        initial_cash=1000.0,
        initial_btc=0.1,
        parameters_json='{"option_delta_btc": -0.6, "max_slippage": 0.02}',
    ),),
)
result = run(config, seed=7)
report = result.analysis_records[0].hedge_reports[0]
```

Each specification creates a separate funded cash/BTC account. IDs must be
unique across spot and hedge agents. Include hedge accounts when checking
population proportions; adding one demonstration account does not establish
an adequate share of option traders in a research baseline.

## Factory lifecycle and reproducibility

A trusted local module provides `factory(parameters_dict, derived_seed)` and
returns a new object with `on_step` and `on_execution` methods. The module must
be importable. Invalid modules, JSON parameters, or interfaces fail the run.

Each run calls every factory afresh. Seeds are deterministically derived from
the master seed and account ID. Stochastic agents should use a local
`random.Random(seed)`. Global mutable state, singleton agents, and shared RNGs
violate the contract; arbitrary Python plugins are not automatically isolated.
Factories receive fresh parameter dictionaries.

`result.hedge_plugins` records IDs, factories, JSON parameters, seeds, and the
SHA-256 of the factory module when available. Record other dependencies and
external files separately. Immutable views prevent accidental live-state
mutation, but are not a security boundary for trusted local Python code.

## Decision callback

`on_step(context) -> HedgeDecision` is called once per step after ordinary
spot fills and before the first hedge execution. All hedgers observe the same
public market snapshot.

| `HedgeContext` field | Meaning |
|---|---|
| `step` | Zero-based interval index |
| `time_years` | `(step + 1) * step_years` |
| `step_years` | Interval duration in years |
| `opening_spot` | Price at the start of the interval |
| `spot` | Provisional post-ordinary, pre-hedge spot |
| `history` | Past closes followed by the current provisional spot |
| `account` | Immutable own ID, cash, and BTC |
| `quotes` | Immutable remaining quotes after ordinary trades |
| `spot_trades` | Ordinary trades in the current interval |
| `fee_rate` | Taker fee rate |
| `volatility` | Immutable historical estimate from completed intervals before this step |

The final hedge-impacted mark and future observations are unavailable.
`volatility.annualized` is the positive model input; `raw_annualized`,
`observations`, `source`, and `floored` disclose estimation and startup details.
It excludes the provisional current-step return even though that provisional
price is available for option pricing. See [volatility timing](DYNAMIC_VOLATILITY.md).
Current-interval information follows this declared phase ordering, not a
precomputed future price path.

```python
from finmath.hedging import HedgeDecision
from finmath.market import Order, Side

def on_step(self, context):
    delta = self.calculate_option_delta(context)
    change = -delta - context.account.btc
    orders = ()
    if change:
        side = Side.BUY if change > 0 else Side.SELL
        limit = context.spot * (1.02 if change > 0 else 0.98)
        orders = (Order(context.account.trader_id, side, abs(change), limit),)
    return HedgeDecision(orders, option_delta_btc=delta)
```

Delta is signed BTC-equivalent exposure, including contract quantities and
multipliers. Orders must be a tuple and belong to the agent's own ID. An empty
tuple means no order. Delta, a diagnostic tag, and an immutable `option_book`
snapshot are optional. A negative BTC target may remain infeasible because
short BTC is prohibited.

## Execution phase

1. Collect and validate all decisions and order owners before any hedge fill.
2. Shuffle hedger priority using a separate local RNG, retaining each agent's order sequence.
3. Execute through the same `Market` on remaining depth, without another `begin_step`.
4. Include actual hedge trades in the shared log, volume, fees, and signed flow.
5. Calculate final marking using the combined flow exactly once.
6. Call `on_execution(report)` for every agent, including empty decisions.

Posted remaining depth is not a separate guarantee of reserved funds.
Multiple hedgers can request the same visible quantity; execution rechecks
price limits, cash, and BTC. No cash, coins, or quotes are replenished between phases.

## Execution feedback and journal

`on_execution(report)` is a notification after all hedge fills and final
marking. It cannot submit another order within the same interval. Agents can
update their internal state for the next step. Callback errors stop the run
rather than silently skipping a seed.

| `HedgeReport` field or property | Meaning |
|---|---|
| `decision_spot`, `closing_spot` | Decision price and final mark |
| `before`, `after` | Actual own cash/BTC around the hedge phase |
| `decision` | Orders, decision-time delta, tag, optional option-book snapshot |
| `executions` | Result of each incoming order |
| `trades` | Actual trades for this hedge account |
| `requested_btc`, `filled_btc`, `unfilled_btc` | Total absolute quantities |
| `signed_filled_btc` | Actual BTC balance change |
| `residual_delta_at_decision` | Submitted option delta plus actual BTC after fills |
| `decision_volatility`, `closing_volatility` | Historical sigma used for this decision and updated for the next |

Each `HedgeOrderExecution` stores the order and actual trades and exposes
`filled_quantity` and `unfilled_quantity`. Zero fills are valid. Cash and BTC
are already updated by the engine: do not book trades again.

Residual delta holds the option Greek fixed at decision time; it is not a new
Greek recalculated at `closing_spot`. If needed, recompute Greeks separately
and label that observation explicitly.

All reports appear in `StepRecord.hedge_reports`; step orders and trades include
both phases in execution order. Use `result.analysis_records` to exclude
burn-in, and `hedge_journal_rows(records)` for CSV-ready records.
The exporter includes market sigma, raw sigma, observation count, bootstrap/
rolling source, floor flag, next-step sigma, and the option book's input mode.

## Boundaries

Spot `Portfolio` and its equity contain cash and BTC only. An internal option
book does not by itself create a shared premium/settlement ledger. The separate
option-market phase now provides that ledger; see [the integration contract](OPTION_MARKET_CONTRACT.md).
Hedgers receive own positions as an immutable tuple. Their `after` balance is
before settlement; `after_settlement` and `settlement_cash_flow` expose subsequent
payments. Cash reconciliation includes both spot and option collected fees.

```bash
python3 -m finmath.demo_hedge
```

This executable example requests 0.5 BTC after an ordinary trade consumes
0.15 BTC from an ask of 0.4. The hedge fills 0.25 BTC, holdings rise from 0.1
to 0.35 BTC, and illustrative option delta -0.6 leaves residual delta -0.25 BTC.
