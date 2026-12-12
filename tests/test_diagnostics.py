"""Diagnostic classification and timestamp/burn-in alignment checks.

Generated with OpenAI Codex, 2026-12-12.
"""

from dataclasses import replace
from math import log, sqrt
from statistics import stdev
import unittest

from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.diagnostics import comparison_configs, diagnose
from finmath.market import Order, Side
from finmath.simulation import Participant, SimulationConfig, run


def config(trader=None, **changes):
    base = SimulationConfig(participants=(
        Participant(trader or Fundamentalist("f", 100.0, 0.02, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("d", 2.0, 1.0, 2.0), 1000.0, 2.0),
    ), steps=5, burn_in=1)
    return replace(base, **changes)


class DiagnosticTests(unittest.TestCase):
    def test_no_signal_and_no_trade_counts_exclude_burn_in(self):
        data = diagnose(run(config(), 7))
        self.assertEqual(data.no_trade_reasons, {"no_orders": 4})
        self.assertEqual(data.no_order_reasons, {"no_signal": 4})
        self.assertEqual(data.summary["no_trade_fraction"], 1.0)
        self.assertEqual(data.summary["trailing_no_trade_steps"], 4)
        self.assertEqual(data.rows[0]["no_order_no_signal"], 1)
        self.assertEqual(data.rows[0]["trader_btc_total"], 1.0)
        self.assertEqual(data.summary["final_trader_btc"], 1.0)

    def test_cash_and_btc_constraints_are_separate_from_no_signal(self):
        for value, cash, btc, expected in ((110.0, 0.0, 1.0, "no_cash"),
                                           (90.0, 1000.0, 0.0, "no_btc")):
            base = config(Fundamentalist("f", value, 0.02, 0.5))
            altered = replace(base, participants=(Participant(base.participants[0].strategy, cash, btc),
                                                  base.participants[1]))
            self.assertEqual(diagnose(run(altered, 7)).no_order_reasons, {expected: 4})

    def test_insufficient_history(self):
        data = diagnose(run(config(TrendFollower("t", 0.1, 10, 0.02)), 7))
        self.assertEqual(data.no_order_reasons, {"insufficient_history": 4})

    def test_price_mismatch(self):
        data = diagnose(run(config(Fundamentalist("f", 100.5, 0.02, 0.5)), 7))
        self.assertEqual(data.no_trade_reasons, {"price_mismatch": 4})
        self.assertEqual(data.no_order_reasons, {})

    def test_no_quotes_and_no_opposite_quotes(self):
        base = config(Fundamentalist("f", 110.0, 0.02, 0.5))
        for cash, btc, expected in ((0.0, 0.0, "no_quotes"), (1000.0, 0.0, "no_opposite_quotes")):
            altered = replace(base, participants=(base.participants[0],
                              Participant(base.participants[1].strategy, cash, btc)))
            self.assertEqual(diagnose(run(altered, 7)).no_trade_reasons, {expected: 4})

    def test_paired_volatility_uses_same_timestamps_and_no_burn_in(self):
        result = run(config(), 7)
        # Quote midpoints at opening times: 100, 200 | 100, 110, 105.
        # Burn-in=2 must discard the 200 -> 100 interval as well.
        mids = (100.0, 200.0, 100.0, 110.0, 105.0)
        spots = (100.0, 150.0, 100.0, 120.0, 108.0)
        records = tuple(replace(r, opening_spot=s, quotes=(
            Order("d", Side.BUY, 0.5, m - 1), Order("d", Side.SELL, 0.5, m + 1)))
                        for r, m, s in zip(result.records, mids, spots))
        result = replace(result, config=replace(result.config, burn_in=2), records=records)
        data = diagnose(result)
        self.assertEqual(data.summary["paired_intervals"], 2)
        self.assertAlmostEqual(data.summary["paired_midquote_volatility"],
                               stdev((log(110 / 100), log(105 / 110))) / sqrt(result.config.step_years))
        self.assertAlmostEqual(data.summary["paired_last_trade_volatility"],
                               stdev((log(120 / 100), log(108 / 120))) / sqrt(result.config.step_years))

    def test_crossed_and_missing_quotes_are_not_forward_filled(self):
        result = run(config(burn_in=0), 7)
        records = list(result.records)
        records[1] = replace(records[1], quotes=(Order("d", Side.BUY, 0.5, 102.0),
                                                Order("d", Side.SELL, 0.5, 101.0)))
        records[3] = replace(records[3], quotes=())
        data = diagnose(replace(result, records=tuple(records)))
        self.assertIsNone(data.rows[1]["opening_midquote"])
        self.assertEqual(data.summary["locked_or_crossed_fraction"], 0.2)
        self.assertEqual(data.summary["paired_intervals"], 0)
        self.assertIsNone(data.summary["paired_midquote_volatility"])

    def test_scenario_size_and_initial_capital_are_comparable(self):
        for cfg in comparison_configs().values():
            self.assertEqual(len(cfg.participants), 120)
            self.assertEqual(sum(p.initial_cash for p in cfg.participants), 120000.0)
            self.assertEqual(sum(p.initial_btc for p in cfg.participants), 240.0)


if __name__ == "__main__":
    unittest.main()
