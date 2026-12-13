"""Historical volatility timing, option inputs, and execution feedback."""

from dataclasses import replace
import json
from math import exp, log, sqrt
from statistics import stdev
import unittest

from finmath.agents import Fundamentalist, SpotDealer
from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.options.integration import OptionBookHedger
from finmath.options.pricing import OptionType, black_scholes_price, black_scholes_greeks
from finmath.simulation import Participant, SimulationConfig, run
from finmath.volatility import RollingVolatilityConfig, estimate_volatility


def config(*, steps=4, burn_in=0, source="market", window=2):
    params = dict(volatility_source=source, positions=[dict(
        contract=dict(id="call", option_type="call", strike=100.0, expiry_years=1.0),
        quantity=-2.0, current_iv=0.5)])
    return SimulationConfig(participants=(
        Participant(Fundamentalist("spot", 110.0, 0.015, 0.5), 1000.0, 1.0),
        Participant(SpotDealer("dealer", 5.0, 1.0, 2.0, (0.4,)), 1000.0, 5.0),
    ), steps=steps, burn_in=burn_in, initial_history=(98.0, 102.0, 100.0), fee_rate=0.001,
        hedgers=(HedgeSpec("hedger", "finmath.options.integration:make_hedger", 1000, 0.1,
                           json.dumps(params)),),
        volatility_config=RollingVolatilityConfig(window=window))


class RollingVolatilityTests(unittest.TestCase):
    def test_known_returns_use_sample_sd_and_year_fraction(self):
        returns = (0.01, -0.02, 0.03)
        prices = [100.0]
        for r in returns:
            prices.append(prices[-1] * exp(r))
        result = estimate_volatility(prices, 1 / 365, RollingVolatilityConfig(window=3))
        self.assertAlmostEqual(result.annualized, stdev(returns) * sqrt(365))
        self.assertEqual(result.source, "rolling")
        self.assertEqual(result.observations, 3)

    def test_rolling_window_excludes_old_shock_and_is_scale_invariant(self):
        cfg = RollingVolatilityConfig(window=2)
        history = (1.0, 100.0, 101.0, 100.0)
        result = estimate_volatility(history, 1 / 365, cfg)
        expected = stdev((log(101 / 100), log(100 / 101))) * sqrt(365)
        self.assertAlmostEqual(result.annualized, expected)
        scaled = estimate_volatility(tuple(1000 * p for p in history), 1 / 365, cfg)
        self.assertAlmostEqual(result.annualized, scaled.annualized)
        weekly = estimate_volatility(history, 7 / 365, cfg)
        self.assertAlmostEqual(result.annualized / sqrt(7), weekly.annualized)

    def test_bootstrap_until_full_window_then_switch(self):
        cfg = RollingVolatilityConfig(window=3, initial=0.4)
        early = estimate_volatility((100.0, 101.0, 100.0), 1 / 365, cfg)
        self.assertEqual(early.annualized, 0.4)
        self.assertIsNone(early.raw_annualized)
        self.assertEqual(early.observations, 2)
        self.assertEqual(early.source, "bootstrap")
        full = estimate_volatility((100.0, 101.0, 100.0, 102.0), 1 / 365, cfg)
        self.assertEqual(full.source, "rolling")
        self.assertNotEqual(full.annualized, early.annualized)

    def test_flat_history_logs_raw_zero_and_positive_floor(self):
        result = estimate_volatility((100.0,) * 4, 1 / 365, RollingVolatilityConfig(window=3))
        self.assertEqual(result.raw_annualized, 0)
        self.assertEqual(result.annualized, 0.0001)
        self.assertTrue(result.floored)
        self.assertEqual(result.source, "rolling")

    def test_invalid_estimator_settings_and_history_fail(self):
        for changes in (dict(window=True), dict(window=1), dict(window=2.5),
                        dict(initial=float("nan")), dict(initial=0),
                        dict(floor=0), dict(floor=1.0)):
            with self.assertRaises(ValueError):
                RollingVolatilityConfig(**changes)
        for history in ((), (0.0,), (float("inf"),)):
            with self.assertRaises(ValueError):
                estimate_volatility(history, 1 / 365, RollingVolatilityConfig())
        with self.assertRaises(ValueError):
            estimate_volatility((100.0,), 0, RollingVolatilityConfig())


class DynamicVolatilityIntegrationTests(unittest.TestCase):
    def test_market_sigma_drives_prices_greeks_and_requested_hedge(self):
        cfg = config()
        result = run(cfg, 7)
        used_sigmas = []
        for record in result.records:
            report = record.hedge_reports[0]
            book = report.decision.option_book
            sigma = record.volatility.annualized
            used_sigmas.append(sigma)
            self.assertEqual(book.volatility_source, "market")
            self.assertEqual(book.positions[0].current_iv, sigma)
            maturity = 1 - report.time_years
            price = black_scholes_price(report.decision_spot, 100, maturity, 0, sigma, OptionType.CALL)
            delta = -2 * black_scholes_greeks(report.decision_spot, 100, maturity, 0,
                                             sigma, OptionType.CALL).delta
            self.assertAlmostEqual(book.value, -2 * price)
            self.assertAlmostEqual(report.decision.option_delta_btc, delta)
            self.assertAlmostEqual(report.requested_btc, abs(-delta - report.before.btc))
            self.assertAlmostEqual(report.residual_delta_at_decision, delta + report.after.btc)
        self.assertGreater(len(set(used_sigmas)), 1)
        self.assertGreater(result.records[0].hedge_reports[0].unfilled_btc, 0)

    def test_decision_sigma_excludes_current_step_and_next_sigma_includes_it(self):
        cfg = config()
        result = run(cfg, 7)
        history = cfg.initial_history
        for record in result.records:
            self.assertEqual(record.volatility.last_price, record.opening_spot)
            expected = stdev([log(b) - log(a) for a, b in
                              zip(history[-3:], history[-2:])]) * sqrt(365)
            self.assertAlmostEqual(record.volatility.raw_annualized, expected)
            report = record.hedge_reports[0]
            self.assertEqual(report.decision_volatility, record.volatility)
            history = history + (record.closing_spot,)
            expected_close = stdev([log(b) - log(a) for a, b in
                                    zip(history[-3:], history[-2:])]) * sqrt(365)
            self.assertAlmostEqual(record.closing_volatility.raw_annualized, expected_close)
            self.assertEqual(report.closing_volatility, record.closing_volatility)
        for previous, following in zip(result.records, result.records[1:]):
            self.assertEqual(previous.closing_volatility, following.volatility)
        self.assertNotEqual(result.records[0].volatility, result.records[0].closing_volatility)

    def test_future_run_length_and_burn_in_do_not_change_earlier_decisions(self):
        result = run(config(steps=4), 7)
        self.assertEqual(result.records[:2], run(config(steps=2), 7).records)
        trimmed = run(config(steps=4, burn_in=2), 7)
        self.assertEqual(result.records, trimmed.records)
        self.assertEqual(len(trimmed.analysis_records), 2)

    def test_fixed_mode_retains_position_sigma_despite_market_changes(self):
        result = run(config(source="fixed"), 7)
        for record in result.records:
            book = record.hedge_reports[0].decision.option_book
            self.assertEqual(book.positions[0].current_iv, 0.5)
            self.assertEqual(book.volatility_source, "fixed")
        self.assertNotEqual(result.records[0].volatility.annualized, 0.5)
        with self.assertRaises(ValueError):
            OptionBookHedger(dict(volatility_source="future"), 7)

    def test_bootstrap_and_no_hedger_records_are_logged(self):
        cfg = config(window=3)
        result = run(cfg, 7)
        self.assertEqual(result.records[0].volatility.source, "bootstrap")
        self.assertEqual(result.records[1].volatility.source, "rolling")
        spot_only = run(replace(cfg, hedgers=()), 7)
        self.assertTrue(all(r.volatility is not None and r.closing_volatility is not None
                            for r in spot_only.records))

    def test_flat_history_still_prices_options_with_an_explicit_floor(self):
        cfg = replace(config(steps=1), initial_history=(100.0, 100.0, 100.0))
        record = run(cfg, 7).records[0]
        self.assertEqual(record.volatility.raw_annualized, 0.0)
        self.assertTrue(record.volatility.floored)
        mark = record.hedge_reports[0].decision.option_book.positions[0]
        self.assertEqual(mark.current_iv, cfg.volatility_config.floor)
        self.assertGreaterEqual(mark.price_per_btc, 0)
        self.assertAlmostEqual(mark.delta_btc, -2.0)

    def test_journal_preserves_input_sigma_source_and_updated_sigma(self):
        result = run(config(window=3), 7)
        rows = hedge_journal_rows(result.records)
        for row, record in zip(rows, result.records):
            self.assertEqual(row["market_volatility"], record.volatility.annualized)
            self.assertEqual(row["closing_market_volatility"], record.closing_volatility.annualized)
            self.assertEqual(row["volatility_source"], record.volatility.source)
            self.assertEqual(row["volatility_observations"], record.volatility.observations)
            self.assertEqual(row["option_volatility_source"], "market")
        self.assertIsNone(rows[0]["raw_market_volatility"])
        self.assertIsNotNone(rows[1]["raw_market_volatility"])


if __name__ == "__main__":
    unittest.main()
