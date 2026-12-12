"""One-change-at-a-time exploratory controls for endogenous price cycles.

No selection of a winning model or formal hypothesis tests. Controls preserve
capital/counts; changed mechanisms and seed-level outputs are recorded.
Source concepts: FinMath Seminar 11, sections 2, 3 and 5.
Implementation generated with OpenAI Codex, 2026-12-12.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
import csv
import hashlib
import json
from math import log
from pathlib import Path
import platform
from statistics import mean, median

from finmath.agents import TrendFollower
from finmath.btc_comparison import lag_correlation, percentile, stylized_facts
from finmath.diagnostics import comparison_configs
from finmath.simulation import run


LABELS = {
    "baseline": "Original model",
    "fixed_mid": "Fixed dealer anchor",
    "quote_mid": "Previous quote midpoint",
    "moving_value": "Moving fundamental center",
    "diverse_sizes": "Different trend sizes",
    "diverse_horizons": "Different trend horizons",
}


def experiment_configs(steps=1760, burn_in=300):
    base = comparison_configs(steps, burn_in)["mixed"]
    configs = {"baseline": base,
               "fixed_mid": replace(base, dealer_anchor="fixed_initial"),
               "quote_mid": replace(base, dealer_anchor="previous_midquote"),
               "moving_value": replace(base, fundamental_anchor="moving_average", fundamental_window=20)}
    trend_count = sum(isinstance(p.strategy, TrendFollower) for p in base.participants)
    sized, horizon = [], []
    j = 0
    for participant in base.participants:
        strategy = participant.strategy
        if isinstance(strategy, TrendFollower):
            # Symmetric size grid keeps mean size .01 and sum size .45 BTC.
            sized.append(replace(participant, strategy=replace(
                strategy, trade_size_btc=0.002 + 0.016 * j / (trend_count - 1))))
            # Five agents per lookback 1..9, preserving mean lookback 5.
            horizon.append(replace(participant, strategy=replace(strategy, lookback=1 + j % 9)))
            j += 1
        else:
            sized.append(participant)
            horizon.append(participant)
    configs["diverse_sizes"] = replace(base, participants=tuple(sized))
    configs["diverse_horizons"] = replace(base, participants=tuple(horizon))
    return configs


def spectral_metrics(returns):
    """Hann-windowed demeaned return spectrum, not a significance test.

    Peak-band power is the fraction in the strongest Fourier bin +/- 2 bins.
    Its size depends on series length/window. Trends and inactivity can also
    concentrate power, so interpret alongside trading activity and ACF.
    """
    import numpy as np
    values = np.asarray(returns, dtype=float)
    if len(values) < 8:
        raise ValueError("Need at least eight returns for spectral diagnostics")
    power = np.abs(np.fft.rfft((values - values.mean()) * np.hanning(len(values)))) ** 2
    power[0] = 0
    total = float(power.sum())
    if total == 0:
        return dict(peak_period_steps=None, peak_band_share=None)
    peak = int(power.argmax())
    band = float(power[max(1, peak - 2):peak + 3].sum())
    return dict(peak_period_steps=len(values) / peak, peak_band_share=band / total)


def _one_run(name, config, seed):
    result = run(config, seed)
    returns = result.analysis_log_returns
    facts = stylized_facts(returns, config.step_years)
    acf = [lag_correlation(returns, lag) for lag in range(1, 41)]
    absolute_acf = [abs(v) for v in acf if v is not None]
    records = result.analysis_records
    no_trade = sum(not r.trades for r in records) / len(records)
    row = dict(scenario=name, seed=seed, **facts, **spectral_metrics(returns),
               mean_abs_acf_1_40=mean(absolute_acf) if absolute_acf else None,
               no_trade_fraction=no_trade, volume_btc=sum(r.volume_btc for r in records),
               anchor_fallbacks=sum(r.dealer_anchor_fallback for r in records))
    # Keep one representative path per condition; other full journals are freed.
    return row, acf, dict(
        prices=result.analysis_prices,
        returns=returns,
        dealer_mid=tuple(r.dealer_mid for r in records),
        fundamental_center=tuple(config.initial_history[-1] + r.fundamental_shift for r in records),
    )


def _csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows):
    keys = [k for k in rows[0] if k not in ("scenario", "seed")]
    return [dict(scenario=name, metric=key,
                 median=median(values) if values else None,
                 p05=percentile(values, 0.05), p95=percentile(values, 0.95),
                 valid_replications=len(values))
            for name in LABELS for key in keys
            for values in [[r[key] for r in rows if r["scenario"] == name and r[key] is not None]]]


def _plot(plt, paths, acfs, summary, output):
    colors = dict(zip(LABELS, ("#124559", "#d17a22", "#7b2cbf", "#2d6a4f", "#b23a48", "#0081a7")))
    fig, axes = plt.subplots(3, 2, figsize=(13, 12), constrained_layout=True)
    for ax, name in zip(axes.flat, LABELS):
        prices = paths[name]["prices"]
        start, end = 0, min(250, len(prices))
        ax.plot(range(start, end), prices[start:end], color=colors[name], label="Traded price")
        if name == "moving_value":
            ax.plot(paths[name]["fundamental_center"][:end], color="#555555", ls="--", label="Valuation center")
        ax.set_title(LABELS[name])
        ax.set_xlabel("Retained step, first 250 after burn-in")
        ax.set_ylabel("USD / BTC (own vertical scale)")
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        ax.grid(alpha=0.2)
        if name == "moving_value":
            ax.legend(fontsize=8)
    fig.suptitle("One mechanism changed per experiment; same reference seed\n"
                 "Own price scales: smoother or flatter is not proof of realism", fontsize=14)
    fig.savefig(output / "cycle_paths.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
    lags = range(1, 41)
    for name in LABELS:
        acf = [median(v) if (v := [a[i] for a in acfs[name] if a[i] is not None]) else float("nan")
               for i in range(40)]
        axes[0, 0].plot(lags, acf, label=LABELS[name], color=colors[name], lw=1.5)
    axes[0, 0].axhline(0, color="#444444", lw=0.6)
    axes[0, 0].set_title("Median return autocorrelation")
    axes[0, 0].set_xlabel("Lag, steps")
    axes[0, 0].legend(fontsize=8)
    for ax, metric, title, multiplier in (
        (axes[0, 1], "peak_band_share", "Return spectrum: strongest 5-bin band", 100),
        (axes[1, 0], "annualized_volatility", "Annualized volatility (not calibrated)", 100),
        (axes[1, 1], "no_trade_fraction", "Steps with no trades", 100),
    ):
        rows = [next(r for r in summary if r["scenario"] == name and r["metric"] == metric) for name in LABELS]
        values = [r["median"] * multiplier if r["median"] is not None else float("nan") for r in rows]
        ax.bar(range(len(LABELS)), values, color=list(colors.values()))
        for i, row in enumerate(rows):
            if row["p05"] is not None:
                ax.vlines(i, row["p05"] * multiplier, row["p95"] * multiplier, color="#333333", lw=1.5)
        ax.set_xticks(range(len(LABELS)), [LABELS[n] for n in LABELS], rotation=25, ha="right", fontsize=8)
        ax.set_title(title)
        ax.set_ylabel("Percent (lines = run percentiles 5-95)")
    fig.suptitle("Exploratory mechanism controls: independent runs within each condition\n"
                 "Common seed labels across conditions; not formal hypothesis tests", fontsize=14)
    fig.savefig(output / "cycle_metrics.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/cycle_experiments"))
    parser.add_argument("--steps", type=int, default=1760)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--first-seed", type=int, default=7)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.replications < 1 or args.workers < 1 or args.steps - args.burn_in < 8:
        parser.error("Need positive workers/replications and at least 8 retained steps")
    configs = experiment_configs(args.steps, args.burn_in)
    args.output.mkdir(parents=True, exist_ok=True)
    rows, paths = [], {}
    acfs = {name: [] for name in LABELS}
    done = 0
    total = len(configs) * args.replications
    def consume(row, acf, path):
        nonlocal done
        rows.append(row)
        acfs[row["scenario"]].append(acf)
        if row["seed"] == args.first_seed:
            paths[row["scenario"]] = path
        done += 1
        if done % 10 == 0 or done == total:
            print(f"Completed {done}/{total} diagnostic runs", flush=True)
    if args.workers == 1:
        for name, cfg in configs.items():
            for seed in range(args.first_seed, args.first_seed + args.replications):
                consume(*_one_run(name, cfg, seed))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            futures = [executor.submit(_one_run, name, cfg, seed)
                       for name, cfg in configs.items()
                       for seed in range(args.first_seed, args.first_seed + args.replications)]
            for future in as_completed(futures):
                consume(*future.result())
    rows.sort(key=lambda r: (list(LABELS).index(r["scenario"]), r["seed"]))
    summary = summarize(rows)
    _csv(args.output / "replications.csv", rows)
    _csv(args.output / "summary.csv", summary)
    _csv(args.output / "reference_paths.csv", [dict(
        scenario=name, retained_step=i, price=price,
        log_return=path["returns"][i - 1] if i else None,
        dealer_mid=path["dealer_mid"][i] if i < len(path["dealer_mid"]) else None,
        fundamental_center=path["fundamental_center"][i] if i < len(path["fundamental_center"]) else None,
    ) for name, path in paths.items() for i, price in enumerate(path["prices"])])
    (args.output / "autocorrelations.json").write_text(json.dumps(acfs), encoding="utf-8")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _plot(plt, paths, acfs, summary, args.output)
    manifest = dict(
        purpose="Exploratory one-factor mechanism controls, not calibration or formal inference",
        seeds=list(range(args.first_seed, args.first_seed + args.replications)),
        configs={name: asdict(cfg) for name, cfg in configs.items()},
        caveats=["Lower correlation can result from bid-ask bounce; check activity and volatility",
                 "Fixed anchor pins prices; moving value introduces lagged trend following",
                 "Equal seed labels do not imply identical order sequences once order counts diverge",
                 "Percentile bands are between-run variation, not confidence intervals",
                 "Peak spectrum band depends on sample length/window; inactivity can distort it"],
        python=platform.python_version(),
        source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (Path(__file__).with_name(name) for name in
                                 ("agents.py", "market.py", "simulation.py", "diagnostics.py", "btc_comparison.py", "cycle_experiments.py"))},
    )
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for name in LABELS:
        print(name, {r["metric"]: r["median"] for r in summary if r["scenario"] == name
                     and r["metric"] in ("acf_return_lag1", "peak_band_share", "peak_period_steps",
                                         "no_trade_fraction", "annualized_volatility", "pearson_kurtosis")})
    print("Saved to", args.output.resolve())


if __name__ == "__main__":
    main()
