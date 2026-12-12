"""Option pricing, Greeks, implied volatility and hedging.

This package is independent of the spot engine in finmath.market /
finmath.simulation. Integration points (option positions, hedge callback)
are added by mutual agreement with Participant 1; see PARTICIPANT_2.md.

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
from .hedge import (
    HedgePlan,
    plan_hedge,
    compute_limit_price,
    to_order_args,
)
from .positions import (
    OptionContract,
    OptionPosition,
    position_delta_btc,
    portfolio_delta_btc,
    position_payoff_usd,
)
from .disagreement import (
    DisagreementConfig,
    generate_forecasts,
    diagnose,
)

__all__ = [
    # pricing
    "OptionType",
    "Greeks",
    "black_scholes_price",
    "black_scholes_greeks",
    "implied_volatility",
    # hedge
    "HedgePlan",
    "plan_hedge",
    "compute_limit_price",
    "to_order_args",
    # positions
    "OptionContract",
    "OptionPosition",
    "position_delta_btc",
    "portfolio_delta_btc",
    "position_payoff_usd",
    # disagreement
    "DisagreementConfig",
    "generate_forecasts",
    "diagnose",
]