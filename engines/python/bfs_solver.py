"""BLOOD RUSH - Python BFS Solver.

Supports:
  1. Default protocol mode (ENGINE_PROTOCOL_V1): JSON on stdin -> JSON on stdout.
  2. Batch benchmark mode: --batch <file.rush> --mode race|blink [--warmup W] [--reps R] [--budget-ms MS]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any


class BfsWorkspace:
    """Reusable flat BFS buffers using generation-stamped visited array."""

    def __init__(self, max_cells: int) -> None:
        self.visited = [0] * max_cells
        self.parent = [-1] * max_cells
        self.queue: deque[int] = deque()
        self.path_buf: list[int] = []
        self.stamp = 0

    def ensure_capacity(self, size: int) -> None:
        if len(self.visited) < size:
            self.visited = [0] * size
            self.parent = [-1] * size
            self.stamp = 0

    def solve(
        self,
        width: int,
        height: int,
        grid: bytes | bytearray,
        sx: int,
        sy: int,
        gx: int,
        gy: int,
    ) -> tuple[bool, int]:
        size = width * height
        self.ensure_capacity(size)

        start_idx = sy * width + sx
        goal_idx = gy * width + gx

        # 35 = ord('#'), 46 = ord('.')
        if grid[start_idx] == 35 or grid[goal_idx] == 35:
            self.path_buf.clear()
            return False, 0

        if start_idx == goal_idx:
            self.path_buf.clear()
            self.path_buf.append(start_idx)
            return True, 0

        self.stamp += 1
        if self.stamp >= 0x7FFFFFFF:
            self.visited = [0] * len(self.visited)
            self.stamp = 1
        stamp = self.stamp

        visited = self.visited
        parent = self.parent
        queue = self.queue
        queue.clear()

        visited[start_idx] = stamp
        parent[start_idx] = -1
        queue.append(start_idx)

        found = False
        # Canonical 4-direction order: Right (+1,0), Down (0,+1), Left (-1,0), Up (0,-1)
        while queue:
            cur = queue.popleft()
            if cur == goal_idx:
                found = True
                break
            cx = cur % width
            cy = cur // width

            if cx + 1 < width:
                n = cur + 1
                if visited[n] != stamp and grid[n] == 46:
                    visited[n] = stamp
                    parent[n] = cur
                    queue.append(n)
            if cy + 1 < height:
                n = cur + width
                if visited[n] != stamp and grid[n] == 46:
                    visited[n] = stamp
                    parent[n] = cur
                    queue.append(n)
            if cx > 0:
                n = cur - 1
                if visited[n] != stamp and grid[n] == 46:
                    visited[n] = stamp
                    parent[n] = cur
                    queue.append(n)
            if cy > 0:
                n = cur - width
                if visited[n] != stamp and grid[n] == 46:
                    visited[n] = stamp
                    parent[n] = cur
                    queue.append(n)

        path_buf = self.path_buf
        path_buf.clear()
        if not found:
            return False, 0

        node = goal_idx
        while node != -1:
            path_buf.append(node)
            node = parent[node]
        path_buf.reverse()
        return True, len(path_buf) - 1


def solve_protocol_json(raw: str) -> dict[str, Any]:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Input JSON must be an object.")
    for field in ("width", "height", "grid", "start", "goal"):
        if field not in data:
            raise ValueError(f"Missing required field: {field}")
    width = data["width"]
    height = data["height"]
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer.")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer.")
    grid = data["grid"]
    if not isinstance(grid, list) or len(grid) != height:
        raise ValueError(f"grid must have exactly {height} rows.")
    for y, row in enumerate(grid):
        if not isinstance(row, str) or len(row) != width:
            raise ValueError(f"grid row {y} must have length {width}.")
        for ch in row:
            if ch not in (".", "#"):
                raise ValueError(f"Invalid grid symbol {ch!r} at row {y}.")
    for name in ("start", "goal"):
        pt = data[name]
        if (
            not isinstance(pt, list)
            or len(pt) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in pt)
        ):
            raise ValueError(f"{name} must be a [x, y] pair of integers.")
        if not (0 <= pt[0] < width and 0 <= pt[1] < height):
            raise ValueError(f"{name} is out of bounds.")

    sx, sy = data["start"][0], data["start"][1]
    gx, gy = data["goal"][0], data["goal"][1]
    flat = "".join(grid).encode("ascii")

    ws = BfsWorkspace(width * height)
    found, path_length = ws.solve(width, height, flat, sx, sy, gx, gy)
    if not found:
        return {"found": False, "path": [], "path_length": 0}
    path = [[idx % width, idx // width] for idx in ws.path_buf]
    return {"found": True, "path": path, "path_length": path_length}


def load_rush_batch(path: Path) -> list[tuple[int, int, int, int, int, int, bytes]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    count = int(lines[0])
    mazes = []
    max_cells = 0
    for i in range(count):
        parts = lines[1 + 2 * i].split()
        w, h, sx, sy, gx, gy = map(int, parts[:6])
        grid_bytes = lines[2 + 2 * i].encode("ascii")
        if len(grid_bytes) != w * h:
            raise ValueError(f"Maze {i}: expected {w*h} bytes, got {len(grid_bytes)}")
        if w * h > max_cells:
            max_cells = w * h
        mazes.append((w, h, sx, sy, gx, gy, grid_bytes))
    return mazes


def run_batch(
    batch_path: Path,
    mode: str,
    warmup: int,
    reps: int,
    budget_ms: int,
) -> dict[str, Any]:
    mazes = load_rush_batch(batch_path)
    if not mazes:
        raise ValueError("Empty batch.")
    max_cells = max(w * h for w, h, _, _, _, _, _ in mazes)
    ws = BfsWorkspace(max_cells)
    n_mazes = len(mazes)

    if mode == "race":
        for _ in range(warmup):
            for w, h, sx, sy, gx, gy, grid in mazes:
                ws.solve(w, h, grid, sx, sy, gx, gy)

        rep_ns: list[int] = []
        found_count = 0
        checksum = 0
        for _ in range(reps):
            fc = 0
            cs = 0
            t0 = time.perf_counter_ns()
            for w, h, sx, sy, gx, gy, grid in mazes:
                found, length = ws.solve(w, h, grid, sx, sy, gx, gy)
                if found:
                    fc += 1
                    cs += length
            t1 = time.perf_counter_ns()
            rep_ns.append(t1 - t0)
            found_count = fc
            checksum = cs

        total_ns = sum(rep_ns)
        sorted_ns = sorted(rep_ns)
        mid = len(sorted_ns) // 2
        median_ns = (
            sorted_ns[mid]
            if len(sorted_ns) % 2 == 1
            else (sorted_ns[mid - 1] + sorted_ns[mid]) // 2
        )
        mean_ns = total_ns / len(rep_ns)
        mazes_per_sec = (n_mazes * len(rep_ns)) / (total_ns / 1e9) if total_ns > 0 else 0.0

        return {
            "engine": "python",
            "mode": "race",
            "mazes_per_rep": n_mazes,
            "warmup": warmup,
            "reps": reps,
            "rep_ns": rep_ns,
            "total_ns": total_ns,
            "mean_ns": round(mean_ns),
            "median_ns": median_ns,
            "completed_mazes": n_mazes * reps,
            "throughput_mazes_per_sec": round(mazes_per_sec, 2),
            "found_count_per_rep": found_count,
            "path_length_sum_per_rep": checksum,
        }

    if mode == "blink":
        for _ in range(warmup):
            for w, h, sx, sy, gx, gy, grid in mazes:
                ws.solve(w, h, grid, sx, sy, gx, gy)

        budget_ns = budget_ms * 1_000_000
        completed = 0
        found_total = 0
        checksum = 0
        idx = 0
        t0 = time.perf_counter_ns()
        while True:
            w, h, sx, sy, gx, gy, grid = mazes[idx]
            found, length = ws.solve(w, h, grid, sx, sy, gx, gy)
            if found:
                found_total += 1
                checksum += length
            completed += 1
            idx += 1
            if idx == n_mazes:
                idx = 0
            now = time.perf_counter_ns()
            if now - t0 >= budget_ns:
                elapsed_ns = now - t0
                break

        throughput = completed / (elapsed_ns / 1e9) if elapsed_ns > 0 else 0.0
        return {
            "engine": "python",
            "mode": "blink",
            "budget_ms": budget_ms,
            "completed_mazes": completed,
            "elapsed_ns": elapsed_ns,
            "throughput_mazes_per_sec": round(throughput, 2),
            "found_total": found_total,
            "path_length_sum": checksum,
        }

    raise ValueError(f"Unknown mode: {mode}")


def main() -> None:
    parser = argparse.ArgumentParser(description="BLOOD RUSH Python BFS solver")
    parser.add_argument("--batch", type=Path, default=None)
    parser.add_argument("--mode", choices=("race", "blink"), default="race")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--reps", type=int, default=15)
    parser.add_argument("--budget-ms", type=int, default=200)
    args = parser.parse_args()

    if args.batch is not None:
        result = run_batch(args.batch, args.mode, args.warmup, args.reps, args.budget_ms)
        sys.stdout.write(json.dumps(result) + "\n")
        return

    raw = sys.stdin.read()
    sol = solve_protocol_json(raw)
    sys.stdout.write(json.dumps(sol) + "\n")


if __name__ == "__main__":
    main()
