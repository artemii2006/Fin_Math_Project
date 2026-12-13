"""Immutable option-book observations for the shared simulation journal.

These are model valuations, not option executions or cash settlements.
"""

from dataclasses import dataclass

from .positions import OptionPosition
from .pricing import black_scholes_greeks, black_scholes_price


@dataclass(frozen=True)
class OptionMark:
    contract_id: str
    quantity: float
    multiplier: float
    remaining_years: float
    current_iv: float
    price_per_btc: float
    value: float
    delta_btc: float
    gamma: float
    vega: float
    theta: float
    rho: float
    expired: bool


@dataclass(frozen=True)
class OptionBookSnapshot:
    spot: float
    time_years: float
    positions: tuple[OptionMark, ...]
    volatility_source: str = "fixed"
    position_source: str = "supplied"

    @property
    def value(self) -> float:
        return sum(p.value for p in self.positions)

    @property
    def delta_btc(self) -> float:
        return sum(p.delta_btc for p in self.positions)


def mark_option_book(positions: tuple[OptionPosition, ...], spot: float,
                     time_years: float, rate: float, carry: float = 0.0, *,
                     volatility_source: str = "fixed", position_source: str = "supplied") -> OptionBookSnapshot:
    marks = []
    for pos in positions:
        contract = pos.contract
        remaining = contract.time_to_expiry(time_years)
        expired = remaining <= 0
        # Expired positions are inactive. Their intrinsic payoff is not booked
        # here: settlement needs a funded counterparty and a separate ledger.
        price = (0.0 if expired else black_scholes_price(
            spot, contract.strike, remaining, rate, pos.current_iv,
            contract.option_type, carry))
        greeks = (None if expired else black_scholes_greeks(
            spot, contract.strike, remaining, rate, pos.current_iv,
            contract.option_type, carry))
        scale = pos.quantity * contract.multiplier
        marks.append(OptionMark(contract.id, pos.quantity, contract.multiplier,
                                remaining, pos.current_iv, price, price * scale,
                                *([getattr(greeks, name) * scale for name in
                                   ("delta", "gamma", "vega", "theta", "rho")]
                                  if greeks is not None else [0.0] * 5), expired))
    return OptionBookSnapshot(spot, time_years, tuple(marks), volatility_source, position_source)
