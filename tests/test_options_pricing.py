"""Tests for finmath.options.pricing. Run with:
    python3 -m unittest discover -s tests -p "test_options_pricing.py" -v
"""
import math
import unittest

from finmath.options import (
    OptionType,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
)
from finmath.options.pricing import norm_cdf


class TestBlackScholesReference(unittest.TestCase):
    """Reference values from Hull, ch. 15. Detects sign/formula errors."""

    def test_reference_call_and_put(self):
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.20
        call = black_scholes_price(S, K, T, r, sigma, OptionType.CALL)
        put = black_scholes_price(S, K, T, r, sigma, OptionType.PUT)
        self.assertAlmostEqual(call, 10.4506, places=4)
        self.assertAlmostEqual(put, 5.5735, places=4)

    def test_reference_delta_gamma_vega(self):
        g = black_scholes_greeks(100.0, 100.0, 1.0, 0.05, 0.20, OptionType.CALL)
        self.assertAlmostEqual(g.delta, 0.6368, places=4)
        self.assertAlmostEqual(g.gamma, 0.018762, places=5)
        self.assertAlmostEqual(g.vega, 37.524, places=2)
        self.assertLess(g.theta, 0.0)

    def test_expiry_returns_intrinsic(self):
        self.assertEqual(
            black_scholes_price(110.0, 100.0, 0.0, 0.05, 0.20, OptionType.CALL), 10.0)
        self.assertEqual(
            black_scholes_price(90.0, 100.0, 0.0, 0.05, 0.20, OptionType.PUT), 10.0)
        self.assertEqual(
            black_scholes_price(90.0, 100.0, 0.0, 0.05, 0.20, OptionType.CALL), 0.0)
        self.assertEqual(
            black_scholes_price(110.0, 100.0, 0.0, 0.05, 0.20, OptionType.PUT), 0.0)


class TestPutCallParity(unittest.TestCase):
    """C - P = S*e^{-qT} - K*e^{-rT}. Holds for any S, K, T, r, sigma, q."""

    def test_parity_with_dividend(self):
        S, K, T, r, q, sigma = 100.0, 105.0, 0.75, 0.03, 0.01, 0.30
        c = black_scholes_price(S, K, T, r, sigma, OptionType.CALL, q)
        p = black_scholes_price(S, K, T, r, sigma, OptionType.PUT, q)
        self.assertAlmostEqual(c - p, S * math.exp(-q * T) - K * math.exp(-r * T), places=10)

    def test_parity_multiple_strikes(self):
        S, T, r, sigma = 100.0, 0.5, 0.04, 0.25
        for K in (80.0, 95.0, 100.0, 110.0, 130.0):
            with self.subTest(K=K):
                c = black_scholes_price(S, K, T, r, sigma, OptionType.CALL)
                p = black_scholes_price(S, K, T, r, sigma, OptionType.PUT)
                self.assertAlmostEqual(c - p, S - K * math.exp(-r * T), places=10)


class TestGreeksVsFiniteDifferences(unittest.TestCase):
    """Analytical Greeks must match central finite differences of the price."""

    def setUp(self):
        self.S, self.K, self.T, self.r, self.sigma = 100.0, 105.0, 0.5, 0.03, 0.25
        self.h_S = 1e-2
        self.h_sig = 1e-4
        self.h_T = 1e-4

    def _greeks(self, ot):
        return black_scholes_greeks(
            self.S, self.K, self.T, self.r, self.sigma, ot)

    def _price(self, S=None, T=None, sigma=None, ot=OptionType.CALL):
        return black_scholes_price(
            S if S is not None else self.S,
            self.K,
            T if T is not None else self.T,
            self.r,
            sigma if sigma is not None else self.sigma,
            ot,
        )

    def test_delta_matches_fd(self):
        for ot in (OptionType.CALL, OptionType.PUT):
            with self.subTest(ot=ot):
                fd = (self._price(S=self.S + self.h_S, ot=ot)
                      - self._price(S=self.S - self.h_S, ot=ot)) / (2 * self.h_S)
                self.assertAlmostEqual(self._greeks(ot).delta, fd, places=5)

    def test_gamma_matches_fd(self):
        for ot in (OptionType.CALL, OptionType.PUT):
            with self.subTest(ot=ot):
                fd = (self._price(S=self.S + self.h_S, ot=ot)
                      - 2 * self._price(ot=ot)
                      + self._price(S=self.S - self.h_S, ot=ot)) / (self.h_S ** 2)
                self.assertAlmostEqual(self._greeks(ot).gamma, fd, places=4)

    def test_vega_matches_fd(self):
        for ot in (OptionType.CALL, OptionType.PUT):
            with self.subTest(ot=ot):
                fd = (self._price(sigma=self.sigma + self.h_sig, ot=ot)
                      - self._price(sigma=self.sigma - self.h_sig, ot=ot)) / (2 * self.h_sig)
                self.assertAlmostEqual(self._greeks(ot).vega, fd, places=4)

    def test_theta_matches_fd(self):
        for ot in (OptionType.CALL, OptionType.PUT):
            with self.subTest(ot=ot):
                fd = -(self._price(T=self.T + self.h_T, ot=ot)
                       - self._price(T=self.T - self.h_T, ot=ot)) / (2 * self.h_T)
                self.assertAlmostEqual(self._greeks(ot).theta, fd, places=3)

    def test_call_put_delta_parity(self):
        for q in (0.0, 0.02):
            gc = black_scholes_greeks(100, 100, 1, 0.05, 0.2, OptionType.CALL, q)
            gp = black_scholes_greeks(100, 100, 1, 0.05, 0.2, OptionType.PUT, q)
            self.assertAlmostEqual(gc.delta - gp.delta, math.exp(-q * 1), places=10)

    def test_call_put_gamma_and_vega_are_equal(self):
        for q in (0.0, 0.02):
            gc = black_scholes_greeks(100, 100, 1, 0.05, 0.2, OptionType.CALL, q)
            gp = black_scholes_greeks(100, 100, 1, 0.05, 0.2, OptionType.PUT, q)
            self.assertAlmostEqual(gc.gamma, gp.gamma, places=12)
            self.assertAlmostEqual(gc.vega, gp.vega, places=10)


class TestImpliedVolatility(unittest.TestCase):
    """Round trip: sigma -> price -> IV must recover sigma."""

    def test_round_trip_atm(self):
        for ot in (OptionType.CALL, OptionType.PUT):
            with self.subTest(ot=ot):
                price = black_scholes_price(100, 100, 1.0, 0.05, 0.20, ot)
                iv = implied_volatility(price, 100, 100, 1.0, 0.05, ot)
                self.assertAlmostEqual(iv, 0.20, places=8)

    def test_round_trip_otm_and_itm(self):
        for K in (70.0, 90.0, 100.0, 110.0, 130.0):
            for sigma in (0.1, 0.3, 0.6):
                with self.subTest(K=K, sigma=sigma):
                    price = black_scholes_price(100, K, 0.5, 0.03, sigma, OptionType.CALL)
                    iv = implied_volatility(price, 100, K, 0.5, 0.03, OptionType.CALL)
                    self.assertAlmostEqual(iv, sigma, places=6)

    def test_round_trip_with_dividend(self):
        for q in (0.0, 0.02, 0.05):
            with self.subTest(q=q):
                price = black_scholes_price(100, 105, 0.75, 0.04, 0.27, OptionType.PUT, q)
                iv = implied_volatility(price, 100, 105, 0.75, 0.04, OptionType.PUT, q)
                self.assertAlmostEqual(iv, 0.27, places=7)

    def test_rejects_price_outside_no_arb_bounds(self):

        with self.assertRaises(ValueError):
            implied_volatility(1e9, 100, 100, 1.0, 0.05, OptionType.CALL)

        with self.assertRaises(ValueError):
            implied_volatility(0.0, 200, 100, 1.0, 0.05, OptionType.CALL)

    def test_rejects_nonpositive_T(self):
        with self.assertRaises(ValueError):
            implied_volatility(1.0, 100, 100, 0.0, 0.05, OptionType.CALL)


class TestInputValidation(unittest.TestCase):
    def test_nonpositive_inputs(self):
        for bad in (dict(S=0.0), dict(K=0.0), dict(sigma=0.0)):
            args = dict(S=100.0, K=100.0, T=1.0, r=0.05, sigma=0.20)
            args.update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                black_scholes_price(**args, option_type=OptionType.CALL)
                black_scholes_greeks(**args, option_type=OptionType.CALL)

    def test_wrong_option_type(self):
        with self.assertRaises(ValueError):
            black_scholes_price(100, 100, 1, 0.05, 0.2, "call")

    def test_norm_cdf_properties(self):
        self.assertAlmostEqual(norm_cdf(0.0), 0.5, places=12)
        self.assertAlmostEqual(norm_cdf(0.0) + norm_cdf(0.0), 1.0, places=12)

        for x in (0.1, 0.5, 1.0, 2.0, -1.5):
            self.assertAlmostEqual(norm_cdf(x) + norm_cdf(-x), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()