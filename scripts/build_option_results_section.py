"""Build the English results section from completed, analyzed experiment CSVs."""
import csv
import hashlib
import json
import platform

import numpy
import scipy
import matplotlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'output/option_experiments'


def read(name):
    with (OUTPUT/name).open(newline='',encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def number(value, digits=4):
    if value in ('',None):
        return '—'
    value=float(value)
    if value and abs(value)<1e-4:
        return f'{value:.2e}'
    return f'{value:.{digits}f}'


def render_outcomes(cells):
    """Keep the shared legend outside the plotted observations."""
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(10.8,4.2))
    levels=sorted({float(r['liquidity']) for r in cells})
    for level in levels:
        group=sorted((r for r in cells if float(r['liquidity'])==level),key=lambda r:float(r['disagreement']))
        x=[float(r['disagreement']) for r in group]
        axes[0].plot(x,[float(r['mean_atm_iv_pct']) for r in group],'o-',label=f'L = {level:g}')
        axes[1].plot(x,[float(r['mean_option_volume_btc']) for r in group],'o-')
    axes[0].set_ylabel('Annualized ATM IV (%)')
    axes[1].set_ylabel('Option volume (BTC per step)')
    for ax in axes:
        ax.set(xlabel='Forecast disagreement D',xticks=[0,.25,.5])
        ax.grid(axis='y',alpha=.25)
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,ncol=5,loc='upper center',frameon=False,title='Option quote depth')
    fig.tight_layout(rect=(0,0,1,.84))
    fig.savefig(OUTPUT/'option_outcomes.png',dpi=180,bbox_inches='tight')
    plt.close(fig)


def main():
    runs=read('option_run_metrics.csv')
    cells=read('cell_summary.csv')
    tests=read('hypothesis_tests.csv')
    render_outcomes(cells)
    sensitivity=read('liquidity_sensitivity.csv')
    assert {int(r['seed']) for r in runs}==set(range(1001,1451)) and len(runs)==450
    completed=[r for r in runs if r['status']=='completed']
    failed=len(runs)-len(completed)
    valid=[int(r['atm_iv_valid_steps']) for r in completed]
    mean_error=max(float(r['forecast_mean_max_abs_error']) for r in completed)
    text=f'''## Option Experiment Results

The main experiment attempted all 450 planned seeds, 1001–1450: {len(completed)} runs completed and {failed} failed. The fifteen cells combine three disagreement levels and five option quote-depth levels, with thirty independent seed assignments per cell. Every run has 1500 daily steps and discards the first 300; the remaining 1200 determine the outcomes. Calibration, integration-check, and final-experiment seeds are disjoint. The fixed 120-account research population and news-volatility coefficient zero are identical across cells; only D and L change.

Among completed runs, ATM IV coverage ranges from {min(valid)} to {max(valid)} of 1200 retained intervals. The largest absolute deviation of the realized mean investor forecast from its fixed 0.50 baseline is {mean_error:.3g}. Each observation in the tests is a run-level mean, not an individual step. Trade volume counts actual executions once, in BTC equivalent. Quotes are observed before option execution, including intervals without trades.

| D | L | Completed runs | IV-eligible runs | Mean ATM IV (%) | Mean volume (BTC/step) | Mean posted depth (BTC) |
|---|---|---:|---:|---:|---:|---:|
'''
    for r in cells:
        text+=f"| {r['disagreement']} | {r['liquidity']} | {r['completed_runs']} | {r['iv_runs']} | {number(r['mean_atm_iv_pct'],3)} | {number(r['mean_option_volume_btc'],5)} | {number(r['mean_option_quote_depth_btc'],4)} |\n"
    text+='''
**Table 3. Factorial option outcomes.** IV eligibility requires at least 960 valid observations per run. Mean IV is reported as annualized percentage volatility; volume is the average executed BTC-equivalent notional per retained step. Posted depth sums available bid and ask notional across listings at the pre-execution snapshot. The final inference eligibility and failure counts follow the frozen protocol.

![Option implied volatility and volume across disagreement and depth](../output/option_experiments/option_outcomes.png)

**Figure 4. Mean option outcomes across the factorial grid.** Each point is the mean of the eligible independent replications in a D-by-L cell. Left: annualized ATM IV from pre-execution bid–ask midpoints. Right: actual executed option volume in BTC equivalent per retained step. Lines identify the five quote-depth multipliers. Each run has 1500 steps with 300 discarded; point estimates are not confidence bands. Source: saved final experiment journals and `cell_summary.csv`.

### Primary hypothesis tests

H1 compares high versus low D in ATM IV at L = 1; H2 compares option volume at the same depth. Both use one-sided Welch tests. H3 uses the categorical D-by-L regression contrast with HC3 standard errors. Its effect is the change in the high-minus-low IV difference per 0.25 increase in L. The primary family contains these three tests; Holm-adjusted p-values determine rejection at 0.05. Confidence intervals are two-sided, pointwise 95% intervals without multiplicity adjustment.

| Test | Effect | Pointwise 95% CI | Statistic | Raw p | Holm p | Directional null rejected? |
|---|---:|---|---:|---:|---:|---|
'''
    for r in tests:
        rejected=r['reject_h0'].lower()=='true'
        text+=f"| {r['hypothesis']} | {number(r['effect'])} | [{number(r['ci95_low'])}, {number(r['ci95_high'])}] | {number(r['statistic'],3)} | {number(r['p_raw'])} | {number(r['p_holm'])} | {'Yes' if rejected else 'No' if r['status']=='tested' else 'Not estimable'} |\n"
    text+='\nH1 effects use ATM IV percentage points, H2 uses BTC per step, and H3 uses ATM IV percentage points per 0.25 increase in L. A failure to reject a directional null is not evidence that the effect is exactly zero.\n\n'
    descriptions={'H1':'greater disagreement raises ATM IV','H2':'greater disagreement increases executed option volume','H3':'the high-minus-low disagreement effect decreases with greater option depth'}
    for r in tests:
        status='supports' if r['reject_h0'].lower()=='true' else 'does not support'
        if r['status']!='tested':
            text+=f"{r['hypothesis']} is descriptive because its primary test is not estimable. "
        else:
            text+=f"{r['hypothesis']} {status} the specified proposition that {descriptions[r['hypothesis']]} after the primary-family Holm correction. "
    if all(float(r['effect']) < 0 for r in sensitivity):
        text+='All five estimated high-minus-low IV effects are negative. Consequently, the significant negative H3 contrast indicates that the negative disagreement effect becomes more pronounced on average as depth rises. It does not confirm the original economic interpretation of weakening a positive disagreement premium. The five-point response is not strictly monotonic. '
    text+='''The signed estimates and intervals describe the direction and magnitude within this simulation; they do not establish corresponding effects in observed BTC option markets.

### Sensitivity and robustness

| L | High-minus-low ATM IV effect (pp) | Pointwise 95% CI | Adjusted p | Holm family |
|---|---:|---|---:|---|
'''
    for r in sensitivity:
        text+=f"| {r['liquidity']} | {number(r['effect'])} | [{number(r['ci95_low'])}, {number(r['ci95_high'])}] | {number(r['p_holm'])} | {r['holm_family'].replace('_',' ')} |\n"
    text+='''
The L = 1 comparison belongs to the primary three-test family. The other four depths have their own secondary Holm family. The intermediate D = 0.25 cells enter the regression and outcome plots. The interaction slope must be read with the signed high-minus-low effect at all five depths: a negative slope alone does not establish that a positive effect is being weakened if that effect is negative throughout.

![Sensitivity of the disagreement effect to quote depth](../output/option_experiments/liquidity_sensitivity.png)

**Figure 5. Quote-depth sensitivity.** Points show mean ATM IV at D = 0.50 minus mean ATM IV at D = 0.00, in annualized percentage points, at each of five depth levels. Vertical lines are pointwise 95% Welch confidence intervals across independent run-level observations. The horizontal line marks zero. The primary and secondary p-value corrections are stated separately in the sensitivity table. Source: `liquidity_sensitivity.csv`; seeds 1001–1450 with 1500 steps and 300 discarded per replication.

'''
    for r in tests:
        if r['hypothesis'] in ('H1','H2'):
            text+=f"The studentized permutation robustness p-value for {r['hypothesis']} is {number(r['permutation_p_raw'])}. "
        else:
            text+=f"The run-resampling 95% bootstrap interval for the H3 contrast is [{number(r['bootstrap_ci95_low'])}, {number(r['bootstrap_ci95_high'])}]. "
    text+='''These robustness calculations use 9999 resamples and the fixed protocol seeds; their intervals and p-values are supplementary to the primary family.

The economic mechanism remains heterogeneous investor values, executed positions, constrained BTC hedging, and subsequent historical-volatility feedback. D is absent from the dealer's quote formula. The midpoint is centered on the historical-volatility Black–Scholes value; disagreement affects later IV through BTC hedge flow and subsequent realized-volatility feedback, rather than a within-step option auction. L changes quoted size before funding constraints. Model-generated effects are conditional on this mechanism, a single option dealer, long-only BTC, and the absence of collateral/liquidation. The strong alternating-return pattern identified in combined-model validation remains an empirical limitation even when hypothesis estimates are precise.

Reproduction: `python3 -m finmath.analyze_option_experiments output/option_experiments/option_run_metrics.csv`, then `python3 scripts/build_option_results_section.py` to generate the report section and the shared-legend figure. Run configuration, source version, calibration assessment, and the frozen protocol are stored in `experiment_manifest.json`; raw compressed journals are retained locally and excluded from Git. Tables and plots are generated from the saved final metrics, without replacing missing IV with zero or using integration-check seeds as hypothesis replications.

'''
    (ROOT/'docs/OPTION_EXPERIMENT_RESULTS.md').write_text(('# BTC Option Experiment Results\n\n'+text).rstrip()+'\n')
    report=ROOT/'docs/COMBINED_REPORT.md'
    body=report.read_text()
    start=body.find('## Option Experiment Results\n')
    if start>=0:
        end=body.index('## Discussion and Limitations',start)
        body=body[:start]+body[end:]
    index=body.index('## Discussion and Limitations')
    body=body[:index]+text+body[index:]
    report.write_text(body)
    files=[OUTPUT/name for name in ('option_run_metrics.csv','experiment_manifest.json','cell_summary.csv','hypothesis_tests.csv','liquidity_sensitivity.csv','option_outcomes.png','liquidity_sensitivity.png')]
    files += [ROOT/'finmath/analyze_option_experiments.py',ROOT/'finmath/option_experiment_statistics.py',Path(__file__)]
    (OUTPUT/'analysis_manifest.json').write_text(json.dumps(dict(completed=len(completed),failed=failed,
        environment=dict(python=platform.python_version(), numpy=numpy.__version__,
                         scipy=scipy.__version__, matplotlib=matplotlib.__version__),
        sources_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}),indent=2)+'\n')
    print('Saved report section and analysis provenance.')


if __name__=='__main__':main()
