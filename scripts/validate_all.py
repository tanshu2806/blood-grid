"""BLOOD RUSH — Stage 4 Reproducible Cross-Language Validation Runner.

Validates Blood, Python, C++, and Rust against:
  1. Simple reachable grid
  2. Straight-line path
  3. Multiple possible paths (canonical R->D->L->U)
  4. Obstacle-heavy winding grid
  5. Unreachable destination
  6. Start equals goal
  7. Invalid dimensions (width=0)
  8. Invalid coordinates (start out of bounds, negative start, missing goal)
  9. Invalid symbols / row width mismatch
 10. Malformed JSON
 11. Standalone 50x50 workload (maze_50_seed42.json)
 12. Full 100-maze batch workload (batch_50x50_100.json + batch_50x50_100.rush)
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from core.validation.validator import reference_bfs, validate_solution

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKLOAD_DIR = PROJECT_ROOT / "benchmarks" / "workloads"
SEED42_PATH = WORKLOAD_DIR / "maze_50_seed42.json"
BATCH_JSON_PATH = WORKLOAD_DIR / "batch_50x50_100.json"
BATCH_RUSH_PATH = WORKLOAD_DIR / "batch_50x50_100.rush"
BATCH_MANIFEST_PATH = WORKLOAD_DIR / "batch_50x50_100.manifest.json"

ENGINES: list[tuple[str, list[str]]] = [
    ("blood", [str(PROJECT_ROOT / "engines" / "blood" / "bfs_solver.exe")]),
    ("python", [sys.executable, str(PROJECT_ROOT / "engines" / "python" / "bfs_solver.py")]),
    ("cpp", [str(PROJECT_ROOT / "engines" / "cpp" / "bfs_solver.exe")]),
    ("rust", [str(PROJECT_ROOT / "engines" / "rust" / "bfs_solver.exe")]),
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_protocol(cmd: list[str], raw_payload: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=raw_payload,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )


def main() -> int:
    # Verify workload integrity first
    manifest = json.loads(BATCH_MANIFEST_PATH.read_text(encoding="utf-8"))
    for fname, expected_hash in manifest["files"].items():
        actual_hash = sha256_file(WORKLOAD_DIR / fname)
        assert actual_hash == expected_hash, f"Hash mismatch for {fname}: {actual_hash} != {expected_hash}"

    print("=== WORKLOAD INTEGRITY (SEPARATE DATASETS) ===")
    print(f"Standalone: {SEED42_PATH.name} sha256={sha256_file(SEED42_PATH)}")
    print(f"Batch JSON: {BATCH_JSON_PATH.name} sha256={sha256_file(BATCH_JSON_PATH)} (count={manifest['count']}, solvable={manifest['solvable_count']}, unsolvable={manifest['unsolvable_count']})")
    print(f"Batch RUSH: {BATCH_RUSH_PATH.name} sha256={sha256_file(BATCH_RUSH_PATH)}")

    positive_cases: list[tuple[str, dict]] = [
        ("1_simple_reachable", {"width": 3, "height": 2, "seed": 1, "grid": ["...", "#.."], "start": [0, 0], "goal": [2, 1]}),
        ("2_straight_line", {"width": 5, "height": 1, "seed": 2, "grid": ["....."], "start": [0, 0], "goal": [4, 0]}),
        ("3_multiple_paths", {"width": 4, "height": 4, "seed": 3, "grid": ["....", "....", "....", "...."], "start": [0, 0], "goal": [3, 3]}),
        ("4_obstacle_heavy", {"width": 5, "height": 5, "seed": 4, "grid": [".....", "####.", ".....", ".####", "....."], "start": [0, 0], "goal": [4, 4]}),
        ("5_unreachable", {"width": 3, "height": 3, "seed": 5, "grid": [".#.", "###", ".#."], "start": [0, 0], "goal": [2, 2]}),
        ("6_start_equals_goal", {"width": 2, "height": 2, "seed": 6, "grid": ["..", ".."], "start": [1, 1], "goal": [1, 1]}),
        ("10_seed42_50x50", json.loads(SEED42_PATH.read_text(encoding="utf-8-sig"))),
    ]

    negative_cases: list[tuple[str, str]] = [
        ("7_zero_width", '{"width":0,"height":1,"seed":0,"grid":[""],"start":[0,0],"goal":[0,0]}'),
        ("8a_oob_start", '{"width":2,"height":2,"seed":0,"grid":["..",".."],"start":[5,0],"goal":[1,1]}'),
        ("8b_negative_start", '{"width":2,"height":2,"seed":0,"grid":["..",".."],"start":[-1,0],"goal":[1,1]}'),
        ("8c_missing_goal", '{"width":2,"height":2,"seed":0,"grid":["..",".."],"start":[0,0]}'),
        ("9a_bad_symbol", '{"width":2,"height":1,"seed":0,"grid":[".X"],"start":[0,0],"goal":[1,0]}'),
        ("9b_bad_row_len", '{"width":3,"height":1,"seed":0,"grid":[".."],"start":[0,0],"goal":[1,0]}'),
        ("9c_malformed_json", '{not valid json'),
    ]

    failures = 0

    print("\n=== POSITIVE & PARITY CASES (4 ENGINES) ===")
    for case_name, maze in positive_cases:
        ref_found, ref_path, _ = reference_bfs(maze)
        ref_len = len(ref_path) - 1 if ref_found else 0
        raw = json.dumps(maze, separators=(",", ":"))
        statuses = []
        for eng_name, cmd in ENGINES:
            proc = run_protocol(cmd, raw)
            if proc.returncode != 0:
                statuses.append(f"{eng_name}=FAIL(exit {proc.returncode})")
                failures += 1
                continue
            try:
                sol = json.loads(proc.stdout)
                validate_solution(maze, sol, check_optimal=True)
                exact = sol["found"] == ref_found and sol["path_length"] == ref_len and sol["path"] == ref_path
                if not exact:
                    statuses.append(f"{eng_name}=MISMATCH")
                    failures += 1
                else:
                    statuses.append(f"{eng_name}=OK")
            except Exception as exc:
                statuses.append(f"{eng_name}=INVALID({exc})")
                failures += 1
        print(f"  {case_name:22s} found={str(ref_found):5s} len={ref_len:<3d} | " + " ".join(statuses))

    print("\n=== NEGATIVE VALIDATION CASES (EXPECT NON-ZERO EXIT) ===")
    for case_name, payload in negative_cases:
        statuses = []
        for eng_name, cmd in ENGINES:
            proc = run_protocol(cmd, payload)
            if proc.returncode == 0:
                statuses.append(f"{eng_name}=FAIL(accepted!)")
                failures += 1
            else:
                statuses.append(f"{eng_name}=REJECT({proc.returncode})")
        print(f"  {case_name:22s} | " + " ".join(statuses))

    print("\n=== 100-MAZE BATCH PROTOCOL PARITY (ALL 100 MAZES x 4 ENGINES) ===")
    batch_mazes = json.loads(BATCH_JSON_PATH.read_text(encoding="utf-8"))
    for eng_name, cmd in ENGINES:
        matched = 0
        found_cnt = 0
        len_sum = 0
        for m in batch_mazes:
            ref_found, ref_path, _ = reference_bfs(m)
            proc = run_protocol(cmd, json.dumps(m, separators=(",", ":")))
            if proc.returncode != 0:
                failures += 1
                continue
            sol = json.loads(proc.stdout)
            validate_solution(m, sol, check_optimal=True)
            if sol["found"] == ref_found and sol["path"] == ref_path:
                matched += 1
            if sol["found"]:
                found_cnt += 1
                len_sum += sol["path_length"]
        ok = matched == len(batch_mazes) and found_cnt == manifest["expected_found_count"] and len_sum == manifest["expected_path_length_sum"]
        if not ok:
            failures += 1
        print(f"  {eng_name:8s}: exact_match={matched}/{len(batch_mazes)} solvable={found_cnt} path_sum={len_sum} status={'PASS' if ok else 'FAIL'}")

    print("\n=== 100-MAZE BATCH `.rush` CHECKSUM PARITY ===")
    for eng_name, cmd in ENGINES:
        proc = subprocess.run(
            cmd + ["--batch", str(BATCH_RUSH_PATH), "--mode", "race", "--warmup", "1", "--reps", "1"],
            text=True, capture_output=True, timeout=30, check=True,
        )
        d = json.loads(proc.stdout)
        ok = (
            d["found_count_per_rep"] == manifest["expected_found_count"]
            and d["path_length_sum_per_rep"] == manifest["expected_path_length_sum"]
        )
        if not ok:
            failures += 1
        print(f"  {eng_name:8s}: solvable={d['found_count_per_rep']} path_sum={d['path_length_sum_per_rep']} status={'PASS' if ok else 'FAIL'}")

    print(f"\nTOTAL FAILURES: {failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
