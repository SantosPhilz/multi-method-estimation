import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from multi_method_estimation import load_estimates, load_weights


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class InputTests(unittest.TestCase):
    def test_synthetic_inputs_load(self):
        rows = load_estimates(PROJECT_ROOT / "data" / "synthetic_estimates.csv")
        weights = load_weights(PROJECT_ROOT / "data" / "method_weights.json")
        self.assertEqual(len(rows), 15)
        self.assertEqual(set(weights), {"survey", "bottom_up", "proxy"})

    def test_csv_error_identifies_row(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.csv"
            path.write_text(
                "country,segment,method,estimate,relative_sd\nA,Consumer,survey,not-a-number,0.1\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "row 2"):
                load_estimates(path)

    def test_csv_rejects_duplicate_headers_and_ragged_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.csv"
            path.write_text(
                "country,segment,method,estimate,estimate,relative_sd\nA,Consumer,survey,100,999,0.1\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "duplicate column"):
                load_estimates(path)
            path.write_text(
                "country,segment,method,estimate,relative_sd\nA,Consumer,survey,100,0.1,extra\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "more values than columns"):
                load_estimates(path)
            path.write_text(
                "country,segment,method,estimate,relative_sd\nA,Consumer,survey,100\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "fewer values than columns"):
                load_estimates(path)

    def test_weights_require_json_object(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "weights.json"
            path.write_text('[1, 2]', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must be an object"):
                load_weights(path)

    def test_weights_reject_duplicate_methods(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "weights.json"
            path.write_text('{"survey": 0.5, "survey": 0.1}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate method"):
                load_weights(path)


class CliTests(unittest.TestCase):
    def test_cli_writes_json_report(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "report.json"
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "multi_method_estimation",
                    "data/synthetic_estimates.csv",
                    "--weights",
                    "data/method_weights.json",
                    "--samples",
                    "50",
                    "--seed",
                    "7",
                    "--output",
                    str(output),
                ],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(process.returncode, 0, process.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["row_count"], 15)
            self.assertEqual(report["segment_count"], 6)
            self.assertEqual(report["uncertainty"]["samples"], 50)
            self.assertEqual(report["grand_total"], sum(report["country_totals"].values()))
            self.assertTrue(any(segment["missing_methods"] for segment in report["segments"]))


if __name__ == "__main__":
    unittest.main()
