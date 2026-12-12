"""Strategy decisions and market integration. OpenAI Codex, 2026-12-11."""

import unittest

from finmath.agents import Fundamentalist, TrendFollower
from finmath.market import Market, Order, Portfolio, Side


class AgentTests(unittest.TestCase):
    def test_fundamentalist_direction_size_and_no_signal(self):
        agent = Fundamentalist("f", 110.0, 0.02, 0.5)
        p = Portfolio(1000.0, 2.0)
        buy = agent.make_order([100.0], p)
        sell = agent.make_order([120.0], p)
        self.assertEqual(buy.side, Side.BUY)
        self.assertAlmostEqual(buy.quantity, 0.2)
        self.assertEqual(buy.limit_price, 110.0)
        self.assertEqual(sell.side, Side.SELL)
        self.assertAlmostEqual(sell.quantity, 0.2)
        self.assertIsNone(agent.make_order([110.0], p))

    def test_order_cap_and_portfolio_are_not_changed_by_decision(self):
        agent = Fundamentalist("f", 110.0, 0.1, 0.5)
        p = Portfolio(1000.0, 2.0)
        history = [100.0]
        self.assertEqual(agent.make_order(history, p).quantity, 0.5)
        self.assertEqual(p, Portfolio(1000.0, 2.0))
        self.assertEqual(history, [100.0])

    def test_buy_budget_includes_fee_at_limit_price(self):
        agent = Fundamentalist("f", 110.0, 0.02, 0.5)
        order = agent.make_order([100.0], Portfolio(11.11, 0.0), fee_rate=0.01)
        self.assertAlmostEqual(order.quantity, 0.1)

    def test_no_borrowing_or_short_selling(self):
        fundamentalist = Fundamentalist("f", 110.0, 0.02, 0.5)
        self.assertIsNone(fundamentalist.make_order([100.0], Portfolio(0.0, 1.0)))
        self.assertIsNone(fundamentalist.make_order([120.0], Portfolio(100.0, 0.0)))
        sell = fundamentalist.make_order([120.0], Portfolio(100.0, 0.05))
        self.assertEqual(sell.quantity, 0.05)
        trend = TrendFollower("t", 0.1, 1, 0.02)
        self.assertIsNone(trend.make_order([100.0, 101.0], Portfolio(0.0, 1.0)))
        self.assertIsNone(trend.make_order([101.0, 100.0], Portfolio(100.0, 0.0)))

    def test_trend_lookback_uses_correct_endpoints(self):
        agent = TrendFollower("t", 0.1, 2, 0.02)
        p = Portfolio(1000.0, 2.0)
        # Last interval falls, but the specified two-interval trend rises.
        order = agent.make_order([100.0, 105.0, 102.0], p)
        self.assertEqual(order.side, Side.BUY)
        self.assertEqual(order.quantity, 0.1)
        self.assertAlmostEqual(order.limit_price, 104.04)
        order = agent.make_order([104.0, 102.0, 100.0], p)
        self.assertEqual(order.side, Side.SELL)
        self.assertEqual(order.limit_price, 98.0)

    def test_trend_waits_for_history_and_ignores_flat_trend(self):
        agent = TrendFollower("t", 0.1, 2, 0.02)
        p = Portfolio(1000.0, 2.0)
        self.assertIsNone(agent.make_order([100.0, 102.0], p))
        self.assertIsNone(agent.make_order([100.0, 105.0, 100.0], p))

    def test_agents_execute_on_same_known_history(self):
        m = Market({"f": Portfolio(1000.0, 1.0), "t": Portfolio(1000.0, 1.0),
                    "dealer": Portfolio(1000.0, 5.0)}, 100.0, 0.01)
        m.begin_step([Order("dealer", Side.BUY, 1.0, 99.0),
                      Order("dealer", Side.SELL, 1.0, 101.0)])
        history = (104.0, 102.0, 100.0)
        orders = [Fundamentalist("f", 110.0, 0.02, 0.5).make_order(history, m.portfolios["f"], m.fee_rate),
                  TrendFollower("t", 0.1, 2, 0.02).make_order(history, m.portfolios["t"], m.fee_rate)]
        fills = [m.execute(order)[0] for order in orders]
        self.assertEqual([t.price for t in fills], [101.0, 99.0])
        self.assertAlmostEqual(m.portfolios["f"].cash, 979.598)
        self.assertAlmostEqual(m.portfolios["t"].cash, 1009.801)
        self.assertAlmostEqual(sum(p.cash for p in m.portfolios.values()) + m.fees_collected, 3000.0)
        self.assertAlmostEqual(sum(p.btc for p in m.portfolios.values()), 7.0)

    def test_signal_does_not_guarantee_execution(self):
        m = Market({"f": Portfolio(1000.0, 1.0), "d": Portfolio(1000.0, 1.0)}, 100.0)
        m.begin_step([Order("d", Side.SELL, 1.0, 111.0)])
        order = Fundamentalist("f", 110.0, 0.02, 0.5).make_order([100.0], m.portfolios["f"])
        self.assertEqual(m.execute(order), [])
        self.assertEqual(m.portfolios["f"], Portfolio(1000.0, 1.0))

    def test_invalid_strategy_configuration_and_inputs(self):
        with self.assertRaises(ValueError):
            Fundamentalist("f", -1.0, 0.02, 0.5)
        with self.assertRaises(ValueError):
            TrendFollower("t", 0.1, 0, 0.02)
        with self.assertRaises(ValueError):
            TrendFollower("t", 0.1, 2, 1.0)
        agent = Fundamentalist("f", 110.0, 0.02, 0.5)
        with self.assertRaises(ValueError):
            agent.make_order([], Portfolio(100.0, 1.0))
        with self.assertRaises(ValueError):
            agent.make_order([100.0], Portfolio(100.0, 1.0), fee_rate=-0.1)


if __name__ == "__main__":
    unittest.main()
