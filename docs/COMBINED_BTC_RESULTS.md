# Combined BTC Model Assessment

The implemented 120-account research model was calibrated separately at D = 0.25 and L = 1.00. Seven news-volatility levels were evaluated with five independent seeds each (301–305): 35 calibration runs, each with 300 burn-in steps and 1095 retained daily returns. The minimum median-volatility gap selects `news_volatility = 0.00`, the lower boundary of the grid. The median annualized last-execution-price volatility is 55.14%, compared with the 2022–2024 BTC/USDT target of 54.37%, a gap of 0.77 percentage points. The fitted parameter is zero news-shock scale; pricing and hedge volatility still vary endogenously with completed BTC returns.

The selected configuration was checked with thirty independent new seeds (401–430), each using 300 burn-in steps and 365 retained daily returns, compared with observed 2025 returns. This shorter historical-window validation is separate from the 1500-step factorial runs. Model ranges below are between-run 5th–95th percentiles, not confidence intervals.

| Metric | BTC/USDT, 2025 | Combined model median | Model 5th–95th percentiles |
|---|---:|---:|---:|
| Annualized volatility | 41.67% | 48.54% | 40.03% to 55.53% |
| Return ACF, lag 1 | -0.077 | -0.741 | -0.784 to -0.652 |
| Absolute-return ACF, lag 1 | 0.175 | 0.746 | 0.635 to 0.790 |
| Pearson kurtosis | 5.289 | 5.748 | 4.146 to 7.719 |

The model reproduces non-Gaussian tail weight qualitatively: median Pearson kurtosis is 5.748, versus 5.289 in BTC, and the empirical value lies within the model's between-run range. This metric is outside the volatility-fitting objective. Absolute returns also exhibit positive short-lag dependence, but the model's typical clustering is substantially stronger. Return ACF is about −0.741 compared with −0.077 in BTC, exposing a pronounced alternating pattern. Thus a close volatility fit and comparable kurtosis coexist with a serious dependence mismatch. The historical period had already been explored, so this remains development validation rather than an untouched holdout.

![Combined-model return diagnostics against BTC/USDT](figures/combined_btc_assessment.png)

**Figure 3. Combined-model validation against BTC/USDT in 2025.** The 120-account research model uses D = 0.25, L = 1.00, selected news volatility zero, 300 burn-in steps, and 365 retained daily last-execution returns per run. Blue boxes show thirty seeds, 401–430: median and quartiles, whiskers at observations within 1.5 interquartile ranges, and points for outliers. Red diamonds mark the observed BTC/USDT value. Panels compare annualized volatility, lag-one ACF of returns and absolute returns, and Pearson kurtosis. The dotted kurtosis line marks the Gaussian value 3. Source: `output/combined_btc_assessment/`; reproduction: `python3 scripts/build_combined_assessment_figure.py`.

The assessment saves the selected configuration and source hash in `assessment.json`, together with the calibration grid, 35 run-level fitting observations, thirty validation observations for each of two price definitions, and empirical comparison tables. The same adapter and selected news coefficient supply the option experiment runner. None of these calibration or validation runs is a final option-hypothesis replication.

