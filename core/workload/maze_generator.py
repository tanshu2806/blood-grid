import argparse
import json
from pathlib import Path
from typing import Any

MASK_64 = (1 << 64) - 1
GOLDEN_GAMMA = 0x9E3779B97F4A7C15
MIX_1 = 0xBF58476D1CE4E5B9
MIX_2 = 0x94D049BB133111EB
GENERATOR_VERSION = "splitmix64-v1"


class SplitMix64:
    """Deterministic SplitMix64 pseudorandom number generator."""

    def __init__(self, seed: int) -> None:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise TypeError("Seed must be an integer.")

        self.state = seed & MASK_64

    def next_u64(self) -> int:
        self.state = (self.state + GOLDEN_GAMMA) & MASK_64
        z = self.state

        z = ((z ^ (z >> 30)) * MIX_1) & MASK_64
        z = ((z ^ (z >> 27)) * MIX_2) & MASK_64
        z = z ^ (z >> 31)

        return z & MASK_64


def generate_maze(
    width: int = 50,
    height: int = 50,
    seed: int = 42,
    obstacle_density_basis_points: int = 2800,
    start: tuple[int, int] | None = None,
    goal: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Generate a deterministic maze following MAZE_GENERATOR_SPEC_V1."""

    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("Width must be a positive integer.")

    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("Height must be a positive integer.")

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("Seed must be an integer.")

    if (
        isinstance(obstacle_density_basis_points, bool)
        or not isinstance(obstacle_density_basis_points, int)
        or not 0 <= obstacle_density_basis_points <= 10000
    ):
        raise ValueError(
            "Obstacle density must be an integer between 0 and 10000 basis points."
        )

    if start is None:
        start = (0, 0)

    if goal is None:
        goal = (width - 1, height - 1)

    for name, point in (("start", start), ("goal", goal)):
        if (
            not isinstance(point, (tuple, list))
            or len(point) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in point)
        ):
            raise ValueError(f"{name} must contain exactly two integer coordinates.")

        x, y = point
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"{name} coordinate is outside the grid.")

    rng = SplitMix64(seed)

    threshold = (
        (1 << 53) * obstacle_density_basis_points
    ) // 10000

    grid: list[str] = []

    for y in range(height):
        row: list[str] = []

        for x in range(width):
            random_value = rng.next_u64() >> 11
            cell = "#" if random_value < threshold else "."
            row.append(cell)

        grid.append("".join(row))

    # Force both endpoints to be walkable after generating every cell.
    start_x, start_y = start
    goal_x, goal_y = goal

    start_row = list(grid[start_y])
    start_row[start_x] = "."
    grid[start_y] = "".join(start_row)

    goal_row = list(grid[goal_y])
    goal_row[goal_x] = "."
    grid[goal_y] = "".join(goal_row)

    return {
        "width": width,
        "height": height,
        "seed": seed,
        "grid": grid,
        "start": [start_x, start_y],
        "goal": [goal_x, goal_y],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate deterministic ALGO RUSH maze workloads."
    )

    parser.add_argument("--width", type=int, default=50)
    parser.add_argument("--height", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--density-bps",
        type=int,
        default=2800,
        help="Obstacle density in basis points (2800 = 28%).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Destination JSON file.",
    )

    args = parser.parse_args()

    maze = generate_maze(
        width=args.width,
        height=args.height,
        seed=args.seed,
        obstacle_density_basis_points=args.density_bps,
    )

    payload = {
        "generator": GENERATOR_VERSION,
        **maze,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)

    args.output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )

    print(f"Generated {args.width}x{args.height} maze")
    print(f"Seed: {args.seed}")
    print(f"Obstacle density: {args.density_bps} basis points")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
