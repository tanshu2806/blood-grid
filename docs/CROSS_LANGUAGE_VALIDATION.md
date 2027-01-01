# Cross-Language Compatibility & Validation Report (Stage 4)

> **Runner:** [`scripts/validate_all.py`](../scripts/validate_all.py) (`python -m scripts.validate_all`)
> **Protocol:** [`core/protocol/ENGINE_PROTOCOL_V1.md`](../core/protocol/ENGINE_PROTOCOL_V1.md)
> **Result:** **`TOTAL FAILURES: 0`** across Blood `0.0.30`, Python `3.13.9`, C++ Clang++ `23.1.7`, and Rust `1.101.0`.

---

## 1. Engine Implementation Audit & Fixes

| Engine | Source | Pre-Stage-4 Validation Gaps | Stage-4 Fix |
|---|---|---|---|
| **Blood** | [`engines/blood/main.blood`](../engines/blood/main.blood) | Hardened in Stage 3 (`validate_maze_input`) | None needed — already validated dims, rows, symbols, endpoints, bounds |
| **Python** | [`engines/python/bfs_solver.py`](../engines/python/bfs_solver.py) | `solve_protocol_json` did not validate required keys, dims, row lengths, `.`/`#` symbols, or endpoint bounds | Added strict input validation matching `ENGINE_PROTOCOL_V1` |
| **C++** | [`engines/cpp/bfs_solver.cpp`](../engines/cpp/bfs_solver.cpp) | Did not require `start`/`goal`/`grid` presence, bounds, or `.`/`#` symbols (defaulted missing coords to `0`) | Added `has_start`/`has_goal`/`has_grid`, bounds checks, and symbol checks |
| **Rust** | [`engines/rust/bfs_solver.rs`](../engines/rust/bfs_solver.rs) | Did not require `start`/`goal`/`grid` presence, bounds, or `.`/`#` symbols; negative ints cast `as usize` | Parsed as `i64` first, added presence, non-negative bounds, and symbol checks |

---

## 2. Optimised Build Configurations Verified

| Engine | Compiler Version | Build Command / Flags | Binary | Status |
|---|---|---|---|---|
| **Blood** | `blood 0.0.30 (#29ac5249, store vintage #0a10e4f8)` | `blood build -o bfs_solver.exe` (default release, overflow checks on) | `engines/blood/bfs_solver.exe` | **PASS** |
| **C++** | `clang version 23.1.7` (`x86_64-pc-windows-msvc`) | `clang++ -O3 -std=c++20 -march=native -o engines\cpp\bfs_solver.exe engines\cpp\bfs_solver.cpp` | `engines/cpp/bfs_solver.exe` | **PASS** |
| **Rust** | `rustc 1.101.0 (4fe83d837 2026-12-22)` | `rustc -C opt-level=3 -C target-cpu=native -o engines\rust\bfs_solver.exe engines\rust\bfs_solver.rs` | `engines/rust/bfs_solver.exe` | **PASS** |
| **Rust (checked)** | `rustc 1.101.0 (4fe83d837 2026-12-22)` | `rustc -C opt-level=3 -C target-cpu=native -C overflow-checks=yes -o engines\rust\bfs_solver_checked.exe engines\rust\bfs_solver.rs` | `engines/rust/bfs_solver_checked.exe` | **PASS** |
| **Python** | `Python 3.13.9` (CPython) | Interpreted (`python engines/python/bfs_solver.py`) | n/a | **PASS** |

*Note: No performance rankings are drawn in Stage 4. Startup & JSON parsing differences: Blood uses built-in `@derive(std.Json)` + `std.json.Writer`; Python uses stdlib `json`; C++ and Rust use hand-written zero-dependency recursive-descent parsers.*

---

## 3. Canonical Workloads & The `70` vs `71` Distinction

The standalone maze and 100-maze batch are **two separate datasets**:

| Dataset | File | Size | SHA-256 | Config | Solvable / Unsolvable |
|---|---|---:|---|---|---|
| **Standalone** | `maze_50_seed42.json` | 3,125 B | `52a55200d016b41a8ad193e24ca0ef53b971110ad1bc2c0d62721f764a110177` | `50×50`, `splitmix64-v1`, seed `42`, `2800 bps` | **`1` / `0`** (`path_length = 98`) |
| **100-Maze Batch (JSON)** | `batch_50x50_100.json` | 275,303 B | `10456b50bbbedb13ebb4263b98d922b744138a410944f485011ef1df569f4f5f` | `50×50`, `splitmix64-v1`, seeds `1000..1099`, `2800 bps` | **`70` / `30`** (`path_sum = 6960`) |
| **100-Maze Batch (Flat)** | `batch_50x50_100.rush` | 252,204 B | `bfa968897d27a0915838910725ed9a24d745cd6bf0d971e8f152163fa8f12e1d` | Same 100 mazes in compact text format | **`70` / `30`** (`path_sum = 6960`) |
| **Batch Manifest** | `batch_50x50_100.manifest.json` | 539 B | `edb257fe0d3f5b44ad4f15938bc8511d25d0d9465479f8dcc52676c0b0a21d22` | Metadata + hashes + expected checksums | — |

**Resolution of `71` vs `70`:** Stage 3 combined `maze_50_seed42.json` (`1` solvable) with `batch_50x50_100.json` (`70` solvable) into a single `101`-maze run (`1 + 70 = 71` solvable, `30` unsolvable). Going forward, each dataset is always reported separately (`1/1` for `seed=42`; `70/100` for `batch_50x50_100`).

---

## 4. Actual Cross-Language Test Results (`python -m scripts.validate_all`)

### Positive & Canonical Exact-Path Parity
All 4 engines matched reachability, optimality, path validity, **and exact path coordinates**:
- `1_simple_reachable` (`found=True`, `len=3`): `blood=OK python=OK cpp=OK rust=OK`
- `2_straight_line` (`found=True`, `len=4`): `blood=OK python=OK cpp=OK rust=OK`
- `3_multiple_paths` (`found=True`, `len=6`): `blood=OK python=OK cpp=OK rust=OK`
- `4_obstacle_heavy` (`found=True`, `len=16`): `blood=OK python=OK cpp=OK rust=OK`
- `5_unreachable` (`found=False`, `len=0`): `blood=OK python=OK cpp=OK rust=OK`
- `6_start_equals_goal` (`found=True`, `len=0`): `blood=OK python=OK cpp=OK rust=OK`
- `10_seed42_50x50` (`found=True`, `len=98`): `blood=OK python=OK cpp=OK rust=OK`

### Negative Validation Cases (All Uniformly Rejected with Exit Code `1`)
- `7_zero_width`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `8a_oob_start`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `8b_negative_start`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `8c_missing_goal`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `9a_bad_symbol`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `9b_bad_row_len`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`
- `9c_malformed_json`: `blood=REJECT(1) python=REJECT(1) cpp=REJECT(1) rust=REJECT(1)`

### Full 100-Maze Batch Protocol JSON Parity (`batch_50x50_100.json`)
- `blood`: `exact_match=100/100`, `solvable=70`, `path_sum=6960` — **PASS**
- `python`: `exact_match=100/100`, `solvable=70`, `path_sum=6960` — **PASS**
- `cpp`: `exact_match=100/100`, `solvable=70`, `path_sum=6960` — **PASS**
- `rust`: `exact_match=100/100`, `solvable=70`, `path_sum=6960` — **PASS**

### Full 100-Maze Batch Compact `.rush` Checksum Parity
- `blood`: `solvable=70`, `path_sum=6960` — **PASS**
- `python`: `solvable=70`, `path_sum=6960` — **PASS**
- `cpp`: `solvable=70`, `path_sum=6960` — **PASS**
- `rust`: `solvable=70`, `path_sum=6960` — **PASS**

### Explored Node Count
Verified exact equality on `batch_50x50_100` between Blood (`exp14`: `148,356` across all 5 BFS variants) and Python reference BFS (`batch_50x50_100.manifest.json`: `reference_total_explored = 148,356`).

---

## 5. Remaining Limitations
- Batch `.rush` loaders assume well-formed canonical workload files verified by SHA-256 hash; full validation of arbitrary external inputs runs in protocol JSON mode.
- Older `maze_50_seed42_cpp.json` and `maze_50_seed42_rust.json` remain preserved for generator-comparison tests (`tests/compare_generators.py`) and differ only in formatting/line endings.
- C++/Rust batch runners do not currently expose `explored_count` in their JSON batch summary (only Blood `exp14` and Python `validator.py` report exact total explored nodes).
