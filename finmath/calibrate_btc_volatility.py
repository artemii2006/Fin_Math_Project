"""Compare spot dealer spreads with the historical BTC volatility target."""

from dataclasses import replace
from pathlib import Path
from statistics import median

from finmath.agents import SpotDealer
from finmath.btc_comparison import log_returns, stylized_facts
from finmath.btc_data import load_daily
from finmath.diagnostics import comparison_configs
from finmath.run_spot_simulations import collect_run_metrics, save_metrics


CALIBRATION_START = "2022-01-01"
CALIBRATION_END = "2024-12-31"
CALIBRATION_SEEDS = (101, 102, 103, 104, 105)
HALF_SPREAD_VALUES = (0.05, 0.10, 0.20, 0.35, 0.50, 0.70, 0.90, 1.20)


def historical_volatility():
    candles, _ = load_daily(Path("data/btcusdt_daily"))
    prices = [candle["close"] for candle in candles if CALIBRATION_START <= candle["date_utc"] <= CALIBRATION_END]
    returns = log_returns(prices)
    return stylized_facts(returns)["annualized_volatility"]


def set_dealer_half_spread(config, half_spread):
    participants = []
    for participant in config.participants:
        if isinstance(participant.strategy, SpotDealer):
            dealer = replace(participant.strategy, half_spread=half_spread)
            participant = replace(participant, strategy=dealer)
        participants.append(participant)
    return replace(config, participants=tuple(participants))


def calibrate(config, target_volatility):
    candidates = []
    runs = []
    for half_spread in HALF_SPREAD_VALUES:
        candidate = set_dealer_half_spread(config, half_spread)
        metrics = collect_run_metrics(candidate, CALIBRATION_SEEDS)
        volatilities = [row["annualized_volatility"] for row in metrics]
        model_volatility = median(volatilities)
        error_pp = 100 * abs(model_volatility - target_volatility)
        candidates.append({
            "half_spread_usd_per_btc": half_spread,
            "target_annualized_volatility": target_volatility,
            "median_annualized_volatility": model_volatility,
            "min_annualized_volatility": min(volatilities),
            "max_annualized_volatility": max(volatilities),
            "absolute_error_pp": error_pp,
            "median_no_trade_fraction": median(row["no_trade_fraction"] for row in metrics),
        })
        for row in metrics:
            runs.append({
                "half_spread_usd_per_btc": half_spread,
                "seed": row["seed"],
                "steps": config.steps,
                "burn_in": config.burn_in,
                "n_analysis_steps": row["n_analysis_steps"],
                "annualized_volatility": row["annualized_volatility"],
                "no_trade_fraction": row["no_trade_fraction"],
                "volume_btc": row["volume_btc"],
            })
        print(f"Half-spread {half_spread:.2f} USD/BTC gives median volatility of {model_volatility:.2%}.", flush=True)
    return candidates, runs


def main() -> None:
    config = comparison_configs(steps=1500, burn_in=300)["mixed"]
    target_volatility = historical_volatility()
    print(f"The annualized BTCUSDT volatility target for 2022–2024 is {target_volatility:.2%}.", flush=True)
    candidates, runs = calibrate(config, target_volatility)
    output = Path("output/btc_calibration")
    save_metrics(candidates, output / "spread_comparison.csv")
    save_metrics(runs, output / "simulation_metrics.csv")

    closest = min(candidates, key=lambda row: row["absolute_error_pp"])
    print(f"The closest half-spread is {closest['half_spread_usd_per_btc']:.2f} USD/BTC.")
    print(f"The absolute gap from the target is {closest['absolute_error_pp']:.2f} percentage points.")
    print(f"Saved tables to {output}.")


if __name__ == "__main__":
    main()
