"""Fit the combined model to BTC volatility and compare its returns with 2025."""

import argparse
from concurrent.futures import ProcessPoolExecutor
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


def _fit_run(job):
    config, seed = job
    facts = stylized_facts(last_trade_returns(run(config, seed)), config.step_years)
    return dict(seed=seed, news_volatility=config.news_volatility,
                annualized_volatility=facts["annualized_volatility"])


def _validation_run(job):
    config, seed = job
    result = run(config, seed)
    return [dict(seed=seed, price_series=name, news_volatility=config.news_volatility,
                 **stylized_facts(returns, config.step_years))
            for name, returns in (("last_trade", last_trade_returns(result)),
                                  ("closing_mark", result.analysis_log_returns))]


def calibrate(config, target, seeds, workers=1):
    candidates, runs = [], []
    jobs = [(replace(config, news_volatility=level), seed)
            for level in NEWS_VOLATILITY_LEVELS for seed in seeds]
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        iterator = pool.map(_fit_run, jobs) if pool else map(_fit_run, jobs)
        for row in iterator:
            runs.append(row)
            if len(runs) % len(seeds) == 0:
                group = runs[-len(seeds):]
                typical = median(r["annualized_volatility"] for r in group)
                candidates.append(dict(news_volatility=row["news_volatility"],
                                       target_annualized_volatility=target,
                                       median_annualized_volatility=typical,
                                       absolute_error_pp=100 * abs(typical - target)))
                print(f"News volatility {row['news_volatility']:.0%} gives median BTC volatility of {typical:.2%}.", flush=True)
    finally:
        if pool:
            pool.shutdown()
    return candidates, runs


def validate(config, observed_returns, seeds, workers=1):
    observed = stylized_facts(observed_returns)
    jobs = [(config, seed) for seed in seeds]
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    runs = []
    try:
        iterator = pool.map(_validation_run, jobs) if pool else map(_validation_run, jobs)
        for index, rows in enumerate(iterator, 1):
            runs.extend(rows)
            if index % 10 == 0 or index == len(seeds):
                print(f"Validated {index} of {len(seeds)} seeds.", flush=True)
    finally:
        if pool:
            pool.shutdown()
    comparison = []
    for series in ("last_trade", "closing_mark"):
        simulated = [r for r in runs if r["price_series"] == series]
        comparison.extend(dict(price_series=series, **r) for r in compare_metrics(observed, simulated))
    return comparison, runs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--model", default="finmath.research_model", help="Python module that supplies the research configuration.")
    source.add_argument("--demo", action="store_true", help="Use the team's illustrative combined model.")
    parser.add_argument("--quick", action="store_true", help="Use one seed per stage for a technical check.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    model = import_module(DEMO_MODULE if args.demo else args.model)
    research = not (model.__name__ == DEMO_MODULE or args.quick)
    output = args.output or Path("output/combined_btc_assessment" if research else "output/combined_btc_check")
    fit_seeds = FIT_SEEDS[:1] if args.quick else FIT_SEEDS
    validation_seeds = VALIDATION_SEEDS[:1] if args.quick else VALIDATION_SEEDS
    fit_days = (date.fromisoformat(CALIBRATION_END) - date.fromisoformat(CALIBRATION_START)).days
    observed_returns = historical_returns()
    fit_config = build_combined_config(model, BURN_IN + fit_days, BURN_IN, BASE_DISAGREEMENT, BASE_LIQUIDITY)
    check_config = build_combined_config(model, BURN_IN + len(observed_returns), BURN_IN, BASE_DISAGREEMENT, BASE_LIQUIDITY)
    candidates, fit_runs = calibrate(fit_config, historical_volatility(), fit_seeds, args.workers)
    best = min(candidates, key=lambda row: row["absolute_error_pp"])
    check_config = replace(check_config, news_volatility=best["news_volatility"])
    comparison, check_runs = validate(check_config, observed_returns, validation_seeds, args.workers)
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
