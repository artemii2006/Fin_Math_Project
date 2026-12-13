# Market Diagnostics

These workflows investigate implementation mechanisms and model weaknesses.
They do not estimate causal effects for real BTC, calibrate the model, or
replace the final hypothesis tests.

## Market compositions and activity

```bash
python3 -m finmath.diagnostics --steps 1500 --burn-in 300 --seed 7
```

Each composition has 120 agents with the same aggregate initial cash and BTC:
90 fundamentalists and 30 dealers, 90 trend followers and 30 dealers, or
45 fundamentalists, 45 trend followers, and 30 dealers. Fundamental valuations
use the same 99–101 range and mean. The common initial history declines from
100.5 to 100 to supply an initial trend signal. Composition changes aggregate
demand rules rather than isolating one coefficient.

`output/diagnostics/` contains comparison and composition plots, step CSVs,
a summary CSV, and a manifest with agent parameters, seed, versions, source
hashes, and inactivity counters. Plots show price, volume, quoted spread,
and dealer inventory distributions. CSVs also include aggregate trader cash/BTC.

`no_trade_reasons` classifies only steps with no trades:

- `no_orders`: no submitted orders;
- `no_quotes`: no available dealer quotes;
- `no_opposite_quotes`: no quotes on the required side;
- `price_mismatch`: opposing quotes exist but limits do not cross;
- `execution_constraints`: crossing prices produce no fill.

`no_order_reasons` classifies individual missing trader orders using pre-step
information and prior account snapshots: no signal, insufficient history,
no cash, no BTC, or another constraint. Noise decisions have an aggregate
`noise_no_order` category. The denominators differ: inactive steps versus absent
orders. These counters do not explain every individual failed order in a step
where another trade occurred.

Transaction-price and midpoint volatility comparisons use aligned beginning-of-step
observations and intervals wholly after burn-in, with at most
`steps - burn_in - 1` pairs. One-sided, locked, or crossed quotes are excluded
without forward-filling. Missing-quote fractions and usable-pair counts are
recorded. The quoted spread refers to the start of the step, not residual depth.
The separate `last_trade_volatility` statistic uses retained closing returns
and is not substituted into the aligned comparison. A volatility difference
alone does not identify a causal contribution of bid-ask bounce.

## Empirical comparison

```bash
python3 -m finmath.btc_comparison --replications 30 --first-seed 7 --burn-in 300
```

The 1,461 BTCUSDT closes give 1,460 log returns. The mixed model uses 1,760 steps,
burn-in 300, and a daily interval of 1/365 year. Price indices scaled to 100
align lengths, not historical events. The original configuration is not fitted
to the data.

`output/btc_comparison/` contains `btc_comparison.png`, `metrics.csv`,
`replications.csv`, `autocorrelations.csv`, `aligned_series.csv`, and `manifest.json`.
Plots include returns, standardised distributions, ACF at lags 1–40, and
30-return rolling volatility. CSV summaries include medians and 5th/95th
percentiles across runs. These bands are not effect confidence intervals.
For constant series, kurtosis and correlations are undefined rather than zero;
volatility is zero. Positive absolute-return ACF at one lag is not sufficient
for validation.

## Last-trade reference feedback

```bash
python3 -m finmath.demo_price_feedback
```

One fundamentalist buys 0.1 BTC each step from a dealer with half-spread 1
and zero inventory sensitivity. With last-trade anchoring, purchase prices
are 101, 102, 103, 104, 105, and 106. With a fixed reference or previous midpoint,
all purchases occur at 101. Trading volume is unchanged. This isolates
mechanical ask-to-reference feedback, not the behaviour of the full mixed market.

## Cycle controls

```bash
python3 -m finmath.cycle_experiments --replications 30 --workers 2
```

Six controls each use 30 seeds, identical population/capital and 1,760 steps
with burn-in 300. Changes are compared separately against baseline, not applied
cumulatively. Worker processes perform independent runs; `--workers 1` is
sequential. Results are sorted by scenario and seed.

| Scenario | Change from baseline |
|---|---|
| `baseline` | Original rules |
| `fixed_mid` | Dealer reference fixed at initial price 100 |
| `quote_mid` | Previous valid best-quote midpoint as dealer reference |
| `moving_value` | Valuation centre follows the last 20 known prices |
| `diverse_sizes` | Trend sizes 0.002–0.018 BTC, mean 0.01 |
| `diverse_horizons` | Lookbacks 1–9, five traders each, mean 5 |

`dealer_anchor`, `fundamental_anchor`, and `fundamental_window` identify these
controls. Defaults are `last_trade`, `fixed`, and 20. Reference, valuation shift,
and fallback are logged. Previous-midpoint mode uses previous-step quotes only;
if no valid two-sided midpoint exists, it falls back to the last traded price.
Fixed reference does not fix execution prices because inventory skew remains.

Moving valuations use
`v_i(t) = v_i(0) + mean(last up to 20 known prices) - initial_spot`.
This preserves cross-sectional valuation gaps, not ratios. It changes the
interpretation of value because valuations follow the market instead of an
independent signal. No new random news is introduced.

Common seed labels do not imply identical random execution sequences across
scenarios. Run-level independence and reproducibility hold within a scenario;
formal pairing assumptions must be specified separately.

Regularity diagnostics include ACF at lags 1–40, mean absolute ACF, and the
share of Hann-windowed demeaned-return spectral power around the strongest
Fourier frequency plus two neighbouring bins on each side. The implied period
is measured in model steps. Spectral concentration is not a significance test:
drift and inactivity can also produce peaks. The spectrum and period of a
constant series are undefined. Always inspect volatility, volume, and inactivity
alongside any apparent reduction in cyclicality.

Outputs include `cycle_paths.png`, `cycle_metrics.png`, `replications.csv`,
`summary.csv`, `reference_paths.csv`, `autocorrelations.json`, and `manifest.json`.
A separate `quote_mid_failure.json` records a seed-7 failure: 892 of 1,460
retained steps had one-sided or missing quotes; BTC was depleted from dealers
and the final 892 steps had no trades. Frequent fallback means this is not a
clean comparison of two fully functioning reference mechanisms.

Fixed reference can expose bid-ask bounce, moving valuations can replace cycles
with drift, and heterogeneous sizes/lookbacks did not remove dependence in the
checked ranges. These observations apply only to the configurations tested.
For the later candidate and its limitations, see [spot dynamics](SPOT_DYNAMICS.md).
