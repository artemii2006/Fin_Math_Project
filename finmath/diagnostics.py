"""Run illustrative market ablations and export aligned diagnostic metrics.

Conceptual sources: FinMath Seminar 11, sections 4–8 (agent comparisons),
Seminar 12, sections 3 and 6 (replications and validation).
These single-seed, uncalibrated runs are diagnostics, not hypothesis tests.
Implementation generated with OpenAI Codex, 2026-12-12.
"""

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import csv
import hashlib
from importlib.metadata import version
import json
from math import log, sqrt
from pathlib import Path
import platform
from statistics import mean, stdev

from finmath.agents import Fundamentalist, NoiseTrader, SpotDealer, TrendFollower
from finmath.market import Side
from finmath.simulation import Participant, SimulationConfig, SimulationResult, run


@dataclass(frozen=True)
class Diagnostics:
    rows: tuple[dict, ...]
    summary: dict
    no_trade_reasons: dict[str, int]
    no_order_reasons: dict[str, int]


def _volatility(returns, step_years):
    return stdev(returns) / sqrt(step_years) if len(returns) >= 2 else None


def diagnose(result: SimulationResult) -> Diagnostics:
    """Use recorded events; aggregate metrics strictly after burn-in.

    Midquotes are observed BEFORE each step's orders. Pair their adjacent
    returns with adjacent opening last-trade prices at the same timestamps.
    Exclude missing/locked/crossed midquotes without forward filling.
    """
    config = result.config
    dealer_ids = {p.strategy.trader_id for p in config.participants
                  if isinstance(p.strategy, SpotDealer)}
    traders = [p.strategy for p in config.participants if not isinstance(p.strategy, SpotDealer)]
    target_mean = mean(p.strategy.target_btc for p in config.participants
                       if isinstance(p.strategy, SpotDealer))
    history = list(config.initial_history)
    previous_accounts = result.initial_accounts
    rows = []
    no_trade_reasons = Counter()
    no_order_reasons = Counter()
    paired_last_returns, paired_mid_returns = [], []

    for record in result.records:
        analysis = record.step >= config.burn_in
        bids = [q.limit_price for q in record.quotes if q.side == Side.BUY]
        asks = [q.limit_price for q in record.quotes if q.side == Side.SELL]
        bid, ask = (max(bids) if bids else None), (min(asks) if asks else None)
        spread = ask - bid if bid is not None and ask is not None else None
        invalid_book = spread is not None and spread <= 0
        midquote = (bid + ask) / 2 if spread is not None and spread > 0 else None
        balances = {a.trader_id: a for a in previous_accounts}
        submitted_ids = {o.trader_id for o in record.orders}
        step_missing = Counter()
        for trader in traders:
            if trader.trader_id in submitted_ids:
                continue
            if isinstance(trader, NoiseTrader):
                # Its random target is not reconstructed from a later RNG
                # state. This category intentionally combines inactivity,
                # zero target change and funding constraints.
                reason = "noise_no_order"
            elif isinstance(trader, TrendFollower) and len(history) <= trader.lookback:
                reason = "insufficient_history"
            else:
                reference = (trader.fundamental_value * record.fundamental_multiplier + record.fundamental_shift if isinstance(trader, Fundamentalist)
                             else history[-1 - trader.lookback])
                # Fundamentalists trade toward value, trend followers away
                # from the historical reference in the direction of change.
                signal = (reference - history[-1] if isinstance(trader, Fundamentalist)
                          else history[-1] - reference)
                account = balances[trader.trader_id]
                if signal == 0:
                    reason = "no_signal"
                elif signal > 0 and account.cash <= 0:
                    reason = "no_cash"
                elif signal < 0 and account.btc <= 0:
                    reason = "no_btc"
                else:
                    reason = "other_constraint"
            step_missing[reason] += 1
            if analysis:
                no_order_reasons[reason] += 1

        no_trade_reason = None
        if not record.trades:
            if not record.orders:
                no_trade_reason = "no_orders"
            elif not record.quotes:
                no_trade_reason = "no_quotes"
            else:
                opposite = [(o, q) for o in record.orders for q in record.quotes
                            if o.side != q.side and o.trader_id != q.trader_id]
                crosses = any(q.limit_price <= o.limit_price if o.side == Side.BUY
                              else q.limit_price >= o.limit_price for o, q in opposite)
                no_trade_reason = ("no_opposite_quotes" if not opposite else
                                   "price_mismatch" if not crosses else "execution_constraints")
            if analysis:
                no_trade_reasons[no_trade_reason] += 1

        dealer_btc = [a.btc for a in record.accounts if a.trader_id in dealer_ids]
        opening_last_print = (record.opening_spot if config.price_mark == "last_trade" else
                              result.records[record.step - 1].last_trade_price if record.step else
                              config.initial_history[-1])
        row = dict(
            step=record.step, analysis=analysis, opening_spot=record.opening_spot,
            closing_spot=record.closing_spot, log_return=record.log_return,
            last_trade_price=record.last_trade_price, opening_last_trade_price=opening_last_print,
            best_bid=bid, best_ask=ask, quoted_spread=spread, opening_midquote=midquote,
            locked_or_crossed=invalid_book, volume_btc=record.volume_btc,
            orders=len(record.orders), trades=len(record.trades),
            no_trade_reason=no_trade_reason, dealer_btc_mean=mean(dealer_btc),
            dealer_btc_min=min(dealer_btc), dealer_btc_max=max(dealer_btc),
            dealer_target_mean=target_mean, fees_collected=record.fees_collected,
            trader_btc_total=sum(a.btc for a in record.accounts if a.trader_id not in dealer_ids),
            trader_cash_total=sum(a.cash for a in record.accounts if a.trader_id not in dealer_ids),
            **{f"no_order_{reason}": step_missing[reason] for reason in
               ("insufficient_history", "no_signal", "no_cash", "no_btc", "other_constraint", "noise_no_order")},
        )
        # Quote snapshots at t and t+1 bracket a whole retained interval only
        # when t >= burn_in. The final closing price has no next quote snapshot.
        if record.step > config.burn_in and rows:
            previous = rows[-1]
            if previous["opening_midquote"] is not None and midquote is not None:
                paired_mid_returns.append(log(midquote) - log(previous["opening_midquote"]))
                paired_last_returns.append(log(opening_last_print) - log(previous["opening_last_trade_price"]))
        rows.append(row)
        history.append(record.closing_spot)
        previous_accounts = record.accounts

    retained = rows[config.burn_in:]
    trailing = 0
    for row in reversed(retained):
        if row["trades"]:
            break
        trailing += 1
    spreads = [r["quoted_spread"] for r in retained
               if r["quoted_spread"] is not None and r["quoted_spread"] > 0]
    summary = dict(
        seed=result.seed, participants=len(config.participants) + len(config.hedgers), steps=config.steps,
        burn_in=config.burn_in, analysis_steps=len(retained),
        no_trade_fraction=sum(r["trades"] == 0 for r in retained) / len(retained),
        trailing_no_trade_steps=trailing,
        volume_btc=sum(r["volume_btc"] for r in retained),
        mean_valid_quoted_spread=mean(spreads) if spreads else None,
        locked_or_crossed_fraction=sum(r["locked_or_crossed"] for r in retained) / len(retained),
        marked_price_volatility=result.realized_volatility,
        last_trade_volatility=(_volatility(
            [log(r.last_trade_price) - log(result.records[r.step - 1].last_trade_price
                                           if r.step else config.initial_history[-1])
             for r in result.analysis_records], config.step_years)
            if config.price_mark == "flow_reference" else result.realized_volatility),
        paired_last_trade_volatility=_volatility(paired_last_returns, config.step_years),
        paired_midquote_volatility=_volatility(paired_mid_returns, config.step_years),
        paired_intervals=len(paired_last_returns),
        final_spot=result.prices[-1],
        final_trader_btc=rows[-1]["trader_btc_total"],
    )
    return Diagnostics(tuple(rows), summary, dict(no_trade_reasons), dict(no_order_reasons))


def comparison_configs(steps=1500, burn_in=300) -> dict[str, SimulationConfig]:
    """120 participants each: 90 equal-funded traders and 30 equal-funded dealers.

    Fundamental beliefs are symmetric around 100; no external price shocks.
    A shared falling prehistory gives trend followers an initial signal.
    """
    configs = {}
    for name, fundamental_count in (("fundamental", 90), ("trend", 0), ("mixed", 45)):
        participants = []
        for i in range(fundamental_count):
            value = 99.0 + 2.0 * i / (fundamental_count - 1)
            participants.append(Participant(
                Fundamentalist(f"f{i}", value, 0.005, 0.05), 1000.0, 1.0))
        for i in range(90 - fundamental_count):
            participants.append(Participant(TrendFollower(f"t{i}", 0.01, 5, 0.01), 1000.0, 1.0))
        for i in range(30):
            participants.append(Participant(
                SpotDealer(f"d{i}", 5.0, 0.1, 0.02, (0.1, 0.2), 0.1), 1000.0, 5.0))
        configs[name] = SimulationConfig(tuple(participants), steps=steps, burn_in=burn_in,
                                         initial_history=(100.5, 100.4, 100.3, 100.2, 100.1, 100.0),
                                         fee_rate=0.001)
    return configs


def _write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot_scenario(plt, name, config, data, path):
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True, constrained_layout=True)
    rows = data.rows
    starts = [r["step"] for r in rows]
    closes = [t + 1 for t in starts]
    axes[0].plot(closes, [r["closing_spot"] for r in rows], color="#124559", lw=1, label="Spot mark (close)")
    if config.price_mark == "flow_reference":
        axes[0].plot(closes, [r["last_trade_price"] for r in rows], color="#555555", lw=0.6,
                     ls=":", label="Last actual trade")
    axes[0].plot(starts, [r["opening_midquote"] for r in rows], color="#d17a22", lw=1,
                 alpha=0.85, label="Quote midpoint (open)")
    axes[0].set_ylabel("USD / BTC")
    axes[0].legend(loc="best", ncol=2)
    axes[1].plot(closes, [r["volume_btc"] for r in rows], color="#247ba0", lw=0.8)
    axes[1].set_ylabel("Volume, BTC / step")
    axes[2].plot(starts, [r["quoted_spread"] for r in rows], color="#9b2226", lw=0.8)
    axes[2].axhline(0, color="#555555", lw=0.6)
    axes[2].set_ylabel("Quoted ask - bid")
    axes[3].fill_between(closes, [r["dealer_btc_min"] for r in rows],
                         [r["dealer_btc_max"] for r in rows], color="#b7d1c5", alpha=0.6,
                         label="Dealer min-max")
    axes[3].plot(closes, [r["dealer_btc_mean"] for r in rows], color="#386641", label="Dealer mean")
    axes[3].axhline(rows[0]["dealer_target_mean"], color="#444444", ls="--", label="Target mean")
    axes[3].set_ylabel("Dealer inventory, BTC")
    axes[3].legend(loc="best", ncol=3)
    axes[3].set_xlabel("Simulation step (0 = initial time)")
    for ax in axes:
        ax.axvspan(0, config.burn_in, color="#cccccc", alpha=0.3)
        ax.grid(alpha=0.2)
    fig.suptitle(f"{name}: {len(config.participants)} agents, seed {data.summary['seed']}\n"
                 "Uncalibrated diagnostic; shaded region = burn-in", fontsize=14)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_comparison(plt, runs, path):
    colors = {"fundamental": "#124559", "trend": "#d17a22", "mixed": "#7b2cbf"}
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    for name, data in runs.items():
        rows = data.rows
        for ax, subset in ((axes[0, 0], rows), (axes[0, 1], rows[:100])):
            ax.plot([r["step"] + 1 for r in subset], [r["closing_spot"] for r in subset],
                    lw=1, color=colors[name], label=name)
    axes[0, 0].set_title("Last trade price: full path")
    axes[0, 1].set_title("First 100 steps (includes burn-in)")
    for ax in axes[0]:
        ax.set_xlabel("Step")
        ax.set_ylabel("USD / BTC")
        ax.legend()
        ax.grid(alpha=0.2)
    names = list(runs)
    axes[1, 0].bar(names, [runs[n].summary["no_trade_fraction"] * 100 for n in names],
                    color=[colors[n] for n in names])
    axes[1, 0].set_ylabel("Steps without trades, %")
    axes[1, 0].set_title("After burn-in")
    for i, name in enumerate(names):
        for offset, key, label, color in ((-0.18, "paired_last_trade_volatility", "Last trade", "#124559"),
                                          (0.18, "paired_midquote_volatility", "Quote midpoint", "#d17a22")):
            value = runs[name].summary[key]
            if value is not None:
                axes[1, 1].bar(i + offset, value * 100, width=0.32, color=color,
                               label=label if i == 0 else None)
    axes[1, 1].set_xticks(range(len(names)), names)
    axes[1, 1].set_ylabel("Annualized volatility, %")
    axes[1, 1].set_title("Same opening timestamps, valid paired intervals")
    axes[1, 1].legend()
    fig.suptitle("Agent composition comparison — illustrative, single seed, uncalibrated", fontsize=14)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/diagnostics"))
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--burn-in", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    # Plotting is optional for the core package; matplotlib supplies PNG output.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    configs = comparison_configs(args.steps, args.burn_in)
    args.output.mkdir(parents=True, exist_ok=True)
    runs = {}
    for name, config in configs.items():
        result = run(config, args.seed)
        data = diagnose(result)
        runs[name] = data
        _write_csv(args.output / f"{name}_steps.csv", data.rows)
        _plot_scenario(plt, name, config, data, args.output / f"{name}.png")
        print(name, json.dumps(data.summary))
        print("  No-trade steps:", data.no_trade_reasons)
        print("  Missing order decisions:", data.no_order_reasons)
    _write_csv(args.output / "summary.csv", [dict(scenario=n, **d.summary) for n, d in runs.items()])
    _plot_comparison(plt, runs, args.output / "comparison.png")
    manifest = dict(
        purpose="Illustrative diagnostics only; not calibrated or hypothesis tests",
        seed=args.seed, python=platform.python_version(), matplotlib=version("matplotlib"),
        source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (Path(__file__).with_name(n) for n in
                                 ("agents.py", "market.py", "simulation.py", "diagnostics.py"))},
        configs={n: dict(steps=c.steps, burn_in=c.burn_in, step_years=c.step_years,
                         initial_history=c.initial_history, fee_rate=c.fee_rate,
                         participants=[dict(strategy_type=type(p.strategy).__name__,
                                            strategy=asdict(p.strategy), initial_cash=p.initial_cash,
                                            initial_btc=p.initial_btc) for p in c.participants])
                 for n, c in configs.items()},
        no_trade_reasons={n: d.no_trade_reasons for n, d in runs.items()},
        no_order_reasons={n: d.no_order_reasons for n, d in runs.items()},
    )
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Saved diagnostics to", args.output.resolve())


if __name__ == "__main__":
    main()
