"""BTC strategies adapted from FinMath Seminar 11, sections 2–5.

Source: FinMath_Seminar11.ipynb by Bashminova D. A., HSE FCS.
Fundamental demand a*(v-p) and chartist demand b*sign(p[t]-p[t-tau])
are adapted to USD/BTC prices and BTC quantities. Limit prices, order caps,
and cash/inventory checks are project extensions.
Implementation generated with OpenAI Codex, 2026-12-11.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, log, tanh
from random import Random

from finmath.market import Order, Portfolio, Side


def _positive(name: str, value: float) -> None:
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")


def _check_inputs(history: Sequence[float], portfolio: Portfolio,
                  fee_rate: float) -> float:
    if len(history) == 0:
        raise ValueError("History must contain the current price")
    _positive("Current price", history[-1])
    if not isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be in [0, 1)")
    if not all(isfinite(x) and x >= 0 for x in (portfolio.cash, portfolio.btc)):
        raise ValueError("Cash and BTC must be finite and nonnegative")
    return history[-1]


def _funded_order(trader_id: str, demand: float, limit_price: float,
                  portfolio: Portfolio, fee_rate: float) -> Order | None:
    """Convert signed BTC demand to a feasible order without changing balances."""
    if demand == 0:
        return None
    side = Side.BUY if demand > 0 else Side.SELL
    if side == Side.BUY:
        # Budget at the worst permitted execution price, including the taker fee.
        available = portfolio.cash / (limit_price * (1 + fee_rate))
    else:
        available = portfolio.btc
    quantity = min(abs(demand), available)
    if quantity <= 0:
        return None
    return Order(trader_id, side, quantity, limit_price)


@dataclass(frozen=True)
class Fundamentalist:
    """Linear demand towards an agent's subjective BTC value.

    Prices and fundamental_value are USD/BTC; aggressiveness converts their
    difference into BTC demand. max_order_btc limits the quantity per decision.
    fundamental_value is a model belief, not an observable intrinsic BTC value.
    With relative_signal=True the signal is log(value/spot), and aggressiveness
    is BTC per unit log gap rather than BTC per absolute price difference.
    """

    trader_id: str
    fundamental_value: float
    aggressiveness: float
    max_order_btc: float
    relative_signal: bool = False

    def __post_init__(self):
        if not self.trader_id:
            raise ValueError("trader_id must not be empty")
        for name in ("fundamental_value", "aggressiveness", "max_order_btc"):
            _positive(name, getattr(self, name))
        if not isinstance(self.relative_signal, bool):
            raise ValueError("relative_signal must be boolean")

    def make_order(self, history: Sequence[float], portfolio: Portfolio,
                   fee_rate: float = 0.0) -> Order | None:
        spot = _check_inputs(history, portfolio, fee_rate)
        # Seminar 11, section 2: D = a * (v - p).
        gap = (log(self.fundamental_value) - log(spot) if self.relative_signal else
               self.fundamental_value - spot)
        demand = self.aggressiveness * gap
        demand = max(-self.max_order_btc, min(demand, self.max_order_btc))
        # Do not buy above the subjective value or sell below it (before fees).
        return _funded_order(self.trader_id, demand, self.fundamental_value,
                             portfolio, fee_rate)


@dataclass(frozen=True)
class TrendFollower:
    """Fixed-size demand in the direction of a lookback price change.

    lookback counts observed time intervals, requiring lookback+1 prices.
    max_slippage bounds the allowed price move from the current observed spot;
    it is a project execution rule, not part of the seminar's demand formula.
    signal_scale optionally replaces sign with tanh(log return / scale).
    """

    trader_id: str
    trade_size_btc: float
    lookback: int
    max_slippage: float
    signal_scale: float | None = None

    def __post_init__(self):
        if not self.trader_id:
            raise ValueError("trader_id must not be empty")
        _positive("trade_size_btc", self.trade_size_btc)
        if isinstance(self.lookback, bool) or not isinstance(self.lookback, int) or self.lookback < 1:
            raise ValueError("lookback must be a positive integer")
        if not isfinite(self.max_slippage) or not 0 <= self.max_slippage < 1:
            raise ValueError("max_slippage must be in [0, 1)")
        if self.signal_scale is not None:
            _positive("signal_scale", self.signal_scale)

    def make_order(self, history: Sequence[float], portfolio: Portfolio,
                   fee_rate: float = 0.0) -> Order | None:
        spot = _check_inputs(history, portfolio, fee_rate)
        if len(history) <= self.lookback:
            return None
        past = history[-1 - self.lookback]
        _positive("Lookback price", past)
        # Seminar 11, section 3: D = b * sign(p[t] - p[t-tau]).
        direction = 1 if spot > past else -1 if spot < past else 0
        # Optional project extension: a weak trend gives a small order rather
        # than the seminar's full bang-bang order. No future returns are used.
        signal = (direction if self.signal_scale is None else
                  tanh((log(spot) - log(past)) / self.signal_scale))
        demand = self.trade_size_btc * signal
        limit_price = spot * (1 + direction * self.max_slippage)
        return _funded_order(self.trader_id, demand, limit_price,
                             portfolio, fee_rate)


@dataclass(frozen=True)
class SpotDealer:
    """Finite bid/ask ladders with the Seminar 11 section 5 inventory skew.

    bid_i = mid - half_spread - sensitivity * inventory - i * level_spacing
    ask_i = mid + half_spread - sensitivity * inventory + i * level_spacing

    Project adaptation: inventory = portfolio.btc - target_btc because this
    market forbids short BTC positions. Negative inventory means below target,
    not a negative BTC balance. Quotes share the available cash/BTC budget.
    Quote generation changes no balances; fills and refresh timing belong to
    Market and its caller. No artificial inventory decay is applied.
    relative_quotes=True applies spread/skew in log-price units instead of USD.
    """

    trader_id: str
    target_btc: float
    half_spread: float
    inventory_sensitivity: float
    level_sizes: tuple[float, ...] = (0.5,)
    level_spacing: float = 0.0
    relative_quotes: bool = False

    def __post_init__(self):
        if not self.trader_id:
            raise ValueError("trader_id must not be empty")
        _positive("half_spread", self.half_spread)
        for name in ("target_btc", "inventory_sensitivity", "level_spacing"):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if not isinstance(self.level_sizes, tuple) or not self.level_sizes:
            raise ValueError("level_sizes must be a nonempty tuple")
        for size in self.level_sizes:
            _positive("Level size", size)
        if not isinstance(self.relative_quotes, bool):
            raise ValueError("relative_quotes must be boolean")

    def make_quotes(self, mid: float, portfolio: Portfolio) -> list[Order]:
        """Return funded BUY/SELL quotes; mid is supplied by the caller.

        Price distances are USD/BTC in absolute mode, dimensionless in relative
        mode; all sizes and target_btc are BTC.
        Sensitivity is the price shift per one BTC of inventory deviation.
        The dealer is passive, so its bids need no taker-fee allowance.
        """
        _check_inputs((mid,), portfolio, fee_rate=0.0)
        inventory = portfolio.btc - self.target_btc
        skew = -self.inventory_sensitivity * inventory
        if self.relative_quotes:
            # Optional log-price version: dimensionless spread/skew, always
            # positive quotes; scaling the currency unit scales all prices.
            from math import exp
            prices = [(mid * exp(skew - self.half_spread - i * self.level_spacing),
                       mid * exp(skew + self.half_spread + i * self.level_spacing))
                      for i in range(len(self.level_sizes))]
        else:
            prices = [
                (mid - self.half_spread + skew - i * self.level_spacing,
                 mid + self.half_spread + skew + i * self.level_spacing)
                for i in range(len(self.level_sizes))
            ]
        # Reject invalid parameters at this mid rather than silently clip prices
        # and change the spread/inventory rule.
        for bid, ask in prices:
            _positive("Bid price", bid)
            _positive("Ask price", ask)
        cash_left, btc_left = portfolio.cash, portfolio.btc
        bids, asks = [], []
        for size, (bid, ask) in zip(self.level_sizes, prices):
            buy_size = min(size, cash_left / bid)
            sell_size = min(size, btc_left)
            if buy_size > 0:
                bids.append(Order(self.trader_id, Side.BUY, buy_size, bid))
                cash_left = max(0.0, cash_left - buy_size * bid)
            if sell_size > 0:
                asks.append(Order(self.trader_id, Side.SELL, sell_size, ask))
                btc_left = max(0.0, btc_left - sell_size)
        return bids + asks


@dataclass(frozen=True)
class NoiseTrader:
    """Budgeted liquidity demand from a random target BTC wealth fraction.

    Concept: noise trading, Seminar 11 section 4. Project extension: random
    portfolio targets instead of unconstrained Gaussian order quantities.
    Target weights use independent Gaussian draws, clipped to [0, 1]; no
    volatility clustering or fat tails are imposed. Codex, 2026-12-12.
    """

    trader_id: str
    target_weight: float
    weight_noise: float
    max_order_btc: float
    max_slippage: float
    activity_probability: float = 1.0

    def __post_init__(self):
        if not self.trader_id:
            raise ValueError("trader_id must not be empty")
        for name in ("target_weight", "activity_probability"):
            value = getattr(self, name)
            if not isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be in [0, 1]")
        if not isfinite(self.weight_noise) or self.weight_noise < 0:
            raise ValueError("weight_noise must be finite and nonnegative")
        _positive("max_order_btc", self.max_order_btc)
        if not isfinite(self.max_slippage) or not 0 <= self.max_slippage < 1:
            raise ValueError("max_slippage must be in [0, 1)")

    def make_order(self, history: Sequence[float], portfolio: Portfolio,
                   fee_rate: float = 0.0, *, rng: Random) -> Order | None:
        spot = _check_inputs(history, portfolio, fee_rate)
        if rng.random() >= self.activity_probability:
            return None
        weight = min(1.0, max(0.0, rng.gauss(self.target_weight, self.weight_noise)))
        target_btc = weight * portfolio.equity(spot) / spot
        demand = max(-self.max_order_btc, min(target_btc - portfolio.btc, self.max_order_btc))
        direction = 1 if demand > 0 else -1 if demand < 0 else 0
        limit = spot * (1 + direction * self.max_slippage)
        return _funded_order(self.trader_id, demand, limit, portfolio, fee_rate)
