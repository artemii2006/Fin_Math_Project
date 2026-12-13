"""Option pricing, Greeks, implied volatility and hedging.

Pricing and position calculations are independent of the spot engine.
The integration module connects them to shared-market hedge execution;
see docs/OPTIONS_GUIDE.md.

Units (must match the spot engine):
  spot, strike, payoff, premium : USD per 1 BTC
  quantity                      : signed number of option contracts
  multiplier                    : BTC per contract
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
