"""Option-book valuation connected to the shared-market hedge phase.

Connect using HedgeSpec(factory='finmath.options.integration:make_hedger').
Positions are supplied at launch, not traded here. No premium or settlement
cash flows are booked.
"""

from dataclasses import replace
from math import isfinite

from finmath.hedging import HedgeDecision
from finmath.market import Order, Side

from .hedge import compute_limit_price, plan_hedge, to_order_args
from .positions import OptionContract, OptionPosition, portfolio_delta_btc
from .pricing import OptionType
from .valuation import mark_option_book


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return value


class OptionBookHedger:
    """Reprice a fixed option book and replan from ACTUAL BTC each step.

    Decisions see the post-ordinary/pre-hedge spot and the simulation clock.
    Market mode uses lagged completed-return volatility from the shared loop.
    Fixed mode retains each position's supplied annualized model volatility.
    Observations in HedgeDecision.option_book are at decision time, not at
    closing spot. Expired positions cease contributing; payoff is not settled.
    """

    def __init__(self, parameters, seed):
        self.rate = _finite(parameters.get("rate", 0.0), "rate")
        self.volatility_source = parameters.get("volatility_source", "market")
        if self.volatility_source not in ("market", "fixed"):
            raise ValueError("volatility_source must be 'market' or 'fixed'")
        self.carry = _finite(parameters.get("carry", 0.0), "carry")
        self.min_change = _finite(parameters.get("min_change_btc", 0.0), "min_change_btc")
        self.half_spread_bps = _finite(parameters.get("half_spread_bps", 0.0), "half_spread_bps")
        self.slippage_bps = _finite(parameters.get("slippage_bps", 200.0), "slippage_bps")
        if min(self.min_change, self.half_spread_bps, self.slippage_bps) < 0:
            raise ValueError("Threshold and price allowances must be nonnegative")
        if self.half_spread_bps + self.slippage_bps >= 10000:
            raise ValueError("Combined price allowance must be below 10000 bps")
        raw_positions = parameters.get("positions", [])
        if not isinstance(raw_positions, list):
            raise ValueError("positions must be a JSON list")
        positions = []
        for item in raw_positions:
            raw_contract = dict(item["contract"])
            raw_contract["option_type"] = OptionType(raw_contract["option_type"])
            contract = OptionContract(**raw_contract)
            if contract.underlying != "BTC":
                raise ValueError("Only BTC option positions can hedge on this market")
            for name in ("strike", "expiry_years", "multiplier"):
                _finite(getattr(contract, name), name)
            quantity = _finite(item["quantity"], "quantity")
            iv = _finite(item["current_iv"], "current_iv")
            premium = _finite(item.get("entry_premium", 0.0), "entry_premium")
            positions.append(OptionPosition(contract, quantity, iv, premium))
        self.positions = tuple(positions)
        self.last_report = None

    def on_step(self, context):
        positions = self.positions
        position_source = "supplied"
        if context.option_positions is not None:
            if self.positions:
                raise ValueError("Do not mix supplied positions with the shared option ledger")
            positions = context.option_positions
            position_source = "ledger"
        if self.volatility_source == "market":
            if context.volatility is None:
                raise ValueError("Market volatility is required in market mode")
            positions = tuple(replace(p, current_iv=context.volatility.annualized)
                              for p in positions)
        book = mark_option_book(positions, context.spot, context.time_years,
                                self.rate, self.carry, volatility_source=self.volatility_source,
                                position_source=position_source)
        delta = portfolio_delta_btc(positions, context.spot, context.time_years,
                                    self.rate, self.carry)
        plan = plan_hedge(delta, context.account.btc, self.min_change)
        orders = ()
        if not plan.is_noop:
            limit = compute_limit_price(context.spot, 1 if plan.change_btc > 0 else -1,
                                        self.half_spread_bps, self.slippage_bps)
            args = to_order_args(plan, limit, context.account.trader_id)
            # The hedge adapter returns uppercase strings; the engine enum uses
            # lowercase values. Map explicitly rather than passing strings.
            orders = (Order(args[0], Side.BUY if args[1] == "BUY" else Side.SELL,
                            args[2], args[3]),)
        return HedgeDecision(orders, delta, "Black-Scholes option-book hedge", book)

    def on_execution(self, report):
        # Market has already booked the actual fills. The next context supplies
        # updated BTC/cash, so partial fills cannot be mistaken for full hedges.
        self.last_report = report


def make_hedger(parameters, seed):
    return OptionBookHedger(parameters, seed)
