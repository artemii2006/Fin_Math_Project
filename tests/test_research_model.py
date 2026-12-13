"""Research population, fixed forecasts, quote adapter, and metrics wiring."""
from dataclasses import replace
from math import isclose
import json
from statistics import mean
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from finmath import research_model
from finmath.agents import Fundamentalist, SpotDealer, TrendFollower
from finmath.assess_combined_btc_model import build_combined_config
from finmath.collect_option_run_metrics import collect_option_run_metrics
from finmath.options.rolling import RollingOptionMarket
from finmath.options.trading import OptionBook
from finmath.prepare_option_experiments import build_run_plan
from finmath.run_option_experiments import build_journal, run_plan
from finmath.simulation import run
from test_rolling_options import context


class ResearchModelTests(unittest.TestCase):
    def test_population_matches_the_protocol_and_accounts_are_unique(self):
        cfg=research_model.build_config(65,10,0.25,1.25)
        strategies=[p.strategy for p in cfg.participants]
        self.assertEqual(sum(isinstance(s,Fundamentalist) for s in strategies),35)
        self.assertEqual(sum(isinstance(s,TrendFollower) for s in strategies),25)
        self.assertEqual(sum(isinstance(s,SpotDealer) for s in strategies),19)
        self.assertEqual((len(cfg.option_accounts),len(cfg.hedgers)),(40,1))
        ids=[s.trader_id for s in strategies]+[a.trader_id for a in (*cfg.option_accounts,*cfg.hedgers)]
        self.assertEqual(len(ids),120)
        self.assertEqual(len(set(ids)),120)
        params=json.loads(cfg.option_markets[0].parameters_json)
        self.assertEqual((params['D'],params['L'],params['base_vol']),(0.25,1.25,0.5))
        self.assertEqual(params['forecast_volatility_source'],'fixed')
        self.assertEqual(params['volatility_source'],'market')
        self.assertEqual(build_combined_config(research_model,65,10,0.25,1.25),cfg)

    def test_fixed_investor_mean_survives_changes_in_dealer_volatility(self):
        params=dict(investor_ids=['a','b'],volatility_source='fixed',
                    forecast_volatility_source='fixed',base_vol=0.5,D=0.5,seed=3)
        m=RollingOptionMarket(params,OptionBook())
        values=[]
        for step, dealer_sigma in enumerate((0.2,0.8)):
            m.base_vol=0.5
            ctx=context(step)
            # Dealer sigma changes independently of the stored investor baseline.
            with patch.object(m,'_sigma',return_value=dealer_sigma):
                qs=m.prepare_quotes(ctx); stats=m.on_step(ctx).forecast_statistics[0]
            self.assertAlmostEqual(stats['mean'],0.5,places=12)
            values.append(qs[1].midpoint_iv)
        self.assertLess(values[0],values[1])

    def test_adapter_copies_pre_execution_quotes_and_real_fills(self):
        result=run(research_model.build_config(65,10,0.25,0.75),501)
        snapshots=research_model.option_quote_snapshots(result)
        journal=build_journal(result,snapshots)
        self.assertEqual(len(journal),65)
        for record,snapshot,row in zip(result.records,snapshots,journal):
            self.assertEqual(snapshot['spot'],record.option_quotes[0].spot)
            self.assertAlmostEqual(snapshot['option_quote_depth_btc'],sum((q.bid_quantity+q.ask_quantity)*q.multiplier for q in record.option_quotes))
            self.assertEqual(len(row['option_fills']),len(record.option_trades))
            self.assertEqual(snapshot['forecast_statistics'][0]['investors'],40)
            self.assertAlmostEqual(snapshot['forecast_statistics'][0]['mean'],0.5)
            self.assertTrue(all(25<=c['days_to_expiry']<=35 for c in snapshot['contracts']))
        json.dumps(journal,allow_nan=False)
        # Exercise the unchanged 1500-row collector schema with an explicit fixture.
        fixture=[dict(journal[0],step=i) for i in range(1500)]
        metrics=collect_option_run_metrics(fixture)
        self.assertEqual(metrics['atm_iv_valid_steps'],1200)
        self.assertAlmostEqual(metrics['forecast_mean'],0.5)
        self.assertLessEqual(metrics['forecast_mean_max_abs_error'],1e-10)
        self.assertAlmostEqual(metrics['mean_option_volume_btc'],sum(t['quantity']*t['multiplier_btc'] for t in fixture[0]['option_fills']))

    def test_batch_journals_resume_without_rerunning_completed_simulations(self):
        cfg=research_model.build_config(3,0,0.25,1)
        result=run(cfg,501)
        plan=[dict(seed=501,disagreement=0.25,liquidity=1,replication=1,steps=3,burn_in=0)]
        with tempfile.TemporaryDirectory() as folder:
            output=Path(folder)
            with patch('finmath.run_option_experiments.run',return_value=result), patch('finmath.run_option_experiments.collect_option_run_metrics',return_value={}):
                run_plan(research_model,plan,0.35,'test-version',output)
            with patch('finmath.run_option_experiments.run',side_effect=AssertionError('must resume')), patch('finmath.run_option_experiments.collect_option_run_metrics',return_value={}):
                rows=run_plan(research_model,plan,0.35,'test-version',output)
            self.assertEqual(rows[0]['status'],'completed')
            self.assertTrue((output/'journals/501.json.gz').exists())

    def test_factorial_cells_change_only_the_declared_treatments(self):
        lo=research_model.build_config(disagreement=0,liquidity=0.5)
        hi=research_model.build_config(disagreement=0.5,liquidity=1.5)
        a=json.loads(lo.option_markets[0].parameters_json);b=json.loads(hi.option_markets[0].parameters_json)
        self.assertEqual([k for k in a if a[k]!=b[k]],['D','L'])
        self.assertEqual(replace(lo,option_markets=()),replace(hi,option_markets=()))
        self.assertEqual(len({r['seed'] for r in build_run_plan()}),450)


if __name__=='__main__':unittest.main()
