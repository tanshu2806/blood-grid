"""Automated tests for the Stage 6 Blood Rush local web application server."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from app.server import RESULTS_DIR, create_server

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGE5_JSON = RESULTS_DIR / "stage5_20270101T084506Z.json"


def http_json(url: str, *, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class TestBloodRushAppServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stage5_hash_before = hashlib.sha256(STAGE5_JSON.read_bytes()).hexdigest()
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_static_frontend_assets_served(self):
        for route in ("/", "/style.css", "/app.js", "/replay_engine.js", "/visual_race.js"):
            with urllib.request.urlopen(f"{self.base}{route}", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 100)

    def test_overview_and_path_scrubbing(self):
        code, data = http_json(f"{self.base}/api/overview")
        self.assertEqual(code, 200)
        self.assertEqual(len(data["languages"]), 4)
        self.assertEqual(data["validation"]["status"], "PASS")
        # Ensure local python executable path is scrubbed
        self.assertEqual(data["historical"]["environment"]["python_executable"], "CPython (local)")

    def test_discoveries_endpoint(self):
        code, data = http_json(f"{self.base}/api/discoveries")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(data["items"]), 12)
        self.assertTrue(all("title" in i and "code" in i and "evidence" in i for i in data["items"]))

    def test_results_json_and_csv_loading_and_traversal_blocked(self):
        code, listing = http_json(f"{self.base}/api/results")
        self.assertEqual(code, 200)
        names = [f["name"] for f in listing["files"]]
        self.assertIn("stage5_20270101T084506Z.json", names)
        self.assertIn("stage5_20270101T084506Z.csv", names)

        code_j, jdata = http_json(f"{self.base}/api/results/stage5_20270101T084506Z.json")
        self.assertEqual(code_j, 200)
        self.assertEqual(jdata["schema"], "blood-rush-stage5-v1")

        code_c, cdata = http_json(f"{self.base}/api/results/stage5_20270101T084506Z.csv")
        self.assertEqual(code_c, 200)
        self.assertEqual(len(cdata["rows"]), 340)

        # Path traversal & arbitrary filenames must be blocked
        code_bad, _ = http_json(f"{self.base}/api/results/..%2F..%2FREADME.md")
        self.assertEqual(code_bad, 400)

    def test_maze_generate_and_validation(self):
        code, maze = http_json(f"{self.base}/api/maze/generate?width=10&height=10&seed=7&density_bps=2000")
        self.assertEqual(code, 200)
        self.assertEqual(maze["width"], 10)
        self.assertEqual(len(maze["grid"]), 10)

        code_bad, _ = http_json(f"{self.base}/api/maze/generate?width=999&height=10")
        self.assertEqual(code_bad, 400)

    def test_maze_solve_real_blood_and_reject_invalid_engine(self):
        _, maze = http_json(f"{self.base}/api/maze/load?name=seed42")
        code, sol = http_json(
            f"{self.base}/api/maze/solve",
            method="POST",
            body={"engine": "blood", "maze": maze, "include_reference_trace": True},
        )
        self.assertEqual(code, 200)
        self.assertTrue(sol["found"])
        self.assertEqual(sol["path_length"], 98)
        self.assertTrue(sol["validated"])
        self.assertIn("reference_explored", sol)

        code_bad_eng, _ = http_json(
            f"{self.base}/api/maze/solve",
            method="POST",
            body={"engine": "bash", "maze": maze},
        )
        self.assertEqual(code_bad_eng, 400)

        code_bad_maze, _ = http_json(
            f"{self.base}/api/maze/solve",
            method="POST",
            body={"engine": "blood", "maze": {"width": 0, "height": 1, "grid": [""], "start": [0, 0], "goal": [0, 0]}},
        )
        self.assertEqual(code_bad_maze, 400)

    def test_live_run_rejects_bad_params_and_preserves_stage5(self):
        code_bad, _ = http_json(
            f"{self.base}/api/run/start",
            method="POST",
            body={"mode": "invalid", "workload": "batch_50x50_100"},
        )
        self.assertEqual(code_bad, 409)

        # Verify historical stage5 file hash unchanged
        after = hashlib.sha256(STAGE5_JSON.read_bytes()).hexdigest()
        self.assertEqual(after, self.stage5_hash_before)

    def test_idle_stop_and_race_cancellation_releases_lock(self):
        # Idle stop should report stopping=False
        code_idle, idle_resp = http_json(f"{self.base}/api/run/stop", method="POST")
        self.assertEqual(code_idle, 200)
        self.assertFalse(idle_resp["stopping"])

        # Start a longer race (50 reps) and immediately request stop
        code, started = http_json(
            f"{self.base}/api/run/start",
            method="POST",
            body={"mode": "race", "workload": "batch_50x50_100", "warmup": 2, "reps": 50},
        )
        self.assertEqual(code, 202)
        self.assertEqual(started["status"], "running")

        time.sleep(0.05)
        code_stop, stop_resp = http_json(f"{self.base}/api/run/stop", method="POST")
        self.assertEqual(code_stop, 200)
        self.assertTrue(stop_resp["stopping"])

        deadline = time.time() + 10
        snap = started
        while time.time() < deadline:
            _, snap = http_json(f"{self.base}/api/run/status")
            if snap["status"] != "running":
                break
            time.sleep(0.05)

        self.assertIn(snap["status"], ("stopped", "completed"))
        if snap.get("saved_file"):
            lp = RESULTS_DIR / snap["saved_file"]
            if lp.exists():
                lp.unlink()

        # Lock MUST be released so a subsequent run can start cleanly
        code_next, next_snap = http_json(
            f"{self.base}/api/run/start",
            method="POST",
            body={"mode": "blink", "workload": "batch_50x50_100", "warmup": 0, "budget_ms": 50},
        )
        self.assertEqual(code_next, 202)
        self.assertEqual(next_snap["status"], "running")
        deadline = time.time() + 15
        while time.time() < deadline:
            _, snap2 = http_json(f"{self.base}/api/run/status")
            if snap2["status"] != "running":
                break
            time.sleep(0.1)
        self.assertEqual(snap2["status"], "completed")
        if snap2.get("saved_file"):
            lp = RESULTS_DIR / snap2["saved_file"]
            if lp.exists():
                lp.unlink()

    def test_live_blink_run_completes_and_preserves_stage5(self):
        code, started = http_json(
            f"{self.base}/api/run/start",
            method="POST",
            body={"mode": "blink", "workload": "batch_50x50_100", "warmup": 1, "budget_ms": 50},
        )
        self.assertEqual(code, 202)
        self.assertEqual(started["status"], "running")

        # Concurrent start must be refused with 409
        code_conc, _ = http_json(
            f"{self.base}/api/run/start",
            method="POST",
            body={"mode": "blink", "workload": "batch_50x50_100", "warmup": 1, "budget_ms": 50},
        )
        self.assertEqual(code_conc, 409)

        deadline = time.time() + 20
        snap = started
        while time.time() < deadline:
            _, snap = http_json(f"{self.base}/api/run/status")
            if snap["status"] != "running":
                break
            time.sleep(0.1)

        self.assertEqual(snap["status"], "completed")
        self.assertIsNotNone(snap["saved_file"])
        self.assertTrue(snap["saved_file"].startswith("live_"))
        for eng in ("blood", "cpp", "rust", "python"):
            self.assertEqual(snap["engines"][eng]["state"], "completed")
            self.assertEqual(snap["engines"][eng]["result"]["correctness_status"], "PASS")

        # Clean up temporary live test file created during unit test
        live_path = RESULTS_DIR / snap["saved_file"]
        if live_path.exists():
            live_path.unlink()

        after = hashlib.sha256(STAGE5_JSON.read_bytes()).hexdigest()
        self.assertEqual(after, self.stage5_hash_before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
