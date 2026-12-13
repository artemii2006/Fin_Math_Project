"""Independent numerical checks of the primary research estimators."""
import unittest
import numpy as np
from scipy.stats import ttest_ind

from finmath.option_experiment_statistics import apply_holm, depth_contrast, welch_greater
from finmath.prepare_option_experiments import DISAGREEMENT_LEVELS, LIQUIDITY_LEVELS


class ExperimentStatisticsTests(unittest.TestCase):
    def test_welch_matches_scipy_for_unequal_variances(self):
        high=np.array([1.2,1.8,2.1,2.2,3.8,5.1])
        low=np.array([0.8,1.1,1.2,1.3,1.6])
        actual=welch_greater(high,low)
        expected=ttest_ind(high,low,equal_var=False,alternative='greater')
        self.assertAlmostEqual(actual['statistic'],expected.statistic)
        self.assertAlmostEqual(actual['p_raw'],expected.pvalue)
        self.assertLess(actual['ci95_low'],actual['effect'])
        self.assertGreater(actual['ci95_high'],actual['effect'])

    def test_closed_form_contrast_matches_general_hc3_matrix_regression(self):
        rng=np.random.default_rng(77)
        cells=[(d,l) for l in LIQUIDITY_LEVELS for d in DISAGREEMENT_LEVELS]
        groups={cell:rng.normal(50+cell[0]*(3-cell[1]),1+cell[1],size=30) for cell in cells}
        actual,weights=depth_contrast(groups,eligible=True)
        X=np.repeat(np.eye(len(cells)),30,axis=0)
        y=np.concatenate([groups[cell] for cell in cells])
        inverse=np.linalg.inv(X.T@X)
        beta=inverse@X.T@y
        residual=y-X@beta
        leverage=np.einsum('ij,jk,ik->i',X,inverse,X)
        weighted=X*(residual/(1-leverage))[:,None]
        covariance=inverse@weighted.T@weighted@inverse
        contrast=np.array([weights.get(cell,0) for cell in cells])
        effect=float(contrast@beta)
        se=float(np.sqrt(contrast@covariance@contrast))
        self.assertAlmostEqual(actual['effect'],effect,places=11)
        self.assertAlmostEqual(actual['statistic'],effect/se,places=10)

    def test_holm_counts_unavailable_tests_without_inventing_p_values(self):
        rows=[{'p_raw':0.01},{'p_raw':0.04},{'p_raw':None}]
        apply_holm(rows)
        self.assertAlmostEqual(rows[0]['p_holm'],0.03)
        self.assertAlmostEqual(rows[1]['p_holm'],0.08)
        self.assertIsNone(rows[2]['p_holm'])
        self.assertEqual([r['reject_h0'] for r in rows],[True,False,None])


if __name__=='__main__':unittest.main()
