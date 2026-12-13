# Implemented Option-Market Contract

## Order, position, and cash flow

The shared loop performs ordinary BTC execution, pre-execution option quote
snapshots for all services, separate option execution,
ledger-based hedge decisions, BTC hedge execution, final marking, and atomic
cash settlement, in that order. Option orders never enter BTC `Market.execute`.

`OptionAccountSpec` registers passive funded option investors. `HedgeSpec`
registers a funded hedging account. IDs must be unique. `OptionMarketSpec`
selects a trusted matching service, with a fresh engine-owned `OptionBook`
per component. Components require distinct contract identifiers.

An actual `OptionTrade` updates the buyer and seller's cash and creates equal
and opposite signed positions. Validation occurs before mutation. The legacy
field `premium_per_contract` is a quote per BTC of underlying notional:

```text
cash_premium = quantity_contracts * multiplier_btc * quote_per_btc
entry_premium_per_contract = multiplier_btc * quote_per_btc
```

The multiplier applies once. Fees go to a separate option fee account.
Insufficient premium funds produce a logged rejection. Invalid accounting is
not silently treated as an unfilled order.

## Hedge callbacks

`on_step(context)` receives own executed positions as an immutable tuple;
`None` means no option market is connected, while `()` means no exposure.
Supplied and ledger exposures cannot be mixed. All hedgers decide before
hedge execution and use remaining BTC depth. Dynamic historical volatility
comes from completed intervals; option quotes and hedge decisions use the
same provisional spot. `on_execution(report)` returns actual fills.

`report.after` is the post-hedge, pre-settlement balance. `after_settlement`
and `settlement_cash_flow` identify subsequent option cash payments.

## Settlement

After final marking, all expired books prepare payments and aggregate net
cash obligations across accounts. Only after every payer passes the cash
check are balances and positions updated. Insufficient settlement cash raises
an explicit shortfall without partial payments, negative cash, outside funding,
or a payoff haircut. Failed runs must not be silently removed from experiments.

Off-grid expiry settles at the first closing endpoint reaching expiry. Both
expiry and settlement time are recorded; a small numerical tolerance handles
floating-point endpoints. The final mark is the declared fixing, including
hedge flow, not a guarantee of executable BTC liquidity at that price.
Repeated settlement is idempotent, including zero-payoff expiry. Settlement
cash becomes available for the next interval. No BTC is transferred by cash
settlement. There is no collateral or liquidation model.

## Long-only BTC policy

Keep theoretical target `-option_delta` and the full requested change visible.
The spot engine limits fills by inventory, cash, depth, and price. For delta
+0.6 and holdings 0.1 BTC, a theoretical sale of 0.7 can fill at most 0.1;
remaining risk is +0.6 BTC. Do not call this unrestricted delta neutrality.

## Demand and IV

`market_order` is an unconditional one-purchase-per-investor demonstration;
nonzero D is rejected in that mode. `valuation` uses investor volatility
forecast factors normalised to mean one. D controls their dispersion, not
maker quotes or IV directly. Investors buy only when their BS value reaches
the quoted ask and they can fund the trade.

Generic IV observations are distinct from the spot-ATM subset, with a default
1% tolerance in strike/spot. Failed inversion remains missing with a status,
not zero. Quotes outside the no-arbitrage bound are rejected before trading.

## Renewable two-sided quotes

`finmath.options.rolling:make_rolling_option_market` supplies calls (and optionally
puts) with 25–35 days remaining and near-spot strikes. `D` sets normalized
forecast dispersion; `L` scales quote depth on both sides. Investors can buy
at ask or sell at bid. The engine freezes every service's immutable quotes
before the first option fill and records them in `StepRecord.option_quotes`.
The quote journal includes intervals without trades. Replacing a listing
preserves old positions until their original expiry. See
[rolling options](ROLLING_OPTIONS.md) for parameters and the JSON schema.

## Reproduction

```bash
python3 -m finmath.demo_option_market
python3 -m unittest discover -s tests -q
```

The demonstration exports option trades, IV observations, settlements,
hedge fills, configuration/source hashes, and per-step reconciliation of
cash plus BOTH fee accounts. It is not a calibrated research experiment.
