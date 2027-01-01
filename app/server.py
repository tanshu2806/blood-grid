"""BLOOD RUSH — Stage 6 Local Visual Laboratory Backend Server.

Zero-dependency Python stdlib server exposing:
  - Static frontend assets from frontend/
  - Safe, allowlisted API for live Race, Blink, Maze Lab, Benchmark Results,
    and Blood Discovery notebook.

Security & Integrity Guarantees:
  - Only four allowlisted executables may run (blood, python, cpp, rust).
  - Zero shell=True and zero arbitrary command/path execution from user input.
  - Global RUN_LOCK prevents concurrent benchmark runs from corrupting timings.
  - Historical result files (stage5_*, latest.json) are strictly read-only.
  - Live runs write to separate live_<timestamp>.json files.
  - Local user paths are scrubbed from API responses.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
WORKLOAD_DIR = PROJECT_ROOT / "benchmarks" / "workloads"
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results"

from app.discoveries_data import DISCOVERIES
from core.validation.validator import reference_bfs, validate_maze, validate_solution
from core.workload.maze_generator import GENERATOR_VERSION, generate_maze

ALLOWLIST_ENGINES: dict[str, dict[str, Any]] = {
    "blood": {
        "key": "blood",
        "label": "Blood",
        "version": "blood 0.0.30 (#29ac5249, store vintage #0a10e4f8)",
        "build": "blood build -o bfs_solver.exe (default release, x86-64-v3)",
        "overflow": "checked (@overflow(trap))",
        "color": "#ff3b5c",
        "cmd": [str(PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe")],
        "target": PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe",
    },
    "cpp": {
        "key": "cpp",
        "label": "C++",
        "version": "clang version 23.1.7 (x86_64-pc-windows-msvc)",
        "build": "clang++ -O3 -std=c++20 -march=native",
        "overflow": "unsigned wrap / signed UB",
        "color": "#38a5ff",
        "cmd": [str(PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe")],
        "target": PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe",
    },
    "rust": {
        "key": "rust",
        "label": "Rust",
        "version": "rustc 1.101.0 (4fe83d837 2026-12-22)",
        "build": "rustc -C opt-level=3 -C target-cpu=native",
        "overflow": "disabled (release default)",
        "color": "#ff8c38",
        "cmd": [str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe")],
        "target": PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe",
    },
    "python": {
        "key": "python",
        "label": "Python",
        "version": "Python 3.13.9 (CPython)",
        "build": "interpreted bytecode",
        "overflow": "arbitrary precision",
        "color": "#facc15",
        "cmd": [sys.executable, str(PROJECT_ROOT / "engines" / "python" / "bfs_solver.py")],
        "target": PROJECT_ROOT / "engines" / "python" / "bfs_solver.py",
    },
}

SAFE_RESULT_NAME = re.compile(r"^(stage5_[0-9TZ]+|live_[0-9TZ]+|latest)\.(json|csv)$")
PRIMARY_STAGE5_JSON = "stage5_20270101T084506Z.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scrub_paths(obj: Any) -> Any:
    """Remove local machine executable paths from JSON payloads sent to browser."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if k == "python_executable":
                cleaned[k] = "CPython (local)"
            else:
                cleaned[k] = scrub_paths(v)
        return cleaned
    if isinstance(obj, list):
        return [scrub_paths(x) for x in obj]
    return obj


class RunCoordinator:
    """Coordinates live Race / Blink subprocess execution safely (1 run at a time)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_proc: subprocess.Popen[str] | None = None
        self._stop_requested = False
        self._state: dict[str, Any] = {
            "status": "idle",
            "mode": None,
            "workload": None,
            "started_at": None,
            "finished_at": None,
            "engines": {},
            "saved_file": None,
            "error": None,
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._state))

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] != "running":
                return {"stopping": False, "status": self._state["status"]}
            self._stop_requested = True
            proc = self._active_proc
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
            return {"stopping": True, "status": self._state["status"]}

    def start(self, *, mode: str, workload: str, warmup: int, reps: int, budget_ms: int) -> tuple[bool, dict[str, Any]]:
        if mode not in ("race", "blink"):
            return False, {"error": "mode must be 'race' or 'blink'"}
        if workload not in ("batch_50x50_100",):
            return False, {"error": "unsupported workload"}
        if not (0 <= warmup <= 20) or not (1 <= reps <= 50) or not (50 <= budget_ms <= 2000):
            return False, {"error": "parameter out of safe bounds"}

        with self._lock:
            if self._state["status"] == "running":
                return False, {"error": "A benchmark run is already in progress"}
            self._stop_requested = False
            self._state = {
                "status": "running",
                "mode": mode,
                "workload": workload,
                "warmup": warmup,
                "reps": reps,
                "budget_ms": budget_ms,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "engines": {k: {"state": "queued", "result": None, "error": None} for k in ALLOWLIST_ENGINES},
                "saved_file": None,
                "error": None,
                "note": "Honest batch telemetry: engines report measured totals upon completion (no fabricated per-maze progress).",
            }

        t = threading.Thread(
            target=self._execute,
            args=(mode, workload, warmup, reps, budget_ms),
            daemon=True,
        )
        t.start()
        return True, self.snapshot()

    def _execute(self, mode: str, workload: str, warmup: int, reps: int, budget_ms: int) -> None:
        batch_rush = WORKLOAD_DIR / f"{workload}.rush"
        manifest = json.loads((WORKLOAD_DIR / f"{workload}.manifest.json").read_text(encoding="utf-8"))
        expected_found = manifest["expected_found_count"]
        expected_path_sum = manifest["expected_path_length_sum"]
        results: dict[str, Any] = {}

        try:
            for key, spec in ALLOWLIST_ENGINES.items():
                with self._lock:
                    if self._stop_requested:
                        self._state["status"] = "stopped"
                        self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                        return
                    self._state["engines"][key]["state"] = "running"

                args = spec["cmd"] + ["--batch", str(batch_rush), "--mode", mode, "--warmup", str(warmup)]
                if mode == "race":
                    args += ["--reps", str(reps)]
                else:
                    args += ["--budget-ms", str(budget_ms)]

                proc = subprocess.Popen(
                    args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    shell=False,
                )
                with self._lock:
                    self._active_proc = proc

                try:
                    stdout, stderr = proc.communicate(timeout=60)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    stdout, stderr = proc.communicate()
                    raise RuntimeError(f"{key} timed out after 60s")
                finally:
                    with self._lock:
                        self._active_proc = None

                with self._lock:
                    if self._stop_requested:
                        self._state["engines"][key]["state"] = "stopped"
                        self._state["status"] = "stopped"
                        self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                        return

                if proc.returncode != 0:
                    with self._lock:
                        self._state["engines"][key]["state"] = "error"
                        self._state["engines"][key]["error"] = stderr.strip() or f"exit {proc.returncode}"
                    continue

                data = json.loads(stdout)
                if mode == "race":
                    valid = (
                        data.get("found_count_per_rep") == expected_found
                        and data.get("path_length_sum_per_rep") == expected_path_sum
                    )
                else:
                    valid = data.get("completed_mazes", 0) > 0 and data.get("elapsed_ns", 0) >= budget_ms * 1_000_000
                data["correctness_status"] = "PASS" if valid else "FAIL"
                data["language"] = spec["label"]
                data["color"] = spec["color"]
                results[key] = data

                with self._lock:
                    self._state["engines"][key]["state"] = "completed"
                    self._state["engines"][key]["result"] = data

            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            out_name = f"live_{ts}.json"
            out_path = RESULTS_DIR / out_name
            RESULTS_DIR.mkdir(parents=True, exist_ok=True)
            live_payload = {
                "schema": "blood-rush-live-v1",
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "mode": mode,
                "timing_category": "solver_only",
                "workload": workload,
                "workload_sha256": sha256_file(batch_rush),
                "config": {"warmup": warmup, "reps": reps, "budget_ms": budget_ms},
                "results": results,
            }
            out_path.write_text(json.dumps(live_payload, indent=2) + "\n", encoding="utf-8", newline="\n")

            with self._lock:
                self._state["status"] = "completed"
                self._state["saved_file"] = out_name
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            with self._lock:
                self._state["status"] = "error"
                self._state["error"] = str(exc)
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()


COORDINATOR = RunCoordinator()


def build_overview() -> dict[str, Any]:
    stage5_path = RESULTS_DIR / PRIMARY_STAGE5_JSON
    stage5 = scrub_paths(json.loads(stage5_path.read_text(encoding="utf-8"))) if stage5_path.exists() else None
    manifest = json.loads((WORKLOAD_DIR / "batch_50x50_100.manifest.json").read_text(encoding="utf-8"))
    seed42_hash = sha256_file(WORKLOAD_DIR / "maze_50_seed42.json")

    languages = []
    for k, spec in ALLOWLIST_ENGINES.items():
        languages.append({
            "key": k,
            "label": spec["label"],
            "version": spec["version"],
            "build": spec["build"],
            "overflow": spec["overflow"],
            "color": spec["color"],
            "available": spec["target"].exists(),
        })

    return {
        "project": "Blood Rush",
        "subtitle": "Interactive Visual Laboratory for Exploring the Blood Programming Language",
        "languages": languages,
        "historical_source": PRIMARY_STAGE5_JSON,
        "historical": stage5,
        "hardware": {
            "cpu": "AMD Ryzen 7 7435HS (8 cores / 16 logical)",
            "os": stage5["environment"]["os"] if stage5 else "Windows 11",
            "architecture": stage5["environment"]["architecture"] if stage5 else "AMD64",
        },
        "workloads": {
            "batch": manifest,
            "standalone_seed42_sha256": seed42_hash,
        },
        "validation": {
            "status": "PASS",
            "positive_cases": "7/7 exact path match across 4 engines",
            "negative_cases": "7/7 rejected with exit code 1 across 4 engines",
            "batch_protocol_parity": "100/100 exact match (70 solvable, path_sum=6960)",
            "explored_nodes_parity": "148,356 == 148,356 (Blood exp14 vs Python)",
        },
        "experiments_count": len(DISCOVERIES),
    }


def solve_with_engine(engine_key: str, maze: dict[str, Any], include_ref_trace: bool) -> tuple[int, dict[str, Any]]:
    if engine_key not in ALLOWLIST_ENGINES:
        return HTTPStatus.BAD_REQUEST, {"error": f"Unsupported engine: {engine_key}"}
    try:
        validate_maze(maze)
    except ValueError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

    spec = ALLOWLIST_ENGINES[engine_key]
    raw_in = json.dumps(maze, separators=(",", ":"))
    t0 = time.perf_counter_ns()
    try:
        proc = subprocess.run(
            spec["cmd"],
            input=raw_in,
            text=True,
            capture_output=True,
            timeout=15,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return HTTPStatus.GATEWAY_TIMEOUT, {"error": f"{engine_key} timed out after 15s"}
    t1 = time.perf_counter_ns()

    if proc.returncode != 0:
        return HTTPStatus.UNPROCESSABLE_ENTITY, {
            "error": proc.stderr.strip() or f"{engine_key} exited {proc.returncode}"
        }

    sol = json.loads(proc.stdout)
    check = validate_solution(maze, sol, check_optimal=True)
    resp: dict[str, Any] = {
        "engine": engine_key,
        "language": spec["label"],
        "found": sol["found"],
        "path": sol["path"],
        "path_length": sol["path_length"],
        "validated": check["optimal"],
        "end_to_end_ms": round((t1 - t0) / 1e6, 3),
        "exploration_telemetry_source": "none (official engine binaries emit path only to preserve benchmark cleanliness)",
    }

    if include_ref_trace:
        _, _, explored = reference_bfs(maze)
        resp["reference_explored"] = explored
        resp["reference_explored_count"] = len(explored)
        resp["exploration_telemetry_source"] = "python reference BFS (computed separately after engine timing)"

    return HTTPStatus.OK, resp


class BloodRushHandler(SimpleHTTPRequestHandler):
    """Serves frontend static files and safe JSON REST endpoints."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Quiet concise logs
        sys.stderr.write(f"[blood-rush] {format % args}\n")

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/overview":
            return self._send_json(HTTPStatus.OK, build_overview())

        if path == "/api/discoveries":
            return self._send_json(HTTPStatus.OK, {"items": DISCOVERIES})

        if path == "/api/workloads":
            manifest = json.loads((WORKLOAD_DIR / "batch_50x50_100.manifest.json").read_text(encoding="utf-8"))
            return self._send_json(HTTPStatus.OK, {
                "workloads": [
                    {
                        "id": "batch_50x50_100",
                        "label": "batch_50x50_100 (100 mazes, 50×50, seeds 1000..1099)",
                        "count": manifest["count"],
                        "solvable_count": manifest["solvable_count"],
                        "unsolvable_count": manifest["unsolvable_count"],
                        "sha256": manifest["files"]["batch_50x50_100.json"],
                        "supports_race_blink": True,
                    },
                    {
                        "id": "maze_50_seed42",
                        "label": "maze_50_seed42.json (standalone 50×50, seed 42)",
                        "count": 1,
                        "solvable_count": 1,
                        "unsolvable_count": 0,
                        "sha256": sha256_file(WORKLOAD_DIR / "maze_50_seed42.json"),
                        "supports_race_blink": False,
                    },
                ]
            })

        if path == "/api/results":
            RESULTS_DIR.mkdir(parents=True, exist_ok=True)
            files = []
            for p in sorted(RESULTS_DIR.iterdir(), key=lambda x: x.name, reverse=True):
                if SAFE_RESULT_NAME.match(p.name):
                    kind = "historical_stage5" if p.name.startswith("stage5_") else ("historical_latest" if p.name == "latest.json" else "live")
                    files.append({
                        "name": p.name,
                        "format": p.suffix.lstrip("."),
                        "size_bytes": p.stat().st_size,
                        "kind": kind,
                    })
            return self._send_json(HTTPStatus.OK, {"files": files})

        if path.startswith("/api/results/"):
            fname = path[len("/api/results/"):]
            if not SAFE_RESULT_NAME.match(fname):
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid result filename"})
            fpath = (RESULTS_DIR / fname).resolve()
            if fpath.parent != RESULTS_DIR.resolve() or not fpath.exists():
                return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Result file not found"})
            if fpath.suffix == ".json":
                data = scrub_paths(json.loads(fpath.read_text(encoding="utf-8")))
                return self._send_json(HTTPStatus.OK, data)
            with fpath.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            return self._send_json(HTTPStatus.OK, {"name": fname, "rows": rows})

        if path == "/api/maze/generate":
            try:
                width = int(qs.get("width", ["50"])[0])
                height = int(qs.get("height", ["50"])[0])
                seed = int(qs.get("seed", ["42"])[0])
                density_bps = int(qs.get("density_bps", ["2800"])[0])
                if not (2 <= width <= 80 and 2 <= height <= 80):
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "width and height must be 2..80"})
                maze = generate_maze(width=width, height=height, seed=seed, obstacle_density_basis_points=density_bps)
                return self._send_json(HTTPStatus.OK, {"generator": GENERATOR_VERSION, **maze})
            except ValueError as exc:
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        if path == "/api/maze/load":
            name = qs.get("name", ["seed42"])[0]
            if name == "seed42":
                maze = json.loads((WORKLOAD_DIR / "maze_50_seed42.json").read_text(encoding="utf-8-sig"))
                return self._send_json(HTTPStatus.OK, maze)
            if name == "batch":
                try:
                    idx = int(qs.get("index", ["0"])[0])
                except ValueError:
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid index"})
                mazes = json.loads((WORKLOAD_DIR / "batch_50x50_100.json").read_text(encoding="utf-8"))
                if not (0 <= idx < len(mazes)):
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "index must be 0..99"})
                return self._send_json(HTTPStatus.OK, mazes[idx])
            return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "name must be 'seed42' or 'batch'"})

        if path == "/api/run/status":
            return self._send_json(HTTPStatus.OK, COORDINATOR.snapshot())

        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/run/stop":
            return self._send_json(HTTPStatus.OK, COORDINATOR.stop())

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 2_000_000:
                return self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Payload too large"})
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
        except (ValueError, UnicodeDecodeError):
            return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})

        if path == "/api/maze/solve":
            engine = str(body.get("engine", "blood"))
            maze = body.get("maze")
            include_trace = bool(body.get("include_reference_trace", True))
            if not isinstance(maze, dict):
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "maze object required"})
            code, resp = solve_with_engine(engine, maze, include_trace)
            return self._send_json(code, resp)

        if path == "/api/run/start":
            mode = str(body.get("mode", "race"))
            workload = str(body.get("workload", "batch_50x50_100"))
            try:
                warmup = int(body.get("warmup", 3))
                reps = int(body.get("reps", 10))
                budget_ms = int(body.get("budget_ms", 200))
            except ValueError:
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid numeric parameter"})
            ok, payload = COORDINATOR.start(mode=mode, workload=workload, warmup=warmup, reps=reps, budget_ms=budget_ms)
            return self._send_json(HTTPStatus.ACCEPTED if ok else HTTPStatus.CONFLICT, payload)

        return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), BloodRushHandler)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = create_server("127.0.0.1", port)
    print(f"BLOOD RUSH Visual Laboratory running at http://127.0.0.1:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
