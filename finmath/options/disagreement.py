"""Disagreement model: individual volatility forecasts with fixed mean.

Used by option investors to form individual Black-Scholes valuations. The
experimental parameter D (disagreement) controls the spread of forecasts
while keeping the cross-sectional MEAN forecast equal to `base_vol`.

Construction (centered log-normal):
    log sigma_i = log base_vol + D * z_i - D^2 / 2,   z_i ~ N(0, 1)
Then:
    E[sigma_i] = base_vol            (exactly, for any D >= 0)
    Var[sigma_i] grows with D
At D = 0 every agent uses base_vol.

Why this construction:
    If the mean forecast changed together with D, any effect on implied vol
    could be attributed to a change in average expectations rather than to
    disagreement itself. Centering removes that confound by design.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class DisagreementConfig:
    """Parameters of the disagreement model.

    base_vol : mean individual volatility forecast, annualized (0.25 = 25%)
    D        : disagreement level, >= 0. D=0 means all agents agree.
    min_vol  : lower clip, must be > 0. Protects against pathological draws.
    seed     : RNG seed for reproducibility.
    """
    base_vol: float
    D: float
    min_vol: float = 0.01
    seed: int = 0

    def __post_init__(self):
        if self.base_vol <= 0 or self.base_vol != self.base_vol:
            raise ValueError("base_vol must be strictly positive and not NaN")
        if self.D < 0 or self.D != self.D:
            raise ValueError("D must be nonnegative and not NaN")
        if self.min_vol <= 0 or self.min_vol != self.min_vol:
            raise ValueError("min_vol must be strictly positive and not NaN")
        if not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("seed must be a nonnegative integer")


def generate_forecasts(config: DisagreementConfig, n_agents: int) -> tuple[float, ...]:
    """Generate one volatility forecast per agent.

    Uses a LOCAL Random(seed) instance so the global RNG is untouched and
    different calls with the same seed give identical results.
    """
    if n_agents < 1:
        raise ValueError("n_agents must be a positive integer")
    rng = random.Random(config.seed)
    log_base = math.log(config.base_vol)
    correction = 0.5 * config.D * config.D
    forecasts = []
    for _ in range(n_agents):
        z = rng.gauss(0.0, 1.0)
        sigma = math.exp(log_base + config.D * z - correction)
        if sigma < config.min_vol:
            sigma = config.min_vol
        forecasts.append(sigma)
    return tuple(forecasts)


def diagnose(forecasts: Sequence[float], base_vol: float) -> dict:
    """Summary statistics for the diagnostics demanded by the plan."""
    if not forecasts:
        raise ValueError("forecasts must not be empty")
    n = len(forecasts)
    mean = sum(forecasts) / n
    var = sum((x - mean) ** 2 for x in forecasts) / n
    std = math.sqrt(var)
    return dict(
        n=n,
        mean=mean,
        std=std,
        min=min(forecasts),
        max=max(forecasts),
        mean_rel_error=abs(mean - base_vol) / base_vol,
    )