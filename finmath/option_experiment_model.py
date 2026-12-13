"""Configure the 120-account experiment and read the team's option quote journal."""

from dataclasses import replace
import json

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.demo_option_market import rolling_option_market_config
from finmath.options.market import OptionAccountSpec


def build_config(steps, burn_in, disagreement, liquidity):
    base = rolling_option_market_config(steps, burn_in, D=disagreement, L=liquidity)
    fundamentalists = tuple(p for p in base.participants if isinstance(p.strategy, Fundamentalist))[:35]
    trend_followers = tuple(p for p in base.participants if isinstance(p.strategy, TrendFollower))[:25]
    spot_dealers = tuple(p for p in base.participants if isinstance(p.strategy, SpotDealer))[:19]
    initial_cash = base.option_accounts[0].initial_cash
    investors = tuple(OptionAccountSpec(f"option_investor_{index}", initial_cash) for index in range(40))
    option_market = base.option_markets[0]
    parameters = json.loads(option_market.parameters_json)
    parameters["investor_ids"] = [investor.trader_id for investor in investors]
    parameters["option_types"] = ["call", "put"]
    option_market = replace(option_market, parameters_json=json.dumps(parameters))
    return replace(base, participants=fundamentalists + trend_followers + spot_dealers,
                   option_accounts=investors, option_markets=(option_market,))


def option_quote_snapshots(result):
    parameters = json.loads(result.config.option_markets[0].parameters_json)
    for record in result.records:
        quotes = record.option_quotes
        spot = quotes[0].spot if quotes else record.hedge_reports[0].decision_spot
        contracts = []
        for quote in quotes:
            contracts.append(dict(id=quote.contract_id, option_type=quote.option_type, strike=quote.strike,
                                  days_to_expiry=round(quote.remaining_days, 9), expiry_years=quote.expiry_years,
                                  multiplier_btc=quote.multiplier, bid=quote.bid, ask=quote.ask,
                                  bid_quantity=quote.bid_quantity, ask_quantity=quote.ask_quantity))
        depth = sum((quote.bid_quantity + quote.ask_quantity) * quote.multiplier for quote in quotes)
        yield dict(step=record.step, spot=spot, rate=parameters["rate"], carry=parameters["carry"],
                   contracts=contracts, option_quote_depth_btc=depth)
