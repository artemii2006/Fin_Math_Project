"""Integration test: option market phase runs inside run().

Run with:
    python3 -m unittest discover -s tests -p "test_options_integration.py" -v

Note on time scale: step_years = 0.02 (about one week) is used instead of the
default 1/365 to keep T = expiry - time_years large enough for implied
volatility to be well-defined. With T ~ 1 day, IV inversion returns 0.0 near
expiry, which is mathematically correct but not useful for a test.
"""
import unittest

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.options.market import OptionMarketSpec
from finmath.simulation import Participant, SimulationConfig, run


def config_with_option_market(steps=10, expiry_years=0.5, step_years=0.02):
    return SimulationConfig(
        participants=(
            Participant(Fundamentalist("investor", 110.0, 0.5, 0.05), 10_000.0, 1.0),
            Participant(TrendFollower("mm", 0.1, 5, 0.02), 10_000.0, 5.0),
                Participant(SpotDealer("dealer", 10.0, 1.0, 2.0, (1.0,)), 10_000.0, 10.0),
        ),
        steps=steps,
        burn_in=0,
        step_years=step_years,
        option_markets=(OptionMarketSpec(
            factory="finmath.options.market:make_option_market",
            parameters_json=(
                '{"base_vol": 0.25, "option_fee_rate": 0.0, '
                '"expiry_years": ' + str(expiry_years) + ', '
                '"strike": 100.0, "investor_id": "investor", "mm_id": "mm"}'
            ),
        ),),
    )


class TestOptionMarketInRun(unittest.TestCase):
    def test_option_trade_appears_in_journal(self):
        result = run(config_with_option_market(), seed=7)
        trades_by_step = [len(r.option_trades) for r in result.records]
        self.assertGreater(sum(trades_by_step), 0, "expected at least one option trade")
        self.assertEqual(sum(trades_by_step), 1, "SimpleOptionMarket should trade once")

    def test_atm_iv_appears_in_journal(self):
        result = run(config_with_option_market(), seed=7)
        ivs = [r.atm_ivs for r in result.records if r.atm_ivs]
        self.assertGreater(len(ivs), 0, "expected at least one ATM IV observation")
        iv_value = ivs[0][0]["iv"]
        self.assertGreater(iv_value, 0.0, "IV should be positive with realistic T")
        self.assertLess(iv_value, 2.0)

    def test_settlement_happens_after_expiry(self):
        # expiry 0.05 with step 0.02: trade at step 0, settles at step 2
        result = run(config_with_option_market(steps=6, expiry_years=0.05), seed=7)
        settlements = [r.option_settlements for r in result.records
                       if r.option_settlements]
        self.assertGreater(len(settlements), 0, "expected at least one settlement")
        payoff_sum = sum(s["payoff"] for s in settlements[0])
        self.assertIsInstance(payoff_sum, float)

    def test_settlement_payoff_signs_opposite(self):
        result = run(config_with_option_market(steps=6, expiry_years=0.05), seed=7)
        settlements = [r.option_settlements for r in result.records
                       if r.option_settlements]
        self.assertGreater(len(settlements), 0)
        first = settlements[0]
        self.assertEqual(len(first), 2, "one long and one short settlement expected")
        payoffs = sorted(s["payoff"] for s in first)
        self.assertAlmostEqual(payoffs[0], -payoffs[1], places=6)

    def test_cash_conserved_across_option_chain(self):
        # option_fee_rate = 0 in config: no option fees, so total is exact
        result = run(config_with_option_market(), seed=7)
        last = result.records[-1]
        total_cash = sum(a.cash for a in last.accounts) + last.fees_collected
        self.assertAlmostEqual(total_cash, 30_000.0, places=4)

    def test_no_option_markets_unchanged_behaviour(self):
        config = SimulationConfig(
            participants=(
                Participant(Fundamentalist("f", 110.0, 0.5, 0.05), 1000.0, 1.0),
                Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (1.0,)), 1000.0, 5.0),
            ),
            steps=3, burn_in=0,
        )
        result = run(config, seed=7)
        for r in result.records:
            self.assertEqual(r.option_trades, ())
            self.assertEqual(r.option_settlements, ())
            self.assertEqual(r.atm_ivs, ())


if __name__ == "__main__":
    unittest.main()
