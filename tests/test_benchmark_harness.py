"""Automated tests for the Stage 5 benchmark harness."""

from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path

from scripts.stage5_benchmark import (
    BATCH_MANIFEST,
    RESULTS_DIR,
    EngineSpec,
    check_engine_available,
    default_engines,
    run_solver_race_once,
    summarize_numbers,
    verify_workload_manifest,
)


class TestStage5BenchmarkHarness(unittest.TestCase):
    def test_all_engines_discoverable(self):
        engines = default_engines()
        keys = {e.key for e in engines}
        self.assertTrue({"blood", "cpp", "rust", "rust_checked", "python"}.issubset(keys))
        for spec in engines:
            ok, reason = check_engine_available(spec)
            self.assertTrue(ok, f"{spec.key} unavailable: {reason}")

    def test_workload_hashes_match_manifest(self):
        manifest = verify_workload_manifest()
        self.assertEqual(
            manifest["files"]["batch_50x50_100.json"],
            "10456b50bbbedb13ebb4263b98d922b744138a410944f485011ef1df569f4f5f",
        )
        self.assertEqual(manifest["expected_found_count"], 70)
        self.assertEqual(manifest["expected_path_length_sum"], 6960)

    def test_summarize_numbers_valid(self):
        st = summarize_numbers([3.0, 1.0, 2.0, 4.0])
        self.assertEqual(st["count"], 4)
        self.assertEqual(st["median"], 2.5)
        self.assertLessEqual(st["min"], st["median"])
        self.assertLessEqual(st["median"], st["max"])
        self.assertGreaterEqual(st["stdev"], 0.0)

    def test_failed_engine_is_reported_not_hidden(self):
        fake = EngineSpec(
            key="fake_fail",
            language="Fake",
            cmd=[sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(2)"],
            version_cmd=[sys.executable, "--version"],
            build_config="fake",
            target_arch="fake",
            overflow_mode="fake",
        )
        batch = BATCH_MANIFEST.parent / "batch_50x50_100.rush"
        with self.assertRaises(RuntimeError) as ctx:
            run_solver_race_once(fake, batch, 0, 1, 70, 6960)
        self.assertIn("exit 2", str(ctx.exception))

    def test_bad_checksum_is_rejected_before_reporting(self):
        bad = EngineSpec(
            key="fake_bad_sum",
            language="Fake",
            cmd=[
                sys.executable,
                "-c",
                "import json; print(json.dumps({'found_count_per_rep': 1, 'path_length_sum_per_rep': 1, 'rep_ns': [100]}))",
            ],
            version_cmd=[sys.executable, "--version"],
            build_config="fake",
            target_arch="fake",
            overflow_mode="fake",
        )
        batch = BATCH_MANIFEST.parent / "batch_50x50_100.rush"
        with self.assertRaises(RuntimeError) as ctx:
            run_solver_race_once(bad, batch, 0, 1, 70, 6960)
        self.assertIn("correctness check failed", str(ctx.exception))

    def test_latest_stage5_json_and_csv_consistent(self):
        json_files = sorted(RESULTS_DIR.glob("stage5_*.json"))
        csv_files = sorted(RESULTS_DIR.glob("stage5_*.csv"))
        if not json_files or not csv_files:
            self.skipTest("No stage5 result files generated yet.")
        latest_json = json.loads(json_files[-1].read_text(encoding="utf-8"))
        with csv_files[-1].open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))

        # Check solver_only race repetition count matches JSON <-> CSV
        expected_race_rows = sum(
            len(v["raw_rep_ns"]) for v in latest_json["solver_only"]["race"].values()
        )
        actual_race_rows = [
            r for r in rows if r["mode"] == "race" and r["timing_category"] == "solver_only"
        ]
        self.assertEqual(len(actual_race_rows), expected_race_rows)
        self.assertTrue(all(r["correctness_status"] == "PASS" for r in rows))
        self.assertTrue(all(int(r["elapsed_ns"]) > 0 for r in rows))
        self.assertTrue(all(int(r["completed_mazes"]) > 0 for r in rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
