"""Isolate last-trade dealer reference feedback, without inventory skew.

Run python3 -m finmath.demo_price_feedback. Teaching case, not market evidence.
Implementation generated with OpenAI Codex, 2026-12-12.
"""

from finmath.agents import Fundamentalist, SpotDealer
from finmath.simulation import Participant, SimulationConfig, run


def feedback_cases():
    results = {}
    for anchor in ("last_trade", "fixed_initial", "previous_midquote"):
        config = SimulationConfig(participants=(
            Participant(Fundamentalist("buyer", 200.0, 0.02, 0.1), 10000.0, 0.0),
            Participant(SpotDealer("dealer", 2.0, 1.0, 0.0, (1.0,)), 10000.0, 2.0),
        ), steps=6, burn_in=0, dealer_anchor=anchor)
        results[anchor] = run(config, seed=7)
    return results


def main():
    print("Same buyer: +0.1 BTC each step; same half-spread=1; inventory sensitivity=0.")
    for anchor, result in feedback_cases().items():
        print("\nAnchor:", anchor)
        for record in result.records:
            print(f"step {record.step}: reference={record.dealer_mid:.0f}, "
                  f"closing trade={record.closing_spot:.0f}, volume={record.volume_btc:.1f} BTC")


if __name__ == "__main__":
    main()
