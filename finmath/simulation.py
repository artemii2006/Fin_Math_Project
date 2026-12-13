"""Reproducible spot simulation with a shared external hedging phase."""

from dataclasses import dataclass, replace
from math import exp, isfinite, log, sqrt
from random import Random
from statistics import mean, stdev

from finmath.agents import Fundamentalist, NoiseTrader, SpotDealer, TrendFollower
from finmath.market import Market, Order, Portfolio, Side, Trade
from finmath.volatility import RollingVolatilityConfig, VolatilityEstimate, estimate_volatility
from finmath.hedging import (HedgeAccount, HedgeContext, HedgeDecision, HedgeOrderExecution,
                             HedgePluginInfo, HedgeReport, HedgeSpec, load_hedgers)


@dataclass(frozen=True)
class Participant:
    """Immutable initial conditions; run() creates fresh mutable portfolios."""

    strategy: Fundamentalist | TrendFollower | NoiseTrader | SpotDealer
    initial_cash: float
    initial_btc: float

    def __post_init__(self):
        if not isinstance(self.strategy, (Fundamentalist, TrendFollower, NoiseTrader, SpotDealer)):
            raise ValueError("Unsupported strategy")
        # Reuse the portfolio's finite, nonnegative balance validation.
        Portfolio(self.initial_cash, self.initial_btc)


@dataclass(frozen=True)
class SimulationConfig:
    participants: tuple[Participant, ...]
    steps: int = 1500
    burn_in: int = 300
    step_years: float = 1 / 365
    initial_history: tuple[float, ...] = (100.0,)
    fee_rate: float = 0.0
    dealer_anchor: str = "last_trade"
    fundamental_anchor: str = "fixed"
    fundamental_window: int = 20
    flow_impact: float = 0.15
    flow_depth_floor_btc: float = 1.0
    news_volatility: float = 0.0
    price_mark: str = "last_trade"
    hedgers: tuple[HedgeSpec, ...] = ()
    volatility_config: RollingVolatilityConfig = RollingVolatilityConfig()

    def __post_init__(self):
        if not isinstance(self.volatility_config, RollingVolatilityConfig):
            raise ValueError("volatility_config must be a RollingVolatilityConfig")
        if not isinstance(self.participants, tuple) or not self.participants:
            raise ValueError("participants must be a nonempty tuple")
        if not all(isinstance(p, Participant) for p in self.participants):
            raise ValueError("Each participant must be a Participant")
        ids = [p.strategy.trader_id for p in self.participants]
        if len(set(ids)) != len(ids):
            raise ValueError("Participant IDs must be unique")
        if not isinstance(self.hedgers, tuple) or not all(isinstance(h, HedgeSpec) for h in self.hedgers):
            raise ValueError("hedgers must be a tuple of HedgeSpec objects")
        all_ids = ids + [h.trader_id for h in self.hedgers]
        if len(set(all_ids)) != len(all_ids):
            raise ValueError("Spot and hedge account IDs must be unique")
        if not any(isinstance(p.strategy, SpotDealer) for p in self.participants):
            raise ValueError("At least one spot dealer is required")
        if isinstance(self.steps, bool) or not isinstance(self.steps, int) or self.steps < 1:
            raise ValueError("steps must be a positive integer")
        if (isinstance(self.burn_in, bool) or not isinstance(self.burn_in, int)
                or not 0 <= self.burn_in < self.steps):
            raise ValueError("burn_in must be an integer in [0, steps)")
        if not isfinite(self.step_years) or self.step_years <= 0:
            raise ValueError("step_years must be finite and positive")
        if (not isinstance(self.initial_history, tuple) or not self.initial_history
                or not all(isfinite(p) and p > 0 for p in self.initial_history)):
            raise ValueError("initial_history must be a nonempty tuple of positive finite prices")
        if not isfinite(self.fee_rate) or not 0 <= self.fee_rate < 1:
            raise ValueError("fee_rate must be in [0, 1)")
        if self.dealer_anchor not in ("last_trade", "previous_midquote", "fixed_initial", "order_flow"):
            raise ValueError("Unknown dealer_anchor")
        if self.fundamental_anchor not in ("fixed", "moving_average", "public_news"):
            raise ValueError("Unknown fundamental_anchor")
        if (isinstance(self.fundamental_window, bool) or not isinstance(self.fundamental_window, int)
                or self.fundamental_window < 1):
            raise ValueError("fundamental_window must be a positive integer")
        if not isfinite(self.flow_impact) or not 0 <= self.flow_impact <= 1:
            raise ValueError("flow_impact must be in [0, 1]")
        if not isfinite(self.flow_depth_floor_btc) or self.flow_depth_floor_btc <= 0:
            raise ValueError("flow_depth_floor_btc must be finite and positive")
        if not isfinite(self.news_volatility) or not 0 <= self.news_volatility <= 2:
            raise ValueError("news_volatility must be annualized and in [0, 2]")
        if self.news_volatility and self.fundamental_anchor != "public_news":
            raise ValueError("Nonzero news_volatility requires public_news anchor")
        if self.price_mark not in ("last_trade", "flow_reference"):
            raise ValueError("Unknown price_mark")
        if self.price_mark == "flow_reference" and self.dealer_anchor != "order_flow":
            raise ValueError("flow_reference marking requires order_flow dealer anchor")


@dataclass(frozen=True)
class AccountSnapshot:
    trader_id: str
    cash: float
    btc: float
    equity: float


@dataclass(frozen=True)
class StepRecord:
    """Post-step state, with the quotes and execution sequence that produced it."""

    step: int
    time_years: float
    opening_spot: float
    closing_spot: float
    log_return: float
    quotes: tuple[Order, ...]
    orders: tuple[Order, ...]
    trades: tuple[Trade, ...]
    accounts: tuple[AccountSnapshot, ...]
    fees_collected: float
    dealer_mid: float | None = None
    fundamental_shift: float = 0.0
    dealer_anchor_fallback: bool = False
    fundamental_multiplier: float = 1.0
    signed_flow_btc: float = 0.0
    quoted_depth_btc: float = 0.0
    next_flow_reference: float | None = None
    last_trade_price: float | None = None
    hedge_reports: tuple[HedgeReport, ...] = ()
    volatility: VolatilityEstimate | None = None
    closing_volatility: VolatilityEstimate | None = None

    @property
    def volume_btc(self) -> float:
        return sum(t.quantity for t in self.trades)


@dataclass(frozen=True)
class SimulationResult:
    config: SimulationConfig
    seed: int
    initial_accounts: tuple[AccountSnapshot, ...]
    records: tuple[StepRecord, ...]
    hedge_plugins: tuple[HedgePluginInfo, ...] = ()

    @property
    def prices(self) -> tuple[float, ...]:
        """Initial price plus one closing price per simulated step."""
        return (self.config.initial_history[-1],) + tuple(r.closing_spot for r in self.records)

    @property
    def analysis_records(self) -> tuple[StepRecord, ...]:
        return self.records[self.config.burn_in:]

    @property
    def analysis_prices(self) -> tuple[float, ...]:
        """Include the boundary price needed for the first retained return."""
        return self.prices[self.config.burn_in:]

    @property
    def analysis_log_returns(self) -> tuple[float, ...]:
        return tuple(r.log_return for r in self.analysis_records)

    @property
    def realized_volatility(self) -> float | None:
        """Annualized sample volatility using only post-burn-in returns.

        Returns None if fewer than two returns remain. Initial prehistory is
        available to strategies but never enters this final statistic.
        """
        returns = self.analysis_log_returns
        return stdev(returns) / sqrt(self.config.step_years) if len(returns) >= 2 else None


def _snapshots(market: Market) -> tuple[AccountSnapshot, ...]:
    return tuple(AccountSnapshot(trader_id, p.cash, p.btc, p.equity(market.spot))
                 for trader_id, p in market.portfolios.items())


def run(config: SimulationConfig, seed: int) -> SimulationResult:
    """Run isolated state using only a local RNG for order/dealer scheduling.

    Ordinary spot strategies decide on one pre-step history before execution.
    External hedgers then observe a common post-spot/pre-hedge snapshot.
    Dealer order is shuffled to randomize priority for equal quote prices;
    incoming orders are shuffled independently. Optional deterministic anchors
    support mechanism experiments; defaults preserve the original model.
    Optional noise agents use a separate RNG, public news changes beliefs, not
    traded prices. Legacy configs do not consume either RNG. Seeds need not yield different
    outcomes if order priority is immaterial.
    """
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    rng = Random(seed)
    noise_rng = Random(f"{seed}:noise")
    news_rng = Random(f"{seed}:news")
    hedge_rng = Random(f"{seed}:hedge_execution")
    hedgers = load_hedgers(config.hedgers, seed)
    portfolios = {p.strategy.trader_id: Portfolio(p.initial_cash, p.initial_btc)
                  for p in config.participants}
    portfolios.update({h.trader_id: Portfolio(h.initial_cash, h.initial_btc) for h in config.hedgers})
    history = list(config.initial_history)
    market = Market(portfolios, initial_spot=history[-1], fee_rate=config.fee_rate)
    initial_accounts = _snapshots(market)
    dealers = [p.strategy for p in config.participants if isinstance(p.strategy, SpotDealer)]
    traders = [p.strategy for p in config.participants if not isinstance(p.strategy, SpotDealer)]
    records = []
    previous_midquote = history[-1]
    initial_spot = history[-1]
    flow_reference = initial_spot
    news_log = 0.0
    last_trade_price = initial_spot
    volatility = estimate_volatility(history, config.step_years, config.volatility_config)

    for step in range(config.steps):
        # 1. Freeze public information. Current-step fills are not visible yet.
        known_history = tuple(history)
        opening_spot = known_history[-1]
        decision_volatility = volatility
        if config.fundamental_anchor == "public_news" and config.news_volatility:
            sigma = config.news_volatility
            news_log += -0.5 * sigma ** 2 * config.step_years + sigma * sqrt(config.step_years) * news_rng.gauss(0, 1)
        fundamental_multiplier = exp(news_log) if config.fundamental_anchor == "public_news" else 1.0

        # 2. Refresh all dealers together. Alternative reference prices are
        # experimental controls; none of them directly sets the traded price.
        fallback = config.dealer_anchor == "previous_midquote" and previous_midquote is None
        dealer_mid = (flow_reference if config.dealer_anchor == "order_flow" else
                      initial_spot if config.dealer_anchor == "fixed_initial" else
                      previous_midquote if config.dealer_anchor == "previous_midquote" and not fallback
                      else opening_spot)
        dealer_sequence = list(dealers)
        rng.shuffle(dealer_sequence)
        quotes = [quote for dealer in dealer_sequence
                  for quote in dealer.make_quotes(dealer_mid, portfolios[dealer.trader_id])]
        market.begin_step(quotes)
        bids = [q.limit_price for q in quotes if q.side == Side.BUY]
        asks = [q.limit_price for q in quotes if q.side == Side.SELL]
        previous_midquote = ((max(bids) + min(asks)) / 2
                             if bids and asks and max(bids) < min(asks) else None)

        # 3. Decide before trading. make_order() does not mutate portfolios.
        orders = []
        fundamental_shift = (mean(known_history[-config.fundamental_window:]) - initial_spot
                             if config.fundamental_anchor == "moving_average" else 0.0)
        for trader in traders:
            strategy = (replace(trader, fundamental_value=trader.fundamental_value * fundamental_multiplier + fundamental_shift)
                        if isinstance(trader, Fundamentalist) and config.fundamental_anchor != "fixed"
                        else trader)
            order = (strategy.make_order(known_history, portfolios[trader.trader_id], config.fee_rate, rng=noise_rng)
                     if isinstance(strategy, NoiseTrader) else
                     strategy.make_order(known_history, portfolios[trader.trader_id], config.fee_rate))
            if order is not None:
                orders.append(order)

        # 4. Randomized execution priority; unfilled incoming quantities expire.
        rng.shuffle(orders)
        fills = []
        for order in orders:
            fills.extend(market.execute(order))
        # 4b. All hedge agents observe the same post-spot/pre-hedge snapshot.
        # Factories never receive Market or live Portfolio references.
        pending_hedges = []
        if hedgers:
            spot_flow = sum(t.quantity if t.taker_id == t.buyer_id else -t.quantity for t in fills)
            provisional_depth = max(config.flow_depth_floor_btc,
                                    sum(q.quantity for q in quotes if q.side == Side.BUY),
                                    sum(q.quantity for q in quotes if q.side == Side.SELL))
            decision_spot = (flow_reference * exp(config.flow_impact * spot_flow / provisional_depth)
                             if config.price_mark == "flow_reference" else market.spot)
            remaining_quotes = market.remaining_quotes()
            spot_trades = tuple(fills)
            for spec, agent, _ in hedgers:
                account = portfolios[spec.trader_id]
                before = HedgeAccount(spec.trader_id, account.cash, account.btc)
                context = HedgeContext(step, (step + 1) * config.step_years, config.step_years,
                                       opening_spot, decision_spot, known_history + (decision_spot,),
                                       before, remaining_quotes, spot_trades, config.fee_rate,
                                       volatility=decision_volatility)
                decision = agent.on_step(context)
                if not isinstance(decision, HedgeDecision):
                    raise ValueError(f"Hedger {spec.trader_id} must return HedgeDecision")
                if any(o.trader_id != spec.trader_id for o in decision.orders):
                    raise ValueError(f"Hedger {spec.trader_id} may only submit its own orders")
                pending_hedges.append((agent, context, decision))
            # Validate every batch before the first hedge execution. Shuffle
            # only plugin priority, preserving each plugin's declared order.
            hedge_rng.shuffle(pending_hedges)
        executed_hedges = []
        for agent, context, decision in pending_hedges:
            executions = []
            for order in decision.orders:
                executed = tuple(market.execute(order))
                fills.extend(executed)
                orders.append(order)
                executions.append(HedgeOrderExecution(order, executed))
            executed_hedges.append((agent, context, decision, tuple(executions)))
        # New opt-in reference: signed EXECUTED taker flow, normalized by posted
        # depth. Unlike last-trade anchoring it does not add a half-spread per
        # print, and balanced executed flow leaves the reference unchanged.
        signed_flow = sum(t.quantity if t.taker_id == t.buyer_id else -t.quantity for t in fills)
        depth = max(config.flow_depth_floor_btc,
                    sum(q.quantity for q in quotes if q.side == Side.BUY),
                    sum(q.quantity for q in quotes if q.side == Side.SELL))
        if config.dealer_anchor == "order_flow":
            flow_reference *= exp(config.flow_impact * signed_flow / depth)
        if fills:
            last_trade_price = fills[-1].price
        if config.price_mark == "flow_reference":
            # Explicit alternative mark: post-flow reference, not a fictional
            # execution. Trade prices/cash transfers remain untouched. This
            # makes the updated public price visible next step without a
            # second last-print delay in the flow feedback loop.
            market.spot = flow_reference

        # The new close may update the NEXT decision's volatility, never the
        # volatility already used for this interval's option orders.
        volatility = estimate_volatility(known_history + (market.spot,), config.step_years,
                                         config.volatility_config)
        hedge_reports = []
        for agent, context, decision, executions in executed_hedges:
            account = portfolios[context.account.trader_id]
            report = HedgeReport(step, (step + 1) * config.step_years, context.spot, market.spot,
                                 context.account, HedgeAccount(context.account.trader_id, account.cash, account.btc),
                                 decision, executions, decision_volatility, volatility)
            hedge_reports.append(report)
            agent.on_execution(report)

        # 5. Append exactly one closing price, even when there were no trades.
        history.append(market.spot)
        records.append(StepRecord(
            step=step,
            time_years=(step + 1) * config.step_years,
            opening_spot=opening_spot,
            closing_spot=market.spot,
            log_return=log(market.spot) - log(opening_spot),
            quotes=tuple(quotes),
            orders=tuple(orders),
            trades=tuple(fills),
            accounts=_snapshots(market),
            fees_collected=market.fees_collected,
            dealer_mid=dealer_mid,
            fundamental_shift=fundamental_shift,
            dealer_anchor_fallback=fallback,
            fundamental_multiplier=fundamental_multiplier,
            signed_flow_btc=signed_flow,
            quoted_depth_btc=depth,
            next_flow_reference=flow_reference if config.dealer_anchor == "order_flow" else None,
            last_trade_price=last_trade_price,
            hedge_reports=tuple(hedge_reports),
            volatility=decision_volatility,
            closing_volatility=volatility,
        ))

    return SimulationResult(config, seed, initial_accounts, tuple(records), tuple(h[2] for h in hedgers))
