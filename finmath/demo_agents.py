"""Run with python3 -m finmath.demo_agents. Teaching inputs, not calibration.

Generated with OpenAI Codex, 2026-12-11. Agent rules: Seminar 11, sections 2–3.
"""

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.market import Market, Portfolio


def main():
    # Both agents observe exactly the same history before either order executes.
    history = (104.0, 102.0, 100.0)
    portfolios = {
        "fundamentalist": Portfolio(cash=1000.0, btc=1.0),
        "trend": Portfolio(cash=1000.0, btc=1.0),
        "dealer": Portfolio(cash=1000.0, btc=5.0),
    }
    market = Market(portfolios, initial_spot=history[-1], fee_rate=0.01)
    fundamentalist = Fundamentalist("fundamentalist", fundamental_value=110.0,
                                    aggressiveness=0.02, max_order_btc=0.5)
    trend = TrendFollower("trend", trade_size_btc=0.1, lookback=2,
                           max_slippage=0.02)
    dealer = SpotDealer("dealer", target_btc=5.0, half_spread=1.0,
                        inventory_sensitivity=2.0, level_sizes=(1.0,))
    quotes = dealer.make_quotes(mid=history[-1], portfolio=portfolios["dealer"])
    print("Dealer quotes:", quotes)
    market.begin_step(quotes)
    orders = [agent.make_order(history, portfolios[agent.trader_id], market.fee_rate)
              for agent in (fundamentalist, trend)]
    print("Known prices:", history)
    for order in orders:
        print("\nDecision:", order)
        if order is not None:
            print("Fills:", market.execute(order))
    print("\nFinal portfolios:")
    for trader_id, portfolio in portfolios.items():
        print(trader_id, portfolio)
    print("Fees collected:", round(market.fees_collected, 8))
    print("Last trade price:", market.spot)
    print("Next dealer quotes using last trade as mid:",
          dealer.make_quotes(mid=market.spot, portfolio=portfolios["dealer"]))


if __name__ == "__main__":
    main()
