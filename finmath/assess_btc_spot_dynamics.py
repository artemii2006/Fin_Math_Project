"""Calibrate the updated BTC spot scenario and compare its returns with 2025."""

from dataclasses import replace
from datetime import date
from math import sqrt
from pathlib import Path
from statistics import median, stdev

from finmath.btc_comparison import log_returns, stylized_facts
from finmath.calibrate_btc_volatility import CALIBRATION_END, CALIBRATION_START, historical_volatility
from finmath.presets import liquidity_config
from finmath.run_spot_simulations import save_metrics
from finmath.simulation import run
from finmath.validate_btc_spot_model import METRICS, compare_metrics, historical_returns


BURN_IN = 300
DAYS_PER_YEAR = 365
NEWS_VOLATILITY_LEVELS = (0.00, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75)
FIT_SEEDS = range(601, 606)
CHECK_SEEDS = range(701, 731)
OUTPUT = Path("output/updated_spot_assessment")


def last_trade_returns(result):
    burn_in = result.config.burn_in
    previous_price = result.records[burn_in - 1].last_trade_price if burn_in else result.config.initial_history[-1]
    prices = [previous_price, *(record.last_trade_price for record in result.analysis_records)]
    return log_returns(prices)


def calibrate(config, target_volatility):
    candidates = []
    runs = []
    step_scale = sqrt(config.step_years)
    for level in NEWS_VOLATILITY_LEVELS:
        candidate = replace(config, news_volatility=level)
        volatilities = []
        for seed in FIT_SEEDS:
            result = run(candidate, seed)
            returns = last_trade_returns(result)
            volatility = stdev(returns) / step_scale
            volatilities.append(volatility)
            row = {"news_volatility": level, "seed": seed, "annualized_volatility": volatility}
            for year in range(len(returns) // DAYS_PER_YEAR):
                start = year * DAYS_PER_YEAR
                year_returns = returns[start:start + DAYS_PER_YEAR]
                row[f"year_{year + 1}_annualized_volatility"] = stdev(year_returns) / step_scale
            runs.append(row)
        fitted_volatility = median(volatilities)
        candidates.append({
            "news_volatility": level,
            "target_annualized_volatility": target_volatility,
            "median_annualized_volatility": fitted_volatility,
            "absolute_error_pp": 100 * abs(fitted_volatility - target_volatility),
        })
        print(f"News volatility {level:.0%} gives median last-trade volatility of {fitted_volatility:.2%}.", flush=True)
    return candidates, runs


def validate(config, observed_returns):
    runs = []
    statistics_by_price = {"last_trade": [], "flow_reference": []}
    for seed in CHECK_SEEDS:
        result = run(config, seed)
        records = result.analysis_records
        return_series = {"last_trade": last_trade_returns(result), "flow_reference": result.analysis_log_returns}
        row = {
            "seed": seed,
            "news_volatility": config.news_volatility,
            "steps": config.steps,
            "burn_in": config.burn_in,
            "n_analysis_steps": len(records),
            "no_trade_fraction": sum(not record.trades for record in records) / len(records),
        }
        for price_series, returns in return_series.items():
            statistics = stylized_facts(returns, config.step_years)
            statistics_by_price[price_series].append(statistics)
            row.update({f"{price_series}_{metric}": statistics[metric] for metric in METRICS})
        runs.append(row)

    observed = stylized_facts(observed_returns)
    comparison = []
    for price_series, statistics in statistics_by_price.items():
        comparison.extend({"price_series": price_series, **row} for row in compare_metrics(observed, statistics))
    return comparison, runs


def main() -> None:
    fit_days = (date.fromisoformat(CALIBRATION_END) - date.fromisoformat(CALIBRATION_START)).days
    fit_config = liquidity_config(steps=BURN_IN + fit_days, burn_in=BURN_IN, public_news=True, smooth_trends=True)
    target = historical_volatility()
    print(f"The annualized BTCUSDT volatility target for 2022–2024 is {target:.2%}.", flush=True)
    candidates, fit_runs = calibrate(fit_config, target)
    best = min(candidates, key=lambda row: row["absolute_error_pp"])

    observed_returns = historical_returns()
    check_config = replace(fit_config, steps=BURN_IN + len(observed_returns), news_volatility=best["news_volatility"])
    print(f"Validating against 2025 data with news_volatility set to {check_config.news_volatility:.0%}.", flush=True)
    comparison, check_runs = validate(check_config, observed_returns)
    save_metrics(candidates, OUTPUT / "news_volatility_grid.csv")
    save_metrics(fit_runs, OUTPUT / "calibration_runs.csv")
    save_metrics(comparison, OUTPUT / "data_vs_model.csv")
    save_metrics(check_runs, OUTPUT / "validation_runs.csv")
    print(f"Saved tables to {OUTPUT}.")


if __name__ == "__main__":
    main()
