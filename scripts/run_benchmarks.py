"""BLOOD RUSH - Cross-language Benchmark Runner (Race & Blink Modes).

Runs Python, C++, Rust, and Blood engines against the exact same pre-generated
workload file, verifies checksums against the manifest, records full environment
metadata, and saves JSON results for documentation and the visualization UI.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from core.validation.validator import reference_bfs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKLOAD_DIR = PROJECT_ROOT / "benchmarks" / "workloads"
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results"
BATCH_RUSH = WORKLOAD_DIR / "batch_50x50_100.rush"
BATCH_JSON = WORKLOAD_DIR / "batch_50x50_100.json"
BATCH_MANIFEST = WORKLOAD_DIR / "batch_50x50_100.manifest.json"
SEED42_JSON = WORKLOAD_DIR / "maze_50_seed42.json"

ENGINES: list[tuple[str, str, list[str], str]] = [
    (
        "blood",
        "Blood 0.0.30 (default release, checked overflow)",
        [str(PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe")],
        "blood build -o bfs_solver.exe",
    ),
    (
        "rust",
        "Rust 1.101.0 (-C opt-level=3 -C target-cpu=native)",
        [str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe")],
        "rustc -C opt-level=3 -C target-cpu=native",
    ),
    (
        "rust_checked",
        "Rust 1.101.0 (-C opt-level=3 -C overflow-checks=yes)",
        [str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver_checked.exe")],
        "rustc -C opt-level=3 -C target-cpu=native -C overflow-checks=yes",
    ),
    (
        "cpp",
        "C++ Clang++ 23.1.7 (-O3 -std=c++20 -march=native)",
        [str(PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe")],
        "clang++ -O3 -std=c++20 -march=native",
    ),
    (
        "python",
        f"Python {platform.python_version()} (CPython)",
        [sys.executable, str(PROJECT_ROOT / "engines" / "python" / "bfs_solver.py")],
        "interpreted",
    ),
]


def capture_version(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, text=True, capture_output=True, timeout=10, check=False)
        return (out.stdout or out.stderr).splitlines()[0].strip()
    except Exception as exc:
        return f"unavailable ({exc})"


def measure_protocol_single(cmd: list[str], maze_json: str, runs: int = 5) -> dict:
    times_ns = []
    last_out = None
    for _ in range(runs):
        t0 = time.perf_counter_ns()
        proc = subprocess.run(
            cmd,
            input=maze_json,
            text=True,
            capture_output=True,
            timeout=15,
            check=True,
        )
        t1 = time.perf_counter_ns()
        times_ns.append(t1 - t0)
        last_out = json.loads(proc.stdout)
    times_ns.sort()
    return {
        "runs": runs,
        "median_ns": times_ns[len(times_ns) // 2],
        "mean_ns": round(sum(times_ns) / len(times_ns)),
        "found": last_out["found"],
        "path_length": last_out["path_length"],
    }


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(BATCH_MANIFEST.read_text(encoding="utf-8"))
    seed42_maze = json.loads(SEED42_JSON.read_text(encoding="utf-8-sig"))
    seed42_raw = json.dumps(seed42_maze, separators=(",", ":"))

    env_info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "versions": {
            "blood": capture_version([str(PROJECT_ROOT / "tools" / "blood" / "bin" / "blood.exe"), "--version"]),
            "python": capture_version([sys.executable, "--version"]),
            "clangxx": capture_version([r"C:\Program Files\LLVM\bin\clang++.exe", "--version"]),
            "rustc": capture_version(["rustc", "--version"]),
            "mingw_gxx_available": capture_version(["g++", "--version"]),
        },
    }

    race_results = []
    blink_results = []
    protocol_results = []

    warmup = 5
    reps = 25
    budget_ms = 200

    for key, label, cmd, build_flags in ENGINES:
        if key != "python" and not Path(cmd[0]).exists():
            print(f"[SKIP] {key}: binary missing at {cmd[0]}")
            continue

        print(f"=== Running {key} ({label}) ===")
        # 1. Race Mode
        r_proc = subprocess.run(
            cmd + ["--batch", str(BATCH_RUSH), "--mode", "race", "--warmup", str(warmup), "--reps", str(reps)],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        r_data = json.loads(r_proc.stdout)
        r_data["key"] = key
        r_data["label"] = label
        r_data["build_flags"] = build_flags
        assert r_data["found_count_per_rep"] == manifest["expected_found_count"], f"{key} found mismatch"
        assert r_data["path_length_sum_per_rep"] == manifest["expected_path_length_sum"], f"{key} checksum mismatch"
        race_results.append(r_data)
        print(
            f"  RACE:  median={r_data['median_ns']/1e6:.3f} ms  mean={r_data['mean_ns']/1e6:.3f} ms  "
            f"throughput={r_data['throughput_mazes_per_sec']:.1f} mazes/s  "
            f"(checksum {r_data['found_count_per_rep']}/{r_data['path_length_sum_per_rep']})"
        )

        # 2. Blink Mode (200 ms)
        b_proc = subprocess.run(
            cmd + ["--batch", str(BATCH_RUSH), "--mode", "blink", "--warmup", str(warmup), "--budget-ms", str(budget_ms)],
            text=True,
            capture_output=True,
            timeout=60,
            check=True,
        )
        b_data = json.loads(b_proc.stdout)
        b_data["key"] = key
        b_data["label"] = label
        b_data["build_flags"] = build_flags
        blink_results.append(b_data)
        print(
            f"  BLINK: completed={b_data['completed_mazes']} mazes in {b_data['elapsed_ns']/1e6:.2f} ms  "
            f"({b_data['throughput_mazes_per_sec']:.1f} mazes/s)"
        )

        # 3. Single-shot subprocess + JSON protocol measurement (separate from solver kernel!)
        p_data = measure_protocol_single(cmd, seed42_raw, runs=5)
        p_data["key"] = key
        p_data["label"] = label
        protocol_results.append(p_data)
        print(f"  PROTO (incl. process spawn + JSON): median={p_data['median_ns']/1e6:.3f} ms")

    # Save exact trace samples for the visualization UI (real reference BFS over seed 42 + first 12 batch mazes)
    batch_mazes = json.loads(BATCH_JSON.read_text(encoding="utf-8"))
    viz_mazes = []
    for m in [seed42_maze] + batch_mazes[:11]:
        found, path, explored = reference_bfs(m)
        viz_mazes.append(
            {
                "seed": m["seed"],
                "width": m["width"],
                "height": m["height"],
                "start": m["start"],
                "goal": m["goal"],
                "grid": m["grid"],
                "found": found,
                "path": path,
                "path_length": len(path) - 1 if found else 0,
                "explored": explored,
                "explored_count": len(explored),
            }
        )

    payload = {
        "environment": env_info,
        "workload": manifest,
        "config": {"warmup": warmup, "reps": reps, "budget_ms": budget_ms},
        "race": race_results,
        "blink": blink_results,
        "protocol_end_to_end": protocol_results,
    }

    out_path = RESULTS_DIR / "latest.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    viz_data_path = PROJECT_ROOT / "frontend" / "data.js"
    viz_data_path.parent.mkdir(parents=True, exist_ok=True)
    viz_bundle = {
        "benchmark": payload,
        "mazes": viz_mazes,
    }
    viz_data_path.write_text(
        "window.BLOOD_RUSH_DATA = " + json.dumps(viz_bundle, separators=(",", ":")) + ";\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"\nSaved results to {out_path} and visualizer bundle to {viz_data_path}")


if __name__ == "__main__":
    main()
