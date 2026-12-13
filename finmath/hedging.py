"""BTC hedge plugin contract. No option valuation or settlement is defined here.

Factories are trusted local Python code, not sandboxed plugins. Views protect
against accidental mutation of the live market; they are not a security boundary.
"""

from dataclasses import dataclass
import hashlib
from importlib import import_module
import json
from math import isfinite
from pathlib import Path
from typing import Protocol

from finmath.market import Order, Portfolio, Trade
from finmath.options.valuation import OptionBookSnapshot
from finmath.options.positions import OptionPosition
from finmath.volatility import VolatilityEstimate


def _reject_json_constant(value):
    raise ValueError(f"Non-finite JSON constant: {value}")


def _parameters(text):
    if not isinstance(text, str):
        raise ValueError("parameters_json must be a JSON string")
    parsed = json.loads(text, parse_constant=_reject_json_constant)
    if not isinstance(parsed, dict):
        raise ValueError("parameters_json must encode an object")
    # Also reject overflow such as 1e999, which json.loads parses as infinity.
    json.dumps(parsed, allow_nan=False)
    return parsed


@dataclass(frozen=True)
class HedgeSpec:
    """Serializable registration; factory(parameters_dict, derived_seed) -> agent."""

    trader_id: str
    factory: str
    initial_cash: float
    initial_btc: float
    parameters_json: str = "{}"

    def __post_init__(self):
        if not isinstance(self.trader_id, str) or not self.trader_id:
            raise ValueError("Hedge trader_id must be a nonempty string")
        if not isinstance(self.factory, str) or self.factory.count(":") != 1:
            raise ValueError("factory must be 'local.module:factory_name'")
        module, name = self.factory.split(":")
        if not all(p.isidentifier() for p in module.split(".")) or not name.isidentifier():
            raise ValueError("Invalid factory module/name")
        Portfolio(self.initial_cash, self.initial_btc)
        _parameters(self.parameters_json)


@dataclass(frozen=True)
class HedgeAccount:
    trader_id: str
    cash: float
    btc: float


@dataclass(frozen=True)
class HedgeContext:
    """Public information AFTER ordinary spot fills and BEFORE any hedge fill.

    history ends with provisional spot at time_years. It contains no final
    hedge-impacted mark of this interval and no subsequent intervals.
    quotes are remaining posted depth; balance constraints are rechecked later.

    option_positions is this account's immutable ledger view. None means
    no option market is connected; an empty tuple means no actual exposure.
    """

    step: int
    time_years: float
    step_years: float
    opening_spot: float
    spot: float
    history: tuple[float, ...]
    account: HedgeAccount
    quotes: tuple[Order, ...]
    spot_trades: tuple[Trade, ...]
    fee_rate: float
    volatility: VolatilityEstimate | None = None
    option_positions: tuple[OptionPosition, ...] | None = None


@dataclass(frozen=True)
class HedgeDecision:
    orders: tuple[Order, ...] = ()
    option_delta_btc: float | None = None
    tag: str = ""
    option_book: OptionBookSnapshot | None = None

    def __post_init__(self):
        if not isinstance(self.orders, tuple) or not all(isinstance(o, Order) for o in self.orders):
            raise ValueError("HedgeDecision.orders must be a tuple of Order objects")
        if self.option_delta_btc is not None and not isfinite(self.option_delta_btc):
            raise ValueError("option_delta_btc must be finite or None")
        if not isinstance(self.tag, str):
            raise ValueError("HedgeDecision.tag must be a string")
        if self.option_book is not None and not isinstance(self.option_book, OptionBookSnapshot):
            raise ValueError("option_book must be an OptionBookSnapshot or None")


@dataclass(frozen=True)
class HedgeOrderExecution:
    order: Order
    trades: tuple[Trade, ...]

    @property
    def filled_quantity(self) -> float:
        return sum(t.quantity for t in self.trades)

    @property
    def unfilled_quantity(self) -> float:
        return max(0.0, self.order.quantity - self.filled_quantity)


@dataclass(frozen=True)
class HedgeReport:
    """Execution feedback after ALL hedge fills and final spot marking.

    residual_delta_at_decision holds option delta fixed at the decision value;
    it is not a recomputed Greek at closing_spot. Plugins can recompute it.
    """

    step: int
    time_years: float
    decision_spot: float
    closing_spot: float
    before: HedgeAccount
    after: HedgeAccount
    decision: HedgeDecision
    executions: tuple[HedgeOrderExecution, ...]
    decision_volatility: VolatilityEstimate | None = None
    closing_volatility: VolatilityEstimate | None = None
    after_settlement: HedgeAccount | None = None

    @property
    def settlement_cash_flow(self) -> float:
        return self.after_settlement.cash - self.after.cash if self.after_settlement else 0.0

    @property
    def requested_btc(self) -> float:
        return sum(e.order.quantity for e in self.executions)

    @property
    def filled_btc(self) -> float:
        return sum(e.filled_quantity for e in self.executions)

    @property
    def unfilled_btc(self) -> float:
        return sum(e.unfilled_quantity for e in self.executions)

    @property
    def signed_filled_btc(self) -> float:
        return self.after.btc - self.before.btc

    @property
    def trades(self) -> tuple[Trade, ...]:
        return tuple(t for e in self.executions for t in e.trades)

    @property
    def residual_delta_at_decision(self) -> float | None:
        delta = self.decision.option_delta_btc
        return delta + self.after.btc if delta is not None else None


class HedgeAgent(Protocol):
    def on_step(self, context: HedgeContext) -> HedgeDecision: ...

    def on_execution(self, report: HedgeReport) -> None: ...


@dataclass(frozen=True)
class HedgePluginInfo:
    trader_id: str
    factory: str
    parameters_json: str
    seed: int
    module_sha256: str | None


def load_hedgers(specs: tuple[HedgeSpec, ...], seed: int):
    """Instantiate fresh agents per run; module/factory global state is forbidden
    by the plugin contract, not enforceable for arbitrary trusted Python code.
    """
    loaded = []
    for spec in specs:
        module_name, factory_name = spec.factory.split(":")
        try:
            module = import_module(module_name)
            factory = getattr(module, factory_name)
            if not callable(factory):
                raise ValueError("Factory is not callable")
            derived_seed = int.from_bytes(hashlib.sha256(
                f"{seed}:hedger:{spec.trader_id}".encode()).digest()[:8], "big")
            agent = factory(_parameters(spec.parameters_json), derived_seed)
            if not callable(getattr(agent, "on_step", None)) or not callable(getattr(agent, "on_execution", None)):
                raise ValueError("Agent requires on_step and on_execution methods")
        except Exception as error:
            raise ValueError(f"Cannot load hedge factory {spec.factory}: {error}") from error
        filename = getattr(module, "__file__", None)
        source_hash = hashlib.sha256(Path(filename).read_bytes()).hexdigest() if filename and Path(filename).is_file() else None
        info = HedgePluginInfo(spec.trader_id, spec.factory, spec.parameters_json, derived_seed, source_hash)
        loaded.append((spec, agent, info))
    return tuple(loaded)


def hedge_journal_rows(records):
    """One CSV-ready row per agent per step, including zero/partial fills.

    Pass result.records for the complete log or result.analysis_records to
    exclude burn-in. Option observations and residuals use decision-time Greeks.
    """
    rows = []
    for record in records:
        for report in record.hedge_reports:
            book = report.decision.option_book
            vol = report.decision_volatility
            closing_vol = report.closing_volatility
            rows.append(dict(
                step=report.step, time_years=report.time_years,
                trader_id=report.before.trader_id,
                decision_spot=report.decision_spot, closing_spot=report.closing_spot,
                option_value_at_decision=book.value if book is not None else None,
                option_delta_btc=report.decision.option_delta_btc,
                requested_btc=report.requested_btc, filled_btc=report.filled_btc,
                unfilled_btc=report.unfilled_btc, signed_filled_btc=report.signed_filled_btc,
                btc_before=report.before.btc, btc_after=report.after.btc,
                cash_before=report.before.cash, cash_after=report.after.cash,
                residual_delta_at_decision=report.residual_delta_at_decision,
                execution_count=len(report.trades),
                hedge_fees=sum(t.fee for t in report.trades),
                market_volatility=vol.annualized if vol else None,
                raw_market_volatility=vol.raw_annualized if vol else None,
                volatility_source=vol.source if vol else None,
                volatility_observations=vol.observations if vol else None,
                volatility_floored=vol.floored if vol else None,
                closing_market_volatility=closing_vol.annualized if closing_vol else None,
                option_volatility_source=book.volatility_source if book else None,
                option_position_source=book.position_source if book else None,
                settlement_cash_flow=report.settlement_cash_flow,
                cash_after_settlement=report.after_settlement.cash if report.after_settlement else report.after.cash,
            ))
    return rows
