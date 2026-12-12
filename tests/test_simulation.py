"""Simulation scheduling, independent state, timing and accounting checks.

Generated with OpenAI Codex, 2026-12-12.
"""

from dataclasses import replace
from math import log, sqrt
from random import getstate
from statistics import stdev
import unittest

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.market import Side
from finmath.simulation import Participant, SimulationConfig, run


def demo_config(**overrides):
    config = SimulationConfig(
        participants=(
            Participant(Fundamentalist("f", 110.0, 0.02, 0.5), 1000.0, 1.0),
            Participant(TrendFollower("t", 0.1, 2, 0.02), 1000.0, 1.0),
            Participant(SpotDealer("d", 5.0, 1.0, 2.0, (1.0,)), 1000.0, 5.0),
        ), steps=8, burn_in=2, initial_history=(104.0, 102.0, 100.0), fee_rate=0.01,
    )
    return replace(config, **overrides)


class SimulationTests(unittest.TestCase):
    def test_seed_reproducibility_isolation_and_no_global_rng_changes(self):
        config = demo_config()
        rng_state = getstate()
        first = run(config, 7)
        run(config, 15)
        self.assertEqual(first, run(config, 7))
        self.assertEqual(getstate(), rng_state)
        self.assertEqual(first.initial_accounts[0].cash, 1000.0)
        self.assertEqual(config.participants[0].initial_btc, 1.0)

    def test_cash_btc_and_equity_accounting_at_every_step(self):
        result = run(demo_config(steps=100), 7)
        for record in result.records:
            self.assertAlmostEqual(sum(a.cash for a in record.accounts) + record.fees_collected, 3000.0)
            self.assertAlmostEqual(sum(a.btc for a in record.accounts), 7.0)
            for account in record.accounts:
                self.assertGreaterEqual(account.cash, 0)
                self.assertGreaterEqual(account.btc, 0)
                self.assertAlmostEqual(account.equity, account.cash + account.btc * record.closing_spot)

    def test_common_history_prevents_within_step_information_leak(self):
        result = run(demo_config(steps=1, burn_in=0), 7)
        record = result.records[0]
        orders = {o.trader_id: o for o in record.orders}
        self.assertAlmostEqual(orders["f"].quantity, 0.2)
        self.assertEqual(orders["t"].side, Side.SELL)
        self.assertEqual(orders["t"].limit_price, 98.0)
        self.assertAlmostEqual(sum(t.quantity for t in record.trades), 0.3)

    def test_next_quotes_use_previous_closing_spot_and_dealer_balance(self):
        result = run(demo_config(), 7)
        dealer = result.config.participants[-1].strategy
        for previous, current in zip(result.records, result.records[1:]):
            balance = next(a for a in previous.accounts if a.trader_id == "d")
            skew = -dealer.inventory_sensitivity * (balance.btc - dealer.target_btc)
            bid = next(q for q in current.quotes if q.side == Side.BUY)
            self.assertAlmostEqual(bid.limit_price, previous.closing_spot - dealer.half_spread + skew)
            self.assertEqual(current.opening_spot, previous.closing_spot)

    def test_history_timing_and_burn_in_boundary(self):
        config = demo_config()
        result = run(config, 7)
        self.assertEqual(len(result.prices), config.steps + 1)
        self.assertEqual(result.prices[0], 100.0)
        self.assertEqual(len(result.analysis_records), 6)
        self.assertEqual(len(result.analysis_prices), 7)
        self.assertEqual(result.analysis_records[0].step, 2)
        expected = tuple(log(b) - log(a) for a, b in zip(result.analysis_prices, result.analysis_prices[1:]))
        self.assertEqual(result.analysis_log_returns, expected)
        self.assertAlmostEqual(result.realized_volatility, stdev(expected) / sqrt(config.step_years))
        self.assertAlmostEqual(result.records[-1].time_years, config.steps * config.step_years)

    def test_trend_waits_for_simulated_history_without_prehistory(self):
        result = run(demo_config(initial_history=(100.0,)), 7)
        self.assertFalse(any(o.trader_id == "t" for r in result.records[:2] for o in r.orders))
        self.assertTrue(any(o.trader_id == "t" for o in result.records[2].orders))

    def test_no_trades_preserves_price_and_appends_zero_returns(self):
        config = SimulationConfig(participants=(
            Participant(Fundamentalist("f", 100.0, 0.02, 0.5), 1000.0, 1.0),
            Participant(SpotDealer("d", 2.0, 1.0, 2.0), 1000.0, 2.0),
        ), steps=4, burn_in=1)
        result = run(config, 7)
        self.assertEqual(result.prices, (100.0,) * 5)
        self.assertTrue(all(not r.trades for r in result.records))
        self.assertEqual(result.realized_volatility, 0.0)

    def test_single_retained_return_has_no_volatility_estimate(self):
        result = run(demo_config(steps=3, burn_in=2), 7)
        self.assertIsNone(result.realized_volatility)

    def test_random_priority_matters_when_quotes_are_scarce(self):
        config = SimulationConfig(participants=(
            Participant(Fundamentalist("f1", 110.0, 0.02, 0.5), 1000.0, 1.0),
            Participant(Fundamentalist("f2", 110.0, 0.02, 0.5), 1000.0, 1.0),
            Participant(SpotDealer("d", 2.0, 1.0, 2.0, (0.1,)), 1000.0, 2.0),
        ), steps=1, burn_in=0)
        buyers = {run(config, seed).records[0].trades[0].buyer_id for seed in range(10)}
        self.assertEqual(buyers, {"f1", "f2"})

    def test_invalid_configuration_and_seed(self):
        for changes in (dict(steps=0), dict(burn_in=8), dict(burn_in=-1),
                        dict(step_years=0), dict(initial_history=()),
                        dict(initial_history=(float("nan"),)), dict(fee_rate=1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                demo_config(**changes)
        participants = demo_config().participants
        with self.assertRaises(ValueError):
            demo_config(participants=(participants[0], participants[0], participants[-1]))
        with self.assertRaises(ValueError):
            demo_config(participants=participants[:2])
        with self.assertRaises(ValueError):
            run(demo_config(), -1)


if __name__ == "__main__":
    unittest.main()
