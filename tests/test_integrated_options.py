"""Integration checks for option calculations and shared-market execution."""

from dataclasses import asdict, replace
import json
import unittest

from finmath.agents import Fundamentalist, SpotDealer
from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.options.hedge import plan_hedge
from finmath.options.integration import OptionBookHedger
from finmath.options.positions import portfolio_delta_btc
from finmath.options.pricing import black_scholes_price, OptionType
from finmath.simulation import Participant, SimulationConfig, run
from finmath.demo_integrated import partial_fill_config


def parameters(**updates):
    values = dict(rate=0.0, slippage_bps=200.0, positions=[dict(
        contract=dict(id="call", option_type="call", strike=100.0, expiry_years=1.0),
        quantity=-2.0, current_iv=0.5)])
    values.update(updates)
    return values


def config(steps=1, cash=1000.0, btc=0.1, params=None):
    return SimulationConfig(participants=(
        Participant(Fundamentalist("spot", 110.0, 0.015, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,)), 1000.0, 5.0),
    ), steps=steps, burn_in=0, initial_history=(100.0,), fee_rate=0.001,
        hedgers=(HedgeSpec("hedger", "finmath.options.integration:make_hedger", cash, btc,
                           json.dumps(parameters() if params is None else params)),))


class IntegratedOptionTests(unittest.TestCase):
    def test_partial_fill_cli_config_keeps_the_declared_shared_depth(self):
        report = run(partial_fill_config(), 7).records[0].hedge_reports[0]
        self.assertAlmostEqual(report.filled_btc, 0.25)
        self.assertGreater(report.unfilled_btc, 0)

    def test_real_pricing_delta_and_partial_hedge_share_spot_depth(self):
        cfg = config()
        result = run(cfg, 7)
        record = result.records[0]
        report = record.hedge_reports[0]
        book = report.decision.option_book
        agent = OptionBookHedger(parameters(), 1)
        expected_delta = portfolio_delta_btc(agent.positions, report.decision_spot,
                                             cfg.step_years, 0.0)
        self.assertAlmostEqual(report.decision.option_delta_btc, expected_delta)
        self.assertAlmostEqual(book.delta_btc, expected_delta)
        self.assertAlmostEqual(book.value, -2 * black_scholes_price(
            report.decision_spot, 100, 1 - cfg.step_years, 0, 0.5, OptionType.CALL))
        self.assertAlmostEqual(report.requested_btc, -expected_delta - 0.1)
        self.assertAlmostEqual(record.trades[0].quantity, 0.15)
        self.assertAlmostEqual(report.filled_btc, 0.25)
        self.assertAlmostEqual(report.unfilled_btc, report.requested_btc - 0.25)
        self.assertAlmostEqual(report.after.btc, 0.35)
        self.assertAlmostEqual(report.after.cash, 974.72475)
        self.assertEqual(book.time_years, report.time_years)
        self.assertTrue(all(t in record.trades for t in report.trades))
        self.assertAlmostEqual(sum(a.cash for a in record.accounts) + record.fees_collected, 3000)
        self.assertAlmostEqual(sum(a.btc for a in record.accounts), 6.1)

    def test_next_step_recomputes_delta_and_uses_actual_partial_fill(self):
        result = run(config(steps=3), 7)
        agent = OptionBookHedger(parameters(), 7)
        previous = None
        for record in result.records:
            report = record.hedge_reports[0]
            if previous is not None:
                self.assertEqual(report.before, previous.after)
            delta = portfolio_delta_btc(agent.positions, report.decision_spot,
                                        report.time_years, 0)
            plan = plan_hedge(delta, report.before.btc)
            self.assertAlmostEqual(report.requested_btc, abs(plan.change_btc))
            self.assertAlmostEqual(report.residual_delta_at_decision, delta + report.after.btc)
            previous = report
        self.assertEqual(result, run(config(steps=3), 7))

    def test_no_cash_and_no_short_btc_produce_unfilled_orders(self):
        report = run(config(cash=0), 7).records[0].hedge_reports[0]
        self.assertGreater(report.requested_btc, 0)
        self.assertEqual(report.filled_btc, 0)
        params = parameters()
        params["positions"][0]["quantity"] = 2.0
        report = run(config(params=params, btc=0), 7).records[0].hedge_reports[0]
        self.assertGreater(report.requested_btc, 0)
        self.assertEqual(report.filled_btc, 0)

    def test_journal_contains_actual_execution_and_option_observation(self):
        result = run(replace(config(steps=3), burn_in=1), 7)
        rows = hedge_journal_rows(result.analysis_records)
        self.assertEqual(len(rows), 2)
        report = result.records[1].hedge_reports[0]
        self.assertEqual(rows[0]["step"], 1)
        self.assertEqual(rows[0]["filled_btc"], report.filled_btc)
        self.assertEqual(rows[0]["unfilled_btc"], report.unfilled_btc)
        self.assertEqual(rows[0]["option_value_at_decision"], report.decision.option_book.value)
        json.dumps(asdict(result))

    def test_expired_options_are_inactive_without_fabricated_cash_settlement(self):
        params = parameters()
        params["positions"][0]["contract"]["expiry_years"] = 1 / 365
        report = run(config(params=params, btc=0), 7).records[0].hedge_reports[0]
        self.assertEqual(report.decision.option_delta_btc, 0)
        self.assertEqual(report.requested_btc, 0)
        self.assertEqual(report.after.cash, report.before.cash)
        self.assertTrue(report.decision.option_book.positions[0].expired)

    def test_validation_of_bridge_parameters(self):
        for updates in (dict(rate=float("inf")), dict(slippage_bps=10000),
                        dict(min_change_btc=-1), dict(positions="wrong")):
            with self.assertRaises(ValueError):
                OptionBookHedger(parameters(**updates), 1)


if __name__ == "__main__":
    unittest.main()
