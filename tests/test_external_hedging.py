"""External hedge lifecycle, immutable views, shared depth and feedback.

Generated with OpenAI Codex, 2026-12-12.
"""

from dataclasses import FrozenInstanceError, asdict, replace
import json
from math import exp
from random import Random, getstate
import unittest
from unittest.mock import patch

from finmath.agents import Fundamentalist, SpotDealer
from finmath.hedging import HedgeDecision, HedgeSpec
from finmath.market import Market, Order, Portfolio, Side
from finmath.simulation import Participant, SimulationConfig, run
from examples.participant3_batch import batch_rows


class Probe:
    def __init__(self, parameters, seed):
        self.parameters = parameters
        self.seed = seed
        self.reports = 0
        self.rng = Random(seed)

    def on_step(self, context):
        if self.parameters.get("mode") == "fail_on_step":
            raise RuntimeError("Intentional on_step failure")
        if self.parameters.get("mode") == "bad_return":
            return []
        if self.parameters.get("mode") == "immutable":
            try:
                context.account.cash = -100
            except FrozenInstanceError:
                pass
            else:
                raise AssertionError("Live mutable account was exposed")
            if context.quotes:
                try:
                    context.quotes[0].quantity = 999
                except FrozenInstanceError:
                    pass
                else:
                    raise AssertionError("Mutable quote was exposed")
        owner = self.parameters.get("owner", context.account.trader_id)
        quantity = self.parameters.get("quantity", 0.0)
        if self.parameters.get("random_quantity"):
            quantity = self.rng.uniform(0.01, 0.04)
        side = Side(self.parameters.get("side", "buy"))
        orders = (Order(owner, side, quantity, 101.0 if side == Side.BUY else 99.0),) if quantity else ()
        tag = json.dumps(dict(reports=self.reports, seed=self.seed, history=context.history,
                              time=context.time_years, spot=context.spot,
                              asks=sum(q.quantity for q in context.quotes if q.side == Side.SELL),
                              spot_trade_count=len(context.spot_trades)))
        return HedgeDecision(orders, option_delta_btc=-0.6, tag=tag)

    def on_execution(self, report):
        if self.parameters.get("mode") == "fail_on_feedback":
            raise RuntimeError("Intentional feedback failure")
        self.reports += 1


def make_probe(parameters, seed):
    return Probe(parameters, seed)


def spec(trader_id="hedger", *, cash=1000.0, btc=0.1, **parameters):
    return HedgeSpec(trader_id, f"{__name__}:make_probe", cash, btc, json.dumps(parameters))


def config(*hedgers, steps=1, **changes):
    base = SimulationConfig(participants=(
        Participant(Fundamentalist("spot", 110.0, 0.015, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,)), 1000.0, 5.0),
    ), steps=steps, burn_in=0, initial_history=(100.0,), fee_rate=0.001,
        hedgers=tuple(hedgers))
    return replace(base, **changes)


class ExternalHedgingTests(unittest.TestCase):
    def test_partial_hedge_uses_post_spot_depth_and_feedback(self):
        result = run(config(spec(quantity=0.5)), 7)
        record = result.records[0]
        report = record.hedge_reports[0]
        self.assertAlmostEqual(json.loads(report.decision.tag)["asks"], 0.25)
        self.assertEqual(json.loads(report.decision.tag)["spot_trade_count"], 1)
        self.assertAlmostEqual(report.executions[0].filled_quantity, 0.25)
        self.assertAlmostEqual(report.executions[0].unfilled_quantity, 0.25)
        self.assertAlmostEqual(report.after.btc, 0.35)
        self.assertAlmostEqual(report.after.cash, 974.72475)
        self.assertAlmostEqual(report.residual_delta_at_decision, -0.25)
        self.assertAlmostEqual(record.volume_btc, 0.4)
        self.assertEqual([o.trader_id for o in record.orders], ["spot", "hedger"])

    def test_empty_decision_still_receives_execution_notification(self):
        result = run(config(spec(), steps=3), 7)
        reports = [r.hedge_reports[0] for r in result.records]
        self.assertEqual([json.loads(r.decision.tag)["reports"] for r in reports], [0, 1, 2])
        self.assertTrue(all(not r.executions for r in reports))

    def test_fresh_agent_rng_and_config_metadata_are_reproducible(self):
        cfg = config(spec(), steps=3)
        global_state = getstate()
        first = run(cfg, 7)
        run(cfg, 11)
        self.assertEqual(first, run(cfg, 7))
        self.assertEqual(getstate(), global_state)
        self.assertEqual(json.loads(first.records[0].hedge_reports[0].decision.tag)["reports"], 0)
        self.assertNotEqual(first.hedge_plugins[0].seed, run(cfg, 11).hedge_plugins[0].seed)
        json.dumps(asdict(cfg))
        self.assertEqual(first.hedge_plugins[0].parameters_json, cfg.hedgers[0].parameters_json)
        self.assertEqual(len(first.hedge_plugins[0].module_sha256), 64)

    def test_callback_history_is_past_closes_plus_provisional_current_spot(self):
        cfg = config(spec(), steps=3, dealer_anchor="order_flow", price_mark="flow_reference")
        result = run(cfg, 7)
        for record in result.records:
            report = record.hedge_reports[0]
            observed = json.loads(report.decision.tag)
            expected_history = cfg.initial_history + tuple(r.closing_spot for r in result.records[:record.step])
            self.assertEqual(observed["history"][:-1], list(expected_history))
            self.assertEqual(observed["history"][-1], report.decision_spot)
            self.assertAlmostEqual(observed["time"], (record.step + 1) * cfg.step_years)

    def test_context_does_not_expose_live_mutable_accounts_or_quotes(self):
        result = run(config(spec(mode="immutable")), 7)
        report = result.records[0].hedge_reports[0]
        self.assertEqual(report.after.cash, 1000.0)

    def test_all_hedgers_decide_before_any_hedge_execution(self):
        cfg = config(spec("h1", quantity=0.3), spec("h2", quantity=0.3))
        result = run(cfg, 7)
        reports = result.records[0].hedge_reports
        self.assertTrue(all(abs(json.loads(r.decision.tag)["asks"] - 0.25) < 1e-12 for r in reports))
        self.assertAlmostEqual(sum(e.filled_quantity for r in reports for e in r.executions), 0.25)
        self.assertEqual(result, run(cfg, 7))

    def test_foreign_orders_are_rejected_before_any_hedge_fill(self):
        cfg = config(spec("h1", quantity=0.1), spec("h2", quantity=0.1, owner="dealer"))
        original_execute = Market.execute
        executed_ids = []
        def observe(market, order):
            executed_ids.append(order.trader_id)
            return original_execute(market, order)
        with patch.object(Market, "execute", observe):
            with self.assertRaisesRegex(ValueError, "own orders"):
                run(cfg, 7)
        self.assertEqual(executed_ids, ["spot"])

    def test_cash_and_short_selling_limits_apply_to_hedge(self):
        result = run(config(spec(quantity=0.5, cash=10.1101, btc=0.0)), 7)
        report = result.records[0].hedge_reports[0]
        self.assertAlmostEqual(report.executions[0].filled_quantity, 0.1)
        self.assertAlmostEqual(report.after.cash, 0.0)
        result = run(config(spec(quantity=0.7, side="sell", btc=0.1)), 7)
        report = result.records[0].hedge_reports[0]
        self.assertAlmostEqual(report.executions[0].filled_quantity, 0.1)
        self.assertEqual(report.after.btc, 0.0)
        self.assertAlmostEqual(report.executions[0].unfilled_quantity, 0.6)

    def test_hedge_flow_affects_final_mark_exactly_once_and_accounts_balance(self):
        cfg = config(spec(quantity=0.5), dealer_anchor="order_flow", price_mark="flow_reference")
        result = run(cfg, 7)
        record = result.records[0]
        self.assertAlmostEqual(record.signed_flow_btc, 0.4)
        self.assertAlmostEqual(record.closing_spot, 100 * exp(0.15 * 0.4))
        report = record.hedge_reports[0]
        self.assertAlmostEqual(report.decision_spot, 100 * exp(0.15 * 0.15))
        self.assertEqual(report.closing_spot, record.closing_spot)
        self.assertAlmostEqual(sum(a.cash for a in record.accounts) + record.fees_collected, 3000.0)
        self.assertAlmostEqual(sum(a.btc for a in record.accounts), 6.1)

    def test_registration_and_factory_validation(self):
        with self.assertRaises(ValueError):
            config(spec("spot"))
        with self.assertRaises(ValueError):
            config(spec("h"), spec("h"))
        for parameters in ("[]", '{"x": NaN}', '{"x": 1e999}'):
            with self.assertRaises(ValueError):
                HedgeSpec("h", f"{__name__}:make_probe", 100, 1, parameters)
        with self.assertRaises(ValueError):
            run(config(replace(spec(), factory="finmath.hedging:absent")), 7)
        with self.assertRaisesRegex(ValueError, "HedgeDecision"):
            run(config(spec(mode="bad_return")), 7)

    def test_remaining_quote_snapshot_is_immutable_and_does_not_refresh(self):
        m = Market({"d": Portfolio(1000, 1), "i": Portfolio(1000, 0)}, 100)
        m.begin_step([Order("d", Side.SELL, 0.4, 101)])
        previous = m.remaining_quotes()
        m.execute(Order("i", Side.BUY, 0.1, 101))
        self.assertEqual(previous[0].quantity, 0.4)
        self.assertAlmostEqual(m.remaining_quotes()[0].quantity, 0.3)
        self.assertEqual(m.step, 0)

    def test_plugin_local_rng_controls_real_orders_reproducibly(self):
        cfg = config(spec(random_quantity=True))
        first = run(cfg, 7)
        self.assertEqual(first, run(cfg, 7))
        self.assertNotEqual(first.records[0].hedge_reports[0].executions[0].order.quantity,
                            run(cfg, 11).records[0].hedge_reports[0].executions[0].order.quantity)

    def test_on_step_error_is_not_silently_discarded(self):
        with self.assertRaisesRegex(RuntimeError, "on_step failure"):
            run(config(spec(mode="fail_on_step")), 7)

    def test_feedback_error_is_not_silently_discarded(self):
        with self.assertRaisesRegex(RuntimeError, "feedback failure"):
            run(config(spec(mode="fail_on_feedback")), 7)

    def test_batch_hedge_metrics_exclude_burn_in_and_preserve_plugin_metadata(self):
        cfg = replace(config(spec(quantity=0.5), steps=3), burn_in=1)
        metadata = []
        row = batch_rows(cfg, [7], metadata)[0]
        self.assertAlmostEqual(row["hedge_requested_btc"], 1.0)
        self.assertAlmostEqual(row["hedge_filled_btc"], 0.0)
        self.assertAlmostEqual(row["hedge_unfilled_btc"], 1.0)
        self.assertAlmostEqual(row["mean_abs_residual_delta_at_decision"], 0.25)
        self.assertEqual(metadata[0]["seed"], 7)
        self.assertEqual(metadata[0]["hedgers"][0]["factory"], cfg.hedgers[0].factory)


if __name__ == "__main__":
    unittest.main()
