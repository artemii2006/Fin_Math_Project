"""Reproducible spot simulation with a shared external hedging phase."""

from dataclasses import dataclass, replace
from math import exp, isfinite, log, sqrt
from random import Random
from statistics import mean, stdev
from types import MappingProxyType

from finmath.agents import Fundamentalist, NoiseTrader, SpotDealer, TrendFollower
from finmath.market import Market, Order, Portfolio, Side, Trade
from finmath.volatility import RollingVolatilityConfig, VolatilityEstimate, estimate_volatility
from finmath.hedging import (HedgeAccount, HedgeContext, HedgeDecision, HedgeOrderExecution,
                             HedgePluginInfo, HedgeReport, HedgeSpec, load_hedgers)
from finmath.options.market import (OptionAccountSpec, OptionMarketContext, OptionMarketSpec,
                                    OptionMarketPluginInfo, OptionStepResult, OptionQuote, load_option_markets)
from finmath.options.positions import OptionPosition
from finmath.options.trading import settle_option_books


@dataclass(frozen=True)
class Participant:
    """Immutable initial conditions; run() creates fresh mutable portfolios."""

    strategy: Fundamentalist | TrendFollower | NoiseTrader | SpotDealer
    initial_cash: float
    initial_btc: float

    def __post_init__(self):
        if not isinstance(self.strategy, (Fundamentalist, TrendFollower, NoiseTrader, SpotDealer)):
            raise ValueError("Unsupported strategy")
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
    option_markets: tuple[OptionMarketSpec, ...] = ()
    volatility_config: RollingVolatilityConfig = RollingVolatilityConfig()
    option_accounts: tuple[OptionAccountSpec, ...] = ()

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
        if not isinstance(self.option_markets, tuple) or not all(
                isinstance(m, OptionMarketSpec) for m in self.option_markets):
            raise ValueError("option_markets must be a tuple of OptionMarketSpec objects")
        if not isinstance(self.option_accounts, tuple) or not all(
                isinstance(a, OptionAccountSpec) for a in self.option_accounts):
            raise ValueError("option_accounts must be a tuple of OptionAccountSpec objects")
        all_ids = ids + [h.trader_id for h in self.hedgers] + [a.trader_id for a in self.option_accounts]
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
class OptionAccountSnapshot:
    trader_id: str
    positions: tuple[OptionPosition, ...]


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
    option_trades: tuple[dict, ...] = ()
    option_settlements: tuple[dict, ...] = ()
    atm_ivs: tuple[dict, ...] = ()
    option_ivs: tuple[dict, ...] = ()
    option_positions: tuple[OptionAccountSnapshot, ...] = ()
    option_fees_collected: float = 0.0
    option_rejections: tuple[dict, ...] = ()
    option_quotes: tuple[OptionQuote, ...] = ()
    option_forecasts: tuple[dict, ...] = ()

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
    option_plugins: tuple[OptionMarketPluginInfo, ...] = ()

    @property
    def prices(self) -> tuple[float, ...]:
        return (self.config.initial_history[-1],) + tuple(r.closing_spot for r in self.records)

    @property
    def analysis_records(self) -> tuple[StepRecord, ...]:
        return self.records[self.config.burn_in:]

    @property
    def analysis_prices(self) -> tuple[float, ...]:
        return self.prices[self.config.burn_in:]

    @property
    def analysis_log_returns(self) -> tuple[float, ...]:
        return tuple(r.log_return for r in self.analysis_records)

    @property
    def realized_volatility(self) -> float | None:
        returns = self.analysis_log_returns
        return stdev(returns) / sqrt(self.config.step_years) if len(returns) >= 2 else None


def _snapshots(market: Market) -> tuple[AccountSnapshot, ...]:
    return tuple(AccountSnapshot(trader_id, p.cash, p.btc, p.equity(market.spot))
                 for trader_id, p in market.portfolios.items())


def run(config: SimulationConfig, seed: int) -> SimulationResult:
    """Run isolated state using only a local RNG for order/dealer scheduling."""
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    rng = Random(seed)
    noise_rng = Random(f"{seed}:noise")
    news_rng = Random(f"{seed}:news")
    hedge_rng = Random(f"{seed}:hedge_execution")
    hedgers = load_hedgers(config.hedgers, seed)
    option_market_instances = load_option_markets(config.option_markets, seed)
    portfolios = {p.strategy.trader_id: Portfolio(p.initial_cash, p.initial_btc)
                  for p in config.participants}
    portfolios.update({h.trader_id: Portfolio(h.initial_cash, h.initial_btc) for h in config.hedgers})
    portfolios.update({a.trader_id: Portfolio(a.initial_cash, a.initial_btc) for a in config.option_accounts})
    for _, component, _, _ in option_market_instances:
        for trader_id in (*getattr(component, "investor_ids", ()), getattr(component, "mm_id", None)):
            if trader_id is not None and trader_id not in portfolios:
                raise ValueError(f"Unregistered option account: {trader_id}")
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
        known_history = tuple(history)
        opening_spot = known_history[-1]
        decision_volatility = volatility
        if config.fundamental_anchor == "public_news" and config.news_volatility:
            sigma = config.news_volatility
            news_log += -0.5 * sigma ** 2 * config.step_years + sigma * sqrt(config.step_years) * news_rng.gauss(0, 1)
        fundamental_multiplier = exp(news_log) if config.fundamental_anchor == "public_news" else 1.0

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

        rng.shuffle(orders)
        fills = []
        for order in orders:
            fills.extend(market.execute(order))

        # A single provisional price is shared by option quoting and hedging.
        spot_flow = sum(t.quantity if t.taker_id == t.buyer_id else -t.quantity for t in fills)
        provisional_depth = max(config.flow_depth_floor_btc,
                                sum(q.quantity for q in quotes if q.side == Side.BUY),
                                sum(q.quantity for q in quotes if q.side == Side.SELL))
        decision_spot = (flow_reference * exp(config.flow_impact * spot_flow / provisional_depth)
                         if config.price_mark == "flow_reference" else market.spot)
        # Privileged option matching services book premiums on the SAME accounts.
        step_option_trades = []
        step_option_atm_ivs = []
        step_option_settlements = []
        step_option_ivs = []
        step_option_rejections = []
        option_books = []
        step_option_quotes = []
        step_option_forecasts = []
        option_contexts = []
        if option_market_instances:
            for spec_i, market_obj, book, info in option_market_instances:
                previous_trades = len(book.trades)
                ctx = OptionMarketContext(
                    step=step,
                    time_years=(step + 1) * config.step_years,
                    step_years=config.step_years,
                    spot=decision_spot,
                    history=known_history + (decision_spot,),
                    accounts_cash=MappingProxyType({k: p.cash for k, p in portfolios.items()}),
                    option_positions=MappingProxyType({k: tuple(v) for k, v in book.positions.items()}),
                    portfolios=portfolios,
                    closing_spot=None,
                    volatility=decision_volatility,
                )
                prepare = getattr(market_obj, "prepare_quotes", None)
                if prepare is not None:
                    option_quote_snapshot = tuple(prepare(ctx))
                    if not all(isinstance(q, OptionQuote) and q.step == step
                               and q.time_years == ctx.time_years and q.spot == ctx.spot for q in option_quote_snapshot):
                        raise ValueError("Invalid pre-execution option quote snapshot")
                    step_option_quotes.extend(option_quote_snapshot)
                option_contexts.append((market_obj, book, ctx, previous_trades))
            # Freeze every component's quotes before the first option fill.
            for market_obj, book, ctx, previous_trades in option_contexts:
                step_result = market_obj.on_step(ctx)
                if not isinstance(step_result, OptionStepResult):
                    raise ValueError("Option market must return OptionStepResult")
                if tuple(book.trades[previous_trades:]) != step_result.trades:
                    raise ValueError("Option-market reports must match actual ledger trades")
                for trade in step_result.trades:
                    step_option_trades.append({
                        "step": trade.step,
                        "buyer_id": trade.buyer_id,
                        "seller_id": trade.seller_id,
                        "contract_id": trade.contract.id,
                        "quantity": trade.quantity,
                        "premium_per_contract": trade.premium_per_contract,
                        "multiplier": trade.contract.multiplier,
                        "total_premium": trade.total_premium,
                        "fee": trade.fee,
                        "time_years": ctx.time_years,
                        "strike": trade.contract.strike,
                        "expiry_years": trade.contract.expiry_years,
                        "option_type": trade.contract.option_type.value,
                    })
                for iv_obs in step_result.atm_ivs:
                    step_option_atm_ivs.append({"step": step, **iv_obs})
                step_option_ivs.extend(dict(step=step, **o) for o in step_result.option_ivs)
                step_option_rejections.extend(dict(step=step, **o) for o in step_result.rejections)
                step_option_forecasts.extend(dict(step=step, **s) for s in step_result.forecast_statistics)
                option_books.append((market_obj, book))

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
            all_option_positions = {}
            for _, book in option_books:
                for tid, plist in book.positions.items():
                    all_option_positions.setdefault(tid, []).extend(plist)
            for spec_h, agent, _ in hedgers:
                account = portfolios[spec_h.trader_id]
                before = HedgeAccount(spec_h.trader_id, account.cash, account.btc)
                context = HedgeContext(step, (step + 1) * config.step_years, config.step_years,
                                       opening_spot, decision_spot, known_history + (decision_spot,),
                                       before, remaining_quotes, spot_trades, config.fee_rate,
                                       volatility=decision_volatility,
                                       option_positions=(tuple(all_option_positions.get(spec_h.trader_id, ()))
                                                         if option_market_instances else None))
                decision = agent.on_step(context)
                if not isinstance(decision, HedgeDecision):
                    raise ValueError(f"Hedger {spec_h.trader_id} must return HedgeDecision")
                if any(o.trader_id != spec_h.trader_id for o in decision.orders):
                    raise ValueError(f"Hedger {spec_h.trader_id} may only submit its own orders")
                pending_hedges.append((agent, context, decision))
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

        signed_flow = sum(t.quantity if t.taker_id == t.buyer_id else -t.quantity for t in fills)
        depth = max(config.flow_depth_floor_btc,
                    sum(q.quantity for q in quotes if q.side == Side.BUY),
                    sum(q.quantity for q in quotes if q.side == Side.SELL))
        if config.dealer_anchor == "order_flow":
            flow_reference *= exp(config.flow_impact * signed_flow / depth)
        if fills:
            last_trade_price = fills[-1].price
        if config.price_mark == "flow_reference":
            market.spot = flow_reference

        volatility = estimate_volatility(known_history + (market.spot,), config.step_years,
                                         config.volatility_config)

        # Preserve hedge cash BEFORE settlement; its transfers are logged separately.
        after_hedges = {context.account.trader_id: HedgeAccount(
            context.account.trader_id, portfolios[context.account.trader_id].cash,
            portfolios[context.account.trader_id].btc) for _, context, _, _ in executed_hedges}
        # Engine-owned settlement across all books is atomic and uses final marks.
        if option_books:
            settlements = settle_option_books(tuple(book for _, book in option_books),
                                               (step + 1) * config.step_years, market.spot, portfolios)
            step_option_settlements.extend(dict(step=step, **s) for s in settlements)

        hedge_reports = []
        for agent, context, decision, executions in executed_hedges:
            account = portfolios[context.account.trader_id]
            report = HedgeReport(step, (step + 1) * config.step_years, context.spot, market.spot,
                                 context.account, after_hedges[context.account.trader_id],
                                 decision, executions, decision_volatility, volatility,
                                 after_settlement=(HedgeAccount(context.account.trader_id, account.cash, account.btc)
                                                   if option_books else None))
            hedge_reports.append(report)
            agent.on_execution(report)

        history.append(market.spot)
        final_positions = {}
        for _, book in option_books:
            for trader_id, positions in book.positions.items():
                final_positions.setdefault(trader_id, []).extend(positions)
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
            option_trades=tuple(step_option_trades),
            option_settlements=tuple(step_option_settlements),
            atm_ivs=tuple(step_option_atm_ivs),
            option_ivs=tuple(step_option_ivs),
            option_positions=tuple(OptionAccountSnapshot(t, tuple(p)) for t, p in sorted(final_positions.items())),
            option_fees_collected=sum(book.fees_collected for _, book in option_books),
            option_rejections=tuple(step_option_rejections),
            option_quotes=tuple(step_option_quotes),
            option_forecasts=tuple(step_option_forecasts),
        ))

    return SimulationResult(config, seed, initial_accounts, tuple(records), tuple(h[2] for h in hedgers),
                            tuple(item[3] for item in option_market_instances))
