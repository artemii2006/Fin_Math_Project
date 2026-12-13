"""Analyze completed BTC option experiments from the planned run metrics CSV."""

import argparse
import csv
from math import isfinite
from pathlib import Path
from statistics import mean

from finmath.option_experiment_statistics import (
    HIGH_D, LOW_D, apply_holm, bootstrap_depth_interval, depth_contrast, permutation_p_value, welch_greater,
)
from finmath.prepare_option_experiments import (
    ANALYSIS_STEPS, DISAGREEMENT_LEVELS, LIQUIDITY_LEVELS, MIN_IV_STEPS, build_run_plan,
)
from finmath.run_spot_simulations import save_metrics


REFERENCE_LIQUIDITY = 1.0
MIN_IV_RUNS = 24


def read_results(path):
    plan = {row["seed"]: row for row in build_run_plan()}
    results = {}
    versions = set()
    with path.open(newline="", encoding="utf-8-sig") as file:
        for source in csv.DictReader(file):
            seed = int(source["seed"])
            if seed not in plan or seed in results:
                raise ValueError(f"Unexpected or duplicate seed {seed}.")
            planned = plan[seed]
            if any(float(source[key]) != planned[key] for key in planned if key != "seed"):
                raise ValueError(f"The parameters for seed {seed} differ from the experiment plan.")
            status = source["status"]
            if status == "failed" and source["error"].strip():
                results[seed] = {**planned, "status": status}
                continue
            if status != "completed" or not source["model_version"].strip():
                raise ValueError(f"For seed {seed}, record a completed run with its model version or give the reason for failure.")

            iv_steps = int(source["atm_iv_valid_steps"])
            iv = float(source["mean_atm_iv"]) if source["mean_atm_iv"].strip() else None
            volume = float(source["mean_option_volume_btc"])
            depth = float(source["mean_option_quote_depth_btc"])
            if not 0 <= iv_steps <= ANALYSIS_STEPS or (iv_steps == 0) != (iv is None):
                raise ValueError(f"The ATM IV observation count is inconsistent with the mean for seed {seed}.")
            if iv is not None and (not isfinite(iv) or iv <= 0):
                raise ValueError(f"Invalid ATM IV for seed {seed}.")
            if any(not isfinite(value) or value < 0 for value in (volume, depth)):
                raise ValueError(f"Invalid option volume or quote depth for seed {seed}.")
            versions.add(source["model_version"].strip())
            results[seed] = {**planned, "status": status, "iv_steps": iv_steps, "iv": iv, "volume": volume, "depth": depth}

    if results.keys() != plan.keys():
        raise ValueError(f"The results table is missing {len(plan.keys() - results.keys())} planned seeds.")
    if len(versions) != 1:
        raise ValueError("Analysis requires one model version and at least one completed run.")
    return [results[seed] for seed in plan]


def mean_if_available(values):
    return mean(values) if values else None


def summarize_groups(results):
    iv_groups, all_iv_groups, volume_groups = {}, {}, {}
    summary = []
    for liquidity in LIQUIDITY_LEVELS:
        for disagreement in DISAGREEMENT_LEVELS:
            cell = (disagreement, liquidity)
            completed = [row for row in results if (row["disagreement"], row["liquidity"]) == cell and row["status"] == "completed"]
            iv_groups[cell] = [100 * row["iv"] for row in completed if row["iv_steps"] >= MIN_IV_STEPS]
            all_iv_groups[cell] = [100 * row["iv"] for row in completed if row["iv_steps"] > 0]
            volume_groups[cell] = [row["volume"] for row in completed]
            summary.append({
                "disagreement": disagreement,
                "liquidity": liquidity,
                "completed_runs": len(completed),
                "iv_runs": len(iv_groups[cell]),
                "iv_runs_with_any_quote": len(all_iv_groups[cell]),
                "mean_iv_coverage": mean_if_available([row["iv_steps"] / ANALYSIS_STEPS for row in completed]),
                "mean_atm_iv_pct": mean_if_available(iv_groups[cell]),
                "zero_volume_runs": volume_groups[cell].count(0),
                "mean_option_volume_btc": mean_if_available(volume_groups[cell]),
                "mean_option_quote_depth_btc": mean_if_available([row["depth"] for row in completed]),
            })
    return summary, iv_groups, all_iv_groups, volume_groups


def compare_at_depth(groups, liquidity, min_runs=None):
    high = groups[HIGH_D, liquidity]
    low = groups[LOW_D, liquidity]
    eligible = min_runs is not None and min(len(high), len(low)) >= min_runs
    result = welch_greater(high, low, eligible)
    return {"n_high": len(high), "n_low": len(low), **result}


def analyze(results):
    summary, iv, available_iv, volume = summarize_groups(results)
    sensitivity = []
    for liquidity in LIQUIDITY_LEVELS:
        result = compare_at_depth(iv, liquidity, MIN_IV_RUNS)
        available_effect = compare_at_depth(available_iv, liquidity)["effect"]
        sensitivity.append({"liquidity": liquidity, **result, "effect_with_any_iv": available_effect})

    reference = next(row for row in sensitivity if row["liquidity"] == REFERENCE_LIQUIDITY)
    volume_result = compare_at_depth(volume, REFERENCE_LIQUIDITY, 2)
    ready_for_interaction = all(len(values) >= MIN_IV_RUNS for values in iv.values())
    interaction, weights = depth_contrast(iv, ready_for_interaction)
    available_interaction, _ = depth_contrast(available_iv, eligible=False)
    interaction.update(n_high=sum(len(iv[HIGH_D, l]) for l in LIQUIDITY_LEVELS),
                       n_low=sum(len(iv[LOW_D, l]) for l in LIQUIDITY_LEVELS))

    primary = []
    tests = (
        ("H1", "ATM IV percentage points", reference, iv, reference["effect_with_any_iv"]),
        ("H2", "BTC per step", volume_result, volume, None),
        ("H3", "ATM IV percentage points per 0.25 increase in L", interaction, None, available_interaction["effect"]),
    )
    for hypothesis, units, result, permutation_groups, available_effect in tests:
        p_permutation, bootstrap_low, bootstrap_high = None, None, None
        if result["p_raw"] is not None:
            if permutation_groups is None:
                bootstrap_low, bootstrap_high = bootstrap_depth_interval(iv, weights)
            else:
                p_permutation = permutation_p_value(permutation_groups[HIGH_D, REFERENCE_LIQUIDITY],
                                                     permutation_groups[LOW_D, REFERENCE_LIQUIDITY])
        fields = ("n_high", "n_low", "effect", "ci95_low", "ci95_high", "statistic", "p_raw")
        primary.append({
            "hypothesis": hypothesis,
            "units": units,
            "status": "tested" if result["p_raw"] is not None else "descriptive",
            **{key: result[key] for key in fields},
            "effect_with_any_iv": available_effect,
            "permutation_p_raw": p_permutation,
            "bootstrap_ci95_low": bootstrap_low,
            "bootstrap_ci95_high": bootstrap_high,
        })

    apply_holm(primary)
    apply_holm([row for row in sensitivity if row is not reference])
    for row in sensitivity:
        row["holm_family"] = "primary" if row is reference else "additional_depth_levels"
        row["status"] = "tested" if row["p_raw"] is not None else "descriptive"
    reference.update(p_holm=primary[0]["p_holm"], reject_h0=primary[0]["reject_h0"])
    return summary, primary, sensitivity


def save_figures(summary, sensitivity, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for liquidity in LIQUIDITY_LEVELS:
        cells = [row for row in summary if row["liquidity"] == liquidity]
        axes[0].plot(DISAGREEMENT_LEVELS, [row["mean_atm_iv_pct"] for row in cells], "o-", label=f"L = {liquidity:g}")
        axes[1].plot(DISAGREEMENT_LEVELS, [row["mean_option_volume_btc"] for row in cells], "o-")
    axes[0].set_ylabel("Annualized ATM IV (%)")
    axes[1].set_ylabel("Option volume (BTC per step)")
    for axis in axes:
        axis.set(xlabel="Forecast disagreement D", xticks=DISAGREEMENT_LEVELS)
        axis.grid(axis="y", alpha=0.25)
    axes[0].legend(title="Quote depth")
    figure.savefig(output / "option_outcomes.png", dpi=160)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7, 4), layout="constrained")
    for row in sensitivity:
        if row["effect"] is not None:
            axis.scatter(row["liquidity"], row["effect"], color="#22577a")
        if row["ci95_low"] is not None:
            axis.vlines(row["liquidity"], row["ci95_low"], row["ci95_high"], color="#22577a")
    axis.axhline(0, color="#555555", linewidth=0.7)
    axis.set(xlabel="Option quote depth L", ylabel="High D minus low D (ATM IV percentage points)", xticks=LIQUIDITY_LEVELS)
    figure.savefig(output / "liquidity_sensitivity.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--output", type=Path, default=Path("output/option_experiments"))
    args = parser.parse_args()
    try:
        results = read_results(args.results)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))

    summary, primary, sensitivity = analyze(results)
    save_metrics(summary, args.output / "cell_summary.csv")
    save_metrics(primary, args.output / "hypothesis_tests.csv")
    save_metrics(sensitivity, args.output / "liquidity_sensitivity.csv")
    save_figures(summary, sensitivity, args.output)
    print(f"Saved tables and charts to {args.output}.")


if __name__ == "__main__":
    main()
