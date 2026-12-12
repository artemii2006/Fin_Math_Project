"""Option pricing, Greeks, implied volatility and hedging.

Units (must match the spot engine):
  spot, strike, payoff, premium : USD per 1 BTC
  quantity                      : BTC (1 contract = 1 BTC unless stated)
  time                          : years
  rate, volatility              : annualized, continuously compounded for r
"""
from .pricing import (
    OptionType,
    Greeks,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
)

__all__ = [
    "OptionType",
    "Greeks",
    "black_scholes_price",
    "black_scholes_greeks",
    "implied_volatility",
]