"""Tests for finmath.options.hedge. Run with:
    python3 -m unittest discover -s tests -p "test_options_hedge.py" -v
"""
import unittest

from finmath.options.hedge import (
    HedgePlan,
    compute_limit_price,
    plan_hedge,
    to_order_args,
)


class TestPlanHedge(unittest.TestCase):
    def test_buy_when_option_delta_is_negative(self):
        plan = plan_hedge(option_delta_btc=-0.6, current_btc=0.1)
        self.assertAlmostEqual(plan.target_btc, 0.6)
        self.assertAlmostEqual(plan.change_btc, 0.5)
        self.assertFalse(plan.is_noop)
        args = to_order_args(plan, 101.0, "trader2")
        self.assertEqual(args[0], "trader2")
        self.assertEqual(args[1], "BUY")
        self.assertAlmostEqual(args[2], 0.5)
        self.assertEqual(args[3], 101.0)

    def test_sell_when_option_delta_is_positive(self):
        plan = plan_hedge(option_delta_btc=+0.4, current_btc=0.1)
        self.assertAlmostEqual(plan.target_btc, -0.4)
        self.assertAlmostEqual(plan.change_btc, -0.5)
        args = to_order_args(plan, 99.0, "trader2")
        self.assertEqual(args[1], "SELL")
        self.assertAlmostEqual(args[2], 0.5)

    def test_noop_when_already_flat(self):
        plan = plan_hedge(option_delta_btc=0.3, current_btc=-0.3)
        self.assertTrue(plan.is_noop)
        self.assertIsNone(to_order_args(plan, 100.0, "trader2"))

    def test_noop_when_current_matches_target(self):
        plan = plan_hedge(option_delta_btc=-0.5, current_btc=0.5)
        self.assertTrue(plan.is_noop)

    def test_dust_suppression(self):
        plan = plan_hedge(option_delta_btc=0.2, current_btc=-0.20005,
                          min_change_btc=1e-3)
        self.assertTrue(plan.is_noop)
        plan2 = plan_hedge(option_delta_btc=0.2, current_btc=-0.20005)
        self.assertFalse(plan2.is_noop)

    def test_negative_min_change_raises(self):
        with self.assertRaises(ValueError):
            plan_hedge(0.0, 0.0, min_change_btc=-1.0)


class TestLimitPrice(unittest.TestCase):
    def test_buy_above_mid(self):
        price = compute_limit_price(100.0, +1, half_spread_bps=10, slippage_bps=5)
        self.assertGreater(price, 100.0)
        self.assertAlmostEqual(price, 100.15, places=10)

    def test_sell_below_mid(self):
        price = compute_limit_price(100.0, -1, half_spread_bps=10, slippage_bps=5)
        self.assertLess(price, 100.0)
        self.assertAlmostEqual(price, 99.85, places=10)

    def test_zero_bps_returns_mid(self):
        self.assertEqual(compute_limit_price(100.0, +1, 0, 0), 100.0)
        self.assertEqual(compute_limit_price(100.0, -1, 0, 0), 100.0)

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            compute_limit_price(100.0, 0, 10, 5)
        with self.assertRaises(ValueError):
            compute_limit_price(100.0, +2, 10, 5)

    def test_invalid_mid_or_bps(self):
        with self.assertRaises(ValueError):
            compute_limit_price(0.0, +1, 10, 5)
        with self.assertRaises(ValueError):
            compute_limit_price(-100.0, +1, 10, 5)
        with self.assertRaises(ValueError):
            compute_limit_price(100.0, +1, -10, 5)


class TestToOrderArgs(unittest.TestCase):
    def test_empty_trader_id(self):
        plan = plan_hedge(0.1, 0.0)
        with self.assertRaises(ValueError):
            to_order_args(plan, 100.0, "")

    def test_nonpositive_limit_for_nonzero_change(self):
        plan = plan_hedge(0.1, 0.0)
        with self.assertRaises(ValueError):
            to_order_args(plan, 0.0, "trader2")
        with self.assertRaises(ValueError):
            to_order_args(plan, -1.0, "trader2")

    def test_quantity_is_always_positive(self):
        for delta in (-0.5, -0.1, 0.1, 0.5):
            with self.subTest(delta=delta):
                plan = plan_hedge(delta, 0.0)
                args = to_order_args(plan, 100.0, "trader2")
                if args is not None:
                    self.assertGreater(args[2], 0.0)

    def test_partial_fill_replanning(self):
        # Requested 0.5, engine filled 0.25, actual = 0.35.
        plan = plan_hedge(option_delta_btc=-0.6, current_btc=0.1)
        self.assertAlmostEqual(plan.change_btc, 0.5)
        next_plan = plan_hedge(option_delta_btc=-0.6, current_btc=0.35)
        self.assertAlmostEqual(next_plan.change_btc, 0.25)
        self.assertFalse(next_plan.is_noop)


if __name__ == "__main__":
    unittest.main()