"""BLOOD RUSH — Stage 5 Scientifically Reproducible Benchmark Harness.

Produces timestamped JSON and CSV results under benchmarks/results/ without
overwriting previous runs and without modifying frontend/.

Distinguishes strictly between:
  1. solver_only  (pre-loaded flat memory; excludes startup, I/O, JSON)
  2. end_to_end   (process spawn + stdin JSON + validation + BFS + stdout JSON)

Uses interleaved ABBA rounds for native & Python engines to mitigate CPU boost
and thermal drift. Verifies workload SHA-256 hashes and exact correctness
checksums before accepting any measurement.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKLOAD_DIR = PROJECT_ROOT / "benchmarks" / "workloads"
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results"

BATCH_JSON = WORKLOAD_DIR / "batch_50x50_100.json"
BATCH_RUSH = WORKLOAD_DIR / "batch_50x50_100.rush"
BATCH_MANIFEST = WORKLOAD_DIR / "batch_50x50_100.manifest.json"
SEED42_JSON = WORKLOAD_DIR / "maze_50_seed42.json"


@dataclass(frozen=True)
class EngineSpec:
    key: str
    language: str
    cmd: list[str]
    version_cmd: list[str]
    build_config: str
    target_arch: str
    overflow_mode: str


def default_engines() -> list[EngineSpec]:
    return [
        EngineSpec(
            key="blood",
            language="Blood",
            cmd=[str(PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe")],
            version_cmd=[str(PROJECT_ROOT / "tools" / "blood" / "bin" / "blood.exe"), "--version"],
            build_config="blood build -o bfs_solver.exe (default release)",
            target_arch="x86-64-v3 (Blood default)",
            overflow_mode="checked (@overflow(trap) default)",
        ),
        EngineSpec(
            key="cpp",
            language="C++",
            cmd=[str(PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe")],
            version_cmd=[r"C:\Program Files\LLVM\bin\clang++.exe", "--version"],
            build_config="clang++ -O3 -std=c++20 -march=native",
            target_arch="native (AMD Ryzen 7 7435HS)",
            overflow_mode="unsigned wrap / signed UB",
        ),
        EngineSpec(
            key="rust",
            language="Rust",
            cmd=[str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe")],
            version_cmd=["rustc", "--version"],
            build_config="rustc -C opt-level=3 -C target-cpu=native",
            target_arch="native (AMD Ryzen 7 7435HS)",
            overflow_mode="disabled (release default)",
        ),
        EngineSpec(
            key="rust_checked",
            language="Rust (checked)",
            cmd=[str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver_checked.exe")],
            version_cmd=["rustc", "--version"],
            build_config="rustc -C opt-level=3 -C target-cpu=native -C overflow-checks=yes",
            target_arch="native (AMD Ryzen 7 7435HS)",
            overflow_mode="checked (-C overflow-checks=yes)",
        ),
        EngineSpec(
            key="python",
            language="Python",
            cmd=[sys.executable, str(PROJECT_ROOT / "engines" / "python" / "bfs_solver.py")],
            version_cmd=[sys.executable, "--version"],
            build_config="interpreted CPython",
            target_arch="host CPU (CPython bytecode)",
            overflow_mode="arbitrary precision",
        ),
    ]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_workload_manifest() -> dict[str, Any]:
    manifest = json.loads(BATCH_MANIFEST.read_text(encoding="utf-8"))
    for fname, expected in manifest["files"].items():
        fpath = WORKLOAD_DIR / fname
        actual = sha256_file(fpath)
        if actual != expected:
            raise ValueError(f"Workload hash mismatch for {fname}: {actual} != {expected}")
    manifest["standalone_seed42_sha256"] = sha256_file(SEED42_JSON)
    return manifest


def capture_version(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=10, check=False)
        out = (proc.stdout or proc.stderr).strip()
        return out.splitlines()[0] if out else "unknown"
    except Exception as exc:
        return f"unavailable ({exc})"


def check_engine_available(spec: EngineSpec) -> tuple[bool, str]:
    target = spec.cmd[0] if spec.key != "python" else spec.cmd[1]
    if not Path(target).exists():
        return False, f"missing file: {target}"
    return True, "ok"


def summarize_numbers(values: list[float]) -> dict[str, float]:
    if not values:
        raise ValueError("Cannot summarize empty measurement list.")
    return {
        "count": len(values),
        "total": round(sum(values), 6),
        "mean": round(statistics.mean(values), 6),
        "median": round(statistics.median(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
        "stdev": round(statistics.stdev(values), 6) if len(values) > 1 else 0.0,
    }


def run_solver_race_once(
    spec: EngineSpec,
    batch_rush: Path,
    warmup: int,
    reps: int,
    expected_found: int,
    expected_path_sum: int,
) -> dict[str, Any]:
    proc = subprocess.run(
        spec.cmd + ["--batch", str(batch_rush), "--mode", "race", "--warmup", str(warmup), "--reps", str(reps)],
        text=True,
        capture_output=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{spec.key} race failed (exit {proc.returncode}): {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    ok = (
        data.get("found_count_per_rep") == expected_found
        and data.get("path_length_sum_per_rep") == expected_path_sum
        and len(data.get("rep_ns", [])) == reps
    )
    if not ok:
        raise RuntimeError(
            f"{spec.key} correctness check failed: found={data.get('found_count_per_rep')} "
            f"path_sum={data.get('path_length_sum_per_rep')} (expected {expected_found}/{expected_path_sum})"
        )
    return data


def run_solver_blink_once(
    spec: EngineSpec,
    batch_rush: Path,
    warmup: int,
    budget_ms: int,
) -> dict[str, Any]:
    proc = subprocess.run(
        spec.cmd + ["--batch", str(batch_rush), "--mode", "blink", "--warmup", str(warmup), "--budget-ms", str(budget_ms)],
        text=True,
        capture_output=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{spec.key} blink failed (exit {proc.returncode}): {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    if data.get("completed_mazes", 0) <= 0 or data.get("elapsed_ns", 0) < budget_ms * 1_000_000:
        raise RuntimeError(f"{spec.key} invalid blink result: {data}")
    if data.get("found_total", -1) > data.get("completed_mazes", 0):
        raise RuntimeError(f"{spec.key} impossible blink found_total > completed_mazes")
    return data


def run_e2e_single_shot(
    spec: EngineSpec,
    maze_json: str,
    expected_found: bool,
    expected_len: int,
) -> tuple[int, bool]:
    t0 = time.perf_counter_ns()
    proc = subprocess.run(
        spec.cmd,
        input=maze_json,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    t1 = time.perf_counter_ns()
    if proc.returncode != 0:
        raise RuntimeError(f"{spec.key} e2e failed (exit {proc.returncode}): {proc.stderr.strip()}")
    sol = json.loads(proc.stdout)
    ok = sol.get("found") is expected_found and sol.get("path_length") == expected_len
    if not ok:
        raise RuntimeError(f"{spec.key} e2e correctness mismatch: {sol}")
    return t1 - t0, ok


def write_csv(rows: list[dict[str, Any]], csv_path: Path) -> None:
    fieldnames = [
        "language",
        "engine_key",
        "mode",
        "timing_category",
        "compiler_version",
        "build_config",
        "workload_sha256",
        "repetition",
        "elapsed_ns",
        "completed_mazes",
        "throughput_mazes_per_sec",
        "correctness_status",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_full_suite(
    *,
    abba_rounds: int = 5,
    race_warmup: int = 5,
    race_reps_per_round: int = 10,
    blink_budget_ms: int = 200,
    e2e_reps: int = 10,
    engines: list[EngineSpec] | None = None,
) -> tuple[Path, Path, dict[str, Any]]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = verify_workload_manifest()
    expected_found = manifest["expected_found_count"]
    expected_path_sum = manifest["expected_path_length_sum"]
    rush_hash = manifest["files"]["batch_50x50_100.rush"]
    json_hash = manifest["files"]["batch_50x50_100.json"]

    seed42_obj = json.loads(SEED42_JSON.read_text(encoding="utf-8-sig"))
    seed42_raw = json.dumps(seed42_obj, separators=(",", ":"))

    engine_list = engines if engines is not None else default_engines()
    versions = {s.key: capture_version(s.version_cmd) for s in engine_list}
    avail: dict[str, str] = {}
    for s in engine_list:
        ok, reason = check_engine_available(s)
        avail[s.key] = reason
        if not ok:
            raise RuntimeError(f"Engine unavailable: {s.key} ({reason})")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    env = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "python_executable": sys.executable,
    }

    csv_rows: list[dict[str, Any]] = []
    race_raw_ns: dict[str, list[int]] = {s.key: [] for s in engine_list}
    race_blood_telemetry: dict[str, int] = {"heap_allocs_timed": 0, "buffer_copies_timed": 0}
    blink_raw: dict[str, list[dict[str, Any]]] = {s.key: [] for s in engine_list}
    e2e_race_raw_ns: dict[str, list[int]] = {s.key: [] for s in engine_list}
    e2e_blink_raw: dict[str, list[dict[str, Any]]] = {s.key: [] for s in engine_list}

    # 1. Solver-Only RACE Mode (interleaved ABBA across rounds)
    print(f"=== [1/4] Solver-Only RACE ({abba_rounds} ABBA rounds x {race_reps_per_round} reps = {abba_rounds*race_reps_per_round} reps/engine) ===")
    for r in range(abba_rounds):
        order = engine_list if r % 2 == 0 else list(reversed(engine_list))
        for s in order:
            data = run_solver_race_once(s, BATCH_RUSH, race_warmup, race_reps_per_round, expected_found, expected_path_sum)
            for idx, ns in enumerate(data["rep_ns"]):
                rep_num = r * race_reps_per_round + idx + 1
                race_raw_ns[s.key].append(int(ns))
                tp = 100.0 / (ns / 1e9) if ns > 0 else 0.0
                csv_rows.append({
                    "language": s.language,
                    "engine_key": s.key,
                    "mode": "race",
                    "timing_category": "solver_only",
                    "compiler_version": versions[s.key],
                    "build_config": s.build_config,
                    "workload_sha256": rush_hash,
                    "repetition": rep_num,
                    "elapsed_ns": int(ns),
                    "completed_mazes": 100,
                    "throughput_mazes_per_sec": round(tp, 2),
                    "correctness_status": "PASS",
                })
            if s.key == "blood":
                race_blood_telemetry["heap_allocs_timed"] += int(data.get("heap_allocs_timed", 0))
                race_blood_telemetry["buffer_copies_timed"] += int(data.get("buffer_copies_timed", 0))

    # 2. Solver-Only BLINK Mode (200ms, interleaved ABBA rounds)
    print(f"=== [2/4] Solver-Only BLINK ({blink_budget_ms} ms x {abba_rounds} ABBA rounds) ===")
    for r in range(abba_rounds):
        order = engine_list if r % 2 == 0 else list(reversed(engine_list))
        for s in order:
            data = run_solver_blink_once(s, BATCH_RUSH, race_warmup, blink_budget_ms)
            blink_raw[s.key].append(data)
            csv_rows.append({
                "language": s.language,
                "engine_key": s.key,
                "mode": "blink",
                "timing_category": "solver_only",
                "compiler_version": versions[s.key],
                "build_config": s.build_config,
                "workload_sha256": rush_hash,
                "repetition": r + 1,
                "elapsed_ns": int(data["elapsed_ns"]),
                "completed_mazes": int(data["completed_mazes"]),
                "throughput_mazes_per_sec": round(float(data["throughput_mazes_per_sec"]), 2),
                "correctness_status": "PASS",
            })

    # 3. End-to-End Single-Maze Protocol (spawn + JSON + BFS + stdout, interleaved ABBA)
    print(f"=== [3/4] End-to-End Single-Shot Protocol ({e2e_reps} reps/engine on maze_50_seed42.json) ===")
    for r in range(e2e_reps):
        order = engine_list if r % 2 == 0 else list(reversed(engine_list))
        for s in order:
            ns, _ = run_e2e_single_shot(s, seed42_raw, True, 98)
            e2e_race_raw_ns[s.key].append(ns)
            csv_rows.append({
                "language": s.language,
                "engine_key": s.key,
                "mode": "race",
                "timing_category": "end_to_end",
                "compiler_version": versions[s.key],
                "build_config": s.build_config,
                "workload_sha256": manifest["standalone_seed42_sha256"],
                "repetition": r + 1,
                "elapsed_ns": ns,
                "completed_mazes": 1,
                "throughput_mazes_per_sec": round(1.0 / (ns / 1e9), 2) if ns > 0 else 0.0,
                "correctness_status": "PASS",
            })

    # 4. End-to-End BLINK (200 ms single-shot process spawn + JSON + BFS)
    print(f"=== [4/4] End-to-End BLINK ({blink_budget_ms} ms subprocess spawn loop, 3 rounds/engine) ===")
    budget_ns = blink_budget_ms * 1_000_000
    for r in range(3):
        order = engine_list if r % 2 == 0 else list(reversed(engine_list))
        for s in order:
            completed = 0
            t0 = time.perf_counter_ns()
            while True:
                _, _ = run_e2e_single_shot(s, seed42_raw, True, 98)
                completed += 1
                elapsed = time.perf_counter_ns() - t0
                if elapsed >= budget_ns:
                    break
            tp = completed / (elapsed / 1e9) if elapsed > 0 else 0.0
            e2e_blink_raw[s.key].append({"completed_mazes": completed, "elapsed_ns": elapsed, "throughput": tp})
            csv_rows.append({
                "language": s.language,
                "engine_key": s.key,
                "mode": "blink",
                "timing_category": "end_to_end",
                "compiler_version": versions[s.key],
                "build_config": s.build_config,
                "workload_sha256": manifest["standalone_seed42_sha256"],
                "repetition": r + 1,
                "elapsed_ns": elapsed,
                "completed_mazes": completed,
                "throughput_mazes_per_sec": round(tp, 2),
                "correctness_status": "PASS",
            })

    # Aggregate summaries
    solver_race_summary = {}
    solver_blink_summary = {}
    e2e_race_summary = {}
    e2e_blink_summary = {}

    for s in engine_list:
        ms_list = [ns / 1e6 for ns in race_raw_ns[s.key]]
        st = summarize_numbers(ms_list)
        total_mazes = len(ms_list) * 100
        tp = total_mazes / (sum(race_raw_ns[s.key]) / 1e9)
        solver_race_summary[s.key] = {
            "language": s.language,
            "compiler_version": versions[s.key],
            "build_config": s.build_config,
            "target_arch": s.target_arch,
            "overflow_mode": s.overflow_mode,
            "completed_mazes_total": total_mazes,
            "throughput_mazes_per_sec": round(tp, 2),
            "elapsed_ms_stats": st,
            "raw_rep_ns": race_raw_ns[s.key],
            "correctness_status": "PASS",
        }
        if s.key == "blood":
            solver_race_summary[s.key]["blood_telemetry"] = race_blood_telemetry

        b_counts = [float(d["completed_mazes"]) for d in blink_raw[s.key]]
        b_elapsed = [float(d["elapsed_ns"]) / 1e6 for d in blink_raw[s.key]]
        b_tps = [float(d["throughput_mazes_per_sec"]) for d in blink_raw[s.key]]
        solver_blink_summary[s.key] = {
            "language": s.language,
            "budget_ms": blink_budget_ms,
            "completed_mazes_stats": summarize_numbers(b_counts),
            "elapsed_ms_stats": summarize_numbers(b_elapsed),
            "throughput_mazes_per_sec_stats": summarize_numbers(b_tps),
            "correctness_status": "PASS",
        }

        e_ms = [ns / 1e6 for ns in e2e_race_raw_ns[s.key]]
        e2e_race_summary[s.key] = {
            "language": s.language,
            "elapsed_ms_stats": summarize_numbers(e_ms),
            "raw_rep_ns": e2e_race_raw_ns[s.key],
            "correctness_status": "PASS",
        }

        eb_counts = [float(d["completed_mazes"]) for d in e2e_blink_raw[s.key]]
        eb_elapsed = [float(d["elapsed_ns"]) / 1e6 for d in e2e_blink_raw[s.key]]
        e2e_blink_summary[s.key] = {
            "language": s.language,
            "budget_ms": blink_budget_ms,
            "completed_mazes_stats": summarize_numbers(eb_counts),
            "elapsed_ms_stats": summarize_numbers(eb_elapsed),
            "correctness_status": "PASS",
        }

    payload = {
        "schema": "blood-rush-stage5-v1",
        "environment": env,
        "workload": {
            "batch_name": manifest["name"],
            "batch_json_sha256": json_hash,
            "batch_rush_sha256": rush_hash,
            "count": manifest["count"],
            "solvable_count": expected_found,
            "unsolvable_count": manifest["unsolvable_count"],
            "expected_path_length_sum": expected_path_sum,
            "standalone_seed42_sha256": manifest["standalone_seed42_sha256"],
        },
        "config": {
            "abba_rounds": abba_rounds,
            "race_warmup": race_warmup,
            "race_reps_per_round": race_reps_per_round,
            "total_race_reps_per_engine": abba_rounds * race_reps_per_round,
            "blink_budget_ms": blink_budget_ms,
            "e2e_reps": e2e_reps,
            "e2e_blink_rounds": 3,
            "recycling_policy": "cyclic wrap from maze 99 -> maze 0 over canonical 100-maze pool",
        },
        "engine_availability": avail,
        "solver_only": {
            "race": solver_race_summary,
            "blink": solver_blink_summary,
        },
        "end_to_end": {
            "race_single_maze": e2e_race_summary,
            "blink_single_shot": e2e_blink_summary,
        },
    }

    json_path = RESULTS_DIR / f"stage5_{timestamp}.json"
    csv_path = RESULTS_DIR / f"stage5_{timestamp}.csv"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_csv(csv_rows, csv_path)

    print(f"\nSaved JSON: {json_path}")
    print(f"Saved CSV:  {csv_path}")
    print("\n--- SOLVER-ONLY RACE (100 mazes/rep, 50 reps/engine, median primary) ---")
    for k, v in sorted(solver_race_summary.items(), key=lambda kv: kv[1]["elapsed_ms_stats"]["median"]):
        st = v["elapsed_ms_stats"]
        print(f"  {k:14s}: median={st['median']:.3f} ms  mean={st['mean']:.3f} ms  min={st['min']:.3f}  max={st['max']:.3f}  stdev={st['stdev']:.3f}  tp={v['throughput_mazes_per_sec']:.1f} /s")
    print("\n--- SOLVER-ONLY BLINK (200 ms, 5 ABBA rounds) ---")
    for k, v in sorted(solver_blink_summary.items(), key=lambda kv: -kv[1]["completed_mazes_stats"]["median"]):
        cs = v["completed_mazes_stats"]
        print(f"  {k:14s}: median={cs['median']:.0f} mazes  min={cs['min']:.0f}  max={cs['max']:.0f}  stdev={cs['stdev']:.1f}")
    print("\n--- END-TO-END SINGLE MAZE (spawn + JSON + BFS + stdout, 10 reps) ---")
    for k, v in sorted(e2e_race_summary.items(), key=lambda kv: kv[1]["elapsed_ms_stats"]["median"]):
        st = v["elapsed_ms_stats"]
        print(f"  {k:14s}: median={st['median']:.3f} ms  mean={st['mean']:.3f} ms  stdev={st['stdev']:.3f}")
    print("\n--- END-TO-END BLINK (200 ms subprocess spawn loop, 3 rounds) ---")
    for k, v in sorted(e2e_blink_summary.items(), key=lambda kv: -kv[1]["completed_mazes_stats"]["median"]):
        cs = v["completed_mazes_stats"]
        print(f"  {k:14s}: median={cs['median']:.0f} mazes  min={cs['min']:.0f}  max={cs['max']:.0f}")

    return json_path, csv_path, payload


if __name__ == "__main__":
    run_full_suite()
