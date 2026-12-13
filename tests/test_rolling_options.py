"""Rolling quote availability, finite execution depth, and shared scheduling."""
from dataclasses import asdict, replace, FrozenInstanceError
import json
from math import nan
import unittest
from unittest.mock import patch

from finmath.demo_option_market import option_market_config
from finmath.market import Portfolio
from finmath.options.market import OptionMarketContext, OptionMarketSpec
from finmath.options.rolling import RollingOptionMarket
from finmath.options.trading import OptionBook
from finmath.simulation import run


def context(step=0, spot=100):
    p = {t: Portfolio(10000, 0) for t in ("a", "b", "mm")}
    return OptionMarketContext(step, (step + 1)/365, 1/365, spot, (spot,), {}, {}, p)


def market(**extra):
    params = dict(investor_ids=["a", "b"], mm_id="mm", base_vol=0.5,
                  volatility_source="fixed", D=0.5, seed=3)
    params.update(extra)
    return RollingOptionMarket(params, OptionBook())


class RollingQuotesTests(unittest.TestCase):
    def test_depth_scales_both_sides_without_changing_prices_or_disagreement(self):
        low, high = market(L=0.5), market(L=1.5)
        for a,b in zip(low.prepare_quotes(context()), high.prepare_quotes(context())):
            self.assertEqual((a.bid,a.ask,a.strike), (b.bid,b.ask,b.strike))
            self.assertAlmostEqual(b.bid_quantity, a.bid_quantity*3)
            self.assertAlmostEqual(b.ask_quantity, a.ask_quantity*3)
        q0 = market(D=0).prepare_quotes(context())
        self.assertEqual(q0, market(D=0.5).prepare_quotes(context()))

    def test_no_trade_steps_have_immutable_quotes_and_midpoint_iv(self):
        m=market(D=0); ctx=context(); quotes=m.prepare_quotes(ctx)
        self.assertEqual(m.on_step(ctx).trades, ())
        self.assertTrue(all(q.bid <= q.ask and q.midpoint_iv is not None for q in quotes))
        with self.assertRaises(FrozenInstanceError):
            quotes[0].bid_quantity=0
        json.dumps([asdict(q) for q in quotes], allow_nan=False)

    def test_rolls_maturity_and_strikes_but_keeps_open_positions_until_expiry(self):
        m=market(); ctx=context(); first=m.prepare_quotes(ctx);m.on_step(ctx)
        self.assertTrue(m.book.trades)
        old_id=m.book.trades[0].contract.id
        for step in range(1,81):
            qs=m.prepare_quotes(context(step,100+step))
            self.assertTrue(all(25-1e-8 <= q.remaining_days <=35+1e-8 for q in qs))
            self.assertTrue(any(abs(q.strike/q.spot-1)<=0.01 for q in qs))
        self.assertNotIn(old_id, [q.contract_id for q in m.quotes])
        self.assertTrue(any(p.contract.id==old_id for p in m.book.get_positions('mm')))
        self.assertEqual(first[0].spot,100)

    def test_two_sided_fills_obey_depth_and_use_recorded_prices(self):
        m=market(quantity=1,quote_quantity=0.02);ctx=context();qs=m.prepare_quotes(ctx)
        trades=m.on_step(ctx).trades
        self.assertTrue(any(t.buyer_id=='mm' for t in trades))
        self.assertTrue(any(t.seller_id=='mm' for t in trades))
        for q in qs:
            buys=[t for t in trades if t.contract.id==q.contract_id and t.buyer_id=='mm']
            sells=[t for t in trades if t.contract.id==q.contract_id and t.seller_id=='mm']
            self.assertLessEqual(sum(t.quantity for t in buys),q.bid_quantity+1e-12)
            self.assertLessEqual(sum(t.quantity for t in sells),q.ask_quantity+1e-12)
            self.assertTrue(all(t.premium_per_contract==q.bid for t in buys))
            self.assertTrue(all(t.premium_per_contract==q.ask for t in sells))

    def test_invalid_controls_and_execution_without_quote_phase_fail(self):
        for values in (dict(L=0),dict(L=nan),dict(L=-1),dict(tenor_days=40),dict(strike_ratios=[0.9]),dict(ask_markup=1)):
            with self.assertRaises(ValueError):market(**values)
        with self.assertRaisesRegex(ValueError,'Prepare'):market().on_step(context())

    def test_funded_bid_sizes_and_execution_do_not_create_negative_cash(self):
        ctx=context();ctx.portfolios['mm'].cash=0.001
        m=market(quantity=100,quote_quantity=100,D=0.9)
        qs=m.prepare_quotes(ctx);trades=m.on_step(ctx).trades
        self.assertTrue(all(p.cash>=0 for p in ctx.portfolios.values()))
        self.assertLessEqual(sum(q.bid_quantity*q.bid*q.multiplier*1.01 for q in qs),0.001+1e-12)


class RollingRunTests(unittest.TestCase):
    def test_common_run_reproduces_quotes_positions_hedges_and_expiry(self):
        cfg=option_market_config(steps=65,burn_in=10,rolling=True,disagreement=0.5,liquidity=0.75)
        a=run(cfg,7);b=run(cfg,7)
        self.assertEqual(a,b)
        initial=sum(x.cash for x in a.initial_accounts)
        self.assertTrue(all(r.option_quotes for r in a.records))
        self.assertTrue(any(r.option_settlements for r in a.records[30:]))
        self.assertTrue(any(r.option_trades for r in a.analysis_records))
        for r in a.records:
            self.assertAlmostEqual(sum(x.cash for x in r.accounts)+r.fees_collected+r.option_fees_collected,initial,places=7)
            self.assertEqual(r.option_quotes[0].spot,r.hedge_reports[0].decision_spot)
            self.assertTrue(all(25-1e-8<=q.remaining_days<=35+1e-8 for q in r.option_quotes))
        self.assertTrue(any(r.hedge_reports[0].decision.option_delta_btc for r in a.records))

    def test_all_components_freeze_quotes_before_any_option_execution(self):
        cfg=option_market_config(steps=3,burn_in=0,rolling=True)
        params=json.loads(cfg.option_markets[0].parameters_json)
        params['contract_id']='second'
        cfg=replace(cfg,option_markets=(*cfg.option_markets,
                    OptionMarketSpec(cfg.option_markets[0].factory,json.dumps(params))))
        events=[]
        prepare,execute=RollingOptionMarket.prepare_quotes,RollingOptionMarket.on_step
        def traced_prepare(m,ctx):
            events.append((ctx.step,'quote'))
            return prepare(m,ctx)
        def traced_execute(m,ctx):
            events.append((ctx.step,'execute'))
            return execute(m,ctx)
        with patch.object(RollingOptionMarket,'prepare_quotes',traced_prepare), patch.object(RollingOptionMarket,'on_step',traced_execute):
            run(cfg,4)
        self.assertEqual(events,[(s,phase) for s in range(3)
                                 for phase in ('quote','quote','execute','execute')])

    def test_zero_disagreement_keeps_every_step_in_quote_dataset(self):
        result=run(option_market_config(steps=12,burn_in=3,rolling=True,disagreement=0),1)
        self.assertTrue(all(r.option_quotes for r in result.records))
        self.assertTrue(all(not r.option_trades for r in result.records))
        self.assertEqual(len(result.analysis_records),9)


if __name__=='__main__':unittest.main()
