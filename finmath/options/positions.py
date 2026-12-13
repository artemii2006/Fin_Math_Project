"""Option contract / position dataclasses and portfolio delta aggregation.

Positions feed the shared simulation through the option-book hedge adapter.
The spot Portfolio itself contains cash and BTC only; option premiums and
settlement require a separate ledger. Position conventions:

  - OptionContract: id, type, strike, ABSOLUTE expiry time in years from
    simulation start (not "time to expiry"); multiplier is BTC per contract.
  - OptionPosition: signed quantity (+ long, - short), current_iv used for
    mark-to-model Greeks, entry_premium for PnL.
  - portfolio_delta_btc: sum over positions of delta * qty * multiplier.
    Expired positions contribute zero (not an error).

Units:
  strike, spot        : USD per 1 BTC
  expiry_years        : years from simulation start
  now_years           : years from simulation start
  quantity            : number of contracts (signed)
  multiplier          : BTC per 1 contract (1.0 for a 1 BTC vanilla)
  current_iv          : annualized volatility, decimal (0.20 = 20%)
  delta_btc returned  : BTC-equivalent delta

Consistency with the engine:
  S, strike, r, q come from the same units as in pricing.py.
  now_years comes from the simulation clock; in the hedge phase it equals
  (step + 1) * step_years for zero-based step indices.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite
from typing import Iterable

from .pricing import (
    OptionType,
    black_scholes_greeks,
)


@dataclass(frozen=True)
class OptionContract:
    """Immutable contract specification.

    expiry_years is ABSOLUTE: it is the simulation time at which the option
    expires, not the time remaining. T_remaining = expiry_years - now_years.
    """
    id: str
    option_type: OptionType
    strike: float
    expiry_years: float
    underlying: str = "BTC"
    multiplier: float = 1.0  # BTC per contract

    def __post_init__(self):
        if not self.id:
            raise ValueError("contract id must not be empty")
        if not isinstance(self.option_type, OptionType):
            raise ValueError("option_type must be an OptionType member")
        if not isfinite(self.strike) or self.strike <= 0:
            raise ValueError("strike must be strictly positive")
        if not isfinite(self.expiry_years) or self.expiry_years <= 0:
            raise ValueError("expiry_years must be strictly positive (absolute time)")
        if not isfinite(self.multiplier) or self.multiplier <= 0:
            raise ValueError("multiplier must be strictly positive")

    def is_expired(self, now_years: float) -> bool:
        """True if the contract has reached or passed its expiry."""
        return now_years >= self.expiry_years or isclose(
            now_years, self.expiry_years, rel_tol=0, abs_tol=1e-12)

    def time_to_expiry(self, now_years: float) -> float:
        """Remaining time in years, clipped to >= 0."""
        return 0.0 if self.is_expired(now_years) else self.expiry_years - now_years


@dataclass(frozen=True)
class OptionPosition:
    """A position in one contract.

    quantity is SIGNED: + long, - short.
    current_iv is the mark-to-model volatility for Greek calculation.
    entry_premium is USD per contract, for PnL later.
    """
    contract: OptionContract
    quantity: float
    current_iv: float
    entry_premium: float = 0.0

    def __post_init__(self):
        if not isfinite(self.quantity):
            raise ValueError("quantity must be finite")
        if not isfinite(self.current_iv) or self.current_iv <= 0:
            raise ValueError("current_iv must be finite and strictly positive")
        if not isfinite(self.entry_premium) or self.entry_premium < 0:
            raise ValueError("entry_premium must be finite and nonnegative")


def position_delta_btc(pos: OptionPosition, S: float, now_years: float,
                       r: float, q: float = 0.0) -> float:
    """Signed BTC delta of one position, or 0.0 if expired."""
    T_remaining = pos.contract.time_to_expiry(now_years)
    if T_remaining <= 0:
        return 0.0
    g = black_scholes_greeks(
        S, pos.contract.strike, T_remaining, r,
        pos.current_iv, pos.contract.option_type, q,
    )
    return pos.quantity * g.delta * pos.contract.multiplier


def portfolio_delta_btc(positions: Iterable[OptionPosition], S: float,
                        now_years: float, r: float, q: float = 0.0) -> float:
    """Sum of signed BTC deltas across all positions."""
    return sum(position_delta_btc(p, S, now_years, r, q) for p in positions)


def position_payoff_usd(pos: OptionPosition, S_T: float) -> float:
    """Cash payoff at expiry, USD, for one position (all contracts).

    Long positions receive (positive quantity), short positions pay (negative).
    Call payoff: max(S_T - K, 0) * qty * multiplier
    Put payoff:  max(K - S_T, 0) * qty * multiplier
    """
    if pos.contract.option_type is OptionType.CALL:
        intrinsic = max(S_T - pos.contract.strike, 0.0)
    else:
        intrinsic = max(pos.contract.strike - S_T, 0.0)
    return pos.quantity * intrinsic * pos.contract.multiplier
