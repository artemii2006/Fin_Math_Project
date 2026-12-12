"""Experimental controls, reference timing and spectral diagnostics.

Generated with OpenAI Codex, 2026-12-12.
"""

from dataclasses import replace
from math import cos, pi
from statistics import mean
import unittest

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.cycle_experiments import experiment_configs, spectral_metrics
from finmath.demo_price_feedback import feedback_cases
from finmath.market import Side
from finmath.simulation import Participant, SimulationConfig, run


def small_config(**overrides):
    base = SimulationConfig(participants=(
        Participant(Fundamentalist("f", 110.0, 0.02, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("d", 2.0, 1.0, 2.0), 1000.0, 2.0),
    ), steps=8, burn_in=1, initial_history=(100.0,))
    return replace(base, **overrides)


class CycleExperimentTests(unittest.TestCase):
    def test_controlled_counts_funds_and_unchanged_default(self):
        configs = experiment_configs(20, 2)
        baseline = configs["baseline"]
        self.assertEqual(baseline.dealer_anchor, "last_trade")
        self.assertEqual(baseline.fundamental_anchor, "fixed")
        for cfg in configs.values():
            self.assertEqual(len(cfg.participants), 120)
            self.assertEqual(sum(p.initial_cash for p in cfg.participants), 120000.0)
            self.assertEqual(sum(p.initial_btc for p in cfg.participants), 240.0)
            self.assertEqual(cfg.steps, baseline.steps)
        self.assertEqual(configs["fixed_mid"].participants, baseline.participants)
        self.assertEqual(configs["moving_value"].participants, baseline.participants)
        sizes = [p.strategy.trade_size_btc for p in configs["diverse_sizes"].participants
                 if isinstance(p.strategy, TrendFollower)]
        horizons = [p.strategy.lookback for p in configs["diverse_horizons"].participants
                    if isinstance(p.strategy, TrendFollower)]
        self.assertAlmostEqual(sum(sizes), 0.45)
        self.assertEqual(mean(horizons), 5)
        self.assertEqual(set(horizons), set(range(1, 10)))

    def test_fixed_anchor_leaves_trade_price_endogenous(self):
        result = run(small_config(dealer_anchor="fixed_initial"), 7)
        self.assertTrue(all(r.dealer_mid == 100.0 for r in result.records))
        self.assertNotEqual(result.records[0].closing_spot, 100.0)
        self.assertEqual(result.records[0].closing_spot, result.records[0].trades[-1].price)

    def test_previous_midpoint_is_known_before_current_orders(self):
        result = run(small_config(dealer_anchor="previous_midquote"), 7)
        for previous, current in zip(result.records, result.records[1:]):
            bid = max(q.limit_price for q in previous.quotes if q.side == Side.BUY)
            ask = min(q.limit_price for q in previous.quotes if q.side == Side.SELL)
            self.assertAlmostEqual(current.dealer_mid, (bid + ask) / 2)

    def test_missing_previous_midpoint_falls_back_and_is_logged(self):
        cfg = small_config(dealer_anchor="previous_midquote")
        dealer = replace(cfg.participants[1], initial_btc=0.0)
        result = run(replace(cfg, participants=(cfg.participants[0], dealer)), 7)
        self.assertFalse(result.records[0].dealer_anchor_fallback)
        self.assertTrue(result.records[1].dealer_anchor_fallback)
        self.assertEqual(result.records[1].dealer_mid, result.records[1].opening_spot)

    def test_moving_values_use_only_known_history_and_do_not_mutate_config(self):
        cfg = small_config(fundamental_anchor="moving_average", fundamental_window=2,
                           initial_history=(90.0, 100.0))
        result = run(cfg, 7)
        first = result.records[0]
        self.assertEqual(first.fundamental_shift, -5.0)
        order = first.orders[0]
        self.assertEqual(order.limit_price, 105.0)
        self.assertAlmostEqual(order.quantity, 0.1)
        next_expected = (100.0 + first.closing_spot) / 2 - 100.0
        self.assertAlmostEqual(result.records[1].fundamental_shift, next_expected)
        self.assertEqual(cfg.participants[0].strategy.fundamental_value, 110.0)
        self.assertEqual(result, run(cfg, 7))

    def test_spectral_peak_identifies_known_period_and_constant_series(self):
        signal = [cos(2 * pi * i / 20) for i in range(400)]
        metrics = spectral_metrics(signal)
        self.assertAlmostEqual(metrics["peak_period_steps"], 20)
        self.assertGreater(metrics["peak_band_share"], 0.99)
        self.assertIsNone(spectral_metrics([0.0] * 400)["peak_period_steps"])

    def test_new_controls_preserve_accounting(self):
        for cfg in (small_config(dealer_anchor="fixed_initial"),
                    small_config(dealer_anchor="previous_midquote"),
                    small_config(fundamental_anchor="moving_average")):
            result = run(replace(cfg, fee_rate=0.01), 7)
            for record in result.records:
                self.assertAlmostEqual(sum(a.cash for a in record.accounts) + record.fees_collected, 2000.0)
                self.assertAlmostEqual(sum(a.btc for a in record.accounts), 3.0)

    def test_invalid_controls(self):
        for overrides in (dict(dealer_anchor="unknown"), dict(fundamental_anchor="unknown"),
                          dict(fundamental_window=0)):
            with self.assertRaises(ValueError):
                small_config(**overrides)

    def test_isolated_last_trade_feedback_vs_quote_anchors(self):
        cases = feedback_cases()
        self.assertEqual(cases["last_trade"].prices, (100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0))
        for name in ("fixed_initial", "previous_midquote"):
            self.assertEqual(cases[name].prices, (100.0,) + (101.0,) * 6)
        for result in cases.values():
            self.assertTrue(all(abs(r.volume_btc - 0.1) < 1e-12 for r in result.records))


if __name__ == "__main__":
    unittest.main()
