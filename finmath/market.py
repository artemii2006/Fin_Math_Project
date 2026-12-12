"""Finite-depth dealer quotes with immediate-or-cancel incoming BTC orders.

Initial implementation generated with OpenAI Codex, 2026-12-11.
Conceptual reference: FinMath Seminar 11, sections 1 and 5 (dealer quotes).
The matching and accounting implementation is new; team review is required.
"""

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class Portfolio:
    cash: float
    btc: float

    def __post_init__(self):
        if not all(isfinite(x) and x >= 0 for x in (self.cash, self.btc)):
            raise ValueError("Initial cash and BTC must be finite and nonnegative")

    def equity(self, spot: float) -> float:
        return self.cash + self.btc * spot


@dataclass(frozen=True)
class Order:
    trader_id: str
    side: Side
    quantity: float
    limit_price: float

    def __post_init__(self):
        if not isinstance(self.side, Side):
            raise ValueError("side must be a Side member")
        if not self.trader_id:
            raise ValueError("trader_id must not be empty")
        if not all(isfinite(x) and x > 0 for x in (self.quantity, self.limit_price)):
            raise ValueError("Order quantity and limit price must be finite and positive")


@dataclass(frozen=True)
class Trade:
    step: int
    buyer_id: str
    seller_id: str
    taker_id: str
    quantity: float
    price: float
    fee: float


@dataclass
class _Quote:
    order: Order
    remaining: float


class Market:
    """Cash-funded spot market; borrowing and short selling are disabled.

    Dealers post quotes each step. Incoming orders consume the best opposite
    prices first; ties follow quote insertion order. Any unfilled incoming
    quantity is cancelled. Quotes do not trade against one another.
    Only the taker pays a proportional fee, credited to fees_collected.
    Execution rechecks available funds and BTC; quotes reserve no assets.
    """

    def __init__(self, portfolios: dict[str, Portfolio], initial_spot: float,
                 fee_rate: float = 0.0):
        if not isfinite(initial_spot) or initial_spot <= 0:
            raise ValueError("initial_spot must be finite and positive")
        if not isfinite(fee_rate) or not 0 <= fee_rate < 1:
            raise ValueError("fee_rate must be in [0, 1)")
        if len({id(p) for p in portfolios.values()}) != len(portfolios):
            raise ValueError("Each trader must have a separate portfolio")
        self.portfolios = portfolios
        self.spot = initial_spot
        self.fee_rate = fee_rate
        self.fees_collected = 0.0
        self.step = -1
        self.trades: list[Trade] = []
        self._quotes: list[_Quote] = []

    def begin_step(self, quotes: list[Order]) -> None:
        """Cancel previous quotes and install a fresh dealer quote batch."""
        for quote in quotes:
            if quote.trader_id not in self.portfolios:
                raise ValueError(f"Unknown dealer: {quote.trader_id}")
        self.step += 1
        self._quotes = [_Quote(q, q.quantity) for q in quotes]

    def execute(self, order: Order) -> list[Trade]:
        """Execute against posted quotes, returning only actual fills.

        The last transaction price becomes spot; no trade leaves spot unchanged.
        Incoming order sequence is chosen by the future simulation scheduler.
        """
        if self.step < 0:
            raise RuntimeError("Call begin_step before submitting orders")
        if order.trader_id not in self.portfolios:
            raise ValueError(f"Unknown trader: {order.trader_id}")
        buying = order.side == Side.BUY
        candidates = sorted(
            (q for q in self._quotes
             if q.order.side != order.side and q.order.trader_id != order.trader_id),
            key=lambda q: q.order.limit_price if buying else -q.order.limit_price,
        )
        remaining = order.quantity
        fills = []
        for quote in candidates:
            price = quote.order.limit_price
            if (buying and price > order.limit_price) or (
                not buying and price < order.limit_price
            ):
                break
            buyer_id = order.trader_id if buying else quote.order.trader_id
            seller_id = quote.order.trader_id if buying else order.trader_id
            buyer = self.portfolios[buyer_id]
            seller = self.portfolios[seller_id]
            buyer_unit_cost = price * (1 + self.fee_rate if buying else 1)
            quantity = min(remaining, quote.remaining, seller.btc,
                           buyer.cash / buyer_unit_cost)
            if quantity <= 0:
                continue
            notional = quantity * price
            fee = notional * self.fee_rate
            buyer.cash = max(0.0, buyer.cash - quantity * buyer_unit_cost)
            buyer.btc += quantity
            seller.btc = max(0.0, seller.btc - quantity)
            seller.cash += notional * (1 if buying else 1 - self.fee_rate)
            self.fees_collected += fee
            quote.remaining = max(0.0, quote.remaining - quantity)
            remaining = max(0.0, remaining - quantity)
            trade = Trade(self.step, buyer_id, seller_id, order.trader_id,
                          quantity, price, fee)
            fills.append(trade)
            self.trades.append(trade)
            self.spot = price
            if remaining == 0:
                break
        return fills

    def remaining_quotes(self) -> tuple[Order, ...]:
        """Immutable copies of remaining posted depth, not reserved funding.

        Capturing this view never refreshes quotes or advances time. Multiple
        agents may observe the same volume; funds are rechecked on execution.
        """
        return tuple(Order(q.order.trader_id, q.order.side, q.remaining,
                           q.order.limit_price) for q in self._quotes if q.remaining > 0)
