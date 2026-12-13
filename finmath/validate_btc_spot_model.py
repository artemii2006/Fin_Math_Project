"""Compare spot simulation results with the observed BTCUSDT returns for 2025."""

from datetime import date, timedelta
from pathlib import Path
from statistics import median

from finmath.btc_comparison import log_returns, percentile, stylized_facts
from finmath.btc_data import load_daily
from finmath.calibrate_btc_volatility import set_dealer_half_spread
from finmath.diagnostics import comparison_configs
from finmath.run_spot_simulations import collect_run_metrics, save_metrics


VALIDATION_START = "2025-01-01"
VALIDATION_END = "2025-12-31"
VALIDATION_SEEDS = range(201, 231)
HALF_SPREAD = 0.90
METRICS = (
    "acf_abs_return_lag1",
    "acf_abs_return_lag5",
    "acf_abs_return_lag20",
    "acf_return_lag1",
    "pearson_kurtosis",
    "annualized_volatility",
)


def historical_returns():
    candles, _ = load_daily(Path("data/btcusdt_daily"))
    previous_day = date.fromisoformat(VALIDATION_START) - timedelta(days=1)
    first_price_date = previous_day.isoformat()
    prices = [candle["close"] for candle in candles if first_price_date <= candle["date_utc"] <= VALIDATION_END]
    return log_returns(prices)


def compare_metrics(historical_metrics, runs):
    comparison = []
    for metric in METRICS:
        values = [run[metric] for run in runs if run[metric] is not None]
        comparison.append({
            "metric": metric,
            "historical_value": historical_metrics[metric],
            "model_median": median(values) if values else None,
            "model_p05": percentile(values, 0.05),
            "model_p95": percentile(values, 0.95),
            "valid_runs": len(values),
            "total_runs": len(runs),
        })
    return comparison


def main() -> None:
    returns = historical_returns()
    burn_in = 300
    base_config = comparison_configs(steps=burn_in + len(returns), burn_in=burn_in)["mixed"]
    config = set_dealer_half_spread(base_config, HALF_SPREAD)
    metrics = collect_run_metrics(config, VALIDATION_SEEDS)
    comparison = compare_metrics(stylized_facts(returns), metrics)
    settings = {"half_spread_usd_per_btc": HALF_SPREAD, "steps": config.steps, "burn_in": burn_in}
    runs = [{**settings, **row} for row in metrics]

    output = Path("output/btc_validation")
    save_metrics(comparison, output / "data_vs_model.csv")
    save_metrics(runs, output / "simulation_metrics.csv")
    print(f"Checked {len(runs)} runs with {len(returns)} steps each after burn-in.")
    print(f"Saved tables to {output}.")


if __name__ == "__main__":
    main()
