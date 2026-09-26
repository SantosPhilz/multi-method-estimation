import math
import unittest

from multi_method_estimation import (
    EstimateInput,
    aggregate_countries,
    build_report,
    combine,
    sensitivity,
    simulate_uncertainty,
)


class CombineTests(unittest.TestCase):
    def test_missing_method_weights_are_renormalized(self):
        rows = [
            EstimateInput("A", "Consumer", "survey", 100),
            EstimateInput("A", "Consumer", "proxy", 200),
        ]
        result = combine(rows, {"survey": 5, "bottom_up": 3, "proxy": 2})[0]
        self.assertAlmostEqual(result.normalized_weights["survey"], 5 / 7)
        self.assertAlmostEqual(result.normalized_weights["proxy"], 2 / 7)
        self.assertAlmostEqual(result.estimate, 900 / 7)
        self.assertEqual(result.missing_methods, ("bottom_up",))
        self.assertAlmostEqual(sum(result.contributions.values()), result.estimate)

    def test_country_aggregation_sums_segments(self):
        rows = [
            EstimateInput("B", "Consumer", "survey", 20),
            EstimateInput("A", "Business", "survey", 15),
            EstimateInput("A", "Consumer", "survey", 10),
        ]
        totals = aggregate_countries(combine(rows, {"survey": 1}))
        self.assertEqual(totals, {"A": 25, "B": 20})

    def test_duplicate_and_unknown_methods_fail(self):
        row = EstimateInput("A", "Consumer", "survey", 100)
        with self.assertRaisesRegex(ValueError, "duplicate estimate"):
            combine([row, row], {"survey": 1})
        with self.assertRaisesRegex(ValueError, "no weight configured"):
            combine([row], {"proxy": 1})

    def test_nonfinite_and_negative_inputs_fail(self):
        for value in (-1, math.inf, math.nan):
            with self.subTest(value=value), self.assertRaises(ValueError):
                EstimateInput("A", "Consumer", "survey", value)
        with self.assertRaisesRegex(ValueError, "relative_sd must be zero"):
            EstimateInput("A", "Consumer", "survey", 0, 0.1)
        with self.assertRaisesRegex(ValueError, "positive number"):
            combine([EstimateInput("A", "Consumer", "survey", 1)], {"survey": 0})

    def test_large_finite_weights_do_not_overflow(self):
        rows = [
            EstimateInput("A", "Consumer", "survey", 100),
            EstimateInput("A", "Consumer", "proxy", 200),
        ]
        weights = {"survey": 1e308, "proxy": 1e308}
        result = combine(rows, weights)[0]
        self.assertAlmostEqual(result.estimate, 150)
        self.assertAlmostEqual(result.normalized_weights["survey"], 0.5)
        report = build_report(rows, weights, samples=5)
        self.assertAlmostEqual(report["grand_total"], 150)
        self.assertAlmostEqual(report["uncertainty"]["grand_total"]["mean"], 150)
        self.assertAlmostEqual(report["sensitivity"]["methods"]["survey"]["weight_shock_total"], 310 / 2.1)


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            EstimateInput("A", "Consumer", "first", 100, 0.2),
            EstimateInput("A", "Consumer", "second", 200, 0.1),
        ]
        self.weights = {"first": 1, "second": 1}

    def test_estimate_and_weight_shocks(self):
        output = sensitivity(self.rows, self.weights, 0.1)
        self.assertAlmostEqual(output["first"]["estimate_shock_total"], 155)
        self.assertAlmostEqual(output["first"]["estimate_shock_delta"], 5)
        self.assertAlmostEqual(output["first"]["weight_shock_total"], 310 / 2.1)
        self.assertLess(output["first"]["weight_shock_delta"], 0)

    def test_simulation_is_seeded_and_summarizes_interval(self):
        first = simulate_uncertainty(self.rows, self.weights, samples=100, seed=7)
        second = simulate_uncertainty(self.rows, self.weights, samples=100, seed=7)
        self.assertEqual(first, second)
        total = first["grand_total"]
        self.assertLess(total["p05"], total["p50"])
        self.assertLess(total["p50"], total["p95"])
        self.assertGreater(total["sd"], 0)
        self.assertEqual(first["countries"]["A"], total)

    def test_report_can_omit_uncertainty(self):
        report = build_report(self.rows, self.weights, samples=0)
        self.assertEqual(report["grand_total"], 150)
        self.assertNotIn("uncertainty", report)
        self.assertEqual(report["segment_count"], 1)


if __name__ == "__main__":
    unittest.main()
