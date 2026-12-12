"""Explicit candidate configurations; none is a calibrated BTC baseline.

Built from Seminar 11 concepts with project extensions documented in README.
Generated with OpenAI Codex, 2026-12-12.
"""

from finmath.agents import Fundamentalist, NoiseTrader, SpotDealer, TrendFollower
from finmath.simulation import Participant, SimulationConfig


def liquidity_config(steps=1500, burn_in=300, *, public_news=False, smooth_trends=True):
    """120 agents, scaled demand/quotes, flow reference and finite resources.

    35 fundamentalists, 35 trend followers, 20 noise traders, 30 dealers.
    Public news is opt-in and exogenous, with illustrative annual sigma .35.
    """
    participants = []
    for i in range(35):
        participants.append(Participant(Fundamentalist(
            f"f{i}", 99.0 + 2.0 * i / 34, 0.5, 0.05, relative_signal=True), 1000.0, 1.0))
    for i in range(35):
        participants.append(Participant(TrendFollower(
            f"t{i}", 0.01, 5, 0.02, signal_scale=0.05 if smooth_trends else None), 1000.0, 1.0))
    for i in range(20):
        participants.append(Participant(NoiseTrader(
            f"n{i}", 1 / 11, 0.03, 0.05, 0.02, 0.8), 1000.0, 1.0))
    for i in range(30):
        participants.append(Participant(SpotDealer(
            f"d{i}", 5.0, 0.001, 0.0002, (0.1, 0.2), 0.001, relative_quotes=True), 1000.0, 5.0))
    return SimulationConfig(
        tuple(participants), steps=steps, burn_in=burn_in,
        initial_history=(100.5, 100.4, 100.3, 100.2, 100.1, 100.0), fee_rate=0.001,
        dealer_anchor="order_flow", flow_impact=0.5, price_mark="flow_reference",
        fundamental_anchor="public_news" if public_news else "fixed",
        news_volatility=0.35 if public_news else 0.0,
    )
