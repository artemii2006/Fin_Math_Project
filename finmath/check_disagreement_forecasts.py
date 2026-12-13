"""Check whether different forecast dispersions preserve the group mean."""

import argparse
from pathlib import Path

from finmath.options.disagreement import DisagreementConfig, diagnose, generate_forecasts
from finmath.options.market import SimpleOptionMarket
from finmath.options.trading import OptionBook
from finmath.run_spot_simulations import save_metrics


BASE_VOLATILITY = 0.50
INVESTORS = 40
DISAGREEMENT_LEVELS = (0.00, 0.25, 0.50)
DIAGNOSTIC_SEEDS = range(521, 531)
MEAN_TOLERANCE = 1e-10
OUTPUT = Path("output/disagreement_diagnostics/forecasts.csv")


def integrated_forecasts(seed, level):
    investor_ids = [f"investor_{index}" for index in range(INVESTORS)]
    market = SimpleOptionMarket(dict(investor_ids=investor_ids, D=level, seed=seed, demand_mode="valuation"), OptionBook())
    return tuple(BASE_VOLATILITY * factor for factor in market.forecast_factors)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integrated", action="store_true", help="Check the option market's normalized investor forecasts.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or (OUTPUT.with_name("integrated_forecasts.csv") if args.integrated else OUTPUT)
    rows = []
    for seed in DIAGNOSTIC_SEEDS:
        previous_std = 0.0
        for level in DISAGREEMENT_LEVELS:
            config = DisagreementConfig(base_vol=BASE_VOLATILITY, D=level, seed=seed)
            forecasts = integrated_forecasts(seed, level) if args.integrated else generate_forecasts(config, INVESTORS)
            statistics = diagnose(forecasts, config.base_vol)
            mean_shift = statistics["mean"] - config.base_vol
            preserves_mean = abs(mean_shift) <= MEAN_TOLERANCE
            spread_ok = statistics["std"] <= MEAN_TOLERANCE if level == 0 else statistics["std"] > previous_std
            rows.append({
                "seed": seed,
                "disagreement": level,
                "investors": INVESTORS,
                "base_volatility": config.base_vol,
                "mean_forecast": statistics["mean"],
                "mean_shift_pp": 100 * mean_shift,
                "forecast_std": statistics["std"],
                "min_forecast": statistics["min"],
                "mean_preserved": preserves_mean,
                "dispersion_matches_level": spread_ok,
            })
            previous_std = statistics["std"]

    save_metrics(rows, output)
    failed_means = sum(not row["mean_preserved"] for row in rows)
    failed_spreads = sum(not row["dispersion_matches_level"] for row in rows)
    print(f"The forecast mean differed from the target in {failed_means} of {len(rows)} checks.")
    print(f"Dispersion differed from the expected ordering in {failed_spreads} of {len(rows)} checks.")
    print(f"Saved the table to {output}.")


if __name__ == "__main__":
    main()
