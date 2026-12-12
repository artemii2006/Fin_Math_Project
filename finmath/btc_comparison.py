"""Compare real daily BTCUSDT returns to independent mixed-market runs.

Metric definitions follow FinMath Seminars 11–12: Pearson kurtosis (normal=3),
lagged Pearson correlations, annualized standard deviation of log returns.
No fitting or hypothesis testing is performed. Seed variation bands are
empirical 5th–95th percentiles across runs, NOT confidence intervals.
Implementation generated with OpenAI Codex, 2026-12-12.
"""

import argparse
from dataclasses import asdict
import csv
import hashlib
import json
from math import isfinite, log, sqrt
from pathlib import Path
import platform
from statistics import mean, median, stdev

from finmath.btc_data import load_daily
from finmath.diagnostics import comparison_configs
from finmath.simulation import run


def log_returns(prices):
    values = tuple(prices)
    if len(values) < 2 or not all(isfinite(x) and x > 0 for x in values):
        raise ValueError("Need at least two finite positive prices")
    return tuple(log(b) - log(a) for a, b in zip(values, values[1:]))


def lag_correlation(values, lag):
    """Pearson corr(x[lag:], x[:-lag]); separate centering in each slice."""
    if isinstance(lag, bool) or not isinstance(lag, int) or lag < 1:
        raise ValueError("lag must be a positive integer")
    if len(values) - lag < 2:
        return None
    left, right = values[lag:], values[:-lag]
    ml, mr = mean(left), mean(right)
    sl = sum((x - ml) ** 2 for x in left)
    sr = sum((x - mr) ** 2 for x in right)
    if sl == 0 or sr == 0:
        return None
    return sum((a - ml) * (b - mr) for a, b in zip(left, right)) / sqrt(sl * sr)


def stylized_facts(returns, step_years=1 / 365):
    values = tuple(returns)
    if len(values) < 2 or not all(isfinite(x) for x in values):
        raise ValueError("Need at least two finite returns")
    if not isfinite(step_years) or step_years <= 0:
        raise ValueError("step_years must be finite and positive")
    mu = mean(values)
    m2 = mean((x - mu) ** 2 for x in values)
    absolute = tuple(abs(x) for x in values)
    return dict(
        mean_daily_return=mu,
        annualized_volatility=stdev(values) / sqrt(step_years),
        skewness=mean((x - mu) ** 3 for x in values) / m2 ** 1.5 if m2 else None,
        pearson_kurtosis=mean((x - mu) ** 4 for x in values) / m2 ** 2 if m2 else None,
        acf_return_lag1=lag_correlation(values, 1),
        acf_abs_return_lag1=lag_correlation(absolute, 1),
        acf_abs_return_lag5=lag_correlation(absolute, 5),
        acf_abs_return_lag20=lag_correlation(absolute, 20),
        zero_return_fraction=sum(x == 0 for x in values) / len(values),
    )


def percentile(values, probability):
    if not 0 <= probability <= 1:
        raise ValueError("probability must be in [0, 1]")
    values = sorted(x for x in values if x is not None)
    if not values:
        return None
    position = probability * (len(values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot(plt, dates, real_prices, model_prices, real_returns, model_returns,
          acf_rows, reference_seed, output):
    colors = ("#124559", "#d17a22")
    fig, axes = plt.subplots(3, 2, figsize=(13, 12), constrained_layout=True)
    x = range(len(real_returns))
    for prices, label, color in ((real_prices, "BTCUSDT (real)", colors[0]),
                                  (model_prices, f"Mixed model (seed {reference_seed})", colors[1])):
        axes[0, 0].plot([100 * p / prices[0] for p in prices], label=label, color=color, lw=1)
    axes[0, 0].set_title("Price indices: each starts at 100")
    axes[0, 0].set_ylabel("Index (not a price forecast)")
    axes[0, 0].legend()
    for returns, label, color in ((real_returns, "BTCUSDT", colors[0]), (model_returns, "Model", colors[1])):
        axes[0, 1].plot(x, [100 * r for r in returns], label=label, color=color, lw=0.6, alpha=0.8)
        sd, mu = stdev(returns), mean(returns)
        if sd:
            axes[1, 0].hist([(r - mu) / sd for r in returns], bins=[-8 + i * 0.2 for i in range(81)],
                            density=True, histtype="step", color=color, lw=1.5, label=label)
        rolling = [100 * stdev(returns[i - 29:i + 1]) * sqrt(365)
                   for i in range(29, len(returns))]
        axes[2, 1].plot(range(29, len(returns)), rolling, color=color, lw=1, label=label)
    axes[0, 1].set_title("Daily log returns: same vertical scale")
    axes[0, 1].set_ylabel("Daily return, %")
    axes[0, 1].legend()
    axes[1, 0].set_title("Standardized returns: shape only, no volatility fit")
    axes[1, 0].set_xlabel("(return - mean) / own sample SD")
    axes[1, 0].set_ylabel("Density (log scale)")
    axes[1, 0].set_yscale("log")
    axes[1, 0].legend()
    for ax, kind, title in ((axes[1, 1], "return", "Return autocorrelation"),
                            (axes[2, 0], "absolute", "Absolute-return autocorrelation")):
        rows = [r for r in acf_rows if r["kind"] == kind]
        lags = [r["lag"] for r in rows]
        ax.plot(lags, [r["real"] for r in rows], color=colors[0], label="BTCUSDT")
        ax.plot(lags, [r["model_median"] for r in rows], color=colors[1], label="Model median")
        ax.fill_between(lags, [r["model_p05"] for r in rows], [r["model_p95"] for r in rows],
                        color=colors[1], alpha=0.25, label="Model run percentiles 5-95")
        ax.axhline(0, color="#444444", lw=0.6)
        ax.set_title(title)
        ax.set_xlabel("Lag, daily intervals")
        ax.set_ylabel("Correlation")
        ax.legend(fontsize=8)
    axes[2, 1].set_title("30-day rolling annualized volatility")
    axes[2, 1].set_ylabel("Annualized volatility, %")
    axes[2, 1].legend()
    for ax in (axes[0, 0], axes[0, 1], axes[2, 1]):
        ax.set_xlabel("Observation index (model time aligned by length only)")
    for ax in axes.flat:
        ax.grid(alpha=0.15)
    fig.suptitle(f"Real BTCUSDT {dates[0]} to {dates[-1]} vs uncalibrated mixed model\n"
                 "Equal sample lengths; model burn-in excluded; percentile bands are not confidence intervals",
                 fontsize=13)
    fig.savefig(output / "btc_comparison.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/btcusdt_daily"))
    parser.add_argument("--output", type=Path, default=Path("output/btc_comparison"))
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--first-seed", type=int, default=7)
    parser.add_argument("--burn-in", type=int, default=300)
    args = parser.parse_args()
    if args.replications < 1:
        parser.error("replications must be positive")
    rows, data_manifest = load_daily(args.data)
    real_prices = tuple(row["close"] for row in rows)
    real_returns = log_returns(real_prices)
    n = len(real_returns)
    config = comparison_configs(steps=n + args.burn_in, burn_in=args.burn_in)["mixed"]
    real_metrics = stylized_facts(real_returns, config.step_years)
    args.output.mkdir(parents=True, exist_ok=True)
    metrics, model_acfs, reference = [], [], None
    for i, seed in enumerate(range(args.first_seed, args.first_seed + args.replications)):
        result = run(config, seed)
        returns = result.analysis_log_returns
        assert len(returns) == n
        metrics.append(dict(seed=seed, n_returns=n, **stylized_facts(returns, config.step_years)))
        model_acfs.append({kind: [lag_correlation(values, lag) for lag in range(1, 41)]
                           for kind, values in (("return", returns), ("absolute", tuple(abs(r) for r in returns)))})
        if reference is None:
            reference = dict(prices=result.analysis_prices, returns=returns, seed=seed)
        # A long run holds many portfolio snapshots; release before the next.
        del result
        if (i + 1) % 5 == 0 or i + 1 == args.replications:
            print(f"Completed {i + 1}/{args.replications} independent runs", flush=True)
    comparison = []
    for metric, real_value in real_metrics.items():
        values = [row[metric] for row in metrics if row[metric] is not None]
        comparison.append(dict(metric=metric, real=real_value, model_reference=metrics[0][metric],
                               model_median=median(values) if values else None,
                               model_p05=percentile(values, 0.05), model_p95=percentile(values, 0.95),
                               valid_replications=len(values)))
    acf_rows = []
    for kind, values in (("return", real_returns), ("absolute", tuple(abs(r) for r in real_returns))):
        for lag in range(1, 41):
            model_values = [run_acf[kind][lag - 1] for run_acf in model_acfs]
            valid = [v for v in model_values if v is not None]
            acf_rows.append(dict(kind=kind, lag=lag, real=lag_correlation(values, lag),
                                 model_median=median(valid) if valid else None,
                                 model_p05=percentile(valid, 0.05), model_p95=percentile(valid, 0.95)))
    _csv(args.output / "metrics.csv", comparison)
    _csv(args.output / "replications.csv", metrics)
    _csv(args.output / "autocorrelations.csv", acf_rows)
    _csv(args.output / "aligned_series.csv", [dict(
        date_utc=row["date_utc"], real_close_usdt=real_prices[i], model_price=reference["prices"][i],
        real_log_return=real_returns[i - 1] if i else None,
        model_log_return=reference["returns"][i - 1] if i else None)
        for i, row in enumerate(rows)])
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _plot(plt, [r["date_utc"] for r in rows], real_prices, reference["prices"], real_returns,
          reference["returns"], acf_rows, reference["seed"], args.output)
    manifest = dict(
        purpose="Diagnostic comparison; no calibration or hypothesis testing",
        real_data=data_manifest, n_prices=len(rows), n_returns=n,
        return_dates=[rows[1]["date_utc"], rows[-1]["date_utc"]],
        model_steps=config.steps, model_burn_in=config.burn_in, step_years=config.step_years,
        seeds=[m["seed"] for m in metrics], reference_seed=reference["seed"],
        band_definition="Empirical percentiles across independent model runs; not confidence intervals",
        kurtosis_definition="Unadjusted central fourth moment / squared central second moment; normal = 3",
        acf_definition="Pearson correlation of lagged slices with separate sample means",
        caveats=["BTCUSDT is USDT, not USD", "Model step assumed to be one calendar day, not calibrated",
                 "No parameters fitted here", "Real full period inspected; not a held-out validation set",
                 "Historical BTC market includes mechanisms absent from this model"],
        python=platform.python_version(),
        source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (Path(__file__).with_name(name) for name in
                                 ("agents.py", "market.py", "simulation.py", "diagnostics.py", "btc_data.py", "btc_comparison.py"))},
        model_config=asdict(config),
    )
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(comparison, indent=2))
    print("Saved comparison to", args.output.resolve())


if __name__ == "__main__":
    main()
