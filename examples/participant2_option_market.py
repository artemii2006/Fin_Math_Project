"""End-to-end option market demo on the shared BTC Market.

Chain: option trade -> positions -> premium transfer -> hedge on BTC
       -> settlement at expiry -> ATM IV from traded premium.

Run:
    python3 -m examples.participant2_option_market

Two fixes vs the previous version:
  1. Hedge limit price now accounts for the dealer's actual half-spread
     (1.0 at spot=100 = 100 bps), so the SELL order crosses and fills.
  2. Reconciliation includes OptionBook.fees_collected, so total cash is
     invariant across premiums, fees, and settlement.
"""
from finmath.agents import SpotDealer
from finmath.market import Market, Order, Portfolio, Side
from finmath.options import (
    OptionContract, OptionType, black_scholes_price,
    plan_hedge, compute_limit_price, to_order_args,
)
from finmath.options.trading import (
    OptionBook, OptionTrade, atm_implied_vol, option_fee,
)


def main():
    S0, r, base_vol = 100.0, 0.05, 0.25
    spot_fee = 0.001
    option_fee_rate = 0.01

    market = Market(
        {"investor": Portfolio(10_000.0, 1.0),
         "mm": Portfolio(10_000.0, 5.0),
         "dealer": Portfolio(10_000.0, 10.0)},
        initial_spot=S0, fee_rate=spot_fee,
    )
    book = OptionBook()

    dealer = SpotDealer("dealer", target_btc=10.0, half_spread=1.0,
                        inventory_sensitivity=0.0, level_sizes=(2.0, 4.0))
    market.begin_step(dealer.make_quotes(S0, market.portfolios["dealer"]))
    print(f"Step 0: dealer quotes around S={S0:.2f}")

    contract = OptionContract("call-105", OptionType.CALL, 105.0,
                              expiry_years=0.5)
    mid = black_scholes_price(S0, contract.strike, 0.5, r, base_vol,
                              OptionType.CALL)
    bid, ask = mid * 0.95, mid * 1.05
    print(f"MM quote: bid={bid:.4f} ask={ask:.4f} (BS mid {mid:.4f})")

    trade = OptionTrade(
        step=0, buyer_id="investor", seller_id="mm",
        contract=contract, quantity=1.0,
        premium_per_contract=ask,
        fee=option_fee(ask, option_fee_rate),
    )
    book.apply_trade(trade, market.portfolios, iv_for_book=base_vol)
    print(f"investor BUY 1 {contract.id} @ {ask:.4f}, "
          f"premium={trade.total_premium:.2f}, fee={trade.fee:.4f}")
    print(f"  investor cash={market.portfolios['investor'].cash:.2f}")
    print(f"  mm       cash={market.portfolios['mm'].cash:.2f}")
    print(f"  book fees_collected={book.fees_collected:.4f}")

    delta = book.delta_btc("mm", S=market.spot, now_years=0.0, r=r)
    plan = plan_hedge(delta, market.portfolios["mm"].btc)
    print(f"\nMM delta={delta:+.4f} BTC, change={plan.change_btc:+.4f}")

    if not plan.is_noop:
        sign = +1 if plan.change_btc > 0 else -1
        # Dealer half-spread is 1.0 at spot 100 = 100 bps. Use 100 + 50 bps
        # so a SELL crosses the best bid by 0.5%.
        limit = compute_limit_price(market.spot, sign,
                                    half_spread_bps=100, slippage_bps=50)
        args = to_order_args(plan, limit, "mm")
        side = Side.BUY if args[1] == "BUY" else Side.SELL
        fills = market.execute(Order(args[0], side, args[2], args[3]))
        filled = sum(t.quantity for t in fills)
        print(f"  hedge {args[1]} {args[2]:.4f} @ limit {args[3]:.4f} "
              f"-> filled {filled:.4f}")
        print(f"  mm BTC = {market.portfolios['mm'].btc:+.4f}, "
              f"residual = {delta + market.portfolios['mm'].btc:+.4f}")

    iv = atm_implied_vol(S0, contract.strike, 0.5, r, ask, OptionType.CALL)
    print(f"\nATM IV from traded premium = {iv:.6f} (base={base_vol})")

    print("\nSettlement at T=0.5, S_T=115.0:")
    for rep in book.settle_expired(0.5, 115.0, market.portfolios):
        print(f"  {rep['trader_id']} {rep['contract_id']} "
              f"qty={rep['quantity']:+.1f} payoff={rep['payoff']:+.2f}")

    total = (sum(p.cash for p in market.portfolios.values())
             + market.fees_collected
             + book.fees_collected)
    initial = 3 * 10_000.0  # three portfolios at 10_000 each
    print(f"\nsum(cash) + market.fees + book.fees = {total:.4f}")
    print(f"initial total = {initial:.4f}, "
          f"difference = {total - initial:+.6f}")
    print("End-to-end demo complete.")


if __name__ == "__main__":
    main()