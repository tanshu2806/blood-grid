# ALGO RUSH - Engine Protocol v1

## Input

Each engine receives one JSON object through standard input.

Required fields:
- width: integer
- height: integer
- seed: integer
- grid: array of strings
- start: [x, y]
- goal: [x, y]

Grid symbols:
- . = walkable
- # = blocked

Coordinates:
- x increases from left to right.
- y increases from top to bottom.
- Grid indexing is grid[y][x].

## Output

Each engine returns one JSON object through standard output.

Required fields:
- found: boolean
- path: array of [x, y] coordinates
- path_length: integer (number of moves, equal to path.length - 1)

If no path exists:
- found = false
- path = []
- path_length = 0

## BFS Rules

- Movement is restricted to four directions.
- Diagonal movement is prohibited.
- Movement cost is one per step.
- The returned path must include start and goal.
- The returned path must be a shortest path.
- If start equals goal, return a path containing only start, with path_length = 0.

## Correctness

The central validator independently checks:
- Output JSON validity.
- Path coordinates are within bounds.
- Start and goal match the input.
- Every path cell is walkable.
- Consecutive coordinates are adjacent.
- Reported path_length equals the number of moves (number of coordinates minus one).
- BFS shortest-path optimality.

## Benchmarking

- Compilation time is recorded separately.
- Process startup and execution are measured separately from solver time.
- Visualization is excluded from timed solver execution.
- All engines receive identical input data.

