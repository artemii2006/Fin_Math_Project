"""Independent worker determinism and incremental/resumable batch tables."""
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from finmath import research_model
from finmath.assess_combined_btc_model import _fit_run, calibrate, validate
from finmath.prepare_option_experiments import RESULT_FIELDS
from finmath.run_option_experiments import run_plan


def fixture_worker(model_name, config, row, version, journals):
    return {**row, **dict.fromkeys(RESULT_FIELDS,''), 'status':'completed', 'model_version':version}


class ParallelResearchTests(unittest.TestCase):
    def test_seed_results_are_identical_in_separate_processes(self):
        cfg=research_model.build_config(30,5,0.25,1)
        jobs=[(cfg,seed) for seed in (501,502)]
        expected=list(map(_fit_run,jobs))
        with ProcessPoolExecutor(max_workers=2) as pool:
            actual=list(pool.map(_fit_run,jobs))
        self.assertEqual(expected,actual)

    def test_parallel_batch_writes_ordered_rows_and_each_checkpoint(self):
        plan=[dict(seed=seed,disagreement=0.25,liquidity=1,replication=i+1,steps=3,burn_in=0)
              for i,seed in enumerate((501,502))]
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            with patch('finmath.run_option_experiments._execute_plan_row',fixture_worker):
                rows=run_plan(research_model,plan,0,'test',folder,workers=2)
            self.assertEqual([r['seed'] for r in rows],[501,502])
            with (folder/'option_run_metrics.csv').open() as f:
                self.assertEqual([int(r['seed']) for r in csv.DictReader(f)],[501,502])
            self.assertFalse((folder/'option_run_metrics.tmp').exists())

    def test_invalid_workers_or_duplicate_seeds_cannot_start(self):
        row=dict(seed=501,disagreement=0.25,liquidity=1,steps=3,burn_in=0)
        with tempfile.TemporaryDirectory() as folder:
            for plan,workers in (([row],0),([row,row],1)):
                with self.assertRaises(ValueError):
                    run_plan(research_model,plan,0,'test',Path(folder),workers=workers)


if __name__=='__main__':unittest.main()
