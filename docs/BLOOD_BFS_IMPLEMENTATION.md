# Blood BFS Grid Solver Implementation (Stage 3)

> **Compiler:** `blood 0.0.30 (#29ac5249, store vintage #0a10e4f8)` on Windows 11 x86-64
> **Primary Solver:** [`engines/blood/main.blood`](../engines/blood/main.blood)
> **Data-Structure Study:** [`experiments/blood/14_bfs_data_structures/main.blood`](../experiments/blood/14_bfs_data_structures/main.blood)

---

## 1. Audit Findings Before Stage 3 Hardening

Inspecting [`engines/blood/main.blood`](../engines/blood/main.blood) against [`ENGINE_PROTOCOL_V1.md`](../core/protocol/ENGINE_PROTOCOL_V1.md) surfaced three gaps that were fixed in Stage 3:
1. **Missing strict validation in `run_protocol()`:** Dimensions (`width > 0`, `height > 0`), row counts, row widths, grid symbols (`.` / `#` only), `start`/`goal` tuple lengths, and endpoint bounds were not validated prior to indexing `m.grid[start_idx]`.
2. **No `visited_count` tracking:** Added `visited_count` inside `SolveResult` (plus `@derive(Copy)`, clearing the last `blood lint` advice so `blood lint` now reports **`0` findings**). Protocol JSON output remains strictly `{found, path, path_length}`.
3. **Missing negative & edge-case tests:** Added straight-line, canonical multi-path, obstacle-heavy winding corridor, invalid-input, and malformed-JSON unit tests (`9/9` native tests passing).

---

## 2. How Blood Handles a Real BFS Implementation

- **JSON input:** Zero-dependency `@derive(std.Json)` (`std.json.decode<MazeInput>(raw)?`) parses the entire `ENGINE_PROTOCOL_V1` object in one line.
- **Validation:** `validate_maze_input(inp: MazeInput) -> Maze fails { std.Malformed }` checks dimensions, row counts/lengths, allowed ASCII bytes, endpoint lengths, and bounds before constructing flat row-major `Vec<u8>`.
- **Output:** `std.json.Writer` emits `{found, path, path_length}`, statically enforcing balanced nesting via `requires w.depth == 0`.
- **Canonical BFS rules:** 4-directional movement only, neighbor order **Right (+1, 0), Down (0, +1), Left (-1, 0), Up (0, -1)**, flat FIFO queue, generation-stamped `visited` array, `parent` array (`-1` sentinel), full in-place path reversal.
- **Zero-allocation hot loop:** Verified with `std.perf.heap_allocs()` in unit tests (`a1 == a0`).

---

## 3. Data-Structure Investigation (Real 100-Maze 50×50 Workload)

Experiment: [`experiments/blood/14_bfs_data_structures/main.blood`](../experiments/blood/14_bfs_data_structures/main.blood)  
Workload: `benchmarks/workloads/batch_50x50_100.rush` (`20` reps × `100` mazes = **`2,000` full 50×50 BFS solves**, `3` warm-up reps, `blood run --release`).

| Variant | Queue | Visited | Parent | Total Time (2,000 solves) | µs / maze | Timed Allocs | Found / Path Sum / Explored |
|---|---|---|---|---:|---:|---:|---|
| **E** | Fixed `[u64; 2500]` | `[u32; 2500]` stamped | `[i32; 2500]` | **41.251 ms** | 20.63 | 0 | `70 / 6960 / 148356` |
| **C** | Flat `Vec<u32>` | `Vec<u32>` stamped | `Vec<i32>` | **41.806 ms** | 20.90 | 0 | `70 / 6960 / 148356` |
| **D** | Flat `Vec<u64>` | `Vec<u8>` cleared/maze | `Vec<i32>` | **42.304 ms** | 21.15 | 0 | `70 / 6960 / 148356` |
| **A** | Flat `Vec<u64>` | `Vec<u32>` stamped | `Vec<i32>` | **43.512 ms** | 21.76 | 0 | `70 / 6960 / 148356` |
| **B** | `std.VecDeque<u64>` | `Vec<u32>` stamped | `Vec<i32>` | **48.350 ms** | 24.18 | 0 | `70 / 6960 / 148356` |

### Why Did Flat `Vec` Beat `std.VecDeque`? (Inspected via `blood show`)

Running `blood show std.VecDeque.pop_front std.VecDeque.push_back` revealed that **`std.VecDeque` in Blood `0.0.30` is NOT a circular ring buffer — it is a two-stack deque** (`d.ends[0]` and `d.ends[1]`):

```blood
// std/vec/deque.blood
pub fn std.VecDeque.pop_front<T>(mut d: std.VecDeque<T>) -> Option<T> {
    if d.ends[0].len() > 0 {
        return Option<T>.Some(d.ends[0].pop())
    }
    vd_pop_empty<T>(mut d, 1, 0, VD_MODE_TO_FRONT)
}
```

- **In the synthetic microbenchmark (`exp12`):** Pushing `2,500` items then popping `2,500` items triggered a full stack transfer/rebalance between `d.ends[1]` and `d.ends[0]`, making `VecDeque` **3.46× slower** (`507.9 µs` vs `146.8 µs`).
- **In realistic 50×50 BFS (`exp14`):** Grid indexing, neighbor checks, integer division/modulo, and `parent` writes dominate, so `VecDeque` was only **1.11× slower** (`48.35 ms` vs `43.51 ms`, **11.1%**) — a concrete reminder not to extrapolate microbenchmark ratios directly to real workloads!
- **Cache-footprint insight:** `Vec<u8>` cleared per maze (`42.30 ms`) and `Vec<u32>` queue (`41.81 ms`) both edged out `Vec<u64>` + stamped `Vec<u32>` (`43.51 ms`) because smaller element widths stay hotter in L1 cache. Fixed-size stack arrays (`E`, `41.25 ms`) were fastest overall but limit grid size at compile time (`2,500` cells max), so `Vec` remains the right general-purpose choice for `ENGINE_PROTOCOL_V1`.

*(Note: `exp14` did not reverse `path_buf` into a coordinate list during timing, which is why its `20.6–24.2 µs/maze` differs slightly from `engines/blood/bfs_solver.exe` Race Mode's `~22.6 µs/maze`.)*

---

## 4. Verification & Cross-Language Parity

### Native Blood Tests (`engines/blood`)
- `blood test`: **`9/9` passed** (reachable, straight-line, canonical multi-path, obstacle-heavy corridor, unreachable, start==goal, invalid coords/symbols/dims, malformed JSON, zero-alloc hot loop).
- `blood check`: **`ok: check`**.
- `blood lint`: **`ok: 0 lint findings`**.
- `blood build -o bfs_solver.exe`: built cleanly.

### Blood vs Python Cross-Check (`101` mazes: `seed=42` + `batch_50x50_100`)
- Solvable: `71` · Unsolvable: `30`
- Reachability match: **`101 / 101`**
- Shortest path length match: **`101 / 101`**
- Exact path sequence match: **`101 / 101`**
- Total explored nodes match (`100`-maze batch): **`148,356 == 148,356`**

### CLI Negative Error-Handling Checks (`engines/blood/bfs_solver.exe`)
| Case | Exit Code | `stderr` |
|---|---:|---|
| `oob_start` (`[5, 0]` on `2×2`) | 1 | `Malformed input` |
| `bad_symbol` (`".X"`) | 1 | `Malformed input` |
| `bad_row_len` (`".."` for `width=3`) | 1 | `Malformed input` |
| `zero_width` (`width=0`) | 1 | `Malformed input` |
| `malformed_json` (`"{not valid json"`) | 1 | `JSON parse error` |

---

## 5. Remaining Issues / Notes
- `load_rush_batch()` validates line/part counts and grid length, though protocol-level symbol/coordinate checks currently focus on `run_protocol()`.
- `std.Vec` indexing and `cur / width` still use default checked overflow/bounds; optional `@overflow(wrap)` or precomputed `cx`/`cy` coordinates were not applied to keep the solver faithful to the shared cross-language baseline.
