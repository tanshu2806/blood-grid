# ALGO RUSH - Maze Generator Specification v1

## Purpose

Generate deterministic maze workloads shared by all language engines.

## Default Configuration

- Width: 50
- Height: 50
- Obstacle density: 2800 basis points (28%)
- Start: [0, 0]
- Goal: [49, 49]
- Random generator: SplitMix64
- Grid symbols: . and #

## Generation Rules

1. Normalize the supplied integer seed to unsigned 64-bit arithmetic.
2. Initialize SplitMix64 state with the normalized seed.
3. For each generated value:
   - Add 0x9E3779B97F4A7C15 to the state, modulo 2^64.
   - Apply the standard SplitMix64 mixing operations:
     - (z XOR (z >> 30)) * 0xBF58476D1CE4E5B9, modulo 2^64.
     - (z XOR (z >> 27)) * 0x94D049BB133111EB, modulo 2^64.
     - z XOR (z >> 31).
4. Generate one value for every cell in row-major order, including start and goal.
5. Extract the upper 53 bits: r = next_u64() >> 11.
6. Calculate threshold = floor((2^53 * obstacle_density_basis_points) / 10000).
7. A cell is blocked when r < threshold.
8. After generating the entire grid, force start and goal to be walkable.
9. Do not force connectivity between start and goal.
10. Preserve the generated grid exactly when serializing it.

All arithmetic in SplitMix64 must use unsigned 64-bit wraparound.

## Reproducibility

- Same seed and configuration must produce identical grids.
- Generator implementation and version must be recorded.
- Each workload must be serialized once and reused by every engine.
- Engines must not generate or modify their own workloads.

## Output

Each maze must follow ENGINE_PROTOCOL_V1.md.

## Validation

The generator must validate:
- Positive dimensions.
- Valid obstacle density between 0 and 10000 basis points, inclusive.
- Start and goal are within bounds.
- Grid dimensions match the configured dimensions.
- Only valid grid symbols are generated.
- Start and goal are walkable.

## Benchmark Fairness

- All engines receive byte-identical input files.
- Solvable and unsolvable mazes are both valid workloads.
- Correctness tests are separate from performance measurements.
- Generator execution time is excluded from solver execution time.


