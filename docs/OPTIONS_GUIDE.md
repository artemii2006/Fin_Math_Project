# Options Integration Guide

Start with [project status](PROJECT_STATUS.md) and [the hedge API](HEDGING_API.md).
`SimulationConfig.hedgers` connects option-book decisions to the shared BTC loop.
The ready-made factory `finmath.options.integration:make_hedger` reprices supplied
positions, calculates aggregate delta, plans a hedge, and records actual fills.

```bash
python3 -m finmath.demo_integrated
```

See [integrated options](INTEGRATED_OPTIONS.md) for parameters and output files.

## Units and existing calculations

`Order` and `Trade` represent BTC only; they do not carry option identifiers,
strikes, or expiry. Do not pass an option contract through the BTC execution
engine as if it were BTC. Spot `Portfolio` stores cash and BTC only.

`finmath.options` provides Black–Scholes prices, Greeks, IV inversion,
contracts, signed positions, portfolio delta, and hedge planning. Spot and
strike must use the same currency per BTC. Time is measured in years;
volatility is annualised and rates are continuously compounded. Handle zero
remaining maturity and prices outside IV inversion bounds explicitly.

The integrated adapter defaults to `volatility_source="market"`, using the
common loop's historical sigma at each decision. For an explicit fixed-sigma
control, set `volatility_source="fixed"`. The market estimate uses completed
intervals, not the current provisional or future closing return. This is a
historical Black–Scholes input, not an observed implied volatility; see
[dynamic volatility](DYNAMIC_VOLATILITY.md).

Daily BTCUSDT candles estimate historical underlying volatility. They are
neither option quotes nor a Heston calibration. Execution prices and marks are
distinct: `Trade.price` transfers cash, while `closing_spot` can be a flow-based
mark. No cash flow should be booked merely because a mark changed.

## Delta hedging

The signed option delta includes contract quantities and multipliers:

```python
target_btc = -option_delta_btc
change_btc = target_btc - actual_btc
```

A positive change produces a buy, a negative change a sell with positive order
quantity, and zero produces no order. A limit price is required. A negative
BTC target can be infeasible because short BTC is prohibited.

The account must be registered before the run. All dealer quotes are posted
through one `begin_step`; the hedge then consumes the remaining shared depth.
`Market.execute` already updates cash and BTC, so fills must not be booked twice.
Residual risk and subsequent hedge plans use actual fills, not requested size.

## Fixed-delta execution demonstration

```bash
python3 -m finmath.demo_hedge
```

An ordinary purchase consumes 0.15 BTC from an ask of 0.4 BTC. A hedge account
starts with 0.1 BTC and illustrative option delta -0.6 BTC, so it requests 0.5 BTC.
Only 0.25 BTC executes; actual holdings become 0.35 BTC and residual delta is
-0.25 BTC. This example uses a fixed external delta; `demo_integrated` calculates
it from actual option positions on each step.

## Remaining option-market integration

The following phases require an explicit design:

1. Freeze public information and contract maturities.
2. Refresh spot and option quotes.
3. Form and execute spot and option orders in a declared sequence.
4. Update both sides' option positions and cash premiums.
5. Use the existing hedge phase on remaining BTC liquidity.
6. Settle expired contracts exactly once and save final account snapshots.

Specify the time transition, expiry payoff, collateral release, and last-period
hedge ordering. Contracts and positions already exist, but option trades,
premiums, risk limits, funded counterparties, and settlement still require a
shared ledger. The existing hedge contract does not create these cash flows.

Before final research runs, verify conservation with premiums and settlement,
include option risk in appropriate snapshots, and freeze the combined model.
Black–Scholes formulas do not require changing BTC execution mechanics.
