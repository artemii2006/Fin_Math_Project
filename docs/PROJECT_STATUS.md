# Project Status

The shared BTC engine, option calculations, and actual delta-hedge execution
are implemented. Economic adequacy for BTC and the project's hypotheses about
disagreement and option prices have not yet been established.

## Implemented components

| Component | Location | Status |
|---|---|---|
| BTC portfolios, orders, trades, fees | `finmath/market.py` | Implemented |
| Four spot strategy types | `finmath/agents.py` | Implemented |
| Clock, history, burn-in, reproducible runs | `finmath/simulation.py` | Implemented |
| Optional flow-based spot dynamics | `finmath/presets.py` | Uncalibrated candidate |
| Pricing, IV, Greeks, option positions | `finmath/options/` | Implemented |
| Option-book hedging through the shared market | `finmath/options/integration.py` | Implemented |
| Actual/partial fill journal | `finmath/hedging.py` | Implemented |
| Stepwise historical volatility and option input | `finmath/volatility.py`, shared loop and option adapter | Implemented; window/startup/floor uncalibrated |
| Real BTCUSDT data and provenance | `finmath/btc_data.py`, `data/` | Available |
| Composition, cycle, and empirical diagnostics | Diagnostic modules and `output/` | Exploratory results |
| Option trades, premiums, ledger, settlement | `finmath/options/trading.py`, `market.py`, shared loop | Implemented; no collateral/liquidation model |
| Final calibration and independent validation | Combined model | Pending |
| Preregistered hypotheses, tests, effects, CIs | Research protocol | Pending |

## Quick start

```bash
python3 -m pip install -e ".[diagnostics]"
python3 -m unittest discover -s tests -v
python3 -m finmath.demo_integrated
```

Simulation and option calculations use the standard library. The diagnostics
extra supplies NumPy and Matplotlib for the full test suite and plots.

## Public interfaces

| Interface | Purpose |
|---|---|
| `Portfolio(cash, btc)` | Mutable cash/BTC account |
| `Order(trader_id, side, quantity, limit_price)` | Incoming or quoted BTC order |
| `Market.begin_step(quotes)` | Refresh all dealer quotes |
| `Market.execute(order)` | Update accounts and return actual trades |
| `Market.remaining_quotes()` | Immutable view of remaining posted depth |
| `Participant(strategy, initial_cash, initial_btc)` | Market agent configuration |
| `run(config, seed)` | Isolated simulation with immutable results |
| `HedgeSpec` | Serializable external hedger and funded account |
| `hedge_journal_rows(records)` | CSV-ready actual execution records |

## Integration constraints

- Orders execute through one shared market; no fresh liquidity is introduced
  between ordinary and hedge execution.
- Available cash and BTC constrain fills. Borrowing and short BTC are excluded.
- Incoming unfilled quantities expire. Quotes never execute against one another.
- Dealer inventory affects the next quote refresh, not an intrastep re-quote.
- Taker fees are recorded separately. No interest or collateral accrual is implicit.
- Spot equity is `cash + btc * spot`; option valuation is a separate observation.
- Factories create fresh hedging agents per run; arbitrary new ordinary strategy
  types require extending the spot scheduling adapter.
- Invalid configurations or callback failures must be investigated, not silently
  dropped from the sample.

## Diagnostic findings

The legacy mixed configuration has annualised volatility near 1.88%, compared
with 51.48% for the empirical BTCUSDT series, and lag-1 return ACF around 0.42
versus -0.024. A candidate with public news and smoothed trends raises median
volatility to 39.28% and reduces lag-1 ACF to 0.017. Heavy tails are not reproduced.
These are exploratory comparisons, not calibrated or causal results.

Potential failure mechanisms include last-trade feedback, regular cycles,
finite-inventory depletion, inactive markets, and seed sensitivity.
Historical results retain manifests with the exact source hashes used for each
run; changed source requires new research runs.

## Remaining work

The proposed integration decisions are recorded in
[OPTION_MARKET_CONTRACT.md](OPTION_MARKET_CONTRACT.md): separate option orders,
an engine-owned position ledger, final-mark cash settlement, and constrained
hedging without BTC borrowing. Ledger and settlement are implemented; off-grid
expiries settle at the first closing endpoint reaching expiry. The collateral
and liquidation model remains outside the current implementation.

1. Calibrate and validate the option market; specify collateral and liquidation if required.
2. Define disagreement and option-market observables, including comparable ATM and maturity.
3. Freeze a shared baseline with the required population proportions and parameter units.
4. Identify real instruments, sources, periods, and the origin of every parameter.
5. Calibrate selected parameters and demonstrate at least one reproduced real stylized fact.
6. Fix three hypotheses and a statistical protocol before final experiments.
7. Use at least 30 independent runs per tested configuration and discard burn-in
   before every final metric. Report at least three tests of two different types,
   effect sizes, confidence intervals, and multiplicity correction.
8. Check sensitivity at five or more values of a selected parameter.

See [options](OPTIONS_GUIDE.md), [calibration](CALIBRATION_GUIDE.md), and
[literature](LITERATURE.md). Build a verified archive with
`python3 scripts/build_bundle.py`; the archive is local and is not automatically published.
