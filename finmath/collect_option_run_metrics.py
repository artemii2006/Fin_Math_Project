"""Summarize option-market snapshots and actual fills for one completed run."""

from collections import Counter
from math import isfinite, log
from statistics import mean

from finmath.options.pricing import OptionType, black_scholes_price, implied_volatility
from finmath.prepare_option_experiments import ANALYSIS_STEPS, BURN_IN, STEPS


def atm_iv_at_step(step):
    calls = [c for c in step["contracts"] if c["option_type"] == "call" and 25 <= c["days_to_expiry"] <= 35]
    if not calls:
        return None, "missing_contract"
    expiry_days = min((c["days_to_expiry"] for c in calls), key=lambda days: (abs(days - 30), days))
    spot = step["spot"]
    strikes = [c for c in calls if c["days_to_expiry"] == expiry_days]
    contract = min(strikes, key=lambda c: (abs(log(c["strike"] / spot)), c["strike"], c["id"]))
    strike = contract["strike"]
    if abs(log(strike / spot)) > 0.02:
        return None, "missing_contract"

    bid, ask = contract["bid"], contract["ask"]
    if bid is None or ask is None or not isfinite(bid) or not isfinite(ask) or not 0 < bid < ask:
        return None, "invalid_quote"
    quantities = (contract["bid_quantity"], contract["ask_quantity"])
    if any(not isfinite(quantity) or quantity <= 0 for quantity in quantities):
        return None, "invalid_quote"

    midpoint = (bid + ask) / 2
    maturity = expiry_days / 365
    rate, carry = step["rate"], step["carry"]
    try:
        volatility = implied_volatility(midpoint, spot, strike, maturity, rate, OptionType.CALL, q=carry)
        if not isfinite(volatility) or volatility <= 0:
            return None, "inversion_failure"
        repriced = black_scholes_price(spot, strike, maturity, rate, volatility, OptionType.CALL, q=carry)
    except (ValueError, RuntimeError):
        return None, "inversion_failure"
    if not isfinite(repriced) or abs(repriced - midpoint) > 1e-8 * max(1, midpoint):
        return None, "inversion_failure"
    return volatility, None


def collect_option_run_metrics(steps):
    if [step["step"] for step in steps] != list(range(STEPS)):
        raise ValueError(f"Expected a journal of {STEPS} consecutive steps indexed from 0 to {STEPS - 1}.")

    iv_values = []
    missing = Counter()
    volumes = []
    quote_depths = []
    forecasts = []
    for step in steps[BURN_IN:]:
        volatility, reason = atm_iv_at_step(step)
        if reason is None:
            iv_values.append(volatility)
        else:
            missing[reason] += 1
        fills = step["option_fills"]
        if len({fill["id"] for fill in fills}) != len(fills):
            raise ValueError(f"Duplicate fill in the journal for step {step['step']}.")
        if any(not isfinite(fill[field]) or fill[field] <= 0 for fill in fills for field in ("quantity", "multiplier_btc")):
            raise ValueError(f"Invalid fill quantity or multiplier at step {step['step']}.")
        depth = step["option_quote_depth_btc"]
        if not isfinite(depth) or depth < 0:
            raise ValueError(f"Invalid option quote depth at step {step['step']}.")
        forecasts.extend(step.get("forecast_statistics", ()))
        volumes.append(sum(fill["quantity"] * fill["multiplier_btc"] for fill in fills))
        quote_depths.append(depth)

    return {
        "forecast_mean": mean(s["mean"] for s in forecasts) if forecasts else None,
        "forecast_std": mean(s["std"] for s in forecasts) if forecasts else None,
        "forecast_min": min(s["min"] for s in forecasts) if forecasts else None,
        "forecast_mean_max_abs_error": max(abs(s["mean"]-s["baseline"]) for s in forecasts) if forecasts else None,
        "mean_atm_iv": mean(iv_values) if iv_values else None,
        "atm_iv_valid_steps": len(iv_values),
        "mean_option_volume_btc": sum(volumes) / ANALYSIS_STEPS,
        "mean_option_quote_depth_btc": mean(quote_depths),
        "option_no_trade_steps": volumes.count(0),
        "atm_iv_missing_contract_steps": missing["missing_contract"],
        "atm_iv_invalid_quote_steps": missing["invalid_quote"],
        "atm_iv_inversion_failure_steps": missing["inversion_failure"],
    }
