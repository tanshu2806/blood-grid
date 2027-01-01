"""Deterministic batch workload generator for BLOOD RUSH benchmarks.

Generates a single shared workload file plus a plain-text compact format
(for fast, uniform, language-agnostic pre-loading into flat memory before timing)
and a manifest recording configuration, seed range, solvability stats, and SHA-256 hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from core.validation.validator import reference_bfs
from core.workload.maze_generator import GENERATOR_VERSION, generate_maze


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_batch(
    output_dir: Path,
    *,
    name: str = "batch_50x50_100",
    count: int = 100,
    width: int = 50,
    height: int = 50,
    base_seed: int = 1000,
    density_bps: int = 2800,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)

    mazes = []
    found_count = 0
    total_path_length = 0
    total_explored = 0

    for i in range(count):
        seed = base_seed + i
        maze = generate_maze(
            width=width,
            height=height,
            seed=seed,
            obstacle_density_basis_points=density_bps,
        )
        found, path, explored = reference_bfs(maze)
        if found:
            found_count += 1
            total_path_length += len(path) - 1
        total_explored += len(explored)
        mazes.append(
            {
                "generator": GENERATOR_VERSION,
                **maze,
            }
        )

    # 1. JSON array workload (for protocol/inspection/UI)
    json_path = output_dir / f"{name}.json"
    json_path.write_text(
        json.dumps(mazes, separators=(",", ":"), ensure_ascii=True) + "\n",
        encoding="utf-8",
    )

    # 2. Compact flat text format (.rush) for uniform, zero-JSON pre-loading
    # Format:
    # Line 1: <count>
    # For each maze:
    #   <width> <height> <sx> <sy> <gx> <gy> <seed>
    #   <flat grid string of length width*height>
    rush_path = output_dir / f"{name}.rush"
    lines = [str(count)]
    for m in mazes:
        sx, sy = m["start"]
        gx, gy = m["goal"]
        lines.append(f"{m['width']} {m['height']} {sx} {sy} {gx} {gy} {m['seed']}")
        lines.append("".join(m["grid"]))
    rush_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    manifest = {
        "name": name,
        "generator": GENERATOR_VERSION,
        "count": count,
        "width": width,
        "height": height,
        "base_seed": base_seed,
        "last_seed": base_seed + count - 1,
        "density_bps": density_bps,
        "solvable_count": found_count,
        "unsolvable_count": count - found_count,
        "expected_found_count": found_count,
        "expected_path_length_sum": total_path_length,
        "reference_total_explored": total_explored,
        "files": {
            json_path.name: sha256_file(json_path),
            rush_path.name: sha256_file(rush_path),
        },
    }

    manifest_path = output_dir / f"{name}.manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate BLOOD RUSH benchmark batch.")
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks/workloads"))
    parser.add_argument("--name", default="batch_50x50_100")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--width", type=int, default=50)
    parser.add_argument("--height", type=int, default=50)
    parser.add_argument("--base-seed", type=int, default=1000)
    parser.add_argument("--density-bps", type=int, default=2800)
    args = parser.parse_args()

    manifest = generate_batch(
        args.output_dir,
        name=args.name,
        count=args.count,
        width=args.width,
        height=args.height,
        base_seed=args.base_seed,
        density_bps=args.density_bps,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
