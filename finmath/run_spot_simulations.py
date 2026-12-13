"""Run a batch of spot simulations and save one metrics row per run."""

import argparse
import csv
from pathlib import Path

from finmath.btc_comparison import stylized_facts
from finmath.diagnostics import comparison_configs
from finmath.simulation import run


def collect_run_metrics(config, seeds):
    rows = []
    for seed in seeds:
        result = run(config, seed)
        records = result.analysis_records
        return_statistics = stylized_facts(result.analysis_log_returns, config.step_years)
        rows.append({
            "seed": seed,
            "n_analysis_steps": len(records),
            "volume_btc": sum(record.volume_btc for record in records),
            "no_trade_fraction": sum(not record.trades for record in records) / len(records),
            **return_statistics,
        })
    return rows


def save_metrics(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("fundamental", "trend", "mixed"), default="mixed")
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--first-seed", type=int, default=7)
    parser.add_argument("--output", type=Path, default=Path("output/spot_batch/metrics.csv"))
    args = parser.parse_args()
    if args.replications < 1 or args.steps - args.burn_in < 2:
        parser.error("Specify at least one run and leave at least two steps after burn-in.")

    config = comparison_configs(steps=args.steps, burn_in=args.burn_in)[args.scenario]
    seeds = range(args.first_seed, args.first_seed + args.replications)
    settings = {"scenario": args.scenario, "steps": config.steps, "burn_in": config.burn_in, "step_years": config.step_years}
    rows = [{**settings, **metrics} for metrics in collect_run_metrics(config, seeds)]
    save_metrics(rows, args.output)
    print(f"Saved {len(rows)} runs to {args.output}.")


if __name__ == "__main__":
    main()
