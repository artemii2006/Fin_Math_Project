"""Data timestamps, calendar integrity and stylized-fact estimators.

Generated with OpenAI Codex, 2026-12-12.
"""

from datetime import date, datetime, timezone
from io import BytesIO
from math import log, sqrt
import unittest
from zipfile import ZipFile

from finmath.btc_comparison import lag_correlation, log_returns, percentile, stylized_facts
from finmath.btc_data import parse_archive, validate_daily_rows


def archive_for(day, unit, close="101"):
    timestamp = int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp()) * unit
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("test.csv", f"{timestamp},100,102,99,{close},10,{timestamp + 86400 * unit - 1},1000,20,5,500,0\n")
    return stream.getvalue()


class BtcComparisonTests(unittest.TestCase):
    def test_millisecond_and_microsecond_daily_dates(self):
        for day, unit in ((date(2024, 12, 31), 1000), (date(2025, 1, 1), 1_000_000)):
            row = parse_archive(archive_for(day, unit))[0]
            self.assertEqual(row["date_utc"], day.isoformat())
            self.assertEqual(row["close"], 101.0)

    def test_rejects_bad_prices_and_ohlc(self):
        for close in ("nan", "-1", "103"):
            with self.assertRaises(ValueError):
                parse_archive(archive_for(date(2024, 1, 1), 1000, close))

    def test_calendar_rejects_missing_or_duplicate_days(self):
        start, end = date(2024, 1, 1), date(2024, 1, 3)
        for days in (("2024-01-01", "2024-01-03"),
                     ("2024-01-01", "2024-01-02", "2024-01-02")):
            with self.assertRaises(ValueError):
                validate_daily_rows([dict(date_utc=d) for d in days], start, end)
        validate_daily_rows([dict(date_utc=f"2024-01-0{i}") for i in (1, 2, 3)], start, end)

    def test_log_returns_are_scale_invariant(self):
        a = log_returns((100.0, 110.0, 99.0))
        b = log_returns((10000.0, 11000.0, 9900.0))
        self.assertAlmostEqual(a[0], log(1.1))
        for left, right in zip(a, b):
            self.assertAlmostEqual(left, right)
        with self.assertRaises(ValueError):
            log_returns((100, 0))

    def test_moment_definitions_and_annualization(self):
        facts = stylized_facts((-1.0, 0.0, 1.0))
        self.assertEqual(facts["mean_daily_return"], 0)
        self.assertAlmostEqual(facts["annualized_volatility"], sqrt(365))
        self.assertAlmostEqual(facts["skewness"], 0)
        self.assertAlmostEqual(facts["pearson_kurtosis"], 1.5)
        self.assertAlmostEqual(facts["zero_return_fraction"], 1 / 3)

    def test_lagged_pearson_correlation(self):
        self.assertAlmostEqual(lag_correlation((1, 2, 3, 4), 1), 1)
        self.assertAlmostEqual(lag_correlation((1, -1, 1, -1, 1, -1), 1), -1)
        self.assertIsNone(lag_correlation((1, 1, 1, 1), 1))
        self.assertIsNone(lag_correlation((1, 2), 1))

    def test_constant_returns_have_no_shape_or_correlation(self):
        facts = stylized_facts((0.0,) * 30)
        self.assertEqual(facts["annualized_volatility"], 0)
        self.assertIsNone(facts["pearson_kurtosis"])
        self.assertIsNone(facts["acf_abs_return_lag5"])

    def test_run_percentiles_are_interpolated_and_ignore_missing(self):
        self.assertAlmostEqual(percentile((0, 10, None), 0.05), 0.5)
        self.assertAlmostEqual(percentile((0, 10), 0.95), 9.5)
        self.assertIsNone(percentile((None,), 0.5))


if __name__ == "__main__":
    unittest.main()
