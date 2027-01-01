# Benchmark Methodology (Stage 5)

> **Important Disclaimer:** Blood Rush is an exploratory **programming-language research laboratory**, **not** a comprehensive language benchmark. All findings apply strictly to the 50×50 deterministic BFS workload, build configurations, and hardware documented below.

## Hardware & Operating System

| Component | Value |
|---|---|
| OS | Microsoft Windows 11 Home Single Language (`10.0.26300`, 64-bit) |
| CPU | AMD Ryzen 7 7435HS (8 cores / 16 logical processors) |
| Architecture | AMD64 / x86-64 |

## Compiler Versions & Build Configurations

| Engine | Compiler / Runtime Version | Exact Build Command / Flags | Target Arch | Overflow Semantics |
|---|---|---|---|---|
| **Blood** | `blood 0.0.30 (#29ac5249, store vintage #0a10e4f8)` | `blood build -o bfs_solver.exe` (default release) | `x86-64-v3` (Blood default) | **Checked** (`@overflow(trap)` default) |
| **C++** | `clang version 23.1.7` (`x86_64-pc-windows-msvc`) | `clang++ -O3 -std=c++20 -march=native` | `native` | Unsigned wrap / signed UB |
| **Rust** | `rustc 1.101.0 (4fe83d837 2026-12-22)` | `rustc -C opt-level=3 -C target-cpu=native` | `native` | Disabled (release default) |
| **Rust (checked)** | `rustc 1.101.0 (4fe83d837 2026-12-22)` | `rustc -C opt-level=3 -C target-cpu=native -C overflow-checks=yes` | `native` | **Checked** |
| **Python** | `Python 3.13.9` (CPython / Anaconda) | `python engines/python/bfs_solver.py` | Host CPU (bytecode) | Arbitrary precision |

> **Target Architecture Note:** Blood defaults to `x86-64-v3` (AVX2) rather than `-march=native`. A separate Stage-0 check (`BLOOD_CPU=native --opt 3`) yielded nearly identical scalar BFS timing (`3.271 ms` vs `3.283 ms` on that earlier run). All unavoidable differences (overflow mode, target arch, Python boxed integers) are explicitly disclosed rather than hidden.

## Canonical Workloads

| Dataset | File | SHA-256 | Config | Solvable / Unsolvable |
|---|---|---|---|---|
| **100-Maze Batch (JSON)** | `benchmarks/workloads/batch_50x50_100.json` | `10456b50bbbedb13ebb4263b98d922b744138a410944f485011ef1df569f4f5f` | `50×50`, `splitmix64-v1`, seeds `1000..1099`, `2800 bps` | `70 / 30` (`path_sum = 6960`) |
| **100-Maze Batch (Flat)** | `benchmarks/workloads/batch_50x50_100.rush` | `bfa968897d27a0915838910725ed9a24d745cd6bf0d971e8f152163fa8f12e1d` | Identical 100 mazes in compact text format | `70 / 30` (`path_sum = 6960`) |
| **Standalone Maze** | `benchmarks/workloads/maze_50_seed42.json` | `52a55200d016b41a8ad193e24ca0ef53b971110ad1bc2c0d62721f764a110177` | `50×50`, `splitmix64-v1`, seed `42`, `2800 bps` | `1 / 0` (`path_length = 98`) |

The harness verifies SHA-256 hashes against `batch_50x50_100.manifest.json` **before** executing any benchmark.

## Timing Boundaries (Strictly Separated)

### A. `solver_only` Timing Category
- **Includes:** BFS traversal + `parent[]` path reconstruction across the 100 pre-loaded mazes.
- **Excludes:** Process startup, file loading, JSON parsing, workload generation, serialization, stdout output.
- **Timers:** Blood `std.perf.now_ns()`, Rust `std::time::Instant::now()`, C++ `std::chrono::steady_clock::now()`, Python `time.perf_counter_ns()`.
- **Anti-DCE:** Every maze returns `(found, path_length)` accumulated into an observable checksum verified against `70/6960` (plus `black_box` on warm-up).

### B. `end_to_end` Timing Category
- **Includes:** Full subprocess spawn, stdin JSON write, parsing, strict input validation, BFS, JSON serialization, stdout read.
- **Measured separately** via `time.perf_counter_ns()` around `subprocess.run(...)` on `maze_50_seed42.json`.

## Benchmark Modes & Execution Schedule

Implemented in [`scripts/stage5_benchmark.py`](../scripts/stage5_benchmark.py):
- **Interleaved ABBA ordering:** Odd rounds run `[blood, cpp, rust, rust_checked, python]`; even rounds run reversed, reducing thermal/boost-clock bias.
- **Solver-Only RACE Mode:** `5` warm-up passes per process, `5` ABBA rounds × `10` reps/round = **`50` timed repetitions per engine** (`5,000` full 50×50 solves/engine). **Median** is the primary comparison metric; mean, min, max, stdev, and throughput are also reported.
- **Solver-Only BLINK Mode:** Fixed **`200 ms`** budget, `5` warm-up passes, `5` ABBA rounds per engine. **Recycling policy:** cyclic wrap from maze index `99` → `0` over the canonical 100-maze pool.
- **End-to-End Single-Shot RACE:** `10` interleaved reps per engine on `maze_50_seed42.json`.
- **End-to-End BLINK:** `200 ms` loop spawning single-shot protocol processes (`3` interleaved rounds per engine).

## Versioning & Artifact Preservation
Results are written to timestamped files under `benchmarks/results/stage5_<YYYYMMDDTHHMMSSZ>.{json,csv}` without overwriting previous runs or modifying `frontend/`.

## Known Limitations
1. Single L1/L2-cache-resident algorithm (`50×50` BFS); results do not generalize to large graphs, I/O-bound workloads, or multi-threaded workloads.
2. Laptop CPU frequency scaling caused baseline shifts between runs (~`3.2 ms` in an earlier sequential run vs `~2.1–2.2 ms` in the uncontended ABBA Stage 5 run).
3. `blood` (`x86-64-v3`) differs slightly in target flag from `cpp`/`rust` (`native`), and integer queue widths differ (`u64` in Blood, `int` in C++, `usize` in Rust).
4. Blood `0.0.30` is early pre-alpha with experimental Windows support.
