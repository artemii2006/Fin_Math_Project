"""Hedge adapter: signed BTC delta change -> concrete order parameters.

This module translates an option-book delta into the parameters of a spot
BTC order. It does NOT import finmath.market / Order / Side / Market:

  - keeps this module testable in isolation;
  - avoids a circular dependency when integration lands;
  - lets the caller decide how to construct the engine's Order.

Contract (see OPTIONS_GUIDE.md):
  option_delta_btc : signed delta of the option book, in BTC
  current_btc      : ACTUAL BTC position from the engine (from Trades)
  target_btc       : -option_delta_btc
  change_btc       : target_btc - current_btc
  if change_btc > 0 : BUY  with quantity = change_btc
  if change_btc < 0 : SELL with quantity = -change_btc  (positive)
  if change_btc == 0: no order

Units:
  BTC quantities in BTC (same as Portfolio.btc)
  limit_price in USD per 1 BTC (same as Order.limit_price)
  bps arguments: 1 bps = 0.0001 of price

Partial execution is normal: the engine may clip the requested quantity by
available cash, available BTC, dealer depth, or the limit price. Callers must
recompute plan_hedge next step from the ACTUAL portfolio.
"""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MIN_CHANGE_BTC = 0.0


@dataclass(frozen=True)
class HedgePlan:
    """Immutable description of one hedge decision."""
    option_delta_btc: float
    target_btc: float
    current_btc: float
    change_btc: float

    @property
    def is_noop(self) -> bool:
        return self.change_btc == 0.0


def plan_hedge(
    option_delta_btc: float,
    current_btc: float,
    min_change_btc: float = DEFAULT_MIN_CHANGE_BTC,
) -> HedgePlan:
    """Compute signed BTC change to flatten the option delta.

    Raises ValueError on negative/NaN min_change_btc or NaN inputs.
    """
    if not isinstance(min_change_btc, (int, float)) or min_change_btc < 0:
        raise ValueError("min_change_btc must be a nonnegative number")
    if option_delta_btc != option_delta_btc:  # NaN check
        raise ValueError("option_delta_btc must not be NaN")
    if current_btc != current_btc:
        raise ValueError("current_btc must not be NaN")

    target = -option_delta_btc
    change = target - current_btc
    if abs(change) < max(min_change_btc, 1e-12):
        change = 0.0
    return HedgePlan(
        option_delta_btc=option_delta_btc,
        target_btc=target,
        current_btc=current_btc,
        change_btc=change,
    )


def compute_limit_price(
    mid_price: float,
    side_sign: int,
    half_spread_bps: float = 0.0,
    slippage_bps: float = 0.0,
) -> float:
    """Aggressive limit price for a hedge order.

    side_sign: +1 for BUY (cross up), -1 for SELL (cross down).
    Raises ValueError on non-positive mid, wrong side_sign, negative bps.
    """
    if side_sign not in (-1, 1):
        raise ValueError("side_sign must be +1 (BUY) or -1 (SELL)")
    if mid_price <= 0 or mid_price != mid_price:
        raise ValueError("mid_price must be strictly positive and not NaN")
    if half_spread_bps < 0 or slippage_bps < 0:
        raise ValueError("half_spread_bps and slippage_bps must be nonnegative")
    total_bps = half_spread_bps + slippage_bps
    return mid_price * (1.0 + side_sign * total_bps / 1e4)


def to_order_args(plan: HedgePlan, limit_price: float, trader_id: str):
    """Return (trader_id, side, quantity, limit_price) or None for a no-op.

    Caller wraps the tuple: Order(*args) when args is not None.
    Side is a string here ("BUY" / "SELL"); caller maps to engine's Side enum.
    Quantity is always positive, as Order requires.
    """
    if not trader_id:
        raise ValueError("trader_id must not be empty")
    if plan.is_noop:
        return None
    if limit_price <= 0 or limit_price != limit_price:
        raise ValueError("limit_price must be strictly positive and not NaN")
    side = "BUY" if plan.change_btc > 0 else "SELL"
    quantity = abs(plan.change_btc)
    return (trader_id, side, quantity, limit_price)