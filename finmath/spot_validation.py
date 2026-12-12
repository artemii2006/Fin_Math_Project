"""Validate opt-in spot dynamics against legacy mechanics and BTC diagnostics.

Profiles are development stages, NOT one-factor causal experiments. Candidate
choices were explored on seed 7; default validation uses fresh seeds 101–130.
Public news is exogenous information, not endogenous volatility clustering.
Implementation generated with OpenAI Codex, 2026-12-12.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
import csv
import hashlib
import json
from math import log, sqrt
from pathlib import Path
import platform
from statistics import mean, median, stdev

from finmath.btc_comparison import lag_correlation, log_returns, percentile, stylized_facts
from finmath.btc_data import load_daily
from finmath.diagnostics import comparison_configs
from finmath.presets import liquidity_config
from finmath.simulation import run


LABELS = {"legacy": "Original model", "flow_only": "Flow reference",
          "liquidity": "Flow + liquidity", "news": "+ Public news", "smooth_news": "+ Smooth trends"}


def validation_configs(steps=1760, burn_in=300):
    original = comparison_configs(steps, burn_in)["mixed"]
    return dict(legacy=original,
                flow_only=replace(original, dealer_anchor="order_flow", flow_impact=0.5,
                                  price_mark="flow_reference"),
                liquidity=liquidity_config(steps, burn_in, smooth_trends=False),
                news=liquidity_config(steps, burn_in, public_news=True, smooth_trends=False),
                smooth_news=liquidity_config(steps, burn_in, public_news=True, smooth_trends=True))


def _evaluate(name, config, seed, keep_path):
    result = run(config, seed)
    records = result.analysis_records
    returns = result.analysis_log_returns
    start_last = (result.records[config.burn_in - 1].last_trade_price
                  if config.burn_in else config.initial_history[-1])
    prints = (start_last,) + tuple(r.last_trade_price for r in records)
    print_returns = log_returns(prints)
    start_cash = sum(a.cash for a in result.initial_accounts)
    start_btc = sum(a.btc for a in result.initial_accounts)
    row = dict(profile=name, seed=seed, **stylized_facts(returns, config.step_years),
               actual_trade_volatility=stdev(print_returns) / sqrt(config.step_years),
               actual_trade_acf1=lag_correlation(print_returns, 1),
               no_trade_fraction=sum(not r.trades for r in records) / len(records),
               volume_btc=sum(r.volume_btc for r in records),
               cash_error_max=max(abs(sum(a.cash for a in r.accounts) + r.fees_collected - start_cash)
                                  for r in result.records),
               btc_error_max=max(abs(sum(a.btc for a in r.accounts) - start_btc) for r in result.records))
    acf = [lag_correlation(returns, lag) for lag in range(1, 41)]
    path = None
    if keep_path:
        path = dict(prices=result.analysis_prices, prints=prints, returns=returns,
                    volume=tuple(r.volume_btc for r in records),
                    news=tuple(r.fundamental_multiplier for r in records))
    return row, acf, path


def _csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot(plt, paths, acfs, rows, summary, real, output):
    colors = dict(zip(LABELS, ("#777777", "#d17a22", "#7b2cbf", "#0081a7", "#124559")))
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
    for name in LABELS:
        med_acf = [median(v) if (v := [a[i] for a in acfs[name] if a[i] is not None]) else float("nan")
                   for i in range(40)]
        axes[0, 0].plot(range(1, 41), med_acf, label=LABELS[name], color=colors[name])
    axes[0, 0].axhline(0, color="#444444", lw=0.6)
    axes[0, 0].set_title("Return autocorrelation: median across runs")
    axes[0, 0].set_xlabel("Lag, steps")
    axes[0, 0].legend(fontsize=8)
    for i, name in enumerate(LABELS):
        values = [r for r in rows if r["profile"] == name]
        axes[0, 1].bar(i, 100 * mean(r["no_trade_fraction"] for r in values), color=colors[name])
        for offset, key, color, label in ((-0.18, "annualized_volatility", colors[name], "Spot mark"),
                                          (0.18, "actual_trade_volatility", "#b8c5cc", "Actual prints")):
            axes[1, 0].bar(i + offset, 100 * median(r[key] for r in values), width=0.32,
                           color=color, label=label if i == 0 else None)
    axes[0, 1].set_title("Mean fraction of steps without trades")
    axes[0, 1].set_ylabel("Percent, averaged over runs")
    axes[1, 0].set_title("Volatility of mark AND actual trade-price series")
    axes[1, 0].set_ylabel("Annualized volatility, %")
    if real is not None:
        axes[1, 0].axhline(real["annualized_volatility"] * 100, color="#9b2226", ls="--", label="Real BTCUSDT")
    axes[1, 0].legend(fontsize=8)
    for ax in (axes[0, 1], axes[1, 0]):
        ax.set_xticks(range(len(LABELS)), [LABELS[n] for n in LABELS], rotation=20, ha="right", fontsize=8)
    path = paths["smooth_news"]
    limit = min(250, len(path["prices"]))
    axes[1, 1].plot(path["prices"][:limit], label="Post-flow reference mark", color="#124559")
    axes[1, 1].plot(path["prints"][:limit], label="Last actual trade", color="#d17a22", alpha=0.8, lw=0.8)
    axes[1, 1].set_title("Candidate reference seed: mark vs execution price")
    axes[1, 1].set_xlabel("Retained step, first 250")
    axes[1, 1].set_ylabel("USD / BTC (model units)")
    axes[1, 1].legend(fontsize=8)
    for ax in axes.flat:
        ax.grid(alpha=0.2)
    fig.suptitle("Spot model development: fresh-seed diagnostics, no parameter calibration\n"
                 "Noise agents and public information are explicit inputs; profiles change multiple mechanisms",
                 fontsize=13)
    fig.savefig(output / "spot_validation.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/spot_validation"))
    parser.add_argument("--data", type=Path, default=Path("data/btcusdt_daily"))
    parser.add_argument("--steps", type=int, default=1760)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--first-seed", type=int, default=101)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.replications < 1 or args.workers < 1 or args.steps - args.burn_in < 2:
        parser.error("Need positive workers/replications and at least two retained steps")
    configs = validation_configs(args.steps, args.burn_in)
    seeds = list(range(args.first_seed, args.first_seed + args.replications))
    rows, paths = [], {}
    acfs = {name: [] for name in configs}
    total = len(configs) * len(seeds)
    def consume(row, acf, path):
        rows.append(row)
        acfs[row["profile"]].append(acf)
        if path is not None:
            paths[row["profile"]] = path
        if len(rows) % 10 == 0 or len(rows) == total:
            print(f"Completed {len(rows)}/{total} validation runs", flush=True)
    if args.workers == 1:
        for name, cfg in configs.items():
            for seed in seeds:
                consume(*_evaluate(name, cfg, seed, seed == args.first_seed))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            futures = [executor.submit(_evaluate, name, cfg, seed, seed == args.first_seed)
                       for name, cfg in configs.items() for seed in seeds]
            for future in as_completed(futures):
                consume(*future.result())
    rows.sort(key=lambda r: (list(configs).index(r["profile"]), r["seed"]))
    summary = []
    for name in configs:
        for key in rows[0]:
            if key in ("profile", "seed"):
                continue
            values = [r[key] for r in rows if r["profile"] == name and r[key] is not None]
            summary.append(dict(profile=name, metric=key, median=median(values) if values else None,
                                p05=percentile(values, 0.05), p95=percentile(values, 0.95),
                                mean=mean(values) if values else None, n=len(values)))
    args.output.mkdir(parents=True, exist_ok=True)
    _csv(args.output / "replications.csv", rows)
    _csv(args.output / "summary.csv", summary)
    _csv(args.output / "reference_paths.csv", [dict(
        profile=name, retained_step=i, marked_spot=price, last_trade_price=paths[name]["prints"][i],
        volume_btc=paths[name]["volume"][i - 1] if i else None,
        log_return=paths[name]["returns"][i - 1] if i else None,
        fundamental_multiplier=paths[name]["news"][i - 1] if i else None,
    ) for name in configs for i, price in enumerate(paths[name]["prices"])])
    (args.output / "autocorrelations.json").write_text(json.dumps(acfs))
    real, source = None, None
    if (args.data / "manifest.json").exists():
        data, source = load_daily(args.data)
        real = stylized_facts(log_returns(tuple(r["close"] for r in data)))
        (args.output / "real_metrics.json").write_text(json.dumps(real, indent=2))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _plot(plt, paths, acfs, rows, summary, real, args.output)
    (args.output / "manifest.json").write_text(json.dumps(dict(
        purpose="Development comparison; not calibrated or causal one-factor inference",
        seeds=seeds, pilot_seed=7, configs={n: asdict(c) for n, c in configs.items()},
        real_data=source, python=platform.python_version(),
        caveats=["Real BTC period was already inspected; only model seeds are fresh",
                 "News annual sigma .35 is illustrative, not calibrated; exogenous variance is explicit",
                 "Flow mark is not an execution price; both series are reported",
                 "Liquidity profile changes composition and relative quote/signal rules",
                 "Between-run percentiles are not effect confidence intervals; no formal hypothesis tests"],
        source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (Path(__file__).with_name(n) for n in
                                 ("agents.py", "market.py", "simulation.py", "presets.py", "spot_validation.py"))},
    ), indent=2))
    for name in configs:
        print(name, {r["metric"]: r["median"] for r in summary if r["profile"] == name and r["metric"] in
                     ("annualized_volatility", "pearson_kurtosis", "acf_return_lag1", "actual_trade_acf1", "no_trade_fraction")})
    print("Saved to", args.output.resolve())


if __name__ == "__main__":
    main()
