(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.BloodRushReplay = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Canonical neighbor order shared with Blood, Rust, C++, and Python solvers.
  const CANONICAL_DIRS = [
    [1, 0],  // Right
    [0, 1],  // Down
    [-1, 0], // Left
    [0, -1], // Up
  ];

  // Optional alternate order for Overlay Comparison demos (still valid 4-dir BFS).
  const ALT_DIRS = [
    [0, 1],  // Down
    [1, 0],  // Right
    [0, -1], // Up
    [-1, 0], // Left
  ];

  function validateMaze(maze) {
    if (!maze || typeof maze !== "object") {
      throw new Error("Maze must be an object.");
    }
    const { width, height, grid, start, goal } = maze;
    if (!Number.isInteger(width) || width <= 0 || !Number.isInteger(height) || height <= 0) {
      throw new Error("Maze dimensions must be positive integers.");
    }
    if (!Array.isArray(grid) || grid.length !== height) {
      throw new Error(`Maze grid must have exactly ${height} rows.`);
    }
    for (let y = 0; y < height; y++) {
      const row = grid[y];
      if (typeof row !== "string" || row.length !== width) {
        throw new Error(`Grid row ${y} must be a string of length ${width}.`);
      }
      for (let x = 0; x < width; x++) {
        const ch = row[x];
        if (ch !== "." && ch !== "#") {
          throw new Error(`Invalid grid symbol '${ch}' at (${x}, ${y}).`);
        }
      }
    }
    for (const [name, pt] of [["start", start], ["goal", goal]]) {
      if (!Array.isArray(pt) || pt.length !== 2 || !Number.isInteger(pt[0]) || !Number.isInteger(pt[1])) {
        throw new Error(`${name} must be a [x, y] integer pair.`);
      }
      if (pt[0] < 0 || pt[0] >= width || pt[1] < 0 || pt[1] >= height) {
        throw new Error(`${name} (${pt[0]}, ${pt[1]}) is out of bounds.`);
      }
    }
  }

  /**
   * Run deterministic BFS replay over a maze and return structured visualization events.
   * Events: discover, visit, goal, path, complete, fail.
   */
  function runBfsReplay(maze, options = {}) {
    validateMaze(maze);
    const dirs = options.order === "alt" ? ALT_DIRS : CANONICAL_DIRS;
    const { width, height, grid, start, goal } = maze;
    const [sx, sy] = start;
    const [gx, gy] = goal;
    const size = width * height;
    const startIdx = sy * width + sx;
    const goalIdx = gy * width + gx;

    const events = [];
    const visitedOrder = [];
    const discoveredOrder = [];

    if (grid[sy][sx] === "#" || grid[gy][gx] === "#") {
      events.push({ type: "fail", reason: "blocked_endpoint" });
      return {
        found: false,
        path: [],
        pathLength: 0,
        order: options.order === "alt" ? "alt" : "canonical",
        visitedOrder,
        discoveredOrder,
        events,
      };
    }

    if (startIdx === goalIdx) {
      discoveredOrder.push([sx, sy]);
      events.push({ type: "discover", x: sx, y: sy, idx: startIdx });
      visitedOrder.push([sx, sy]);
      events.push({ type: "visit", x: sx, y: sy, idx: startIdx });
      events.push({ type: "goal", x: gx, y: gy, idx: goalIdx });
      const path = [[sx, sy]];
      events.push({ type: "path", path });
      events.push({ type: "complete", found: true, pathLength: 0, visitedCount: 1, discoveredCount: 1 });
      return {
        found: true,
        path,
        pathLength: 0,
        order: options.order === "alt" ? "alt" : "canonical",
        visitedOrder,
        discoveredOrder,
        events,
      };
    }

    const visited = new Uint8Array(size);
    const parent = new Int32Array(size);
    parent.fill(-1);
    const queue = new Int32Array(size);
    let head = 0;
    let tail = 0;

    visited[startIdx] = 1;
    queue[tail++] = startIdx;
    discoveredOrder.push([sx, sy]);
    events.push({ type: "discover", x: sx, y: sy, idx: startIdx });

    let found = false;
    while (head < tail) {
      const cur = queue[head++];
      const cx = cur % width;
      const cy = Math.floor(cur / width);

      visitedOrder.push([cx, cy]);
      events.push({ type: "visit", x: cx, y: cy, idx: cur });

      if (cur === goalIdx) {
        found = true;
        events.push({ type: "goal", x: gx, y: gy, idx: goalIdx });
        break;
      }

      for (let i = 0; i < dirs.length; i++) {
        const nx = cx + dirs[i][0];
        const ny = cy + dirs[i][1];
        if (nx >= 0 && nx < width && ny >= 0 && ny < height) {
          const nidx = ny * width + nx;
          if (!visited[nidx] && grid[ny][nx] === ".") {
            visited[nidx] = 1;
            parent[nidx] = cur;
            queue[tail++] = nidx;
            discoveredOrder.push([nx, ny]);
            events.push({ type: "discover", x: nx, y: ny, idx: nidx });
          }
        }
      }
    }

    if (!found) {
      events.push({ type: "complete", found: false, pathLength: 0, visitedCount: visitedOrder.length, discoveredCount: discoveredOrder.length });
      return {
        found: false,
        path: [],
        pathLength: 0,
        order: options.order === "alt" ? "alt" : "canonical",
        visitedOrder,
        discoveredOrder,
        events,
      };
    }

    const path = [];
    let node = goalIdx;
    while (node !== -1) {
      path.push([node % width, Math.floor(node / width)]);
      node = parent[node];
    }
    path.reverse();

    events.push({ type: "path", path });
    events.push({
      type: "complete",
      found: true,
      pathLength: path.length - 1,
      visitedCount: visitedOrder.length,
      discoveredCount: discoveredOrder.length,
    });

    return {
      found: true,
      path,
      pathLength: path.length - 1,
      order: options.order === "alt" ? "alt" : "canonical",
      visitedOrder,
      discoveredOrder,
      events,
    };
  }

  /**
   * Compute overlap statistics between two replay visited slices up to given cursors.
   */
  function computeOverlap(visitedA, countA, visitedB, countB) {
    const setA = new Set();
    const limitA = Math.min(countA, visitedA.length);
    for (let i = 0; i < limitA; i++) {
      setA.add(`${visitedA[i][0]},${visitedA[i][1]}`);
    }
    let overlap = 0;
    let onlyB = 0;
    const limitB = Math.min(countB, visitedB.length);
    for (let i = 0; i < limitB; i++) {
      const key = `${visitedB[i][0]},${visitedB[i][1]}`;
      if (setA.has(key)) overlap++;
      else onlyB++;
    }
    return {
      onlyA: setA.size - overlap,
      onlyB,
      overlap,
    };
  }

  function pathsEqual(p1, p2) {
    if (!Array.isArray(p1) || !Array.isArray(p2) || p1.length !== p2.length) return false;
    for (let i = 0; i < p1.length; i++) {
      if (p1[i][0] !== p2[i][0] || p1[i][1] !== p2[i][1]) return false;
    }
    return true;
  }

  /**
   * Verify a real native solver response against a canonical replay result.
   */
  function checkParity(replay, nativeResult) {
    if (!nativeResult || nativeResult.error) {
      return { status: "error", detail: nativeResult ? nativeResult.error : "missing result" };
    }
    const foundMatch = Boolean(nativeResult.found) === Boolean(replay.found);
    const lenMatch = Number(nativeResult.path_length) === Number(replay.pathLength);
    const exactPath = pathsEqual(nativeResult.path, replay.path);
    if (!foundMatch) return { status: "mismatch", detail: "reachability mismatch" };
    if (!lenMatch) return { status: "mismatch", detail: `length mismatch (${nativeResult.path_length} vs ${replay.pathLength})` };
    if (exactPath) return { status: "exact", detail: "exact path match" };
    return { status: "optimal_alt", detail: "equal shortest length, different tie-break path" };
  }

  return {
    CANONICAL_DIRS,
    ALT_DIRS,
    validateMaze,
    runBfsReplay,
    computeOverlap,
    pathsEqual,
    checkParity,
  };
});
