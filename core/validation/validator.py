"""Central validator for ALGO RUSH / BLOOD RUSH ENGINE_PROTOCOL_V1."""

from __future__ import annotations

from collections import deque
from typing import Any

# Canonical 4-direction neighbor order shared across ALL languages:
# Right (+1, 0), Down (0, +1), Left (-1, 0), Up (0, -1)
DIRECTIONS: tuple[tuple[int, int], ...] = ((1, 0), (0, 1), (-1, 0), (0, -1))


def validate_maze(maze: dict[str, Any]) -> None:
    """Validate an input maze dictionary against ENGINE_PROTOCOL_V1."""
    required = ("width", "height", "grid", "start", "goal")
    for field in required:
        if field not in maze:
            raise ValueError(f"Missing required maze field: {field}")

    width = maze["width"]
    height = maze["height"]
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer.")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer.")

    grid = maze["grid"]
    if not isinstance(grid, list) or len(grid) != height:
        raise ValueError(f"grid must have exactly {height} rows.")

    for y, row in enumerate(grid):
        if not isinstance(row, str) or len(row) != width:
            raise ValueError(f"grid row {y} must be a string of length {width}.")
        for x, ch in enumerate(row):
            if ch not in (".", "#"):
                raise ValueError(f"Invalid grid symbol {ch!r} at ({x}, {y}).")

    for name in ("start", "goal"):
        pt = maze[name]
        if (
            not isinstance(pt, list)
            or len(pt) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in pt)
        ):
            raise ValueError(f"{name} must be a [x, y] list of integers.")
        x, y = pt
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"{name} ({x}, {y}) is out of bounds.")


def reference_bfs(maze: dict[str, Any]) -> tuple[bool, list[list[int]], list[list[int]]]:
    """Reference BFS returning (found, path, explored_order)."""
    validate_maze(maze)

    width = maze["width"]
    height = maze["height"]
    grid = maze["grid"]
    sx, sy = maze["start"]
    gx, gy = maze["goal"]

    if grid[sy][sx] == "#" or grid[gy][gx] == "#":
        return False, [], []

    if sx == gx and sy == gy:
        return True, [[sx, sy]], [[sx, sy]]

    size = width * height
    visited = bytearray(size)
    parent = [-1] * size
    start_idx = sy * width + sx
    goal_idx = gy * width + gx

    visited[start_idx] = 1
    queue: deque[int] = deque([start_idx])
    explored: list[list[int]] = []

    found = False
    while queue:
        cur = queue.popleft()
        cx = cur % width
        cy = cur // width
        explored.append([cx, cy])

        if cur == goal_idx:
            found = True
            break

        for dx, dy in DIRECTIONS:
            nx = cx + dx
            ny = cy + dy
            if 0 <= nx < width and 0 <= ny < height:
                nidx = ny * width + nx
                if not visited[nidx] and grid[ny][nx] == ".":
                    visited[nidx] = 1
                    parent[nidx] = cur
                    queue.append(nidx)

    if not found:
        return False, [], explored

    path: list[list[int]] = []
    node = goal_idx
    while node != -1:
        path.append([node % width, node // width])
        node = parent[node]
    path.reverse()
    return True, path, explored


def validate_solution(
    maze: dict[str, Any],
    solution: dict[str, Any],
    *,
    check_optimal: bool = True,
) -> dict[str, Any]:
    """Validate an engine solution dictionary against ENGINE_PROTOCOL_V1.

    Raises ValueError on any violation. Returns summary info on success.
    """
    validate_maze(maze)

    for field in ("found", "path", "path_length"):
        if field not in solution:
            raise ValueError(f"Missing required solution field: {field}")

    found = solution["found"]
    path = solution["path"]
    path_length = solution["path_length"]

    if not isinstance(found, bool):
        raise ValueError("found must be a boolean.")
    if not isinstance(path, list):
        raise ValueError("path must be a list.")
    if isinstance(path_length, bool) or not isinstance(path_length, int):
        raise ValueError("path_length must be an integer.")

    width = maze["width"]
    height = maze["height"]
    grid = maze["grid"]
    start = maze["start"]
    goal = maze["goal"]

    if not found:
        if path != []:
            raise ValueError("When found is false, path must be empty.")
        if path_length != 0:
            raise ValueError("When found is false, path_length must be 0.")
        if check_optimal:
            ref_found, _, _ = reference_bfs(maze)
            if ref_found:
                raise ValueError("Engine reported unreachable, but a valid path exists.")
        return {"found": False, "path_length": 0, "optimal": True}

    if len(path) == 0:
        raise ValueError("When found is true, path cannot be empty.")
    if path_length != len(path) - 1:
        raise ValueError(
            f"path_length ({path_length}) must equal len(path) - 1 ({len(path) - 1})."
        )

    for i, coord in enumerate(path):
        if (
            not isinstance(coord, list)
            or len(coord) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in coord)
        ):
            raise ValueError(f"path[{i}] must be a [x, y] list of integers.")
        x, y = coord
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"path[{i}] = ({x}, {y}) is out of bounds.")
        if grid[y][x] != ".":
            raise ValueError(f"path[{i}] = ({x}, {y}) is blocked.")
        if i > 0:
            px, py = path[i - 1]
            if abs(x - px) + abs(y - py) != 1:
                raise ValueError(
                    f"Non-adjacent step from ({px}, {py}) to ({x}, {y}) at index {i}."
                )

    if path[0] != start:
        raise ValueError(f"path[0] ({path[0]}) does not match start ({start}).")
    if path[-1] != goal:
        raise ValueError(f"path[-1] ({path[-1]}) does not match goal ({goal}).")

    if check_optimal:
        ref_found, ref_path, _ = reference_bfs(maze)
        if not ref_found:
            raise ValueError("Engine reported a path, but reference BFS found none.")
        expected_len = len(ref_path) - 1
        if path_length != expected_len:
            raise ValueError(
                f"Suboptimal path: got length {path_length}, optimal is {expected_len}."
            )

    return {"found": True, "path_length": path_length, "optimal": True}
