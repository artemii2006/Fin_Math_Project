"""End-to-end demonstration of Participant 2's independent layer.

Run:
    python3 -m examples.participant2_options_demo

Shows:
  1. Black-Scholes pricing and Greeks for a call and a put.
  2. Implied volatility round-trip (price -> IV -> price).
  3. Portfolio delta from a mixed option book.
  4. Hedge planning and order arguments (partial fill included).
  5. Expiry payoff.

This demo does NOT call finmath.market or finmath.simulation. It is the
independent part of Participant 2's work: pricing, Greeks, IV, positions,
hedge planning. Integration with the spot engine requires a callback in
run(), agreed with Participant 1 (see PARTICIPANT_2.md).
"""
from finmath.options import (
    OptionType,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
    OptionContract,
    OptionPosition,
    portfolio_delta_btc,
    position_payoff_usd,
    plan_hedge,
    compute_limit_price,
    to_order_args,
)


def section(title):
    print(f"\n=== {title} ===")


def main():
    S = 100.0
    r = 0.05
    q = 0.0
    sigma = 0.25
    now = 0.0
    trader_id = "mm_option"

    section("1. Pricing and Greeks")
    K = 100.0
    T = 0.5
    for ot in (OptionType.CALL, OptionType.PUT):
        price = black_scholes_price(S, K, T, r, sigma, ot, q)
        g = black_scholes_greeks(S, K, T, r, sigma, ot, q)
        print(f"{ot.value:4s}  price={price:8.4f}  "
              f"delta={g.delta:+.4f}  gamma={g.gamma:.6f}  "
              f"vega={g.vega:.4f}  theta={g.theta:+.4f}  rho={g.rho:+.4f}")

    section("2. Implied volatility round-trip")
    for ot in (OptionType.CALL, OptionType.PUT):
        price = black_scholes_price(S, K, T, r, sigma, ot, q)
        iv = implied_volatility(price, S, K, T, r, ot, q)
        print(f"{ot.value:4s}  price={price:.6f}  iv={iv:.8f}  "
              f"error={abs(iv - sigma):.2e}")

    section("3. Portfolio delta from a mixed option book")
    positions = [
        OptionPosition(
            contract=OptionContract("c-100", OptionType.CALL, 100.0, expiry_years=1.0),
            quantity=+2.0,
            current_iv=0.25,
        ),
        OptionPosition(
            contract=OptionContract("p-95", OptionType.PUT, 95.0, expiry_years=1.0),
            quantity=-1.0,
            current_iv=0.28,
        ),
        OptionPosition(
            contract=OptionContract("c-110", OptionType.CALL, 110.0, expiry_years=0.5),
            quantity=+1.0,
            current_iv=0.22,
        ),
    ]
    delta_btc = portfolio_delta_btc(positions, S=S, now_years=now, r=r, q=q)
    print(f"portfolio delta = {delta_btc:+.6f} BTC")

    section("4. Hedge planning (partial fill included)")
    current_btc = 0.20
    plan = plan_hedge(option_delta_btc=delta_btc, current_btc=current_btc)
    print(f"option delta     = {plan.option_delta_btc:+.6f} BTC")
    print(f"target BTC       = {plan.target_btc:+.6f}")
    print(f"current BTC      = {plan.current_btc:+.6f}")
    print(f"requested change = {plan.change_btc:+.6f} BTC")

    if plan.is_noop:
        print("no hedge order needed")
    else:
        side_sign = +1 if plan.change_btc > 0 else -1
        limit = compute_limit_price(S, side_sign,
                                    half_spread_bps=10, slippage_bps=5)
        args = to_order_args(plan, limit_price=limit, trader_id=trader_id)
        print(f"limit_price      = {limit:.4f}")
        print(f"Order args       = (trader_id={args[0]!r}, "
              f"side={args[1]!r}, quantity={args[2]:.6f}, "
              f"limit_price={args[3]:.4f})")

        fill_fraction = 0.60
        filled = args[2] * fill_fraction
        actual_btc = current_btc + (filled if plan.change_btc > 0 else -filled)
        residual = delta_btc + actual_btc
        print(f"assume fill      = {filled:.6f} BTC ({fill_fraction:.0%})")
        print(f"actual BTC       = {actual_btc:+.6f}")
        print(f"residual delta   = {residual:+.6f} BTC  "
              f"(next step will replan from actual position)")

    section("5. Expiry payoff for each position")
    for S_T in (85.0, 100.0, 115.0):
        total = sum(position_payoff_usd(p, S_T) for p in positions)
        detail = ", ".join(
            f"{p.contract.id}={position_payoff_usd(p, S_T):+.2f}"
            for p in positions
        )
        print(f"S_T={S_T:6.2f}  total payoff = {total:+8.2f} USD  ({detail})")

    print("\nDemo complete. Independent of finmath.market and finmath.simulation.")


if __name__ == "__main__":
    main()