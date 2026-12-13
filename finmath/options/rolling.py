"""Two-sided option quotes, rolling issuance, and valuation-driven execution."""
from math import exp, isfinite
import random
from statistics import mean, pstdev

from .market import SimpleOptionMarket, OptionStepResult, OptionQuote
from .positions import OptionContract
from .pricing import OptionType, black_scholes_price, implied_volatility
from .trading import OptionTrade, option_fee




class RollingOptionMarket(SimpleOptionMarket):
    """Refresh near-ATM 30-day contracts without discarding existing positions.

    Investors may open long or short options, subject to quoted depth and premium
    funding. Option shorts have no margin model; settlement funding remains an
    explicit engine constraint. The ledger charges the premium buyer the fee.
    """
    def __init__(self, params, book):
        params = dict(params)
        params.setdefault("demand_mode", "valuation")
        params.setdefault("volatility_source", "market")
        params.setdefault("contract_id", "rolling")
        params.setdefault("quantity", 0.01)
        super().__init__(params, book)
        if self.demand_mode != "valuation":
            raise ValueError("Rolling options require valuation demand")
        self.forecast_volatility_source = params.get("forecast_volatility_source", "market")
        if self.forecast_volatility_source not in ("market", "fixed"):
            raise ValueError("Unknown investor forecast volatility source")
        self.L = float(params.get("L", 1.0))
        self.quote_quantity = float(params.get("quote_quantity", 0.1))
        self.tenor_days = float(params.get("tenor_days", 30.0))
        self.min_days = float(params.get("min_days", 25.0))
        self.max_days = float(params.get("max_days", 35.0))
        self.strike_band = float(params.get("strike_band", 0.05))
        self.strike_ratios = tuple(float(v) for v in params.get("strike_ratios", (0.95, 1, 1.05)))
        self.option_types = tuple(OptionType(v) for v in params.get("option_types", ("call",)))
        numbers = (self.L, self.quote_quantity, self.tenor_days, self.min_days,
                   self.max_days, self.strike_band, *self.strike_ratios)
        if not all(isfinite(v) for v in numbers) or self.L <= 0 or self.quote_quantity <= 0:
            raise ValueError("L and quote_quantity must be positive and finite")
        if not 25 <= self.min_days <= self.tenor_days <= self.max_days <= 35:
            raise ValueError("Rolling quote tenors must stay within 25–35 days")
        if not 0 < self.strike_band < 1 or not 0 <= self.spread < 1:
            raise ValueError("Invalid strike band or two-sided spread")
        if (not self.strike_ratios or 1.0 not in self.strike_ratios
                or any(v <= 0 for v in self.strike_ratios)
                or len(set(self.strike_ratios)) != len(self.strike_ratios)
                or not self.option_types or len(set(self.option_types)) != len(self.option_types)):
            raise ValueError("Use distinct positive strike ratios including 1 and distinct option types")
        self.prefix = self.contract.id
        self.multiplier = self.contract.multiplier
        self.listed = ()
        self.quotes = ()
        self.prepared_step = None
        self.rng = random.Random(int(params.get("seed", 0)))

    def _sigma(self, ctx):
        if self.volatility_source == "fixed":
            return self.base_vol
        if ctx.volatility is None:
            raise ValueError("Historical volatility required for market quoting")
        return ctx.volatility.annualized

    def prepare_quotes(self, ctx):
        """Called by the engine before any option service executes orders."""
        eligible = tuple(c for c in self.listed
                         if self.min_days - 1e-9 <= (c.expiry_years - ctx.time_years) * 365 <= self.max_days + 1e-9
                         and abs(c.strike / ctx.spot - 1) <= self.strike_band + 1e-12)
        if any(not any(c.option_type == kind and abs(c.strike / ctx.spot - 1) <= self.atm_tolerance
                       for c in eligible) for kind in self.option_types):
            expiry = ctx.time_years + self.tenor_days / 365
            eligible = tuple(OptionContract(f"{self.prefix}:{ctx.step}:{kind.value}:{i}",
                                           kind, ctx.spot * ratio, expiry, self.multiplier)
                             for kind in self.option_types
                             for i, ratio in enumerate(self.strike_ratios)
                             if abs(ratio - 1) <= self.strike_band + 1e-12)
        # Removing a listing never removes its open positions from the ledger.
        self.listed = eligible
        sigma = self._sigma(ctx)
        quotes = []
        budget = ctx.portfolios[self.mm_id].cash / max(len(eligible), 1)
        for c in eligible:
            T = c.expiry_years - ctx.time_years
            mid = black_scholes_price(ctx.spot, c.strike, T, self.rate, sigma, c.option_type, self.carry)
            discounted_spot = ctx.spot * exp(-self.carry * T)
            discounted_strike = c.strike * exp(-self.rate * T)
            lower = max((discounted_spot - discounted_strike) * (1 if c.option_type == OptionType.CALL else -1), 0)
            upper = discounted_spot if c.option_type == OptionType.CALL else discounted_strike
            # Bound prices, not IV; bid/ask midpoint remains an observable quote.
            bid = max(lower, mid * (1 - self.spread))
            ask = min(upper, mid * (1 + self.spread))
            size = self.quote_quantity * self.L
            cost = c.multiplier * bid * (1 + self.fee_rate)
            bid_size = min(size, budget / cost) if cost > 0 else size
            try:
                iv = implied_volatility((bid + ask) / 2, ctx.spot, c.strike, T,
                                        self.rate, c.option_type, self.carry)
                status = "ok"
            except ValueError:
                iv, status = None, "inversion_failed"
            quotes.append(OptionQuote(ctx.step, ctx.time_years, c.id, self.mm_id, ctx.spot,
                                      c.strike, c.expiry_years, T, T * 365, c.option_type.value,
                                      c.multiplier, bid, ask, bid_size, size, iv, status,
                                      abs(c.strike / ctx.spot - 1) <= self.atm_tolerance))
        self.quotes = tuple(quotes)
        self.prepared_step = (ctx.step, ctx.time_years, ctx.spot)
        return self.quotes

    def on_step(self, ctx):
        if self.prepared_step != (ctx.step, ctx.time_years, ctx.spot):
            raise ValueError("Prepare and record quotes before option execution")
        sigma = self._sigma(ctx)
        baseline = self.base_vol if self.forecast_volatility_source == "fixed" else sigma
        forecasts = tuple(baseline * factor for factor in self.forecast_factors)
        statistics = dict(maker_id=self.mm_id, investors=len(forecasts),
                          source=self.forecast_volatility_source, baseline=baseline,
                          mean=mean(forecasts), std=pstdev(forecasts), min=min(forecasts))
        contracts = {c.id: c for c in self.listed}
        depth = {q.contract_id: [q.bid_quantity, q.ask_quantity] for q in self.quotes}
        trades, observations = [], []
        order = list(zip(self.investor_ids, self.forecast_factors))
        self.rng.shuffle(order)
        for kind in self.option_types:
            choices = [q for q in self.quotes if q.option_type == kind.value]
            quote = min(choices, key=lambda q: abs(q.strike / ctx.spot - 1))
            c = contracts[quote.contract_id]
            remaining = depth[c.id]
            for investor, factor in order:
                value = black_scholes_price(ctx.spot, c.strike, quote.remaining_years,
                                           self.rate, baseline * factor, c.option_type, self.carry)
                if value > quote.ask and remaining[1] > 0:
                    buyer, seller, price, side = investor, self.mm_id, quote.ask, 1
                elif value < quote.bid and remaining[0] > 0:
                    buyer, seller, price, side = self.mm_id, investor, quote.bid, 0
                else:
                    continue
                unit_cost = price * c.multiplier * (1 + self.fee_rate)
                affordable = (ctx.portfolios[buyer].cash / unit_cost * (1 - 1e-14)
                              if unit_cost > 0 else self.quantity)
                quantity = min(self.quantity, remaining[side], affordable)
                if quantity <= 1e-12:
                    continue
                fee = option_fee(quantity * c.multiplier * price, self.fee_rate)
                trade = OptionTrade(ctx.step, buyer, seller, c, quantity, price, fee)
                self.book.apply_trade(trade, ctx.portfolios, iv_for_book=sigma)
                remaining[side] = max(0, remaining[side] - quantity)
                trades.append(trade)
                try:
                    iv = implied_volatility(price, ctx.spot, c.strike, quote.remaining_years,
                                            self.rate, c.option_type, self.carry)
                    status = "ok"
                except ValueError:
                    iv, status = None, "inversion_failed"
                observations.append(dict(contract_id=c.id, iv=iv, status=status, spot=ctx.spot,
                                         strike=c.strike, remaining_years=quote.remaining_years,
                                         moneyness=c.strike / ctx.spot, is_atm=quote.is_atm))
        return OptionStepResult(trades=tuple(trades), option_ivs=tuple(observations),
                                atm_ivs=tuple(o for o in observations if o['is_atm']),
                                forecast_statistics=(statistics,))


def make_rolling_option_market(parameters, book):
    return RollingOptionMarket(parameters, book)
