"""Manual common-market step demonstrating partial BTC hedge execution.

No option valuation, contract trade, margin or settlement is implemented here.
The signed option delta is an illustrative external input in BTC units.
Generated with OpenAI Codex, 2026-12-12. Spot rules: Seminar 11, sections 2, 5.
"""

from finmath.agents import Fundamentalist, SpotDealer
from finmath.market import Market, Order, Portfolio, Side


def demo_hedge():
    market = Market({
        "spot_trader": Portfolio(1000.0, 1.0),
        "option_account": Portfolio(1000.0, 0.1),
        "dealer": Portfolio(1000.0, 5.0),
    }, initial_spot=100.0, fee_rate=0.001)
    history = (100.0,)
    dealer = SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,))
    market.begin_step(dealer.make_quotes(history[-1], market.portfolios["dealer"]))

    # An ordinary spot order consumes the SAME finite dealer depth first.
    spot_agent = Fundamentalist("spot_trader", 110.0, 0.015, 0.5)
    spot_order = spot_agent.make_order(history, market.portfolios["spot_trader"], market.fee_rate)
    market.execute(spot_order)

    # Aggregate signed option exposure already includes positions and contract
    # multipliers: e.g. a short option book has delta -0.6 BTC in this example.
    option_delta_btc = -0.6
    account = market.portfolios["option_account"]
    target_btc = -option_delta_btc
    change_btc = target_btc - account.btc
    hedge = Order("option_account", Side.BUY if change_btc > 0 else Side.SELL,
                  abs(change_btc), limit_price=101.0)
    fills = market.execute(hedge)
    # Market already updated cash and BTC. Do not book the fills a second time.
    return dict(requested_btc=abs(change_btc), filled_btc=sum(t.quantity for t in fills),
                actual_btc=account.btc, cash_usd=account.cash,
                residual_delta_btc=option_delta_btc + account.btc,
                fees_collected=market.fees_collected,
                total_cash_including_fees=sum(p.cash for p in market.portfolios.values()) + market.fees_collected,
                total_btc=sum(p.btc for p in market.portfolios.values()))


def main():
    for key, value in demo_hedge().items():
        print(f"{key}: {value:.8f}")
    print("Manual adapter example only: the integrated run() hedge phase remains to be implemented.")


if __name__ == "__main__":
    main()
