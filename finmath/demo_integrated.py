"""One run: BTC agents -> option-book pricing/Greeks -> actual BTC hedge fills.

Run python3 -m finmath.demo_integrated. Demonstrates integration
with an initially supplied book, not option trading or expiry settlement.
"""

import argparse
import csv
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path

from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.agents import Fundamentalist, SpotDealer
from finmath.presets import liquidity_config
from finmath.simulation import Participant, SimulationConfig, run


def integrated_config(steps=1500, burn_in=300):
    config = liquidity_config(steps, burn_in, public_news=True)
    parameters = dict(rate=0.0, slippage_bps=200.0, min_change_btc=0.0001,
                      volatility_source="market",
                      positions=[dict(
                          contract=dict(id="call-100", option_type="call", strike=100.0,
                                        expiry_years=(steps + 30) * config.step_years,
                                        multiplier=1.0),
                          quantity=-1.0, current_iv=0.5)])
    return replace(config, hedgers=(HedgeSpec(
        "option_account", "finmath.options.integration:make_hedger",
        1000.0, 0.1, json.dumps(parameters)),))


def partial_fill_config():
    config = integrated_config(1, 0)
    return replace(config, participants=(
        Participant(Fundamentalist("spot", 110.0, 0.015, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,)), 1000.0, 5.0),
    ), initial_history=(100.0,), dealer_anchor="last_trade", price_mark="last_trade",
                   fundamental_anchor="fixed", news_volatility=0.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--partial-fill-demo", action="store_true",
                        help="Run a one-step example where ordinary trading leaves only 0.25 BTC for the hedge")
    parser.add_argument("--output", type=Path, default=Path("output/integrated_options"))
    args = parser.parse_args()
    config = partial_fill_config() if args.partial_fill_demo else integrated_config(args.steps, args.burn_in)
    result = run(config, args.seed)
    rows = hedge_journal_rows(result.records)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "hedge_journal.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(
        purpose="Integrated supplied option book with historical volatility and shared BTC hedge execution",
        limitations=["No option trade, premium transfer, collateral or expiry settlement",
                     "Illustrative parameters; not a calibrated research baseline",
                     "One extra hedge agent; research population shares require a separate baseline"],
        config=asdict(result.config), seed=result.seed,
        hedge_plugins=[asdict(p) for p in result.hedge_plugins],
        journal_includes_burn_in=True, analysis_starts_at_step=result.config.burn_in)
    root = Path(__file__).resolve().parents[1]
    sources = ("finmath/market.py", "finmath/simulation.py", "finmath/hedging.py",
               "finmath/agents.py", "finmath/presets.py", "finmath/options/integration.py",
               "finmath/options/valuation.py", "finmath/options/pricing.py",
               "finmath/options/positions.py", "finmath/options/hedge.py",
               "finmath/volatility.py", "finmath/demo_integrated.py")
    manifest["source_sha256"] = {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in sources}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # Full immutable observations retain per-position prices and all Greeks.
    observations = [dict(step=r.step, trader_id=h.before.trader_id,
                         option_book=asdict(h.decision.option_book))
                    for r in result.records for h in r.hedge_reports]
    (args.output / "option_observations.json").write_text(
        json.dumps(observations, indent=2), encoding="utf-8")
    analysis = hedge_journal_rows(result.analysis_records)
    print(f"Completed {len(result.records)} steps; retained {len(analysis)} after burn-in.")
    print(f"Requested: {sum(r['requested_btc'] for r in analysis):.8f} BTC; "
          f"filled: {sum(r['filled_btc'] for r in analysis):.8f} BTC; "
          f"unfilled: {sum(r['unfilled_btc'] for r in analysis):.8f} BTC.")
    print(f"Saved journal, option observations and configuration to {args.output.resolve()}")


if __name__ == "__main__":
    main()
