"""Accounting and execution checks. Generated with OpenAI Codex, 2026-12-11."""

import unittest

from finmath.market import Market, Order, Portfolio, Side


class MarketTests(unittest.TestCase):
    def market(self, fee=0.0):
        return Market({
            "investor": Portfolio(1000.0, 2.0),
            "dealer_a": Portfolio(1000.0, 5.0),
            "dealer_b": Portfolio(1000.0, 5.0),
        }, initial_spot=100.0, fee_rate=fee)

    def test_best_price_partial_fill_and_quote_depletion(self):
        m = self.market()
        m.begin_step([
            Order("dealer_a", Side.SELL, 1.0, 102.0),
            Order("dealer_b", Side.SELL, 0.5, 101.0),
        ])
        fills = m.execute(Order("investor", Side.BUY, 2.0, 102.0))
        self.assertEqual([(t.price, t.quantity) for t in fills],
                         [(101.0, 0.5), (102.0, 1.0)])
        self.assertEqual(m.execute(Order("investor", Side.BUY, 1.0, 102.0)), [])
        self.assertEqual(m.spot, 102.0)
        self.assertAlmostEqual(m.portfolios["investor"].cash, 847.5)

    def test_conservation_with_fees_in_both_directions(self):
        for side in Side:
            with self.subTest(side=side):
                m = self.market(fee=0.01)
                opposite = Side.SELL if side == Side.BUY else Side.BUY
                m.begin_step([Order("dealer_a", opposite, 1.0, 100.0)])
                m.execute(Order("investor", side, 1.0, 100.0))
                self.assertAlmostEqual(sum(p.cash for p in m.portfolios.values())
                                       + m.fees_collected, 3000.0)
                self.assertAlmostEqual(sum(p.btc for p in m.portfolios.values()), 12.0)
                self.assertAlmostEqual(m.fees_collected, 1.0)
                investor = m.portfolios["investor"]
                self.assertAlmostEqual(investor.cash, 899.0 if side == Side.BUY else 1099.0)

    def test_cash_limit_includes_buyer_fee(self):
        m = self.market(fee=0.01)
        m.portfolios["investor"].cash = 50.5
        m.begin_step([Order("dealer_a", Side.SELL, 2.0, 100.0)])
        fills = m.execute(Order("investor", Side.BUY, 2.0, 100.0))
        self.assertAlmostEqual(fills[0].quantity, 0.5)
        self.assertAlmostEqual(m.portfolios["investor"].cash, 0.0)

    def test_inventory_and_passive_buyer_cash_limits(self):
        m = self.market()
        m.portfolios["dealer_a"].cash = 50.0
        m.begin_step([Order("dealer_a", Side.BUY, 10.0, 100.0)])
        fills = m.execute(Order("investor", Side.SELL, 10.0, 100.0))
        self.assertEqual(fills[0].quantity, 0.5)
        m.begin_step([Order("dealer_b", Side.BUY, 10.0, 100.0)])
        fills = m.execute(Order("investor", Side.SELL, 10.0, 100.0))
        self.assertEqual(fills[0].quantity, 1.5)
        self.assertEqual(m.portfolios["investor"].btc, 0.0)

    def test_limit_no_self_trade_and_quote_expiry(self):
        m = self.market()
        m.begin_step([
            Order("investor", Side.SELL, 1.0, 90.0),
            Order("dealer_a", Side.SELL, 1.0, 102.0),
        ])
        self.assertEqual(m.execute(Order("investor", Side.BUY, 1.0, 101.0)), [])
        self.assertEqual(m.spot, 100.0)
        m.begin_step([])
        self.assertEqual(m.execute(Order("investor", Side.BUY, 1.0, 110.0)), [])

    def test_equal_prices_follow_quote_insertion_order(self):
        m = self.market()
        m.begin_step([Order(t, Side.SELL, 1.0, 100.0)
                      for t in ("dealer_b", "dealer_a")])
        fill = m.execute(Order("investor", Side.BUY, 1.0, 100.0))[0]
        self.assertEqual(fill.seller_id, "dealer_b")

    def test_invalid_inputs(self):
        for quantity in (0.0, -1.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Order("investor", Side.BUY, quantity, 100.0)
        with self.assertRaises(ValueError):
            Portfolio(-1.0, 0.0)
        with self.assertRaises(RuntimeError):
            self.market().execute(Order("investor", Side.BUY, 1.0, 100.0))


if __name__ == "__main__":
    unittest.main()
