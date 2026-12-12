"""Integrated run() example demonstrating partial BTC hedge execution.

No option valuation, contract trade, margin or settlement is implemented here.
The signed option delta is an illustrative external input in BTC units.
Generated with OpenAI Codex, 2026-12-12. Spot rules: Seminar 11, sections 2, 5.
"""

from finmath.agents import Fundamentalist, SpotDealer
from math import isfinite
from finmath.market import Order, Side
from finmath.hedging import HedgeDecision, HedgeSpec
from finmath.simulation import Participant, SimulationConfig, run


class FixedDeltaHedger:
    """Replace the constant delta with your option-book calculation.

    A fresh instance is created by make_hedger for each run. This example does
    not use randomness; stochastic agents should construct Random(seed).
    """

    def __init__(self, parameters, seed):
        self.option_delta = float(parameters["option_delta_btc"])
        self.slippage = float(parameters.get("max_slippage", 0.02))
        self.buy_limit = parameters.get("buy_limit")
        self.sell_limit = parameters.get("sell_limit")
        if not isfinite(self.option_delta) or not 0 <= self.slippage < 1:
            raise ValueError("Invalid option delta or slippage")
        for limit in (self.buy_limit, self.sell_limit):
            if limit is not None and (not isfinite(limit) or limit <= 0):
                raise ValueError("Explicit hedge limits must be finite and positive")
        self.last_report = None

    def on_step(self, context):
        change = -self.option_delta - context.account.btc
        orders = ()
        if change:
            side = Side.BUY if change > 0 else Side.SELL
            limit = (self.buy_limit if side == Side.BUY else self.sell_limit)
            if limit is None:
                limit = context.spot * (1 + self.slippage if side == Side.BUY else 1 - self.slippage)
            orders = (Order(context.account.trader_id, side, abs(change), limit),)
        return HedgeDecision(orders, option_delta_btc=self.option_delta, tag="illustrative fixed option delta")

    def on_execution(self, report):
        # Cash and BTC were already updated by Market. Keep feedback for your
        # next decision/diagnostics; do not book transactions a second time.
        self.last_report = report


def make_hedger(parameters, seed):
    return FixedDeltaHedger(parameters, seed)


def demo_hedge():
    config = SimulationConfig(participants=(
        Participant(Fundamentalist("spot_trader", 110.0, 0.015, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,)), 1000.0, 5.0),
    ), steps=1, burn_in=0, initial_history=(100.0,), fee_rate=0.001,
        hedgers=(HedgeSpec("option_account", "examples.participant2_hedge:make_hedger",
                           1000.0, 0.1, '{"option_delta_btc": -0.6, "buy_limit": 101.0}'),))
    result = run(config, seed=7)
    record = result.records[0]
    report = record.hedge_reports[0]
    return dict(requested_btc=sum(e.order.quantity for e in report.executions),
                filled_btc=sum(e.filled_quantity for e in report.executions),
                actual_btc=report.after.btc, cash_usd=report.after.cash,
                residual_delta_btc=report.residual_delta_at_decision,
                fees_collected=record.fees_collected,
                total_cash_including_fees=sum(p.cash for p in record.accounts) + record.fees_collected,
                total_btc=sum(p.btc for p in record.accounts))


def main():
    for key, value in demo_hedge().items():
        print(f"{key}: {value:.8f}")
    print("Integrated run() hedge phase; option delta is an external example, not a traded contract.")


if __name__ == "__main__":
    main()
