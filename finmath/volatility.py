"""Rolling historical volatility from completed price observations only."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, log, sqrt
from statistics import stdev


@dataclass(frozen=True)
class RollingVolatilityConfig:
    window: int = 30
    initial: float = 0.5
    floor: float = 0.0001

    def __post_init__(self):
        if isinstance(self.window, bool) or not isinstance(self.window, int) or self.window < 2:
            raise ValueError("Volatility window must be an integer of at least two returns")
        if (isinstance(self.initial, bool) or isinstance(self.floor, bool)
                or not isfinite(self.initial) or not isfinite(self.floor)
                or not 0 < self.floor <= self.initial):
            raise ValueError("Volatility values must be finite with 0 < floor <= initial")


@dataclass(frozen=True)
class VolatilityEstimate:
    annualized: float
    raw_annualized: float | None
    observations: int
    window: int
    source: str
    floored: bool
    last_price: float


def estimate_volatility(history: Sequence[float], step_years: float,
                        config: RollingVolatilityConfig) -> VolatilityEstimate:
    """Use exactly window returns once available, otherwise a labelled bootstrap.

    SD uses the sample denominator n-1 and annualization by sqrt(1/dt).
    Flat windows retain a raw estimate of zero; the positive pricing floor is
    logged separately. Initial known prehistory may enter early windows.
    """
    if not isfinite(step_years) or step_years <= 0:
        raise ValueError("step_years must be finite and positive")
    prices = tuple(history[-(config.window + 1):])
    if not prices or not all(isfinite(p) and p > 0 for p in prices):
        raise ValueError("Volatility history must contain positive finite prices")
    count = len(prices) - 1
    if count < config.window:
        return VolatilityEstimate(config.initial, None, count, config.window,
                                  "bootstrap", False, prices[-1])
    returns = [log(b) - log(a) for a, b in zip(prices, prices[1:])]
    raw = stdev(returns) / sqrt(step_years)
    if not isfinite(raw):
        raise ValueError("Non-finite historical volatility")
    return VolatilityEstimate(max(config.floor, raw), raw, count, config.window,
                              "rolling", raw < config.floor, prices[-1])
