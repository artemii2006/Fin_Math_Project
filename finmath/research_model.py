"""Frozen research population and adapter for combined calibration and experiments.

120 funded accounts: 35 fundamentalists, 25 trend followers, 40 option investors,
19 spot dealers and one hedging option dealer. Investors have a fixed 50% mean
volatility forecast; dealer prices and hedge Greeks use historical volatility.
"""
from dataclasses import replace
import json
from math import isclose

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.demo_option_market import rolling_option_market_config

BASE_VOLATILITY = 0.50
RATE = 0.0
CARRY = 0.0


def build_config(steps=1500, burn_in=300, disagreement=0.25, liquidity=1.0):
    """Use exactly this population and pricing specification in every stage."""
    cfg = rolling_option_market_config(steps, burn_in, D=disagreement, L=liquidity)
    trends = [p for p in cfg.participants if isinstance(p.strategy, TrendFollower)][:25]
    dealers = [p for p in cfg.participants if isinstance(p.strategy, SpotDealer)][:19]
    fundamentalists = [p for p in cfg.participants if isinstance(p.strategy, Fundamentalist)]
    investors = tuple(replace(cfg.option_accounts[0], trader_id=f"option_investor_{i}") for i in range(40))
    params = json.loads(cfg.option_markets[0].parameters_json)
    params.update(investor_ids=[a.trader_id for a in investors], base_vol=BASE_VOLATILITY,
                  forecast_volatility_source="fixed", volatility_source="market",
                  rate=RATE, carry=CARRY, option_types=["call"],
                  quote_quantity=0.1, quantity=0.01, contract_id="research_call")
    return replace(cfg, participants=tuple(fundamentalists + trends + dealers),
                   option_accounts=investors,
                   option_markets=(replace(cfg.option_markets[0], parameters_json=json.dumps(params)),))


def option_quote_snapshots(result):
    """Adapt actual immutable pre-execution records to the metrics collector."""
    if len(result.config.option_markets) != 1:
        raise ValueError("Research adapter expects one option quoting component")
    params = json.loads(result.config.option_markets[0].parameters_json)
    snapshots = []
    for record in result.records:
        quotes = record.option_quotes
        spot = quotes[0].spot if quotes else record.hedge_reports[0].decision_spot
        if any(q.step != record.step or q.spot != spot for q in quotes):
            raise ValueError("Quotes must share a pre-execution step and spot")
        contracts = [dict(id=q.contract_id, option_type=q.option_type, strike=q.strike,
                          expiry_years=q.expiry_years, days_to_expiry=round(q.remaining_days, 10),
                          multiplier_btc=q.multiplier, bid=q.bid, ask=q.ask,
                          bid_quantity=q.bid_quantity, ask_quantity=q.ask_quantity)
                     for q in quotes]
        if (len(record.option_forecasts) != 1
                or record.option_forecasts[0]['investors'] != 40
                or record.option_forecasts[0]['source'] != 'fixed'):
            raise ValueError("Research journal requires fixed forecasts from all forty investors")
        if any(not isclose(s['baseline'], params['base_vol'], abs_tol=1e-12, rel_tol=0)
               or abs(s['mean'] - s['baseline']) > 1e-10 for s in record.option_forecasts):
            raise ValueError("Investor forecasts violate the fixed-mean research specification")
        snapshots.append(dict(step=record.step, spot=spot, rate=params['rate'], carry=params['carry'],
                              contracts=contracts,
                              option_quote_depth_btc=sum((q.bid_quantity+q.ask_quantity)*q.multiplier for q in quotes),
                              forecast_statistics=record.option_forecasts))
    return snapshots
