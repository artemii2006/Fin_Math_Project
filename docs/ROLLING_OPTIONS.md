# Rolling two-sided option market

The shared `run(config, seed)` supports renewable option quotes, valuation-based
buying and selling, ledger-based BTC hedges, and cash settlement. The original
single-contract demonstration remains available without the `--rolling` flag.

## Run with D and L

```bash
python3 -m finmath.demo_option_market --rolling --D 0.50 --L 1.25 \
  --steps 1500 --burn-in 300 --seed 7 --output output/rolling_options
```

```python
from finmath.demo_option_market import rolling_option_market_config
from finmath.simulation import run

config = rolling_option_market_config(steps=1500, burn_in=300, D=0.50, L=1.25)
result = run(config, seed=7)
quotes = result.records[0].option_quotes
analysis_quotes = [q for record in result.analysis_records for q in record.option_quotes]
```

The factory is `finmath.options.rolling:make_rolling_option_market`. Its JSON
parameters include `D`, `L`, `quote_quantity`, `quantity`, `tenor_days`,
`strike_ratios`, and `option_types`. The configuration is recorded in the run
manifest along with the seed and source hashes.

## Contracts and quotes

Default listings are European calls at 95%, 100%, and 105% of the spot at
issuance. `option_types=["call", "put"]` enables both types. The default expiry
is 30 calendar days from issuance. The service retains listings only while
remaining maturity is 25–35 days and strike/spot is within the configured 5%
band. When no eligible contract is within the 1% ATM tolerance, it issues a new
grid at the current provisional BTC spot. Contract IDs contain the component
prefix, issuance step, type, and strike index. Use a distinct `contract_id`
prefix for each registered component.

Replacement changes the quoted listings. Existing positions retain their
original strike, quantity, ID, and expiry and remain in the ledger until
cash settlement. Positions are never silently rolled, cancelled, or paid on
replacement. Historical sigma and the same provisional spot feed both option
valuation and the subsequent BTC hedge phase.

For each listing, the dealer evaluates Black–Scholes at the common historical
sigma, adds/subtracts a proportional spread, and bounds the prices by the
European no-arbitrage limits. `D` affects investors' normalized forecast
factors, not the dealer's quote formula. Default requested depth on each side
is `quote_quantity * L` contracts. Bid depth is additionally limited by the
maker's available premium cash, allocated across listings and including the
buyer's fee. Thus L scales both sides' requested depth; a cash-constrained
bid can display less. Ask depth permits funded premium trades with short
options; there is no collateral/margin model.

Investors compare their valuations with the closest-to-ATM contract of each
enabled type. A value above ask leads to a buy; a value below bid leads to a
sale. Investor priority is shuffled using a component-local seeded generator.
Each investor requests at most `quantity` contracts per type per interval.
Fills can be partial and consume the quote's remaining volume. Premium funding
limits execution. The existing ledger convention charges the premium buyer
the option fee, including when that buyer is the maker. Opposite option trades
are retained as offsetting lots until expiry. Investors can hold short options;
BTC borrowing and short selling remain prohibited.

## Pre-execution quote journal

Every option service's `prepare_quotes(context)` is called before the first
option execution in that interval. Immutable `OptionQuote` objects (the shared schema in `finmath.options.market`) are retained
in `StepRecord.option_quotes` before `on_step(context)` executes investors'
orders. Execution uses separate remaining-depth counters and does not mutate
the saved quote. Services without the optional preparation hook remain
compatible with the shared engine.

`option_quotes.json` contains one row per listing per interval, including
intervals without option trades. The fields are:

| Field | Meaning |
|---|---|
| `step`, `time_years` | Decision interval and simulation clock |
| `contract_id`, `maker_id`, `option_type` | Listing and quoting account |
| `spot`, `strike`, `expiry_years` | Provisional BTC price and original contract terms |
| `remaining_years`, `remaining_days` | Remaining maturity when the quote is posted |
| `multiplier` | BTC notional per contract |
| `bid`, `ask` | Dealer buying/selling prices, in model currency per BTC |
| `bid_quantity`, `ask_quantity` | Pre-execution available volume in contracts |
| `midpoint_iv`, `iv_status` | IV inverted from `(bid + ask) / 2`, with explicit failure status |
| `is_atm` | Whether strike/spot is within the declared ATM tolerance |

Multiply contract quantity by `multiplier` for BTC-equivalent depth. Quote
prices exclude fees. A quoted midpoint is an observation without requiring a
trade. It is not the final BTC close: the subsequent hedge flow can change the
closing mark. Burn-in rows are preserved in raw journals and excluded using
`result.analysis_records` or `step >= config.burn_in` for analysis. Missing IV
is `null`, never zero.

Other outputs retain actual option executions, trade-based IV, settlement
payments, hedge execution reports, and per-step cash/BTC reconciliation.
The default output directory for `--rolling` is `output/rolling_options`;
the original demonstration writes to `output/option_market`.

## Research configuration

`finmath.research_model` connects this engine to combined calibration and the
450-run experiment workflow. It uses 120 accounts, forty investors, nineteen
BTC dealers and one hedging option dealer, and a fixed 50% mean investor
forecast. The 135-account demonstration described here is preserved as a
separate control. See [research adapter](RESEARCH_MODEL.md).

## Checks and interpretation

Checks cover depth scaling, both execution directions, partial option fills,
no-trade quote coverage, immutability, maturity/strike renewal, preservation of
old positions, actual-position hedges, expiry settlement, multi-service phase
ordering, funded bids, reproducibility, and cash conservation.

The default population is the existing 135-account integration population:
120 spot agents, fourteen option investors, and one hedging option maker. This
is not the distinct 120-agent factorial population described in the research
report. This workflow supplies the requested quote/execution data; it does not
perform a 450-run factorial experiment or statistical hypothesis analysis.

A 1500-step seed-7 technical check at D = 0.50 and L = 1.00 produced 3730
listing snapshots covering all 1500 intervals. Valid ATM midpoint IV was
available in all 1200 retained intervals. There were 16635 option executions
after burn-in, with trades on both sides, and the maximum cash reconciliation
error including both fee accounts was approximately 1.75e-10 model currency
units. This is one integration check, not a replicated hypothesis result.
