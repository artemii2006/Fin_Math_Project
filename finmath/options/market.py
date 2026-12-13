"""Trusted option matching service used between ordinary BTC and hedge phases.

This component uses the engine's cash accounts and OptionBook. Hedge agents
receive immutable own-position views, never the service's live portfolios.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from importlib import import_module
import json
from math import exp, isfinite
from pathlib import Path
from statistics import mean
from typing import Mapping

from finmath.market import Portfolio
from finmath.volatility import VolatilityEstimate
from .disagreement import DisagreementConfig, generate_forecasts
from .pricing import OptionType, black_scholes_price, implied_volatility
from .positions import OptionContract, OptionPosition
from .trading import OptionBook, OptionTrade, OptionFundingError, option_fee


def _reject_constant(value):
    raise ValueError(f"Non-finite JSON value: {value}")


def _parameters(text):
    obj = json.loads(text, parse_constant=_reject_constant)
    if not isinstance(obj, dict):
        raise ValueError("Option-market parameters must be a JSON object")
    json.dumps(obj, allow_nan=False)
    return obj


@dataclass(frozen=True)
class OptionAccountSpec:
    trader_id: str
    initial_cash: float
    initial_btc: float = 0.0

    def __post_init__(self):
        if not isinstance(self.trader_id, str) or not self.trader_id:
            raise ValueError("Option account requires a nonempty ID")
        Portfolio(self.initial_cash, self.initial_btc)


@dataclass(frozen=True)
class OptionMarketSpec:
    factory: str
    parameters_json: str = "{}"
    initial_cash: float = 0.0
    initial_btc: float = 0.0

    def __post_init__(self):
        if not isinstance(self.factory, str) or self.factory.count(":") != 1:
            raise ValueError("Option factory must be module:callable")
        module, name = self.factory.split(":")
        if not all(p.isidentifier() for p in module.split(".")) or not name.isidentifier():
            raise ValueError("Invalid option factory name")
        _parameters(self.parameters_json)
        if self.initial_cash != 0 or self.initial_btc != 0:
            raise ValueError("Register funded accounts with OptionAccountSpec or HedgeSpec")


@dataclass(frozen=True)
class OptionMarketPluginInfo:
    factory: str
    parameters_json: str
    seed: int
    module_sha256: str | None


@dataclass(frozen=True)
class OptionQuote:
    """Immutable, pre-execution quote; prices per BTC and depth in contracts."""
    step: int
    time_years: float
    contract_id: str
    maker_id: str
    spot: float
    strike: float
    expiry_years: float
    remaining_years: float
    remaining_days: float
    option_type: str
    multiplier: float
    bid: float
    ask: float
    bid_quantity: float
    ask_quantity: float
    midpoint_iv: float | None
    iv_status: str
    is_atm: bool



@dataclass(frozen=True)
class OptionStepResult:
    trades: tuple[OptionTrade, ...] = ()
    settlements: tuple[dict, ...] = ()
    atm_ivs: tuple[dict, ...] = ()
    option_ivs: tuple[dict, ...] = ()
    rejections: tuple[dict, ...] = ()
    forecast_statistics: tuple[dict, ...] = ()


@dataclass(frozen=True)
class OptionMarketContext:
    """Trusted service context; portfolios is a privileged accounting handle."""
    step: int
    time_years: float
    step_years: float
    spot: float
    history: tuple[float, ...]
    accounts_cash: Mapping[str, float]
    option_positions: Mapping[str, tuple[OptionPosition, ...]]
    portfolios: dict
    closing_spot: float | None = None
    volatility: VolatilityEstimate | None = None


class SimpleOptionMarket:
    """Single-contract dealer with explicit order-taking or valuation demand.

    market_order is an unconditional one-purchase-per-investor demonstration.
    valuation compares each investor's BS value with the dealer ask. D changes
    normalised forecast factors, never quotes or IV directly. No collateral is
    modelled; settlement shortfalls fail explicitly in OptionBook.
    """
    def __init__(self, params: dict, book: OptionBook):
        self.base_vol = float(params.get("base_vol", 0.25))
        self.rate = float(params.get("rate", 0.0))
        self.carry = float(params.get("carry", 0.0))
        self.D = float(params.get("D", 0.0))
        self.fee_rate = float(params.get("option_fee_rate", 0.01))
        self.spread = float(params.get("ask_markup", 0.05))
        self.atm_tolerance = float(params.get("atm_tolerance", 0.01))
        self.quantity = float(params.get("quantity", 1.0))
        self.volatility_source = params.get("volatility_source", "fixed")
        self.demand_mode = params.get("demand_mode", "market_order")
        numbers = (self.base_vol, self.rate, self.carry, self.D, self.fee_rate,
                   self.spread, self.atm_tolerance, self.quantity)
        if not all(isfinite(v) for v in numbers) or self.base_vol <= 0 or self.quantity <= 0:
            raise ValueError("Option-market parameters must be finite with positive volatility and quantity")
        if self.D < 0 or self.spread < 0 or not 0 <= self.atm_tolerance < 1:
            raise ValueError("Invalid disagreement, markup or ATM tolerance")
        option_fee(0.0, self.fee_rate)
        if self.volatility_source not in ("market", "fixed"):
            raise ValueError("Unknown option quoting volatility source")
        if self.demand_mode not in ("market_order", "valuation"):
            raise ValueError("Unknown option demand mode")
        if self.D and self.demand_mode != "valuation":
            raise ValueError("D requires valuation demand; it has no role in unconditional orders")
        self.investor_id = params.get("investor_id", "investor")
        self.mm_id = params.get("mm_id", "mm")
        investors = params.get("investor_ids", [self.investor_id])
        if not isinstance(investors, (list, tuple)) or not investors:
            raise ValueError("investor_ids must be a nonempty sequence")
        self.investor_ids = tuple(investors)
        if (not all(isinstance(t, str) and t for t in (*self.investor_ids, self.mm_id))
                or len(set(self.investor_ids)) != len(self.investor_ids)
                or self.mm_id in self.investor_ids):
            raise ValueError("Investors and market maker require distinct nonempty account IDs")
        if self.D and len(self.investor_ids) < 2:
            raise ValueError("Cross-sectional disagreement requires at least two investors")
        self.contract = OptionContract(
            params.get("contract_id", "call-105"), OptionType(params.get("option_type", "call")),
            float(params.get("strike", 105.0)), float(params.get("expiry_years", 0.5)),
            multiplier=float(params.get("multiplier", 1.0)))
        self.book = book
        factors = generate_forecasts(DisagreementConfig(1.0, self.D, min_vol=1e-8,
                                                        seed=int(params.get("seed", 0))), len(investors))
        average = mean(factors)
        self.forecast_factors = tuple(f / average for f in factors)

    def on_step(self, ctx):
        if self.contract.is_expired(ctx.time_years):
            return OptionStepResult()
        for trader_id in (*self.investor_ids, self.mm_id):
            if trader_id not in ctx.portfolios:
                raise ValueError(f"Unregistered option account: {trader_id}")
        sigma = self.base_vol
        if self.volatility_source == "market":
            if ctx.volatility is None:
                raise ValueError("Historical volatility required for market quoting")
            sigma = ctx.volatility.annualized
        S, T = ctx.spot, self.contract.expiry_years - ctx.time_years
        mid = black_scholes_price(S, self.contract.strike, T, self.rate, sigma,
                                  self.contract.option_type, self.carry)
        ask = mid * (1 + self.spread)
        upper = (S * exp(-self.carry * T) if self.contract.option_type is OptionType.CALL
                 else self.contract.strike * exp(-self.rate * T))
        # Do not silently clamp an invalid quote or commit cash before IV checks.
        if not isfinite(ask) or ask >= upper:
            return OptionStepResult(rejections=({"contract_id": self.contract.id,
                                                 "reason": "quote_outside_no_arbitrage_bounds"},))
        try:
            iv = implied_volatility(ask, S, self.contract.strike, T, self.rate,
                                    self.contract.option_type, self.carry)
            status = "ok"
        except ValueError:
            iv, status = None, "inversion_failed"
        trades, observations, rejections = [], [], []
        already_bought = {t.buyer_id for t in self.book.trades if t.contract.id == self.contract.id}
        for trader_id, factor in zip(self.investor_ids, self.forecast_factors):
            if trader_id in already_bought:
                continue
            if self.demand_mode == "valuation":
                value = black_scholes_price(S, self.contract.strike, T, self.rate,
                                           sigma * factor, self.contract.option_type, self.carry)
                if value < ask:
                    continue
            fee = option_fee(self.quantity * self.contract.multiplier * ask, self.fee_rate)
            trade = OptionTrade(ctx.step, trader_id, self.mm_id, self.contract,
                                self.quantity, ask, fee)
            try:
                self.book.apply_trade(trade, ctx.portfolios, iv_for_book=sigma)
            except OptionFundingError:
                rejections.append(dict(trader_id=trader_id, contract_id=self.contract.id,
                                       reason="insufficient_option_premium_cash"))
                continue
            trades.append(trade)
            observations.append(dict(contract_id=self.contract.id, buyer_id=trader_id,
                                     iv=iv, status=status, spot=S, strike=self.contract.strike,
                                     remaining_years=T, moneyness=self.contract.strike / S,
                                     is_atm=abs(self.contract.strike / S - 1) <= self.atm_tolerance))
        return OptionStepResult(trades=tuple(trades), option_ivs=tuple(observations),
                                atm_ivs=tuple(o for o in observations if o["is_atm"]),
                                rejections=tuple(rejections))

    def on_settlement(self, ctx):
        if ctx.closing_spot is None:
            return ()
        return tuple(self.book.settle_expired(ctx.time_years, ctx.closing_spot, ctx.portfolios))


def make_option_market(parameters, book):
    return SimpleOptionMarket(parameters, book)


def load_option_markets(specs, seed):
    loaded, contract_ids = [], set()
    for i, spec in enumerate(specs):
        module_name, factory_name = spec.factory.split(":")
        try:
            module = import_module(module_name)
            factory = getattr(module, factory_name)
            derived_seed = int.from_bytes(hashlib.sha256(f"{seed}:option_market:{i}".encode()).digest()[:8], "big")
            book = OptionBook()
            params = _parameters(spec.parameters_json)
            params["seed"] = derived_seed
            obj = factory(params, book)
            if not callable(getattr(obj, "on_step", None)) or not callable(getattr(obj, "on_settlement", None)):
                raise ValueError("Option market requires on_step and on_settlement")
            contract = getattr(obj, "contract", None)
            if contract is not None:
                if contract.id in contract_ids:
                    raise ValueError("Each option-market component requires a distinct contract ID")
                contract_ids.add(contract.id)
        except Exception as error:
            raise ValueError(f"Cannot load option-market factory {spec.factory}: {error}") from error
        filename = getattr(module, "__file__", None)
        digest = hashlib.sha256(Path(filename).read_bytes()).hexdigest() if filename else None
        info = OptionMarketPluginInfo(spec.factory, spec.parameters_json, derived_seed, digest)
        loaded.append((spec, obj, book, info))
    return tuple(loaded)
