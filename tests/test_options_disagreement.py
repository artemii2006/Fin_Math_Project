"""Tests for finmath.options.disagreement. Run with:
    python3 -m unittest discover -s tests -p "test_options_disagreement.py" -v
"""
import unittest

from finmath.options.disagreement import (
    DisagreementConfig,
    generate_forecasts,
    diagnose,
)


class TestConfigValidation(unittest.TestCase):
    def test_valid_config(self):
        cfg = DisagreementConfig(base_vol=0.25, D=0.5, seed=7)
        self.assertEqual(cfg.base_vol, 0.25)
        self.assertEqual(cfg.D, 0.5)

    def test_invalid_configs(self):
        with self.assertRaises(ValueError):
            DisagreementConfig(base_vol=0.0, D=0.5)
        with self.assertRaises(ValueError):
            DisagreementConfig(base_vol=-0.1, D=0.5)
        with self.assertRaises(ValueError):
            DisagreementConfig(base_vol=0.25, D=-0.1)
        with self.assertRaises(ValueError):
            DisagreementConfig(base_vol=0.25, D=0.5, min_vol=0.0)
        with self.assertRaises(ValueError):
            DisagreementConfig(base_vol=0.25, D=0.5, seed=-1)


class TestGenerateForecasts(unittest.TestCase):
    def test_zero_disagreement_gives_identical_forecasts(self):
        cfg = DisagreementConfig(base_vol=0.25, D=0.0, seed=7)
        forecasts = generate_forecasts(cfg, n_agents=40)
        self.assertEqual(len(forecasts), 40)
        for f in forecasts:
            self.assertAlmostEqual(f, 0.25, places=10)

    def test_all_forecasts_positive(self):
        for D in (0.0, 0.2, 0.5, 1.0):
            with self.subTest(D=D):
                cfg = DisagreementConfig(base_vol=0.25, D=D, min_vol=0.01, seed=7)
                forecasts = generate_forecasts(cfg, n_agents=1000)
                self.assertTrue(all(f > 0 for f in forecasts))

    def test_mean_stays_close_to_base_vol_across_D(self):
        base = 0.25
        for D in (0.0, 0.2, 0.5, 1.0):
            with self.subTest(D=D):
                cfg = DisagreementConfig(base_vol=base, D=D, min_vol=0.001, seed=7)
                forecasts = generate_forecasts(cfg, n_agents=2000)
                stats = diagnose(forecasts, base)
                self.assertLess(stats["mean_rel_error"], 0.03)

    def test_std_increases_with_D(self):
        base = 0.25
        stds = []
        for D in (0.0, 0.2, 0.5, 1.0):
            cfg = DisagreementConfig(base_vol=base, D=D, min_vol=0.001, seed=42)
            forecasts = generate_forecasts(cfg, n_agents=2000)
            stds.append(diagnose(forecasts, base)["std"])
        for a, b in zip(stds, stds[1:]):
            self.assertLessEqual(a, b)

    def test_reproducibility(self):
        cfg1 = DisagreementConfig(base_vol=0.25, D=0.5, seed=7)
        cfg2 = DisagreementConfig(base_vol=0.25, D=0.5, seed=7)
        self.assertEqual(
            generate_forecasts(cfg1, 50),
            generate_forecasts(cfg2, 50),
        )

    def test_different_seeds_differ(self):
        cfg1 = DisagreementConfig(base_vol=0.25, D=0.5, seed=7)
        cfg2 = DisagreementConfig(base_vol=0.25, D=0.5, seed=8)
        self.assertNotEqual(
            generate_forecasts(cfg1, 50),
            generate_forecasts(cfg2, 50),
        )

    def test_zero_agents_raises(self):
        cfg = DisagreementConfig(base_vol=0.25, D=0.5, seed=7)
        with self.assertRaises(ValueError):
            generate_forecasts(cfg, n_agents=0)


class TestDiagnose(unittest.TestCase):
    def test_diagnose_basic(self):
        forecasts = (0.2, 0.25, 0.3)
        stats = diagnose(forecasts, base_vol=0.25)
        self.assertEqual(stats["n"], 3)
        self.assertAlmostEqual(stats["mean"], 0.25, places=10)
        self.assertGreater(stats["std"], 0.0)
        self.assertEqual(stats["min"], 0.2)
        self.assertEqual(stats["max"], 0.3)
        self.assertAlmostEqual(stats["mean_rel_error"], 0.0, places=10)

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            diagnose([], base_vol=0.25)


if __name__ == "__main__":
    unittest.main()