import unittest

import pandas as pd

try:
    from backend.diagnostics import grouped_forecast_metrics
except ModuleNotFoundError:
    from diagnostics import grouped_forecast_metrics


class GroupedForecastMetricsTests(unittest.TestCase):
    def setUp(self):
        self.actual = pd.Series(
            [100.0, 200.0, 100.0, 100.0],
            index=pd.to_datetime([
                "2026-12-01 00:00",
                "2026-12-01 01:00",
                "2026-12-02 00:00",
                "2026-12-04 03:00",
            ]),
        )
        self.predicted = [110.0, 180.0, 120.0, 95.0]

    def test_groups_by_hour_and_reports_sample_counts(self):
        result = grouped_forecast_metrics(self.actual, self.predicted, "hour")
        self.assertEqual(result["group_by"], "hour")
        self.assertEqual([row["label"] for row in result["metrics"]], ["00:00", "01:00", "03:00"])
        self.assertEqual([row["samples"] for row in result["metrics"]], [2, 1, 1])
        self.assertAlmostEqual(result["metrics"][0]["mae"], 15.0)

    def test_groups_by_weekday(self):
        result = grouped_forecast_metrics(self.actual, self.predicted, "weekday")
        self.assertEqual([row["label"] for row in result["metrics"]], ["Tuesday", "Wednesday", "Friday"])
        self.assertEqual(result["metrics"][0]["samples"], 2)

    def test_zero_actual_values_do_not_break_mape(self):
        actual = pd.Series([0.0], index=pd.to_datetime(["2026-12-01 00:00"]))
        result = grouped_forecast_metrics(actual, [5.0], "hour")
        self.assertIsNone(result["metrics"][0]["mape"])
        self.assertEqual(result["metrics"][0]["mae"], 5.0)

    def test_rejects_unknown_grouping(self):
        with self.assertRaises(ValueError):
            grouped_forecast_metrics(self.actual, self.predicted, "month")

    def test_rejects_mismatched_prediction_count(self):
        with self.assertRaises(ValueError):
            grouped_forecast_metrics(self.actual, [1.0], "hour")


if __name__ == "__main__":
    unittest.main()
