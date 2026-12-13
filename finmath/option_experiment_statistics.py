"""Welch comparisons, the depth interaction contrast, and robustness checks."""

from math import copysign, inf, sqrt

import numpy as np
from scipy.stats import t

from finmath.prepare_option_experiments import DISAGREEMENT_LEVELS, LIQUIDITY_LEVELS


ALPHA = 0.05
RESAMPLES = 9999
LOW_D, _, HIGH_D = DISAGREEMENT_LEVELS
DEPTH_WEIGHTS = dict(zip(LIQUIDITY_LEVELS, (-0.2, -0.1, 0.0, 0.1, 0.2)))


def test_result(effect, standard_error, degrees, direction):
    row = {"effect": effect, "ci95_low": None, "ci95_high": None, "statistic": None, "p_raw": None}
    if effect is None or not standard_error or degrees <= 0:
        return row
    statistic = effect / standard_error
    half_width = t.ppf(1 - ALPHA / 2, degrees) * standard_error
    p_value = t.sf(statistic, degrees) if direction == "greater" else t.cdf(statistic, degrees)
    row.update(ci95_low=effect - half_width, ci95_high=effect + half_width, statistic=statistic, p_raw=p_value)
    return row


def welch_greater(high, low, eligible=True):
    effect = float(np.mean(high) - np.mean(low)) if len(high) and len(low) else None
    if not eligible or min(len(high), len(low)) < 2:
        return test_result(effect, None, 0, "greater")
    high_variance = np.var(high, ddof=1) / len(high)
    low_variance = np.var(low, ddof=1) / len(low)
    if high_variance + low_variance == 0:
        return test_result(effect, None, 0, "greater")
    degrees = (high_variance + low_variance)**2 / (high_variance**2 / (len(high) - 1) + low_variance**2 / (len(low) - 1))
    return test_result(effect, sqrt(high_variance + low_variance), degrees, "greater")


def depth_contrast(groups, eligible):
    weights = {}
    for liquidity, weight in DEPTH_WEIGHTS.items():
        if weight:
            weights[HIGH_D, liquidity] = weight
            weights[LOW_D, liquidity] = -weight
    effect = None
    if all(len(groups[cell]) for cell in weights):
        effect = float(sum(weight * np.mean(groups[cell]) for cell, weight in weights.items()))
    if not eligible:
        return test_result(effect, None, 0, "less"), weights

    # In a cell-means regression, each observation has leverage 1 / cell size.
    # Its HC3 variance for the cell mean is sample variance / (cell size - 1).
    variance = sum(weight**2 * np.var(groups[cell], ddof=1) / (len(groups[cell]) - 1) for cell, weight in weights.items())
    degrees = sum(map(len, groups.values())) - len(groups)
    return test_result(effect, sqrt(variance), degrees, "less"), weights


def studentized_statistic(high, low):
    difference = np.mean(high) - np.mean(low)
    standard_error = sqrt(np.var(high, ddof=1) / len(high) + np.var(low, ddof=1) / len(low))
    if standard_error:
        return difference / standard_error
    return copysign(inf, difference) if difference else 0.0


def permutation_p_value(high, low):
    rng = np.random.default_rng(9001)
    observed = studentized_statistic(high, low)
    pooled = np.concatenate((high, low))
    high_size = len(high)
    extreme = 0
    for _ in range(RESAMPLES):
        shuffled = rng.permutation(pooled)
        statistic = studentized_statistic(shuffled[:high_size], shuffled[high_size:])
        extreme += statistic >= observed
    return (extreme + 1) / (RESAMPLES + 1)


def bootstrap_depth_interval(groups, weights):
    rng = np.random.default_rng(9002)
    effects = np.zeros(RESAMPLES)
    for cell, weight in weights.items():
        values = groups[cell]
        samples = rng.choice(values, size=(RESAMPLES, len(values)), replace=True)
        effects += weight * samples.mean(axis=1)
    return np.percentile(effects, (2.5, 97.5))


def apply_holm(rows):
    # Unavailable tests count as p = 1 in the family and keep blank p-values in the output.
    ordered = sorted(rows, key=lambda row: row["p_raw"] if row["p_raw"] is not None else 1.0)
    previous = 0.0
    for rank, row in enumerate(ordered):
        raw = row["p_raw"]
        adjusted = max(previous, min(1.0, (len(rows) - rank) * (raw if raw is not None else 1.0)))
        row["p_holm"] = adjusted if raw is not None else None
        row["reject_h0"] = adjusted <= ALPHA if raw is not None else None
        previous = adjusted
