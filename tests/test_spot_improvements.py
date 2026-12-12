"""Flow reference, budgeted noise trading and public-news information timing.

Generated with OpenAI Codex, 2026-12-12.
"""

from dataclasses import replace
from math import exp, log
from random import Random, getstate
import unittest

from finmath.agents import Fundamentalist, NoiseTrader, SpotDealer, TrendFollower
from finmath.presets import liquidity_config
from finmath.diagnostics import diagnose
from finmath.market import Portfolio, Side
from finmath.simulation import Participant, SimulationConfig, run


def flow_config(**overrides):
    base = SimulationConfig(participants=(
        Participant(Fundamentalist("buyer", 200.0, 0.02, 0.1), 10000.0, 0.0),
        Participant(SpotDealer("dealer", 2.0, 1.0, 0.0, (1.0,)), 10000.0, 2.0),
    ), steps=8, burn_in=1, dealer_anchor="order_flow")
    return replace(base, **overrides)


class SpotImprovementTests(unittest.TestCase):
    def test_noise_target_rebalances_in_both_directions_without_mutating(self):
        portfolio = Portfolio(1000.0, 1.0)
        buyer = NoiseTrader("n", 0.5, 0.0, 0.2, 0.02)
        seller = replace(buyer, target_weight=0.01)
        self.assertEqual(buyer.make_order((100.0,), portfolio, rng=Random(7)).side, Side.BUY)
        self.assertEqual(seller.make_order((100.0,), portfolio, rng=Random(7)).side, Side.SELL)
        self.assertEqual(portfolio, Portfolio(1000.0, 1.0))

    def test_noise_respects_cap_cash_fee_and_inventory(self):
        agent = NoiseTrader("n", 1.0, 0.0, 0.5, 0.02)
        order = agent.make_order((100.0,), Portfolio(10.302, 0.0), 0.01, rng=Random(7))
        self.assertAlmostEqual(order.quantity, 0.1)
        seller = replace(agent, target_weight=0.0)
        self.assertAlmostEqual(seller.make_order((100.0,), Portfolio(0, 0.1), rng=Random(7)).quantity, 0.1)
        self.assertIsNone(seller.make_order((100.0,), Portfolio(0, 0), rng=Random(7)))
        self.assertIsNone(replace(agent, activity_probability=0).make_order((100.0,), Portfolio(1000, 1), rng=Random(7)))

    def test_noise_can_trade_without_a_trend_and_remains_reproducible(self):
        agent = NoiseTrader("n", 0.1, 0.03, 0.05, 0.02)
        p = Portfolio(1000.0, 1.0)
        first = agent.make_order((100.0, 100.0, 100.0), p, rng=Random(7))
        self.assertIsNotNone(first)
        self.assertEqual(first, agent.make_order((100.0, 100.0, 100.0), p, rng=Random(7)))

    def test_flow_reference_depends_on_volume_not_half_spread(self):
        cfg = flow_config()
        first = run(cfg, 7)
        wider_dealer = replace(cfg.participants[1], strategy=replace(cfg.participants[1].strategy, half_spread=2.0))
        second = run(replace(cfg, participants=(cfg.participants[0], wider_dealer)), 7)
        self.assertEqual([r.next_flow_reference for r in first.records],
                         [r.next_flow_reference for r in second.records])
        self.assertAlmostEqual(first.records[0].next_flow_reference, 100 * exp(0.15 * 0.1))
        smaller_buyer = replace(cfg.participants[0], strategy=replace(cfg.participants[0].strategy, max_order_btc=0.01))
        small = run(replace(cfg, participants=(smaller_buyer, cfg.participants[1])), 7)
        self.assertLess(small.records[0].next_flow_reference, first.records[0].next_flow_reference)

    def test_balanced_flow_or_no_trades_does_not_move_reference(self):
        cfg = flow_config()
        seller = Participant(Fundamentalist("seller", 50.0, 0.02, 0.1), 1000, 1)
        result = run(replace(cfg, participants=cfg.participants + (seller,)), 7)
        self.assertTrue(all(abs(r.signed_flow_btc) < 1e-12 for r in result.records))
        self.assertTrue(all(abs(r.next_flow_reference - 100) < 1e-12 for r in result.records))
        no_signal = replace(cfg.participants[0], strategy=replace(cfg.participants[0].strategy, fundamental_value=100.0))
        quiet = run(replace(cfg, participants=(no_signal, cfg.participants[1])), 7)
        self.assertTrue(all(r.next_flow_reference == 100 for r in quiet.records))

    def test_flow_includes_only_executed_not_requested_quantity(self):
        cfg = flow_config()
        dealer = replace(cfg.participants[1], strategy=replace(cfg.participants[1].strategy, level_sizes=(0.025,)))
        result = run(replace(cfg, participants=(cfg.participants[0], dealer)), 7)
        self.assertEqual(result.records[0].orders[0].quantity, 0.1)
        self.assertEqual(result.records[0].signed_flow_btc, 0.025)
        self.assertAlmostEqual(result.records[0].next_flow_reference, 100 * exp(0.15 * 0.025))

    def test_public_news_is_separate_from_noise_and_does_not_set_trade_price(self):
        cfg = flow_config(fundamental_anchor="public_news", news_volatility=0.35)
        result = run(cfg, 7)
        noise = Participant(NoiseTrader("noise", 0.1, 0.03, 0.05, 0.02), 1000, 1)
        extra = run(replace(cfg, participants=cfg.participants + (noise,)), 7)
        self.assertEqual([r.fundamental_multiplier for r in result.records],
                         [r.fundamental_multiplier for r in extra.records])
        first = result.records[0]
        self.assertNotEqual(first.fundamental_multiplier, 1.0)
        self.assertEqual(first.closing_spot, first.trades[-1].price)
        self.assertAlmostEqual(first.orders[0].limit_price, 200 * first.fundamental_multiplier)

    def test_zero_news_matches_fixed_valuations(self):
        cfg = flow_config()
        fixed = run(cfg, 7)
        news = run(replace(cfg, fundamental_anchor="public_news", news_volatility=0), 7)
        self.assertEqual(fixed.prices, news.prices)

    def test_accounting_reproducibility_and_diagnostics_with_noise_news(self):
        cfg = flow_config(steps=50, fundamental_anchor="public_news", news_volatility=0.35, fee_rate=0.001)
        cfg = replace(cfg, participants=cfg.participants + (
            Participant(NoiseTrader("noise", 0.1, 0.03, 0.05, 0.02), 1000, 1),))
        state = getstate()
        result = run(cfg, 7)
        self.assertEqual(result, run(cfg, 7))
        self.assertEqual(state, getstate())
        for r in result.records:
            self.assertAlmostEqual(sum(a.cash for a in r.accounts) + r.fees_collected, 21000)
            self.assertAlmostEqual(sum(a.btc for a in r.accounts), 3)
            self.assertTrue(all(a.cash >= 0 and a.btc >= 0 for a in r.accounts))
        self.assertEqual(len(diagnose(result).rows), 50)

    def test_invalid_new_parameters(self):
        for params in (dict(flow_impact=-1), dict(flow_depth_floor_btc=0),
                       dict(news_volatility=0.35), dict(news_volatility=-1)):
            with self.assertRaises(ValueError):
                flow_config(**params)
        with self.assertRaises(ValueError):
            NoiseTrader("n", 2, 0.1, 0.1, 0.02)

    def test_smooth_trend_size_vanishes_for_weak_signal(self):
        p = Portfolio(1000, 1)
        agent = TrendFollower("t", 0.1, 1, 0.02, signal_scale=0.05)
        weak = agent.make_order((100.0, 100.01), p)
        strong = agent.make_order((100.0, 110.0), p)
        self.assertLess(weak.quantity, strong.quantity)
        self.assertLess(strong.quantity, 0.1)
        self.assertIsNone(agent.make_order((100.0, 100.0), p))

    def test_relative_rules_are_invariant_to_currency_unit(self):
        agent = Fundamentalist("f", 110.0, 0.5, 0.5, relative_signal=True)
        order = agent.make_order((100.0,), Portfolio(1000, 1))
        scaled = replace(agent, fundamental_value=11000.0).make_order((10000.0,), Portfolio(100000, 1))
        self.assertAlmostEqual(order.quantity, scaled.quantity)
        dealer = SpotDealer("d", 2, 0.001, 0.0002, (0.1,), relative_quotes=True)
        quotes = dealer.make_quotes(100, Portfolio(1000, 3))
        scaled_quotes = dealer.make_quotes(10000, Portfolio(100000, 3))
        for a, b in zip(quotes, scaled_quotes):
            self.assertAlmostEqual(a.quantity, b.quantity)
            self.assertAlmostEqual(100 * a.limit_price, b.limit_price)

    def test_reference_mark_is_not_booked_as_an_execution(self):
        cfg = flow_config(price_mark="flow_reference")
        record = run(cfg, 7).records[0]
        self.assertEqual(record.closing_spot, record.next_flow_reference)
        self.assertEqual(record.last_trade_price, record.trades[-1].price)
        self.assertNotEqual(record.closing_spot, record.last_trade_price)
        buyer = next(a for a in record.accounts if a.trader_id == "buyer")
        self.assertAlmostEqual(buyer.cash, 10000 - 0.1 * 101)
        self.assertAlmostEqual(buyer.equity, buyer.cash + buyer.btc * record.closing_spot)

    def test_reference_with_no_flow_stays_put_and_is_not_trading_activity(self):
        cfg = flow_config(price_mark="flow_reference")
        seller = Participant(Fundamentalist("seller", 50, 0.02, 0.1), 1000, 1)
        result = run(replace(cfg, participants=cfg.participants + (seller,)), 7)
        self.assertTrue(all(r.closing_spot == 100 for r in result.records))
        self.assertTrue(all(r.volume_btc > 0 for r in result.records))

    def test_new_preset_all_types_have_at_least_ten_percent(self):
        from collections import Counter
        cfg = liquidity_config(steps=20, burn_in=5, public_news=True)
        counts = Counter(type(p.strategy).__name__ for p in cfg.participants)
        self.assertEqual(sum(counts.values()), 120)
        self.assertGreaterEqual(min(counts.values()), 12)
        result = run(cfg, 7)
        self.assertEqual(len(result.analysis_log_returns), 15)
        for record in result.records:
            self.assertAlmostEqual(sum(a.cash for a in record.accounts) + record.fees_collected, 120000)
            self.assertAlmostEqual(sum(a.btc for a in record.accounts), 240)

    def test_scaled_full_run_preserves_btc_orders_and_relative_prices(self):
        cfg = liquidity_config(steps=20, burn_in=5, public_news=True)
        scaled_participants = []
        for p in cfg.participants:
            strategy = (replace(p.strategy, fundamental_value=100 * p.strategy.fundamental_value)
                        if isinstance(p.strategy, Fundamentalist) else p.strategy)
            scaled_participants.append(replace(p, strategy=strategy, initial_cash=100 * p.initial_cash))
        scaled_cfg = replace(cfg, participants=tuple(scaled_participants),
                             initial_history=tuple(100 * x for x in cfg.initial_history))
        original, scaled = run(cfg, 7), run(scaled_cfg, 7)
        for a, b in zip(original.records, scaled.records):
            self.assertAlmostEqual(100 * a.closing_spot, b.closing_spot, places=7)
            self.assertAlmostEqual(a.volume_btc, b.volume_btc)

    def test_new_diagnostics_distinguishes_marks_and_last_prints(self):
        cfg = flow_config(price_mark="flow_reference")
        result = run(cfg, 7)
        data = diagnose(result)
        self.assertAlmostEqual(data.summary["marked_price_volatility"], result.realized_volatility)
        self.assertEqual(data.rows[0]["last_trade_price"], result.records[0].trades[-1].price)
        self.assertNotEqual(data.rows[0]["closing_spot"], data.rows[0]["last_trade_price"])


if __name__ == "__main__":
    unittest.main()
