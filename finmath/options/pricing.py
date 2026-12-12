"""Black-Scholes pricing, Greeks and implied volatility.

Pure standard library. No dependency on the spot engine, numpy or matplotlib,
so this module can be tested and reviewed in isolation.

Conventions (must match finmath.market / finmath.simulation):
  S       spot price, USD per 1 BTC
  K       strike, USD per 1 BTC
  T       time to expiry in YEARS (>= 0)
  r       risk-free rate, continuously compounded, annualized (0.05 = 5%)
  sigma   annualized volatility (0.20 = 20%)
  q       continuous carry / dividend yield, annualized (default 0)

Greeks' units (state these in the report to avoid ambiguity):
  delta   d(price)/dS, dimensionless, BTC-equivalent per 1 BTC notional
  gamma   d^2(price)/dS^2, per 1 USD move of S
  vega    d(price)/d(sigma) for a 1.00 change in sigma (i.e. 100 vol points)
  theta   d(price)/dt for 1 YEAR of calendar time (negative for long options)
  rho     d(price)/d(r) for a 1.00 change in r

References:
  Hull, Options, Futures and Other Derivatives, ch. 15 (Greeks).
  Black, F., Scholes, M. (1973). The pricing of options and corporate
  liabilities. Journal of Political Economy, 81(3), 637-654.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


_SQRT_2 = math.sqrt(2.0)
_SQRT_2PI = math.sqrt(2.0 * math.pi)


class OptionType(str, Enum):
    """European call or put. String values keep logging and CSV simple."""
    CALL = "call"
    PUT = "put"


@dataclass(frozen=True)
class Greeks:
    """Analytical Greeks. Per-unit conventions documented in the module docstring."""
    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float


def norm_cdf(x: float) -> float:
    """Standard normal CDF via erfc; numerically stable in both tails."""
    return 0.5 * math.erfc(-x / _SQRT_2)


def norm_pdf(x: float) -> float:
    """Standard normal PDF."""
    return math.exp(-0.5 * x * x) / _SQRT_2PI


def _d1_d2(S: float, K: float, T: float, r: float, sigma: float, q: float):
    """Return (d1, d2). Raises on non-positive inputs that would make BS undefined."""
    if S <= 0 or K <= 0:
        raise ValueError("S and K must be strictly positive")
    if T <= 0:
        raise ValueError("T must be strictly positive for d1/d2")
    if sigma <= 0:
        raise ValueError("sigma must be strictly positive for d1/d2")
    v = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / v
    return d1, d1 - v


def black_scholes_price(
    S: float, K: float, T: float, r: float, sigma: float,
    option_type: OptionType, q: float = 0.0,
) -> float:
    """European option price. At T=0 returns intrinsic value (expiry payoff).

    Use this for:
      - market maker quoting;
      - individual investor valuation with the investor's own sigma;
      - computing payoff at expiry for settlement.
    """
    if not isinstance(option_type, OptionType):
        raise ValueError("option_type must be an OptionType member")
    if T <= 0:
        return max(S - K, 0.0) if option_type is OptionType.CALL else max(K - S, 0.0)
    d1, d2 = _d1_d2(S, K, T, r, sigma, q)
    df_r = math.exp(-r * T)
    df_q = math.exp(-q * T)
    if option_type is OptionType.CALL:
        return S * df_q * norm_cdf(d1) - K * df_r * norm_cdf(d2)
    return K * df_r * norm_cdf(-d2) - S * df_q * norm_cdf(-d1)

def black_scholes_greeks(
    S: float, K: float, T: float, r: float, sigma: float,
    option_type: OptionType, q: float = 0.0,
) -> Greeks:
    """Analytical Greeks. Raises at T=0 (Greeks are not defined at expiry)."""
    if not isinstance(option_type, OptionType):
        raise ValueError("option_type must be an OptionType member")
    d1, d2 = _d1_d2(S, K, T, r, sigma, q)
    df_r = math.exp(-r * T)
    df_q = math.exp(-q * T)
    sqrtT = math.sqrt(T)
    pdf_d1 = norm_pdf(d1)

    gamma = df_q * pdf_d1 / (S * sigma * sqrtT)
    vega = S * df_q * pdf_d1 * sqrtT

    if option_type is OptionType.CALL:
        delta = df_q * norm_cdf(d1)
        theta = (
            -S * df_q * pdf_d1 * sigma / (2.0 * sqrtT)
            - r * K * df_r * norm_cdf(d2)
            + q * S * df_q * norm_cdf(d1)
        )
        rho = K * T * df_r * norm_cdf(d2)
    else:
        delta = -df_q * norm_cdf(-d1)
        theta = (
            -S * df_q * pdf_d1 * sigma / (2.0 * sqrtT)
            + r * K * df_r * norm_cdf(-d2)
            - q * S * df_q * norm_cdf(-d1)
        )
        rho = -K * T * df_r * norm_cdf(-d2)

    return Greeks(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho)


def implied_volatility(
    price: float, S: float, K: float, T: float, r: float,
    option_type: OptionType, q: float = 0.0,
    tol: float = 1e-10, max_iter: int = 200,
) -> float:
    """Invert BS price to sigma. Safeguarded Newton with bisection fallback.

    Raises ValueError if:
      - price is outside the no-arbitrage bounds;
      - T <= 0 (caller should use expiry payoff, not IV);
      - iteration did not converge (should not happen within bounds).
    """
    if not isinstance(option_type, OptionType):
        raise ValueError("option_type must be an OptionType member")
    if T <= 0:
        raise ValueError("T must be strictly positive for implied volatility")
    df_r = math.exp(-r * T)
    df_q = math.exp(-q * T)
    if option_type is OptionType.CALL:
        lower = max(S * df_q - K * df_r, 0.0)
        upper = S * df_q
    else:
        lower = max(K * df_r - S * df_q, 0.0)
        upper = K * df_r
    if price < lower - 1e-10:
        raise ValueError(f"price {price} below no-arb lower bound {lower}")
    if price > upper + 1e-10:
        raise ValueError(f"price {price} above no-arb upper bound {upper}")
    if price <= lower + 1e-12:
        return 0.0

    sigma = max(0.01, min(math.sqrt(2.0 * math.pi / T) * price / S, 5.0))
    lo, hi = 1e-6, 10.0
    for _ in range(max_iter):
        diff = black_scholes_price(S, K, T, r, sigma, option_type, q) - price
        if abs(diff) < tol:
            return sigma
        if diff > 0:
            hi = sigma
        else:
            lo = sigma
        v = black_scholes_greeks(S, K, T, r, sigma, option_type, q).vega
        new_sigma = sigma - diff / v if v > 1e-10 else 0.5 * (lo + hi)
        if not (lo < new_sigma < hi):
            new_sigma = 0.5 * (lo + hi)
        if abs(new_sigma - sigma) < tol:
            return new_sigma
        sigma = new_sigma
    raise RuntimeError(f"implied volatility did not converge (price={price})")