"""Runnable team examples: partial fills and independent replication rows.

Generated with OpenAI Codex, 2026-12-12.
"""

import unittest

from examples.participant2_hedge import demo_hedge
from examples.participant3_batch import batch_rows
from finmath.diagnostics import comparison_configs


class HandoffExampleTests(unittest.TestCase):
    def test_partial_hedge_uses_shared_depth_and_preserves_accounts(self):
        result = demo_hedge()
        self.assertAlmostEqual(result["requested_btc"], 0.5)
        self.assertAlmostEqual(result["filled_btc"], 0.25)
        self.assertAlmostEqual(result["actual_btc"], 0.35)
        self.assertAlmostEqual(result["residual_delta_btc"], -0.25)
        self.assertAlmostEqual(result["total_cash_including_fees"], 3000.0)
        self.assertAlmostEqual(result["total_btc"], 6.1)

    def test_batch_is_reproducible_one_row_per_seed_and_discards_burn_in(self):
        config = comparison_configs(steps=20, burn_in=5)["mixed"]
        rows = batch_rows(config, [7, 8])
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["seed"] for r in rows], [7, 8])
        self.assertTrue(all(r["n_analysis_steps"] == 15 for r in rows))
        self.assertEqual(rows, batch_rows(config, [7, 8]))


if __name__ == "__main__":
    unittest.main()
