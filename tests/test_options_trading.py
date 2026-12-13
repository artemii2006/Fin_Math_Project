"""Tests for finmath.options.trading. Run with:
    python3 -m unittest discover -s tests -p "test_options_trading.py" -v
"""
import unittest

from finmath.options import OptionType, OptionContract, black_scholes_price
from finmath.options.trading import (
    OptionBook, OptionTrade, atm_implied_vol, option_fee,
)


class FakePortfolio:
    """Minimal stand-in for finmath.market.Portfolio (cash + btc only)."""
    def __init__(self, cash, btc=0.0):
        self.cash = cash
        self.btc = btc


def contract(cid="c", ot=OptionType.CALL, K=100.0, expiry=1.0, multiplier=1.0):
    return OptionContract(cid, ot, K, expiry_years=expiry, multiplier=multiplier)


class TestTrade(unittest.TestCase):
    def test_total_premium(self):
        t = OptionTrade(0, "a", "b", contract(), 2.0, 5.0, 0.0)
        self.assertAlmostEqual(t.total_premium, 10.0)

    def test_total_premium_zero_fee(self):
        t = OptionTrade(0, "a", "b", contract(), 1.5, 4.0)
        self.assertAlmostEqual(t.total_premium, 6.0)
        self.assertEqual(t.fee, 0.0)


class TestBook(unittest.TestCase):
    def _setup(self):
        book = OptionBook()
        p = {"inv": FakePortfolio(1000.0), "mm": FakePortfolio(1000.0)}
        return book, p

    def test_apply_trade_transfers_premium_and_positions(self):
        book, p = self._setup()
        t = OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, 0.0)
        book.apply_trade(t, p, iv_for_book=0.25)
        self.assertAlmostEqual(p["inv"].cash, 990.0)
        self.assertAlmostEqual(p["mm"].cash, 1010.0)
        self.assertEqual(book.get_positions("inv")[0].quantity, +1.0)
        self.assertEqual(book.get_positions("mm")[0].quantity, -1.0)
        self.assertEqual(book.get_positions("inv")[0].current_iv, 0.25)
        self.assertEqual(book.fees_collected, 0.0)

    def test_fee_is_collected_not_destroyed(self):
        book, p = self._setup()
        t = OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, 0.5)
        book.apply_trade(t, p, iv_for_book=0.25)
        self.assertAlmostEqual(book.fees_collected, 0.5)
        # sum(cash) + fees_collected must equal initial total
        total = sum(x.cash for x in p.values()) + book.fees_collected
        self.assertAlmostEqual(total, 2000.0)

    def test_buyer_must_afford_premium_plus_fee(self):
        book, p = self._setup()
        p["inv"].cash = 5.0
        with self.assertRaises(ValueError):
            book.apply_trade(
                OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, 0.5),
                p, iv_for_book=0.25)

    def test_negative_fee_rejected(self):
        book, p = self._setup()
        with self.assertRaises(ValueError):
            book.apply_trade(
                OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, -0.1),
                p, iv_for_book=0.25)

    def test_delta_btc_short_call_is_negative(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, 0.0),
            p, iv_for_book=0.2)
        d = book.delta_btc("mm", S=100.0, now_years=0.0, r=0.05)
        self.assertLess(d, 0.0)

    def test_delta_btc_long_call_is_positive(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(), 1.0, 10.0, 0.0),
            p, iv_for_book=0.2)
        d = book.delta_btc("inv", S=100.0, now_years=0.0, r=0.05)
        self.assertGreater(d, 0.0)

    def test_settle_expired_call_itm(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(K=100.0), 2.0, 5.0, 0.0),
            p, iv_for_book=0.25)
        reports = book.settle_expired(now_years=1.0, S_T=110.0, portfolios=p)
        # 2 long calls, intrinsic 10 -> investor +20, MM -20
        self.assertAlmostEqual(p["inv"].cash, 1000.0 - 10.0 + 20.0)
        self.assertAlmostEqual(p["mm"].cash, 1000.0 + 10.0 - 20.0)
        self.assertEqual(len(reports), 2)
        for r in reports:
            self.assertAlmostEqual(r["intrinsic"], 10.0)

    def test_settle_expired_call_otm(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(K=100.0), 1.0, 5.0, 0.0),
            p, iv_for_book=0.25)
        book.settle_expired(now_years=1.0, S_T=90.0, portfolios=p)
        self.assertAlmostEqual(p["inv"].cash, 995.0)
        self.assertAlmostEqual(p["mm"].cash, 1005.0)

    def test_settle_expired_put_itm(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm",
                        contract(ot=OptionType.PUT, K=100.0), 1.0, 5.0, 0.0),
            p, iv_for_book=0.25)
        book.settle_expired(now_years=1.0, S_T=90.0, portfolios=p)
        self.assertAlmostEqual(p["inv"].cash, 1000.0 - 5.0 + 10.0)
        self.assertAlmostEqual(p["mm"].cash, 1000.0 + 5.0 - 10.0)

    def test_settle_keeps_live_positions(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(expiry=2.0), 1.0, 5.0, 0.0),
            p, iv_for_book=0.25)
        book.settle_expired(now_years=1.0, S_T=110.0, portfolios=p)
        self.assertEqual(len(book.get_positions("inv")), 1)
        self.assertEqual(len(book.get_positions("mm")), 1)

    def test_settle_cash_conserved(self):
        book, p = self._setup()
        book.apply_trade(
            OptionTrade(0, "inv", "mm", contract(K=100.0), 2.0, 5.0, 0.1),
            p, iv_for_book=0.25)
        book.settle_expired(now_years=1.0, S_T=110.0, portfolios=p)
        total = sum(x.cash for x in p.values()) + book.fees_collected
        self.assertAlmostEqual(total, 2000.0)


class TestFee(unittest.TestCase):
    def test_fee_fraction(self):
        self.assertAlmostEqual(option_fee(10.0, 0.01), 0.1)
        self.assertEqual(option_fee(10.0, 0.0), 0.0)

    def test_invalid_fee_rate(self):
        with self.assertRaises(ValueError):
            option_fee(10.0, -0.01)
        with self.assertRaises(ValueError):
            option_fee(10.0, 1.0)


class TestATMIV(unittest.TestCase):
    def test_round_trip(self):
        S = K = 100.0
        T, r, sigma = 1.0, 0.05, 0.25
        premium = black_scholes_price(S, K, T, r, sigma, OptionType.CALL)
        iv = atm_implied_vol(S, K, T, r, premium, OptionType.CALL)
        self.assertAlmostEqual(iv, sigma, places=8)


if __name__ == "__main__":
    unittest.main()