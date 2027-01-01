"""Comprehensive automated tests for BLOOD RUSH.

Covers:
  - Grid validation & reference BFS (simple, multi-path, unreachable, start==goal, blocked, invalid).
  - Cross-language ENGINE_PROTOCOL_V1 parity across Python, C++, Rust, and Blood.
  - Benchmark batch mode parity (matching found_count and path_length_sum across all 4 engines).
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from core.validation.validator import reference_bfs, validate_maze, validate_solution
from engines.python.bfs_solver import solve_protocol_json

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKLOAD_SEED42 = PROJECT_ROOT / "benchmarks" / "workloads" / "maze_50_seed42.json"
BATCH_RUSH = PROJECT_ROOT / "benchmarks" / "workloads" / "batch_50x50_100.rush"
BATCH_MANIFEST = PROJECT_ROOT / "benchmarks" / "workloads" / "batch_50x50_100.manifest.json"

ENGINES: dict[str, list[str]] = {
    "python": [sys.executable, str(PROJECT_ROOT / "engines" / "python" / "bfs_solver.py")],
    "cpp": [str(PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe")],
    "rust": [str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe")],
    "blood": [str(PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe")],
}


def run_engine_protocol(cmd: list[str], maze: dict) -> dict:
    payload = json.dumps(maze, separators=(",", ":"))
    proc = subprocess.run(
        cmd,
        input=payload,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Engine {cmd} exited {proc.returncode}: stderr={proc.stderr!r}, stdout={proc.stdout!r}"
        )
    return json.loads(proc.stdout)


class TestReferenceBfsAndValidator(unittest.TestCase):
    def test_simple_reachable_grid(self):
        maze = {
            "width": 3,
            "height": 2,
            "seed": 1,
            "grid": ["...", "#.."],
            "start": [0, 0],
            "goal": [2, 1],
        }
        found, path, explored = reference_bfs(maze)
        self.assertTrue(found)
        self.assertEqual(len(path) - 1, 3)
        self.assertEqual(path[0], [0, 0])
        self.assertEqual(path[-1], [2, 1])
        self.assertGreaterEqual(len(explored), 4)
        validate_solution(maze, {"found": found, "path": path, "path_length": len(path) - 1})

    def test_multiple_shortest_paths_open_grid(self):
        maze = {
            "width": 4,
            "height": 4,
            "seed": 2,
            "grid": ["....", "....", "....", "...."],
            "start": [0, 0],
            "goal": [3, 3],
        }
        found, path, _ = reference_bfs(maze)
        self.assertTrue(found)
        self.assertEqual(len(path) - 1, 6)
        # Canonical order: Right first, then Down
        self.assertEqual(path[0], [0, 0])
        self.assertEqual(path[1], [1, 0])
        validate_solution(maze, {"found": found, "path": path, "path_length": 6})

    def test_unreachable_grid(self):
        maze = {
            "width": 3,
            "height": 3,
            "seed": 3,
            "grid": [".#.", "###", ".#."],
            "start": [0, 0],
            "goal": [2, 2],
        }
        found, path, _ = reference_bfs(maze)
        self.assertFalse(found)
        self.assertEqual(path, [])
        validate_solution(maze, {"found": False, "path": [], "path_length": 0})

    def test_start_equals_goal(self):
        maze = {
            "width": 2,
            "height": 2,
            "seed": 4,
            "grid": ["..", ".."],
            "start": [1, 1],
            "goal": [1, 1],
        }
        found, path, _ = reference_bfs(maze)
        self.assertTrue(found)
        self.assertEqual(path, [[1, 1]])
        validate_solution(maze, {"found": True, "path": [[1, 1]], "path_length": 0})

    def test_blocked_start_or_goal(self):
        maze_blocked_start = {
            "width": 2,
            "height": 2,
            "seed": 5,
            "grid": ["#.", ".."],
            "start": [0, 0],
            "goal": [1, 1],
        }
        found, path, _ = reference_bfs(maze_blocked_start)
        self.assertFalse(found)
        self.assertEqual(path, [])

        maze_blocked_goal = {
            "width": 2,
            "height": 2,
            "seed": 6,
            "grid": ["..", ".#"],
            "start": [0, 0],
            "goal": [1, 1],
        }
        found, path, _ = reference_bfs(maze_blocked_goal)
        self.assertFalse(found)
        self.assertEqual(path, [])

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            validate_maze({"width": 0, "height": 1, "grid": [""], "start": [0, 0], "goal": [0, 0]})
        with self.assertRaises(ValueError):
            validate_maze({"width": 2, "height": 1, "grid": [".X"], "start": [0, 0], "goal": [1, 0]})
        with self.assertRaises(ValueError):
            validate_maze({"width": 2, "height": 1, "grid": [".."], "start": [5, 0], "goal": [1, 0]})

    def test_validator_rejects_bad_solutions(self):
        maze = {
            "width": 3,
            "height": 2,
            "seed": 1,
            "grid": ["...", ".#."],
            "start": [0, 0],
            "goal": [2, 1],
        }
        # Diagonal jump
        with self.assertRaises(ValueError):
            validate_solution(maze, {"found": True, "path": [[0, 0], [1, 1], [2, 1]], "path_length": 2})
        # Wrong path_length
        with self.assertRaises(ValueError):
            validate_solution(
                maze,
                {"found": True, "path": [[0, 0], [1, 0], [2, 0], [2, 1]], "path_length": 99},
            )
        # Missing field
        with self.assertRaises(ValueError):
            validate_solution(maze, {"found": False, "path": []})


class TestCrossLanguageProtocolParity(unittest.TestCase):
    def _check_all_engines(self, maze: dict) -> dict[str, dict]:
        results = {}
        ref_sol = solve_protocol_json(json.dumps(maze))
        validate_solution(maze, ref_sol)
        for name, cmd in ENGINES.items():
            if name != "python" and not Path(cmd[0]).exists():
                self.skipTest(f"{name} binary not built: {cmd[0]}")
            sol = run_engine_protocol(cmd, maze)
            validate_solution(maze, sol, check_optimal=True)
            # Because every language uses the exact same canonical neighbor order,
            # even the exact path sequence MUST match identically!
            self.assertEqual(sol["found"], ref_sol["found"], f"{name}: found mismatch")
            self.assertEqual(sol["path_length"], ref_sol["path_length"], f"{name}: length mismatch")
            self.assertEqual(sol["path"], ref_sol["path"], f"{name}: path mismatch")
            results[name] = sol
        return results

    def test_seed42_50x50_maze(self):
        maze = json.loads(WORKLOAD_SEED42.read_text(encoding="utf-8-sig"))
        self._check_all_engines(maze)

    def test_edge_case_unreachable(self):
        self._check_all_engines(
            {
                "width": 4,
                "height": 4,
                "seed": 99,
                "grid": ["..#.", ".##.", "###.", "...."],
                "start": [0, 0],
                "goal": [3, 3],
            }
        )

    def test_edge_case_start_equals_goal(self):
        self._check_all_engines(
            {
                "width": 3,
                "height": 3,
                "seed": 100,
                "grid": ["...", "...", "..."],
                "start": [1, 1],
                "goal": [1, 1],
            }
        )

    def test_edge_case_blocked_start(self):
        self._check_all_engines(
            {
                "width": 2,
                "height": 2,
                "seed": 101,
                "grid": ["#.", ".."],
                "start": [0, 0],
                "goal": [1, 1],
            }
        )

    def test_edge_case_winding_corridor(self):
        self._check_all_engines(
            {
                "width": 5,
                "height": 5,
                "seed": 102,
                "grid": [
                    ".....",
                    "####.",
                    ".....",
                    ".####",
                    ".....",
                ],
                "start": [0, 0],
                "goal": [4, 4],
            }
        )


class TestBenchmarkBatchConsistency(unittest.TestCase):
    def test_race_mode_matches_manifest_checksums(self):
        manifest = json.loads(BATCH_MANIFEST.read_text(encoding="utf-8"))
        for name, cmd in ENGINES.items():
            if name != "python" and not Path(cmd[0]).exists():
                self.skipTest(f"{name} binary not built: {cmd[0]}")
            proc = subprocess.run(
                cmd + ["--batch", str(BATCH_RUSH), "--mode", "race", "--warmup", "1", "--reps", "3"],
                text=True,
                capture_output=True,
                timeout=30,
                check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["mode"], "race")
            self.assertEqual(data["mazes_per_rep"], manifest["count"])
            self.assertEqual(data["reps"], 3)
            self.assertEqual(len(data["rep_ns"]), 3)
            self.assertEqual(data["completed_mazes"], manifest["count"] * 3)
            self.assertEqual(data["found_count_per_rep"], manifest["expected_found_count"])
            self.assertEqual(data["path_length_sum_per_rep"], manifest["expected_path_length_sum"])
            self.assertGreater(data["total_ns"], 0)
            self.assertGreater(data["throughput_mazes_per_sec"], 0)

    def test_blink_mode_respects_budget_and_counts(self):
        for name, cmd in ENGINES.items():
            if name != "python" and not Path(cmd[0]).exists():
                self.skipTest(f"{name} binary not built: {cmd[0]}")
            proc = subprocess.run(
                cmd + ["--batch", str(BATCH_RUSH), "--mode", "blink", "--warmup", "1", "--budget-ms", "50"],
                text=True,
                capture_output=True,
                timeout=30,
                check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["mode"], "blink")
            self.assertEqual(data["budget_ms"], 50)
            self.assertGreaterEqual(data["elapsed_ns"], 50_000_000)
            self.assertGreater(data["completed_mazes"], 0)
            self.assertGreater(data["throughput_mazes_per_sec"], 0)
            self.assertGreaterEqual(data["completed_mazes"], data["found_total"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
