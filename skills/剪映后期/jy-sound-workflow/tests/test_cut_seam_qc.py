"""Pure input binding checks for the read-only seam QC helper."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cut_seam_qc", BASE / "scripts/cut_seam_qc.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class CutSeamQcTests(unittest.TestCase):
    def test_reads_microsecond_report_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps({"seams_us": [1_000_000, 1_000_000, 2_500_000]}), encoding="utf-8")
            self.assertEqual(MODULE.seam_seconds(path), [1.0, 2.5])

    def test_rejects_negative_or_non_numeric_seams(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps({"seams_us": [-1]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                MODULE.seam_seconds(path)


if __name__ == "__main__":
    unittest.main()
