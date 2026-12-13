"""Shared option trading, ledger-based hedging, and funded cash settlement.

Run python3 -m finmath.demo_option_market. Illustrative parameters, not a
calibrated experiment or a test of the project's hypotheses.
"""

import argparse
import csv
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path

from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.options.market import OptionAccountSpec, OptionMarketSpec
from finmath.presets import liquidity_config
from finmath.simulation import run


def option_market_config(steps=1500, burn_in=300, *, disagreement=0.4,
                         rolling=False, liquidity=1.0):
    if steps < 3:
        raise ValueError("The complete-chain demonstration needs at least three intervals")
    cfg = liquidity_config(steps, burn_in, public_news=True)
    investors = [f"option_investor_{i}" for i in range(14)]
    params = dict(investor_ids=investors, mm_id="option_mm", strike=100.0,
                  contract_id="call-100", expiry_years=max(2, steps - 5) * cfg.step_years,
                  multiplier=1.0, quantity=0.1, D=disagreement,
                  demand_mode="valuation", volatility_source="market",
                  option_fee_rate=0.01, rate=0.0, carry=0.0)
    factory = "finmath.options.market:make_option_market"
    if rolling:
        params.update(contract_id="rolling", L=liquidity, quantity=0.01,
                      quote_quantity=0.1, tenor_days=30, min_days=25, max_days=35)
        factory = "finmath.options.rolling:make_rolling_option_market"
    elif liquidity != 1.0:
        raise ValueError("Liquidity treatment requires rolling=True")
    hedge = dict(positions=[], volatility_source="market", rate=0.0, carry=0.0,
                 slippage_bps=200.0, min_change_btc=0.0001)
    return replace(cfg,
        option_accounts=tuple(OptionAccountSpec(t, 1000.0) for t in investors),
        hedgers=(HedgeSpec("option_mm", "finmath.options.integration:make_hedger",
                           10000.0, 0.1, json.dumps(hedge)),),
        option_markets=(OptionMarketSpec(factory, json.dumps(params)),))


def rolling_option_market_config(steps=1500, burn_in=300, *, D=0.4, L=1.0):
    """Shared-run configuration with explicit disagreement and depth treatments."""
    return option_market_config(steps, burn_in, disagreement=D, liquidity=L, rolling=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--disagreement", "--D", type=float, default=0.4)
    parser.add_argument("--rolling", action="store_true", help="Quote renewable 25–35 day options")
    parser.add_argument("--liquidity", "--L", type=float, default=1.0)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.output is None:
        args.output = Path("output/rolling_options" if args.rolling else "output/option_market")
    result = run(option_market_config(args.steps, args.burn_in, disagreement=args.disagreement,
                                     rolling=args.rolling, liquidity=args.liquidity), args.seed)
    initial_cash = sum(a.cash for a in result.initial_accounts)
    initial_btc = sum(a.btc for a in result.initial_accounts)
    metrics = [dict(step=r.step, time_years=r.time_years, closing_spot=r.closing_spot,
                    spot_fees=r.fees_collected, option_fees=r.option_fees_collected,
                    cash_error=sum(a.cash for a in r.accounts) + r.fees_collected
                               + r.option_fees_collected - initial_cash,
                    btc_error=sum(a.btc for a in r.accounts) - initial_btc,
                    active_position_lots=sum(len(a.positions) for a in r.option_positions))
               for r in result.records]
    assert max(abs(m["cash_error"]) for m in metrics) < 1e-7
    assert max(abs(m["btc_error"]) for m in metrics) < 1e-9
    trades = [t for r in result.records for t in r.option_trades]
    settlements = [s for r in result.records for s in r.option_settlements]
    ivs = [o for r in result.records for o in r.option_ivs]
    quotes = [asdict(q) for r in result.records for q in r.option_quotes]
    forecasts = [s for r in result.records for s in r.option_forecasts]
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("hedge_journal.csv", hedge_journal_rows(result.records)),
                       ("run_metrics.csv", metrics)):
        with (args.output / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    for name, entries in (("option_trades.json", trades), ("option_settlements.json", settlements),
                          ("option_ivs.json", ivs), ("option_quotes.json", quotes),
                          ("option_forecasts.json", forecasts)):
        (args.output / name).write_text(json.dumps(entries, indent=2), encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    sources = [p for p in (root / "finmath").rglob("*.py")]
    manifest = dict(purpose="Complete-chain integration demonstration; no calibration or hypothesis tests",
                    config=asdict(result.config), seed=result.seed,
                    hedge_plugins=[asdict(p) for p in result.hedge_plugins],
                    option_plugins=[asdict(p) for p in result.option_plugins],
                    source_sha256={str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in sources},
                    journal_includes_burn_in=True, analysis_starts_at_step=result.config.burn_in,
                    max_cash_error=max(abs(m["cash_error"]) for m in metrics),
                    max_btc_error=max(abs(m["btc_error"]) for m in metrics),
                    quote_snapshot_phase="before all option executions; after ordinary BTC trading",
                    quote_depth_unit="contracts; BTC equivalent = quantity * multiplier",
                    limitations=["Dealer quote mechanism; no collateral or liquidation model",
                                 "Unfunded settlement fails atomically; failed runs must not be silently discarded",
                                 "Missing IV observations are not replaced with zeros"])
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Completed {len(result.records)} steps with {len(result.initial_accounts)} funded accounts.")
    print(f"Option trades: {len(trades)}; settlement records: {len(settlements)}; "
          f"active position lots at end: {metrics[-1]['active_position_lots']}.")
    print(f"Maximum cash error including BOTH fee accounts: {manifest['max_cash_error']:.3g}")
    print(f"Saved complete-chain records to {args.output.resolve()}")


if __name__ == "__main__":
    main()
