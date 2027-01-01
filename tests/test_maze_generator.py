import json
import unittest
from pathlib import Path

from core.workload.maze_generator import (
    GENERATOR_VERSION,
    SplitMix64,
    generate_maze,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VECTOR_FILE = PROJECT_ROOT / "tests" / "reference_vectors" / "splitmix64.json"


class TestSplitMix64(unittest.TestCase):

    def test_reference_vectors(self):
        vectors = json.loads(VECTOR_FILE.read_text(encoding="utf-8-sig"))

        self.assertEqual(vectors["version"], GENERATOR_VERSION)

        for vector in vectors["vectors"]:
            rng = SplitMix64(vector["seed"])

            actual = [
                f"{rng.next_u64():016X}"
                for _ in range(len(vector["outputs"]))
            ]

            self.assertEqual(
                actual,
                vector["outputs"],
                f"Reference vector failed for seed {vector['seed']}",
            )

    def test_seed_normalization(self):
        normal = SplitMix64(42)
        normalized = SplitMix64(42 + (1 << 64))

        self.assertEqual(normal.next_u64(), normalized.next_u64())


class TestMazeGenerator(unittest.TestCase):

    def test_default_dimensions_and_endpoints(self):
        maze = generate_maze()

        self.assertEqual(maze["width"], 50)
        self.assertEqual(maze["height"], 50)
        self.assertEqual(len(maze["grid"]), 50)
        self.assertTrue(all(len(row) == 50 for row in maze["grid"]))
        self.assertEqual(maze["start"], [0, 0])
        self.assertEqual(maze["goal"], [49, 49])
        self.assertEqual(maze["grid"][0][0], ".")
        self.assertEqual(maze["grid"][49][49], ".")

    def test_same_seed_produces_same_maze(self):
        first = generate_maze(seed=42)
        second = generate_maze(seed=42)

        self.assertEqual(first, second)

    def test_different_seeds_produce_different_mazes(self):
        first = generate_maze(seed=42)
        second = generate_maze(seed=43)

        self.assertNotEqual(first["grid"], second["grid"])

    def test_valid_grid_symbols(self):
        maze = generate_maze()

        for row in maze["grid"]:
            self.assertTrue(set(row).issubset({".", "#"}))

    def test_zero_obstacle_density(self):
        maze = generate_maze(
            width=10,
            height=10,
            obstacle_density_basis_points=0,
        )

        self.assertTrue(all(row == "." * 10 for row in maze["grid"]))

    def test_full_obstacle_density_preserves_endpoints(self):
        maze = generate_maze(
            width=10,
            height=10,
            obstacle_density_basis_points=10000,
        )

        self.assertEqual(maze["grid"][0][0], ".")
        self.assertEqual(maze["grid"][9][9], ".")

        blocked = sum(row.count("#") for row in maze["grid"])
        self.assertEqual(blocked, 98)

    def test_invalid_dimensions_are_rejected(self):
        with self.assertRaises(ValueError):
            generate_maze(width=0)

        with self.assertRaises(ValueError):
            generate_maze(height=-1)

    def test_invalid_density_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_maze(obstacle_density_basis_points=10001)

        with self.assertRaises(ValueError):
            generate_maze(obstacle_density_basis_points=-1)

    def test_out_of_bounds_endpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_maze(start=(50, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)

