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

Integration with `run()` is specified in OPTION_MARKET_CONTRACT.md but not
implemented here. The engine-owned option ledger and the option-market phase
are the next integration step; see that document.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .pricing import OptionType, implied_volatility
from .positions import OptionContract, OptionPosition, portfolio_delta_btc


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

    def add_position(self, trader_id: str, position: OptionPosition) -> None:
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

        buyer = portfolios[trade.buyer_id]
        seller = portfolios[trade.seller_id]
        premium = trade.total_premium  # already includes multiplier
        if buyer.cash < premium + trade.fee:
            raise ValueError(f"buyer {trade.buyer_id} cannot afford premium+fee")

        buyer.cash -= premium + trade.fee
        seller.cash += premium
        self.fees_collected += trade.fee

        # FIXED: entry_premium includes the multiplier, to match total_premium.
        # entry_premium is now USD per whole contract (not per BTC notional).
        entry = trade.premium_per_contract * trade.contract.multiplier

        self.add_position(trade.buyer_id, OptionPosition(
            contract=trade.contract, quantity=+trade.quantity,
            current_iv=iv_for_book,
            entry_premium=entry))
        self.add_position(trade.seller_id, OptionPosition(
            contract=trade.contract, quantity=-trade.quantity,
            current_iv=iv_for_book,
            entry_premium=entry))
        self.trades.append(trade)

    def settle_expired(self, now_years: float, S_T: float,
                       portfolios: dict) -> list[dict]:
        """Settle expired contracts at S_T and remove them from the book.

        For each expired position:
          payoff = signed_quantity * intrinsic * multiplier
          portfolios[trader_id].cash += payoff
        Returns one dict per closed position for logging.

        Idempotent: closed positions are removed, so a repeated call cannot
        pay twice. Settlement uses the supplied S_T (caller passes the
        engine's final closing mark in integration).
        """
        reports = []
        for trader_id, positions in self.positions.items():
            kept = []
            for pos in positions:
                if pos.contract.time_to_expiry(now_years) > 0:
                    kept.append(pos)
                    continue
                if pos.contract.option_type is OptionType.CALL:
                    intrinsic = max(S_T - pos.contract.strike, 0.0)
                else:
                    intrinsic = max(pos.contract.strike - S_T, 0.0)
                payoff = pos.quantity * intrinsic * pos.contract.multiplier
                portfolios[trader_id].cash += payoff
                reports.append(dict(
                    trader_id=trader_id,
                    contract_id=pos.contract.id,
                    option_type=pos.contract.option_type.value,
                    strike=pos.contract.strike,
                    quantity=pos.quantity,
                    multiplier=pos.contract.multiplier,
                    S_T=S_T,
                    intrinsic=intrinsic,
                    payoff=payoff,
                ))
            self.positions[trader_id] = kept
        return reports


def option_fee(premium_total: float, fee_rate: float) -> float:
    """Taker fee in USD on the total premium. Clipped to [0, premium_total)."""
    if fee_rate < 0 or fee_rate >= 1:
        raise ValueError("fee_rate must be in [0, 1)")
    return premium_total * fee_rate


def atm_implied_vol(S: float, K: float, T: float, r: float, premium: float,
                    option_type: OptionType, q: float = 0.0) -> float:
    """Implied volatility of one option from its traded premium.

    premium here is price_per_btc (per BTC of underlying notional), matching
    the Black-Scholes convention used in pricing.py.
    """
    return implied_volatility(premium, S, K, T, r, option_type, q)