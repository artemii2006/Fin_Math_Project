"""Run the option experiment grid and save metrics from actual market journals."""

import argparse
from dataclasses import asdict, replace
import gzip
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path

from finmath.assess_combined_btc_model import DEMO_MODULE, EXPERIMENT_MODULE, build_combined_config, source_version
from finmath.collect_option_run_metrics import collect_option_run_metrics
from finmath.prepare_option_experiments import DISAGREEMENT_LEVELS, MIN_IV_STEPS, RESULT_FIELDS, build_run_plan
from finmath.run_spot_simulations import save_metrics
from finmath.simulation import run


def build_journal(result, quote_snapshots):
    """Use actual pre-execution quotes and the engine's recorded option fills."""
    journal = []
    for record, snapshot in zip(result.records, quote_snapshots, strict=True):
        if snapshot["step"] != record.step:
            raise ValueError(f"Quote snapshot does not match simulation step {record.step}.")
        fills = [dict(trade, id=index, multiplier_btc=trade["multiplier"])
                 for index, trade in enumerate(record.option_trades)]
        journal.append(dict(snapshot, option_fills=fills, option_settlements=record.option_settlements,
                            btc_hedge_filled=sum(report.filled_btc for report in record.hedge_reports)))
    return journal


def run_plan(model, plan, news_volatility, version, output, assessment=None):
    configs = {}
    for row in plan:
        cell = row["disagreement"], row["liquidity"]
        if cell not in configs:
            config = build_combined_config(model, row["steps"], row["burn_in"], *cell)
            configs[cell] = replace(config, news_volatility=news_volatility)
    protocol = Path(__file__).resolve().parents[1] / "docs" / "EXPERIMENT_PROTOCOL.md"
    manifest = dict(model=model.__name__, model_version=version, run_plan=plan, assessment=assessment,
                    protocol_sha256=sha256(protocol.read_bytes()).hexdigest(),
                    configurations=[dict(disagreement=d, liquidity=l, config=asdict(config))
                                    for (d, l), config in configs.items()])
    manifest_path = output / "experiment_manifest.json"
    manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if manifest_path.exists() and manifest_path.read_text(encoding="utf-8") != manifest_text:
        raise ValueError("This output folder contains a different experiment. Use a separate output folder.")
    journals = output / "journals"
    journals.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(manifest_text, encoding="utf-8")
    (output / protocol.name).write_bytes(protocol.read_bytes())

    metrics_rows = []
    for index, row in enumerate(plan, start=1):
        seed = row["seed"]
        cell = row["disagreement"], row["liquidity"]
        journal_path = journals / f"{seed}.json.gz"
        metrics_row = dict(row, **dict.fromkeys(RESULT_FIELDS, ""))
        metrics_row["model_version"] = version
        if journal_path.exists():
            with gzip.open(journal_path, "rt", encoding="utf-8") as file:
                journal = json.load(file)
        else:
            try:
                result = run(configs[cell], seed)
            except ValueError as error:
                metrics_rows.append(dict(metrics_row, status="failed", error=str(error)))
                print(f"Seed {seed} failed: {error}", flush=True)
                continue
            journal = build_journal(result, model.option_quote_snapshots(result))
        metrics = collect_option_run_metrics(journal)
        if not journal_path.exists():
            temporary_path = journal_path.with_suffix(".tmp")
            with gzip.open(temporary_path, "wt", encoding="utf-8", compresslevel=1) as file:
                json.dump(journal, file, allow_nan=False)
            temporary_path.replace(journal_path)
        metrics_rows.append(dict(metrics_row, status="completed", **metrics))
        if index % 15 == 0 or index == len(plan):
            print(f"Processed {index} of {len(plan)} planned runs.", flush=True)
    temporary_table = output / "option_run_metrics.tmp"
    save_metrics(metrics_rows, temporary_table)
    temporary_table.replace(output / "option_run_metrics.csv")
    return metrics_rows


def report_integration_checks(rows):
    completed = [row for row in rows if row["status"] == "completed"]
    covered = sum(row["atm_iv_valid_steps"] >= MIN_IV_STEPS for row in completed)
    print(f"ATM IV met the coverage threshold in {covered} of {len(rows)} combinations.")
    for disagreement in DISAGREEMENT_LEVELS:
        group = [row for row in completed if row["disagreement"] == disagreement]
        depths = {row["liquidity"]: round(row["mean_option_quote_depth_btc"], 6) for row in group}
        print(f"D = {disagreement:g}: mean posted depth in BTC by L is {depths}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=EXPERIMENT_MODULE, help="Python module with the configuration and quote snapshots.")
    parser.add_argument("--assessment", type=Path, required=True, help="Combined-model assessment.json.")
    parser.add_argument("--check", action="store_true", help="Run one reserved seed in each of the 15 combinations.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    model = import_module(args.model)
    if not callable(getattr(model, "build_config", None)) or not callable(getattr(model, "option_quote_snapshots", None)):
        parser.error("The research model must provide build_config and option_quote_snapshots.")
    assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
    version = source_version(model)
    matches_model = assessment["model"] == model.__name__ and assessment["model_version"] == version
    quick_check = args.check and assessment.get("quick") and assessment["model"] != DEMO_MODULE
    if not matches_model or not (assessment["research"] or quick_check):
        parser.error("Use an assessment of this model and source version. Final runs require a full assessment.")
    plan = build_run_plan()
    if args.check:
        first_runs = [row for row in plan if row["replication"] == 1]
        plan = [dict(row, seed=501 + index) for index, row in enumerate(first_runs)]
    output = args.output or Path("output/option_experiment_checks" if args.check else "output/option_experiments")
    rows = run_plan(model, plan, assessment["news_volatility"], version, output, assessment=assessment)
    if args.check:
        report_integration_checks(rows)
    failed = sum(row["status"] == "failed" for row in rows)
    print(f"Saved {len(rows)} run rows, including {failed} failed runs, to {output}.")


if __name__ == "__main__":
    main()
