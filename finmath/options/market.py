"""Option market phase for the shared run() loop.

Called by the shared loop AFTER ordinary BTC orders and BEFORE hedge
decisions. Implements the contract in OPTION_MARKET_CONTRACT.md, section 1:

  - a separate option matching component (not Market.execute on BTC);
  - only actual fills create positions and move premiums;
  - atomic premium + position update via OptionBook.apply_trade;
  - settlement once per expiry, after the final closing mark.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from importlib import import_module

from .pricing import OptionType, black_scholes_price, implied_volatility
from .positions import OptionContract, OptionPosition
from .trading import OptionBook, OptionTrade, option_fee


@dataclass(frozen=True)
class OptionMarketSpec:
    """Configuration of one option market, analogous to HedgeSpec."""
    factory: str
    parameters_json: str
    initial_cash: float = 0.0
    initial_btc: float = 0.0


@dataclass(frozen=True)
class OptionStepResult:
    """What the option market returns to the shared loop for one step."""
    trades: tuple[OptionTrade, ...] = ()
    settlements: tuple[dict, ...] = ()
    atm_ivs: tuple[dict, ...] = ()


@dataclass(frozen=True)
class OptionMarketContext:
    """Public snapshot passed to on_step and on_settlement."""
    step: int
    time_years: float
    step_years: float
    spot: float
    history: tuple[float, ...]
    accounts_cash: dict[str, float]
    option_positions: dict[str, list[OptionPosition]]
    portfolios: dict
    closing_spot: float | None = None


class SimpleOptionMarket:
    """One-investor, one-MM option market with a single contract.

    Reproduces the exact chain of examples/participant2_option_market.py
    inside run(): investor buys at MM ask, MM hedges via hedge phase,
    expiry settled by on_settlement.
    """

    def __init__(self, params: dict, book: OptionBook):
        self.base_vol = float(params.get("base_vol", 0.25))
        self.rate = float(params.get("rate", 0.0))
        self.carry = float(params.get("carry", 0.0))
        self.D = float(params.get("D", 0.0))
        self.fee_rate = float(params.get("option_fee_rate", 0.01))
        self.investor_id = params.get("investor_id", "investor")
        self.mm_id = params.get("mm_id", "mm")
        self.contract = OptionContract(
            id=params.get("contract_id", "call-105"),
            option_type=OptionType(params.get("option_type", "call")),
            strike=float(params.get("strike", 105.0)),
            expiry_years=float(params.get("expiry_years", 0.5)),
            multiplier=float(params.get("multiplier", 1.0)),
        )
        self.book = book
        self._settled_keys: set[tuple] = set()
        self._rng = random.Random(int(params.get("seed", 0)))

    def on_step(self, ctx: OptionMarketContext) -> OptionStepResult:
        if ctx.time_years >= self.contract.expiry_years:
            return OptionStepResult()
        if any(t.contract.id == self.contract.id for t in self.book.trades):
            return OptionStepResult()

        S = ctx.spot
        T = self.contract.expiry_years - ctx.time_years
        mid = black_scholes_price(S, self.contract.strike, T, self.rate,
                                  self.base_vol, self.contract.option_type,
                                  self.carry)
        ask = mid * 1.05
        premium_per_contract = ask
        fee = option_fee(premium_per_contract * self.contract.multiplier,
                         self.fee_rate)
        trade = OptionTrade(
            step=ctx.step,
            buyer_id=self.investor_id,
            seller_id=self.mm_id,
            contract=self.contract,
            quantity=1.0,
            premium_per_contract=premium_per_contract,
            fee=fee,
        )
        try:
            self.book.apply_trade(trade, ctx.portfolios, iv_for_book=self.base_vol)
        except ValueError:
            return OptionStepResult()

        iv = implied_volatility(premium_per_contract, S, self.contract.strike,
                                T, self.rate, self.contract.option_type,
                                self.carry)
        return OptionStepResult(
            trades=(trade,),
            atm_ivs=({"contract_id": self.contract.id, "iv": iv},),
        )

    def on_settlement(self, ctx: OptionMarketContext) -> tuple[dict, ...]:
        if ctx.closing_spot is None:
            return ()
        if ctx.time_years < self.contract.expiry_years:
            return ()
        key = (self.contract.id, self.contract.expiry_years)
        if key in self._settled_keys:
            return ()
        reports = self.book.settle_expired(
            now_years=ctx.time_years,
            S_T=ctx.closing_spot,
            portfolios=ctx.portfolios,
        )
        if reports:
            self._settled_keys.add(key)
        return tuple(reports)


def make_option_market(parameters: dict, book: OptionBook) -> SimpleOptionMarket:
    """Factory used by OptionMarketSpec."""
    return SimpleOptionMarket(parameters, book)


def _parameters(text: str) -> dict:
    obj = json.loads(text) if text else {}
    if not isinstance(obj, dict):
        raise ValueError("Option-market parameters must be a JSON object")
    return obj


def load_option_markets(specs: tuple[OptionMarketSpec, ...], seed: int):
    """Instantiate fresh option markets per run, each with its own OptionBook.

    Returns: tuple of (spec, market_obj, book) tuples.
    """
    loaded = []
    for i, spec in enumerate(specs):
        module_name, factory_name = spec.factory.split(":")
        try:
            module = import_module(module_name)
            factory = getattr(module, factory_name)
            if not callable(factory):
                raise ValueError("Factory is not callable")
            derived_seed = int.from_bytes(hashlib.sha256(
                f"{seed}:option_market:{i}".encode()).digest()[:8], "big")
            book = OptionBook()
            params = _parameters(spec.parameters_json)
            params["seed"] = derived_seed
            market_obj = factory(params, book)
            if not callable(getattr(market_obj, "on_step", None)) or \
               not callable(getattr(market_obj, "on_settlement", None)):
                raise ValueError("Option market requires on_step and on_settlement methods")
        except Exception as error:
            raise ValueError(f"Cannot load option-market factory {spec.factory}: {error}") from error
        loaded.append((spec, market_obj, book))
    return tuple(loaded)