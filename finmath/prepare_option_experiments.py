"""Write the seed grid and the empty results table for the option experiments."""

from pathlib import Path

from finmath.run_spot_simulations import save_metrics


DISAGREEMENT_LEVELS = (0.00, 0.25, 0.50)
LIQUIDITY_LEVELS = (0.50, 0.75, 1.00, 1.25, 1.50)
STEPS = 1500
BURN_IN = 300
ANALYSIS_STEPS = STEPS - BURN_IN
MIN_IV_STEPS = 960
REPLICATIONS = 30
OUTPUT = Path("output/option_experiment_plan")
RESULT_FIELDS = (
    "forecast_mean", "forecast_std", "forecast_min", "forecast_mean_max_abs_error",
    "model_version", "status", "error", "mean_atm_iv", "atm_iv_valid_steps",
    "mean_option_volume_btc", "mean_option_quote_depth_btc", "option_no_trade_steps",
    "atm_iv_missing_contract_steps", "atm_iv_invalid_quote_steps", "atm_iv_inversion_failure_steps",
)


def build_run_plan():
    rows = []
    for liquidity_index, liquidity in enumerate(LIQUIDITY_LEVELS):
        for disagreement_index, disagreement in enumerate(DISAGREEMENT_LEVELS):
            cell_index = len(DISAGREEMENT_LEVELS) * liquidity_index + disagreement_index
            for replication in range(1, REPLICATIONS + 1):
                rows.append({
                    "seed": 1000 + REPLICATIONS * cell_index + replication,
                    "disagreement": disagreement,
                    "liquidity": liquidity,
                    "replication": replication,
                    "steps": STEPS,
                    "burn_in": BURN_IN,
                })
    return rows


def main() -> None:
    plan = build_run_plan()
    empty_metrics = dict.fromkeys(RESULT_FIELDS, "")
    template = [{**row, **empty_metrics, "status": "pending"} for row in plan]
    save_metrics(plan, OUTPUT / "run_plan.csv")
    save_metrics(template, OUTPUT / "run_metrics_template.csv")
    print(f"Saved the plan for {len(plan)} runs and an empty metrics template to {OUTPUT}.")


if __name__ == "__main__":
    main()
