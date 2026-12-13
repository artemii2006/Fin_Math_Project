"""Tests for finmath.options.positions. Run with:
    python3 -m unittest discover -s tests -p "test_options_positions.py" -v
"""
import unittest

from finmath.options import OptionType
from finmath.options.positions import (
    OptionContract,
    OptionPosition,
    portfolio_delta_btc,
    position_delta_btc,
    position_payoff_usd,
)


def make_call(strike=100.0, expiry=1.0, multiplier=1.0, contract_id="c"):
    return OptionContract(
        id=contract_id,
        option_type=OptionType.CALL,
        strike=strike,
        expiry_years=expiry,
        multiplier=multiplier,
    )


def make_put(strike=100.0, expiry=1.0, multiplier=1.0, contract_id="p"):
    return OptionContract(
        id=contract_id,
        option_type=OptionType.PUT,
        strike=strike,
        expiry_years=expiry,
        multiplier=multiplier,
    )


class TestContractValidation(unittest.TestCase):
    def test_valid_contract(self):
        c = make_call()
        self.assertEqual(c.id, "c")
        self.assertEqual(c.multiplier, 1.0)

    def test_invalid_contracts(self):
        with self.assertRaises(ValueError):
            OptionContract("", OptionType.CALL, 100.0, 1.0)
        with self.assertRaises(ValueError):
            OptionContract("c", "call", 100.0, 1.0)  # not enum member
        with self.assertRaises(ValueError):
            OptionContract("c", OptionType.CALL, 0.0, 1.0)
        with self.assertRaises(ValueError):
            OptionContract("c", OptionType.CALL, 100.0, 0.0)
        with self.assertRaises(ValueError):
            OptionContract("c", OptionType.CALL, 100.0, 1.0, multiplier=0.0)

    def test_expiry_helpers(self):
        c = make_call(expiry=1.0)
        self.assertFalse(c.is_expired(0.5))
        self.assertTrue(c.is_expired(1.0))
        self.assertTrue(c.is_expired(1.5))
        self.assertAlmostEqual(c.time_to_expiry(0.5), 0.5)
        self.assertEqual(c.time_to_expiry(2.0), 0.0)


class TestPositionDelta(unittest.TestCase):
    def setUp(self):
        self.S = 100.0
        self.r = 0.05
        self.iv = 0.20

    def test_long_call_positive_delta(self):
        pos = OptionPosition(make_call(), quantity=1.0, current_iv=self.iv)
        d = position_delta_btc(pos, self.S, now_years=0.0, r=self.r)
        self.assertGreater(d, 0.0)
        self.assertLess(d, 1.0)  # delta of a call is in (0, 1)

    def test_short_call_negative_delta(self):
        pos = OptionPosition(make_call(), quantity=-1.0, current_iv=self.iv)
        d = position_delta_btc(pos, self.S, now_years=0.0, r=self.r)
        self.assertLess(d, 0.0)

    def test_long_put_negative_delta(self):
        pos = OptionPosition(make_put(), quantity=1.0, current_iv=self.iv)
        d = position_delta_btc(pos, self.S, now_years=0.0, r=self.r)
        self.assertLess(d, 0.0)
        self.assertGreater(d, -1.0)  # delta of a put is in (-1, 0)

    def test_short_put_positive_delta(self):
        pos = OptionPosition(make_put(), quantity=-1.0, current_iv=self.iv)
        d = position_delta_btc(pos, self.S, now_years=0.0, r=self.r)
        self.assertGreater(d, 0.0)

    def test_multiplier_scales_delta(self):
        pos1 = OptionPosition(make_call(multiplier=1.0), quantity=1.0, current_iv=self.iv)
        pos10 = OptionPosition(make_call(multiplier=10.0), quantity=1.0, current_iv=self.iv)
        d1 = position_delta_btc(pos1, self.S, now_years=0.0, r=self.r)
        d10 = position_delta_btc(pos10, self.S, now_years=0.0, r=self.r)
        self.assertAlmostEqual(d10, 10.0 * d1, places=10)

    def test_expired_contributes_zero(self):
        pos = OptionPosition(make_call(expiry=1.0), quantity=1.0, current_iv=self.iv)
        d = position_delta_btc(pos, self.S, now_years=1.0, r=self.r)
        self.assertEqual(d, 0.0)
        d_after = position_delta_btc(pos, self.S, now_years=1.5, r=self.r)
        self.assertEqual(d_after, 0.0)


class TestPortfolioDelta(unittest.TestCase):
    def test_sum_of_positions(self):
        S, r, iv = 100.0, 0.05, 0.20
        positions = [
            OptionPosition(make_call(strike=100.0, contract_id="c1"), quantity=+2.0, current_iv=iv),
            OptionPosition(make_put(strike=100.0, contract_id="p1"), quantity=-1.0, current_iv=iv),
        ]
        total = portfolio_delta_btc(positions, S, now_years=0.0, r=r)
        # Long 2 calls (delta ~ 0.6 each) minus 1 short put (delta ~ -0.4 each)
        # = ~ 2*0.6 - 1*(-0.4) = 1.6
        self.assertGreater(total, 1.0)
        self.assertLess(total, 2.0)

    def test_empty_portfolio(self):
        self.assertEqual(portfolio_delta_btc([], 100.0, 0.0, 0.05), 0.0)

    def test_expired_all_zero(self):
        positions = [
            OptionPosition(make_call(expiry=1.0, contract_id="c"), quantity=1.0, current_iv=0.2),
            OptionPosition(make_put(expiry=1.0, contract_id="p"), quantity=1.0, current_iv=0.2),
        ]
        total = portfolio_delta_btc(positions, 100.0, now_years=2.0, r=0.05)
        self.assertEqual(total, 0.0)


class TestPayoff(unittest.TestCase):
    def test_long_call_itm(self):
        pos = OptionPosition(make_call(strike=100.0), quantity=1.0, current_iv=0.2)
        self.assertAlmostEqual(position_payoff_usd(pos, S_T=110.0), 10.0)

    def test_long_call_otm(self):
        pos = OptionPosition(make_call(strike=100.0), quantity=1.0, current_iv=0.2)
        self.assertEqual(position_payoff_usd(pos, S_T=90.0), 0.0)

    def test_long_put_itm(self):
        pos = OptionPosition(make_put(strike=100.0), quantity=1.0, current_iv=0.2)
        self.assertAlmostEqual(position_payoff_usd(pos, S_T=90.0), 10.0)

    def test_short_call_pays_out(self):
        pos = OptionPosition(make_call(strike=100.0), quantity=-1.0, current_iv=0.2)
        self.assertAlmostEqual(position_payoff_usd(pos, S_T=110.0), -10.0)

    def test_short_put_pays_out(self):
        pos = OptionPosition(make_put(strike=100.0), quantity=-1.0, current_iv=0.2)
        self.assertAlmostEqual(position_payoff_usd(pos, S_T=90.0), -10.0)

    def test_multiplier_applies_to_payoff(self):
        pos = OptionPosition(make_call(strike=100.0, multiplier=10.0), quantity=1.0, current_iv=0.2)
        self.assertAlmostEqual(position_payoff_usd(pos, S_T=110.0), 100.0)


if __name__ == "__main__":
    unittest.main()