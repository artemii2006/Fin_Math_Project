"""Dealer inventory examples: python3 -m finmath.demo_dealer.

Teaching parameters, not calibration. Rule adapted from Seminar 11, section 5.
Implementation generated with OpenAI Codex, 2026-12-11.
"""

from finmath.agents import SpotDealer
from finmath.market import Market, Order, Portfolio, Side


def show(dealer, portfolio, mid=100.0):
    quotes = dealer.make_quotes(mid, portfolio)
    print(f"BTC={portfolio.btc:.2f}, deviation={portfolio.btc - dealer.target_btc:+.2f}")
    for quote in quotes:
        print(f"  {quote.side.value:4s}: {quote.quantity:.2f} BTC at {quote.limit_price:.2f}")
    return quotes


def main():
    dealer = SpotDealer("dealer", target_btc=2.0, half_spread=1.0,
                        inventory_sensitivity=2.0, level_sizes=(0.5,))
    print("Fixed mid=100, target=2 BTC, half-spread=1, sensitivity=2")
    for btc in (1.0, 2.0, 3.0):
        show(dealer, Portfolio(1000.0, btc))

    # Separate runs, each starting at target. Holding mid constant isolates
    # the effect of inventory; a simulation may instead supply updated mid.
    for side in (Side.SELL, Side.BUY):
        market = Market({"dealer": Portfolio(1000.0, 2.0),
                         "investor": Portfolio(1000.0, 1.0)}, 100.0)
        print(f"\nInvestor {side.value}s 0.5 BTC; dealer takes opposite side")
        quotes = dealer.make_quotes(100.0, market.portfolios["dealer"])
        market.begin_step(quotes)
        limit = 99.0 if side == Side.SELL else 101.0
        print("Fills:", market.execute(Order("investor", side, 0.5, limit)))
        print("Refreshed quotes, keeping mid=100 to isolate inventory:")
        quotes = show(dealer, market.portfolios["dealer"])
        market.begin_step(quotes)


if __name__ == "__main__":
    main()
