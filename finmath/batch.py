"""Export one metrics row per independent spot-market run.

Uncalibrated workflow demonstration, not final hypothesis tests.
"""

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
from statistics import mean

from finmath.btc_comparison import stylized_facts
from finmath.diagnostics import comparison_configs
from finmath.simulation import run


def batch_rows(config, seeds, plugin_records=None):
    rows = []
    for seed in seeds:
        result = run(config, seed)
        records = result.analysis_records
        reports = [report for r in records for report in r.hedge_reports]
        executions = [e for report in reports for e in report.executions]
        residuals = [abs(r.residual_delta_at_decision) for r in reports
                     if r.residual_delta_at_decision is not None]
        atm = [o["iv"] for r in records for o in r.atm_ivs if o.get("iv") is not None]
        if plugin_records is not None:
            plugin_records.append(dict(seed=seed, hedgers=[asdict(h) for h in result.hedge_plugins]))
        rows.append(dict(seed=seed, n_analysis_steps=len(records),
                         volume_btc=sum(r.volume_btc for r in records),
                         no_trade_fraction=sum(not r.trades for r in records) / len(records),
                         hedge_requested_btc=sum(e.order.quantity for e in executions),
                         hedge_filled_btc=sum(e.filled_quantity for e in executions),
                         hedge_unfilled_btc=sum(e.unfilled_quantity for e in executions),
                         mean_abs_residual_delta_at_decision=mean(residuals) if residuals else None,
                         option_trade_count=sum(len(r.option_trades) for r in records),
                         option_settlement_count=sum(len(r.option_settlements) for r in records),
                         atm_iv_observations=len(atm),
                         mean_observed_atm_iv=mean(atm) if atm else None,
                         **stylized_facts(result.analysis_log_returns, config.step_years)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--first-seed", type=int, default=7)
    parser.add_argument("--output", type=Path, default=Path("output/batch"))
    args = parser.parse_args()
    if args.replications < 1 or args.steps - args.burn_in < 2:
        parser.error("Need positive replication count and at least two retained steps")
    config = comparison_configs(args.steps, args.burn_in)["mixed"]
    seeds = list(range(args.first_seed, args.first_seed + args.replications))
    plugin_records = []
    rows = batch_rows(config, seeds, plugin_records)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "replications.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    root = Path(__file__).resolve().parents[1]
    manifest = dict(purpose="Uncalibrated spot-only integration example, no hypothesis tests",
                    config=asdict(config), seeds=seeds, python=platform.python_version(),
                    hedge_plugins_by_run=plugin_records,
                    source_sha256={name: hashlib.sha256((root / "finmath" / name).read_bytes()).hexdigest()
                                   for name in ("agents.py", "market.py", "simulation.py", "hedging.py", "diagnostics.py", "btc_comparison.py")})
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved {len(rows)} replication rows to {args.output.resolve()}")
    print("Diagnostics only. Final research needs calibration and a predeclared test protocol.")


if __name__ == "__main__":
    main()
