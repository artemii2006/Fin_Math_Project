"""Option trading, position bookkeeping, and cash settlement.

This module fills the gap left by `OptionBookHedger`, which receives a
*supplied* option book at launch and never changes it. Here we add:

  1. OptionTrade records executed trades between an investor and an MM.
  2. OptionBook tracks positions per trader, updates cash for both sides,
     and collects option fees in its own `fees_collected` account.
  3. settle_expired closes expired positions, transfers payoff, returns report.

Premium convention (matches OPTION_MARKET_CONTRACT.md, section 1):

    price_per_btc = option quote in model currency per BTC of underlying
    cash_premium  = filled_contracts * contract.multiplier * price_per_btc

The multiplier is applied EXACTLY ONCE: in OptionTrade.total_premium and in
OptionPosition.entry_premium. It is NOT applied again in apply_trade.

Units (must match the spot engine):
  premium_per_contract : USD per 1 BTC of underlying notional
  quantity             : number of contracts (positive in OptionTrade;
                         signed inside OptionBook)
  payoff               : USD, signed (+ long, - short)
  fees_collected       : USD, mirrors Market.fees_collected

The book does NOT touch Portfolio.btc — only Portfolio.cash is updated when
premiums or payoffs change hands. Option positions live in this module, not
in the engine's Portfolio. Cash is conserved across the whole chain:

    sum(Portfolio.cash) + Market.fees_collected + OptionBook.fees_collected
        = constant

The shared run() owns these books and performs option execution before hedging
and atomic settlement after final marking; see OPTION_MARKET_CONTRACT.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isclose, isfinite
from typing import Iterable

from .pricing import OptionType, implied_volatility
from .positions import OptionContract, OptionPosition, portfolio_delta_btc


class OptionFundingError(ValueError):
    """A valid order cannot be funded; balances and positions remain unchanged."""


@dataclass(frozen=True)
class OptionTrade:
    """One executed option trade between a buyer and a seller.

    quantity             : strictly positive; direction is buyer -> seller.
    premium_per_contract : USD per 1 BTC of underlying notional.
    fee                  : USD paid by the buyer (taker); goes to fees_collected.

    total_premium scales by contract.multiplier, per the integration contract.
    """
    step: int
    buyer_id: str
    seller_id: str
    contract: OptionContract
    quantity: float
    premium_per_contract: float
    fee: float = 0.0

    def __post_init__(self):
        if isinstance(self.step, bool) or not isinstance(self.step, int) or self.step < 0:
            raise ValueError("Trade step must be a nonnegative integer")
        if not self.buyer_id or not self.seller_id or self.buyer_id == self.seller_id:
            raise ValueError("Option trades require distinct registered counterparties")
        if not isinstance(self.contract, OptionContract):
            raise ValueError("trade.contract must be an OptionContract")
        for value in (self.quantity, self.premium_per_contract, self.fee):
            if not isfinite(value):
                raise ValueError("Option trade values must be finite")
        if self.quantity <= 0 or self.premium_per_contract < 0 or self.fee < 0:
            raise ValueError("Quantity must be positive; premium and fee nonnegative")
        if not isfinite(self.total_premium + self.fee):
            raise ValueError("Option notional overflows")

    @property
    def total_premium(self) -> float:
        # FIXED: multiplier applied here, exactly once.
        # Contract: cash_premium = filled * multiplier * price_per_btc
        return self.quantity * self.contract.multiplier * self.premium_per_contract


@dataclass
class OptionBook:
    """Positions, trades, and collected fees.

    positions[trader_id]  : list of OptionPosition (signed quantities)
    trades                : list of OptionTrade in execution order
    fees_collected        : USD taken by the taker fee, mirrors Market
    """
    positions: dict[str, list[OptionPosition]] = field(default_factory=dict)
    trades: list[OptionTrade] = field(default_factory=list)
    fees_collected: float = 0.0
    contracts: dict[str, OptionContract] = field(default_factory=dict)
    settled_contracts: set[str] = field(default_factory=set)

    def add_position(self, trader_id: str, position: OptionPosition) -> None:
        if not isinstance(trader_id, str) or not trader_id or not isinstance(position, OptionPosition):
            raise ValueError("Invalid option account or position")
        old = self.contracts.get(position.contract.id)
        if old is not None and old != position.contract:
            raise ValueError("Contract ID cannot refer to different specifications")
        if position.contract.id in self.settled_contracts:
            raise ValueError("Cannot reopen a settled contract ID")
        self.contracts[position.contract.id] = position.contract
        self.positions.setdefault(trader_id, []).append(position)

    def get_positions(self, trader_id: str) -> list[OptionPosition]:
        return list(self.positions.get(trader_id, ()))

    def delta_btc(self, trader_id: str, S: float, now_years: float,
                  r: float, q: float = 0.0) -> float:
        return portfolio_delta_btc(self.get_positions(trader_id),
                                   S, now_years, r, q)

    def apply_trade(self, trade: OptionTrade, portfolios: dict,
                    iv_for_book: float) -> None:
        """Transfer premium + fee and add positions to both sides.

        Buyer pays premium + fee. Seller receives premium. Fee goes to
        `self.fees_collected` (not to the seller), mirroring Market.fees_collected.

        premium already includes the contract multiplier via trade.total_premium,
        so it must not be scaled again here.

        iv_for_book : the mark-to-model volatility used for Greeks on this
                      contract (usually the MM's mid-IV, not the traded IV).
        """
        if trade.quantity <= 0 or trade.premium_per_contract < 0:
            raise ValueError("trade quantity must be positive, premium nonnegative")
        if trade.fee < 0:
            raise ValueError("fee must be nonnegative")

        if trade.buyer_id not in portfolios or trade.seller_id not in portfolios:
            raise ValueError("Option counterparties must have registered cash accounts")
        old = self.contracts.get(trade.contract.id)
        if old is not None and old != trade.contract:
            raise ValueError("Contract ID cannot refer to different specifications")
        if trade.contract.id in self.settled_contracts:
            raise ValueError("Cannot trade a settled contract")
        # Construct and validate both positions BEFORE any live balance changes.
        entry = trade.premium_per_contract * trade.contract.multiplier
        long = OptionPosition(trade.contract, trade.quantity, iv_for_book, entry)
        short = OptionPosition(trade.contract, -trade.quantity, iv_for_book, entry)
        buyer = portfolios[trade.buyer_id]
        seller = portfolios[trade.seller_id]
        if not all(isfinite(p.cash) and p.cash >= 0 for p in (buyer, seller)):
            raise ValueError("Option accounts require nonnegative finite cash")
        premium = trade.total_premium  # already includes multiplier
        if buyer.cash < premium + trade.fee:
            raise OptionFundingError(f"buyer {trade.buyer_id} cannot afford premium+fee")
        if not isfinite(seller.cash + premium) or not isfinite(self.fees_collected + trade.fee):
            raise ValueError("Option accounting overflows")

        buyer.cash -= premium + trade.fee
        seller.cash += premium
        self.fees_collected += trade.fee

        self.contracts[trade.contract.id] = trade.contract
        self.add_position(trade.buyer_id, long)
        self.add_position(trade.seller_id, short)
        self.trades.append(trade)

    def _settlement_plan(self, now_years, S_T, portfolios):
        if not isfinite(now_years) or now_years < 0 or not isfinite(S_T) or S_T <= 0:
            raise ValueError("Settlement requires finite nonnegative time and positive spot")
        reports, net_cash, quantities, kept_positions, closed_ids = [], {}, {}, {}, set()
        for trader_id, positions in self.positions.items():
            kept = []
            for pos in positions:
                if not pos.contract.is_expired(now_years):
                    kept.append(pos)
                    continue
                if trader_id not in portfolios:
                    raise ValueError("Unregistered settlement counterparty")
                intrinsic = (max(S_T - pos.contract.strike, 0.0)
                             if pos.contract.option_type is OptionType.CALL
                             else max(pos.contract.strike - S_T, 0.0))
                payoff = pos.quantity * intrinsic * pos.contract.multiplier
                if not isfinite(payoff):
                    raise ValueError("Non-finite settlement payoff")
                net_cash[trader_id] = net_cash.get(trader_id, 0.0) + payoff
                quantities[pos.contract.id] = quantities.get(pos.contract.id, 0.0) + pos.quantity
                closed_ids.add(pos.contract.id)
                reports.append(dict(trader_id=trader_id, contract_id=pos.contract.id,
                                    option_type=pos.contract.option_type.value,
                                    strike=pos.contract.strike, quantity=pos.quantity,
                                    multiplier=pos.contract.multiplier, S_T=S_T,
                                    intrinsic=intrinsic, payoff=payoff, time_years=now_years,
                                    expiry_years=pos.contract.expiry_years))
            kept_positions[trader_id] = kept
        if any(not isclose(q, 0.0, abs_tol=1e-10) for q in quantities.values()):
            raise ValueError("Settlement requires balanced long/short counterparties")
        return reports, net_cash, kept_positions, closed_ids

    def settle_expired(self, now_years: float, S_T: float, portfolios: dict) -> list[dict]:
        """Cash-settle expired exposures atomically, without borrowing or haircut.

        Closed positions are removed, making repeated settlement idempotent.
        A payer shortfall raises before changing any balances or positions.
        """
        return settle_option_books((self,), now_years, S_T, portfolios)


def settle_option_books(books, now_years, S_T, portfolios):
    """Prepare every book, check aggregate net payments, then commit once."""
    plans = [book._settlement_plan(now_years, S_T, portfolios) for book in books]
    aggregate = {}
    for _, changes, _, _ in plans:
        for trader_id, change in changes.items():
            aggregate[trader_id] = aggregate.get(trader_id, 0.0) + change
    for trader_id, change in aggregate.items():
        cash = portfolios[trader_id].cash
        if not isfinite(cash) or not isfinite(cash + change) or cash + change < 0:
            raise ValueError(f"Settlement shortfall for {trader_id}: cash={cash}, net_payment={change}")
    for trader_id, change in aggregate.items():
        portfolios[trader_id].cash += change
    reports = []
    for index, (book, plan) in enumerate(zip(books, plans)):
        entries, _, kept, closed = plan
        book.positions = kept
        book.settled_contracts.update(closed)
        reports.extend(dict(market_index=index, **entry) for entry in entries)
    return reports


def option_fee(premium_total: float, fee_rate: float) -> float:
    """Taker fee in USD on the total premium. Clipped to [0, premium_total)."""
    if not isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be in [0, 1)")
    if not isfinite(premium_total) or premium_total < 0:
        raise ValueError("premium_total must be finite and nonnegative")
    return premium_total * fee_rate


def atm_implied_vol(S: float, K: float, T: float, r: float, premium: float,
                    option_type: OptionType, q: float = 0.0) -> float:
    """Implied volatility of one option from its traded premium.

    premium here is price_per_btc (per BTC of underlying notional), matching
    the Black-Scholes convention used in pricing.py.
    """
    return implied_volatility(premium, S, K, T, r, option_type, q)
