"""Dealer pricing, depth budgets and actual inventory feedback.

Implementation generated with OpenAI Codex, 2026-12-11.
"""

import unittest

from finmath.agents import SpotDealer
from finmath.market import Market, Order, Portfolio, Side


class DealerTests(unittest.TestCase):
    def dealer(self, **overrides):
        params = dict(trader_id="d", target_btc=2.0, half_spread=1.0,
                      inventory_sensitivity=2.0, level_sizes=(0.5,))
        params.update(overrides)
        return SpotDealer(**params)

    def test_inventory_shifts_both_quotes_and_preserves_spread(self):
        for btc, expected in ((1.0, (101.0, 103.0)),
                              (2.0, (99.0, 101.0)), (3.0, (97.0, 99.0))):
            with self.subTest(btc=btc):
                portfolio = Portfolio(1000.0, btc)
                quotes = self.dealer().make_quotes(100.0, portfolio)
                self.assertEqual(tuple(q.limit_price for q in quotes), expected)
                self.assertEqual(quotes[1].limit_price - quotes[0].limit_price, 2.0)
                self.assertEqual(portfolio, Portfolio(1000.0, btc))

    def test_ladder_prices_and_shared_cash_inventory_budgets(self):
        dealer = self.dealer(level_sizes=(0.5, 1.0), level_spacing=1.0)
        # Neutral inventory at 2 BTC; limited cash spans multiple bids.
        quotes = dealer.make_quotes(100.0, Portfolio(60.0, 2.0))
        bids = [q for q in quotes if q.side == Side.BUY]
        asks = [q for q in quotes if q.side == Side.SELL]
        self.assertEqual([q.limit_price for q in bids], [99.0, 98.0])
        self.assertEqual([q.limit_price for q in asks], [101.0, 102.0])
        self.assertAlmostEqual(sum(q.quantity * q.limit_price for q in bids), 60.0)
        self.assertAlmostEqual(bids[1].quantity, 10.5 / 98.0)
        quotes = dealer.make_quotes(100.0, Portfolio(1000.0, 0.6))
        asks = [q for q in quotes if q.side == Side.SELL]
        self.assertAlmostEqual(sum(q.quantity for q in asks), 0.6)

    def test_missing_cash_or_btc_removes_only_unfunded_side(self):
        quotes = self.dealer().make_quotes(100.0, Portfolio(0.0, 2.0))
        self.assertEqual([q.side for q in quotes], [Side.SELL])
        quotes = self.dealer().make_quotes(100.0, Portfolio(1000.0, 0.0))
        self.assertEqual([q.side for q in quotes], [Side.BUY])
        self.assertEqual(self.dealer().make_quotes(100.0, Portfolio(0.0, 0.0)), [])

    def test_real_fills_change_next_quotes_in_correct_direction(self):
        for side, expected_btc, expected_prices in (
            (Side.SELL, 2.5, (98.0, 100.0)),
            (Side.BUY, 1.5, (100.0, 102.0)),
        ):
            with self.subTest(side=side):
                dealer = self.dealer()
                m = Market({"d": Portfolio(1000.0, 2.0),
                            "i": Portfolio(1000.0, 1.0)}, 100.0, 0.01)
                m.begin_step(dealer.make_quotes(100.0, m.portfolios["d"]))
                price = 99.0 if side == Side.SELL else 101.0
                self.assertEqual(len(m.execute(Order("i", side, 0.5, price))), 1)
                self.assertEqual(m.portfolios["d"].btc, expected_btc)
                quotes = dealer.make_quotes(100.0, m.portfolios["d"])
                self.assertEqual(tuple(q.limit_price for q in quotes), expected_prices)
                # Generating new quotes does not implicitly replace posted ones.
                self.assertEqual(m.step, 0)
                m.begin_step(quotes)
                self.assertEqual(m.step, 1)
                self.assertAlmostEqual(sum(p.cash for p in m.portfolios.values())
                                       + m.fees_collected, 2000.0)
                self.assertAlmostEqual(sum(p.btc for p in m.portfolios.values()), 3.0)

    def test_large_order_walks_generated_ladder(self):
        m = Market({"d": Portfolio(1000.0, 2.0), "i": Portfolio(1000.0, 1.0)}, 100.0)
        dealer = self.dealer(level_sizes=(0.25, 0.5), level_spacing=1.0)
        m.begin_step(dealer.make_quotes(100.0, m.portfolios["d"]))
        trades = m.execute(Order("i", Side.BUY, 0.6, 102.0))
        self.assertEqual([t.price for t in trades], [101.0, 102.0])
        self.assertAlmostEqual(sum(t.quantity for t in trades), 0.6)
        self.assertAlmostEqual(trades[0].quantity, 0.25)
        self.assertAlmostEqual(trades[1].quantity, 0.35)

    def test_invalid_parameters_and_nonpositive_quote_prices(self):
        for params in (dict(half_spread=0.0), dict(inventory_sensitivity=-1.0),
                       dict(target_btc=-1.0), dict(level_sizes=()),
                       dict(level_sizes=(0.0,)), dict(level_spacing=-1.0)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.dealer(**params)
        with self.assertRaises(ValueError):
            self.dealer().make_quotes(1.0, Portfolio(1000.0, 2.0))


if __name__ == "__main__":
    unittest.main()
