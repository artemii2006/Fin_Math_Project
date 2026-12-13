# Options Integration Guide

The proposed order/position/settlement sequence and the selected long-only BTC
hedging policy are specified in [the option-market contract](OPTION_MARKET_CONTRACT.md).
That document distinguishes implemented hooks from the ledger and settlement
features still to be implemented.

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

## Implemented option-market integration

Run `python3 -m finmath.demo_option_market` for actual option trading,
ledger-based hedges, and cash settlement. `OptionAccountSpec` registers funded
option investors, while the hedging market maker uses `HedgeSpec` with empty
supplied positions. `OptionMarketSpec` selects the matching service.

The shared loop executes option trades after ordinary BTC orders, then passes
each hedger its immutable own ledger positions. Premiums affect the same cash
accounts used for hedging. `HedgeContext.option_positions=None` means there is
no market ledger; an empty tuple means the account has no executed exposure.
Supplied and ledger positions cannot be mixed in one hedge account.

Settlement is centralised after the final closing mark. Every book is prepared
before any cash payment; net payer shortfalls stop the run without partial
payments or negative balances. Off-grid expiry uses the first endpoint reaching
expiry, with both declared expiry and actual settlement time logged. No
collateral or liquidation model is implied.

`HedgeReport.after` remains the post-hedge, pre-settlement balance.
`after_settlement` and `settlement_cash_flow` identify later cash payments.
Step records retain option positions, trades, rejections, both fee accounts,
generic option IV observations, and a spot-ATM subset (default tolerance 1%).

`market_order` demand is an unconditional one-purchase demonstration and rejects
nonzero D. `valuation` demand compares each investor's BS value with the maker
ask. Its forecast factors are normalised to cross-sectional mean one; D changes
their dispersion, never quotes or IV directly. Missing IV remains missing.
The current quote rule and finite contract experiment are not calibrated and
do not establish the project's statistical conclusions.
