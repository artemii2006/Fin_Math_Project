"""Fit the combined model to BTC volatility and compare its returns with 2025."""

import argparse
from dataclasses import asdict, replace
from datetime import date
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from statistics import median

from finmath.assess_btc_spot_dynamics import NEWS_VOLATILITY_LEVELS, last_trade_returns
from finmath.btc_comparison import stylized_facts
from finmath.calibrate_btc_volatility import CALIBRATION_END, CALIBRATION_START, historical_volatility
from finmath.prepare_option_experiments import BURN_IN
from finmath.run_spot_simulations import save_metrics
from finmath.simulation import run
from finmath.validate_btc_spot_model import compare_metrics, historical_returns


FIT_SEEDS = range(301, 306)
VALIDATION_SEEDS = range(401, 431)
BASE_DISAGREEMENT = 0.25
BASE_LIQUIDITY = 1.0
DEMO_MODULE = "finmath.demo_option_market"


def source_version(model):
    """Include local Python sources and the supplied model adapter."""
    digest = sha256()
    root = Path(__file__).resolve().parent
    for path in sorted(root.rglob("*.py")):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(sha256(path.read_bytes()).digest())
    digest.update(sha256(Path(model.__file__).read_bytes()).digest())
    return digest.hexdigest()


def build_combined_config(model, steps, burn_in, disagreement, liquidity):
    if model.__name__ == DEMO_MODULE:
        config = model.option_market_config(steps, burn_in, disagreement=disagreement)
    else:
        config = model.build_config(steps=steps, burn_in=burn_in, disagreement=disagreement, liquidity=liquidity)
    if not config.option_markets or not config.hedgers:
        raise ValueError("The combined configuration must enable option trading and BTC hedging.")
    if (config.steps, config.burn_in, config.step_years) != (steps, burn_in, 1 / 365):
        raise ValueError("The configuration must use the requested run length, burn-in and daily intervals.")
    if config.fundamental_anchor != "public_news":
        raise ValueError("News-volatility calibration requires the public-news fundamental anchor.")
    return config


def calibrate(config, target, seeds):
    candidates = []
    runs = []
    for level in NEWS_VOLATILITY_LEVELS:
        candidate = replace(config, news_volatility=level)
        volatilities = []
        for seed in seeds:
            result = run(candidate, seed)
            facts = stylized_facts(last_trade_returns(result), candidate.step_years)
            volatility = facts["annualized_volatility"]
            volatilities.append(volatility)
            runs.append(dict(seed=seed, news_volatility=level, annualized_volatility=volatility))
        typical_volatility = median(volatilities)
        candidates.append(dict(news_volatility=level, target_annualized_volatility=target,
                               median_annualized_volatility=typical_volatility,
                               absolute_error_pp=100 * abs(typical_volatility - target)))
        print(f"News volatility {level:.0%} gives median BTC volatility of {typical_volatility:.2%}.", flush=True)
    return candidates, runs


def validate(config, observed_returns, seeds):
    runs = []
    observed = stylized_facts(observed_returns)
    for seed in seeds:
        result = run(config, seed)
        for price_series, returns in (("last_trade", last_trade_returns(result)),
                                      ("closing_mark", result.analysis_log_returns)):
            runs.append(dict(seed=seed, price_series=price_series, news_volatility=config.news_volatility,
                             **stylized_facts(returns, config.step_years)))
    comparison = []
    for price_series in ("last_trade", "closing_mark"):
        simulated = [row for row in runs if row["price_series"] == price_series]
        comparison.extend(dict(price_series=price_series, **row) for row in compare_metrics(observed, simulated))
    return comparison, runs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--model", default="finmath.research_model", help="Python module that supplies the research configuration.")
    source.add_argument("--demo", action="store_true", help="Use the team's illustrative combined model.")
    parser.add_argument("--quick", action="store_true", help="Use one seed per stage for a technical check.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    model = import_module(DEMO_MODULE if args.demo else args.model)
    research = not (model.__name__ == DEMO_MODULE or args.quick)
    output = args.output or Path("output/combined_btc_assessment" if research else "output/combined_btc_check")
    fit_seeds = FIT_SEEDS[:1] if args.quick else FIT_SEEDS
    validation_seeds = VALIDATION_SEEDS[:1] if args.quick else VALIDATION_SEEDS
    fit_days = (date.fromisoformat(CALIBRATION_END) - date.fromisoformat(CALIBRATION_START)).days
    observed_returns = historical_returns()
    fit_config = build_combined_config(model, BURN_IN + fit_days, BURN_IN, BASE_DISAGREEMENT, BASE_LIQUIDITY)
    check_config = build_combined_config(model, BURN_IN + len(observed_returns), BURN_IN, BASE_DISAGREEMENT, BASE_LIQUIDITY)
    candidates, fit_runs = calibrate(fit_config, historical_volatility(), fit_seeds)
    best = min(candidates, key=lambda row: row["absolute_error_pp"])
    check_config = replace(check_config, news_volatility=best["news_volatility"])
    comparison, check_runs = validate(check_config, observed_returns, validation_seeds)
    save_metrics(candidates, output / "news_volatility_grid.csv")
    save_metrics(fit_runs, output / "calibration_runs.csv")
    save_metrics(comparison, output / "data_vs_model.csv")
    save_metrics(check_runs, output / "validation_runs.csv")
    assessment = dict(model=model.__name__, model_version=source_version(model), research=research, quick=args.quick,
                      news_volatility=check_config.news_volatility, fit_seeds=list(fit_seeds),
                      validation_seeds=list(validation_seeds), disagreement=BASE_DISAGREEMENT,
                      liquidity=BASE_LIQUIDITY, calibration_target=best["target_annualized_volatility"],
                      calibration_config=asdict(replace(fit_config, news_volatility=best["news_volatility"])),
                      validation_config=asdict(check_config))
    (output / "assessment.json").write_text(json.dumps(assessment, indent=2) + "\n", encoding="utf-8")
    print(f"Saved the calibration and validation tables to {output}.")


if __name__ == "__main__":
    main()
