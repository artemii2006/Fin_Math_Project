"""Step-by-step teaching run: python3 -m finmath.demo_simulation.

Not calibrated data or final project results. OpenAI Codex, 2026-12-12.
"""

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.simulation import Participant, SimulationConfig, run


def main():
    config = SimulationConfig(
        participants=(
            Participant(Fundamentalist("fundamentalist", 110.0, 0.02, 0.5), 1000.0, 1.0),
            Participant(TrendFollower("trend", 0.1, 2, 0.02), 1000.0, 1.0),
            Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (1.0,)), 1000.0, 5.0),
        ),
        steps=8,
        burn_in=2,
        initial_history=(104.0, 102.0, 100.0),
        fee_rate=0.01,
    )
    result = run(config, seed=7)
    print("Teaching run: 3 participants, 8 steps; first 2 discarded from analysis.")
    print("Known prehistory:", config.initial_history)
    for record in result.records:
        label = "burn-in" if record.step < config.burn_in else "analysis"
        print(f"\nStep {record.step} ({label}): opening spot={record.opening_spot:.4f}")
        for quote in record.quotes:
            print(f"  quote {quote.trader_id}: {quote.side.value} {quote.quantity:.4f} @ {quote.limit_price:.4f}")
        for order in record.orders:
            print(f"  order {order.trader_id}: {order.side.value} {order.quantity:.4f}, limit={order.limit_price:.4f}")
        for trade in record.trades:
            print(f"  fill: {trade.buyer_id} buys from {trade.seller_id} "
                  f"{trade.quantity:.4f} @ {trade.price:.4f}; fee={trade.fee:.4f}")
        print(f"  close={record.closing_spot:.4f}; volume={record.volume_btc:.4f} BTC")
        for account in record.accounts:
            print(f"  {account.trader_id}: cash={account.cash:.4f}, BTC={account.btc:.4f}, "
                  f"equity={account.equity:.4f}")
    print("\nPrice history:", tuple(round(p, 4) for p in result.prices))
    print("Retained returns:", len(result.analysis_log_returns))
    print(f"Post-burn-in annualized realized volatility: {result.realized_volatility:.4%}")
    print("This short demonstration does not support statistical research conclusions.")


if __name__ == "__main__":
    main()
