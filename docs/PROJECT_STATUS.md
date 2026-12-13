# Project Status

The shared BTC engine, funded option trading, actual-position hedging, rolling
quotes, settlement, combined-model calibration, and the 450-run experiment are
implemented and executed. The research model has 120 accounts and the fixed
forecast-mean specification in [RESEARCH_MODEL.md](RESEARCH_MODEL.md).

## Completed components

| Component | Location | Evidence |
|---|---|---|
| BTC portfolios, finite quotes, trades, and fees | `finmath/market.py` | Accounting and execution tests |
| Spot strategies, shared clock, history, and burn-in | `agents.py`, `simulation.py` | Reproducible seeded runs |
| Dynamic historical sigma | `finmath/volatility.py` | Lagged inputs, bootstrap, floor, and window checks |
| Pricing, IV, Greeks, matched option positions | `finmath/options/` | Pricing and ledger tests |
| Two-sided renewable option quotes | `finmath/options/rolling.py` | Pre-execution snapshots, 25–35 day maturities, D/L controls |
| Ledger hedges and cash settlement | Shared engine and option integration | Actual/partial fills, one-time atomic payments |
| Research adapter and fixed mean forecasts | `finmath/research_model.py` | 35 fundamentalists, 25 trend traders, 40 investors, 20 makers |
| Real BTC/USDT data | `data/btcusdt_daily/` | Archive checksums, daily-series validation, provenance |
| Combined calibration and validation | `output/combined_btc_assessment/` | 35 fitting runs and 30 new validation seeds |
| Final-version integration checks | `output/option_experiment_checks_final/` | All 15 cells completed with full ATM IV coverage |
| Main experiments | `output/option_experiments/` | All 450 seeds completed; 30 per cell; 1200 retained observations per run |
| Hypothesis tests and sensitivity | Same output directory | Two Welch tests, HC3 interaction contrast, 95% CIs, Holm correction, five L levels |
| Statistical robustness and numerical checks | Analysis modules and tests | Permutation/bootstrap checks and independent estimator verification |
| Report, figures, and literature | [Combined report](COMBINED_REPORT.md) | Numerical results, captions, limitations, and references |

There are 240 passing automated tests. Parallel runs reproduce seeded
sequential outcomes. The batch saves its table after each completed run and
can resume from saved journals.

## Findings and scope

Combined calibration selects news-shock scale zero, giving median annualized
volatility 55.14% against 54.37% in 2022–2024. The 2025-window validation gives
48.54% versus 41.67% volatility and Pearson kurtosis 5.748 versus 5.289.
Heavy tails are reproduced qualitatively. Return ACF is −0.741 versus −0.077,
showing excessive alternating dependence; absolute-return persistence is also
too strong. This empirical limitation remains after the technical checks.

At baseline depth, high disagreement reduces ATM IV by 9.350 percentage points,
contrary to H1, and raises volume by 0.05867 BTC per step, supporting H2 after
Holm adjustment. The H3 contrast is significantly negative, but all five IV
differences are negative. It therefore does not establish attenuation of a
positive disagreement premium. [Full results](OPTION_EXPERIMENT_RESULTS.md).

## Reproduction

```bash
python3 -m pip install -e ".[diagnostics]"
python3 -m unittest discover -s tests -q
python3 -m finmath.assess_combined_btc_model --workers 4
python3 -m finmath.run_option_experiments --workers 4 \
  --assessment output/combined_btc_assessment/assessment.json
python3 -m finmath.analyze_option_experiments \
  output/option_experiments/option_run_metrics.csv
python3 scripts/build_option_results_section.py
```

Saved manifests identify the exact code, configuration, calibration assessment,
protocol, and seeds. Changed source requires a new assessment before generating
new experiments. Reanalysis of saved data is separate from changing trading
rules. Use a fresh output directory for a different source/configuration.
The diagnostics dependency group includes NumPy, SciPy, and Matplotlib.

## Model boundaries

BTC borrowing and short selling are excluded; residual hedge exposure is
recorded. Option shorts have no collateral, liquidation, or default recovery
model. Unfunded settlement fails explicitly. Quotes follow a dealer rule rather
than an option auction; disagreement affects later IV through BTC hedging and
historical-volatility feedback. Spot equity excludes option mark-to-model value.
Calibration concerns BTC spot returns, without claiming a fit to observed BTC
option prices. The research configuration lists calls; the general rolling
service also supports puts.

Improving return dependence, calibrating to real option quotes, and adding
collateral/liquidation are possible extensions. They are outside the completed
experiment specification.
