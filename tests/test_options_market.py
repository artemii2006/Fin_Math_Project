"""Tests for finmath.options.market. Run with:
    python3 -m unittest discover -s tests -p "test_options_market.py" -v
"""
import unittest

from finmath.options import OptionType, OptionContract
from finmath.options.market import (
    OptionMarketContext,
    OptionMarketSpec,
    SimpleOptionMarket,
    make_option_market,
)
from finmath.options.trading import OptionBook


class FakePortfolio:
    def __init__(self, cash=10_000.0, btc=0.0):
        self.cash = cash
        self.btc = btc


def make_ctx(step=0, time_years=0.0, spot=100.0, portfolios=None,
             closing_spot=None):
    p = portfolios or {"investor": FakePortfolio(), "mm": FakePortfolio()}
    return OptionMarketContext(
        step=step, time_years=time_years, step_years=1/365,
        spot=spot, history=(spot,),
        accounts_cash={k: v.cash for k, v in p.items()},
        option_positions={}, portfolios=p, closing_spot=closing_spot,
    )


class TestSimpleOptionMarket(unittest.TestCase):
    def _market(self, **overrides):
        params = dict(base_vol=0.25, rate=0.05, D=0.0,
                      contract_id="c", strike=105.0, expiry_years=0.5)
        params.update(overrides)
        return SimpleOptionMarket(params, OptionBook())

    def test_on_step_creates_trade_and_positions(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        res = m.on_step(make_ctx(portfolios=p))
        self.assertEqual(len(res.trades), 1)
        self.assertEqual(len(res.option_ivs), 1)
        self.assertEqual(len(res.atm_ivs), 0)  # K=105, spot=100 is not within 1% ATM
        self.assertGreater(res.option_ivs[0]["iv"], 0.25)  # ask > mid
        self.assertEqual(len(m.book.get_positions("investor")), 1)
        self.assertEqual(len(m.book.get_positions("mm")), 1)
        self.assertLess(p["investor"].cash, 10_000.0)
        self.assertGreater(p["mm"].cash, 10_000.0)

    def test_on_step_no_trade_after_expiry(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        res = m.on_step(make_ctx(time_years=0.6, portfolios=p))
        self.assertEqual(res.trades, ())
        self.assertEqual(res.atm_ivs, ())

    def test_on_step_no_trade_if_already_traded(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        m.on_step(make_ctx(portfolios=p))
        res = m.on_step(make_ctx(step=1, portfolios=p))
        self.assertEqual(res.trades, ())

    def test_on_settlement_pays_once(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        m.on_step(make_ctx(portfolios=p))
        cash_before = (p["investor"].cash, p["mm"].cash)
        reports = m.on_settlement(make_ctx(
            time_years=0.5, portfolios=p, closing_spot=115.0))
        self.assertGreater(len(reports), 0)
        # second call must not pay again
        again = m.on_settlement(make_ctx(
            time_years=0.5, portfolios=p, closing_spot=115.0))
        self.assertEqual(again, ())
        self.assertNotEqual((p["investor"].cash, p["mm"].cash), cash_before)

    def test_on_settlement_no_closing_spot_is_noop(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        m.on_step(make_ctx(portfolios=p))
        self.assertEqual(m.on_settlement(make_ctx(time_years=0.5, portfolios=p)), ())

    def test_cash_conserved(self):
        m = self._market()
        p = {"investor": FakePortfolio(), "mm": FakePortfolio()}
        m.on_step(make_ctx(portfolios=p))
        m.on_settlement(make_ctx(
            time_years=0.5, portfolios=p, closing_spot=115.0))
        total = sum(x.cash for x in p.values()) + m.book.fees_collected
        self.assertAlmostEqual(total, 20_000.0)


class TestSpec(unittest.TestCase):
    def test_spec_is_constructible(self):
        spec = OptionMarketSpec(factory="finmath.options.market:make_option_market",
                                parameters_json='{"base_vol": 0.25}')
        self.assertIn("make_option_market", spec.factory)


if __name__ == "__main__":
    unittest.main()
