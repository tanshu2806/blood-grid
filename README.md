# BLOOD RUSH

**An experimental programming-language research laboratory for exploring [Blood](https://blood-lang.org) alongside Rust, C++, and Python using a deterministic 50×50 BFS grid solver.**

> **Not a comprehensive language benchmark.** Blood Rush uses Breadth-First Search on deterministic 50×50 mazes as a shared laboratory to investigate Blood's language design, ownership model, effect system, standard library, tooling, compiler diagnostics, and AI-agent ergonomics.

---

## Why Blood Rush?

[Blood](https://github.com/anomalyco/blood) (`0.0.30`, early pre-alpha) is an intriguing new systems language designed with AI coding agents and rapid verification in mind — featuring compile-time memory safety with no lifetimes, zero-GC buffers, algebraic effects (`needs`/`provide`), built-in `@derive(std.Json)`, refinement preconditions, and offline agent documentation (`blood guide`, `std.sig`).

Rather than reading docs passively, **Blood Rush** implements the exact same algorithm and protocol across four languages and documents every real compiler interaction in [`docs/BLOOD_LANGUAGE_DISCOVERY.md`](docs/BLOOD_LANGUAGE_DISCOVERY.md).

## Key Measured Results (Real Data — Stage 5 ABBA)

Workload: `batch_50x50_100` — **100 deterministic 50×50 mazes** (`splitmix64-v1`, 28% obstacles, seeds `1000..1099`, 70 solvable / 30 unsolvable, checksum `70/6960`).  
Machine: Windows 11 x86-64, AMD Ryzen 7 7435HS.  
Config: 5 interleaved ABBA rounds × 10 reps = **50 timed reps/engine** (`5` warm-up passes), `200 ms` Blink budget.

| Engine | Solver-Only Race Median | Throughput | Solver-Only Blink (200 ms) | Single-Shot E2E (Spawn + JSON) |
|---|---:|---:|---:|---:|
| **Blood 0.0.30** (default release, checked, `x86-64-v3`) | **2.090 ms** | 45,576.2 /s | 9,684 mazes | 8.257 ms |
| **Rust 1.101.0** (`-O3 target-cpu=native`) | **2.185 ms** | 45,107.1 /s | 9,084 mazes | 7.397 ms |
| **C++ Clang++ 23.1.7** (`-O3 -march=native`) | **2.223 ms** | 44,546.1 /s | 8,967 mazes | 7.048 ms |
| **Rust 1.101.0** (`-O3 overflow-checks=yes`) | **2.248 ms** | 43,989.2 /s | 8,876 mazes | 7.461 ms |
| **Python 3.13.9** (CPython) | **67.689 ms** | 1,472.2 /s | 298 mazes | 94.013 ms |

Blood timed runtime telemetry (`std.perf`): **`heap_allocs_timed = 0`**, **`buffer_copies_timed = 0`** across all `5,000` timed Race solves.

> See [`docs/BENCHMARK_METHODOLOGY.md`](docs/BENCHMARK_METHODOLOGY.md) and [`docs/BENCHMARK_RESULTS.md`](docs/BENCHMARK_RESULTS.md) for full variability stats, hashes, and caveats.

## Launch the Interactive Visual Laboratory (Stages 6–8 + Cinema Race Arena)

Includes a unified **Blood-Drop + Maze-Path** dark theme across both the full research lab and the standalone **Cinema Race Arena**:
- **Cinema Race Arena** (`http://127.0.0.1:8765/arena.html`): minimal dual-fighter Race & Blink arena with selectable `28% Canonical` / `35% Dense` / `38% Twisted` SplitMix64-v1 mazes, neon shortest-path replays, proportional `3×3` Blink burst mosaic, playback speed control (`0.1×–4×`), and optional live backend measurement (`Measure live`).
- **Full Lab** (`http://127.0.0.1:8765/`): **Overview**, **Live Visual Race** (Side-by-Side, Overlay Comparison, and 16:9 Presentation Mode with real native solver verification), **Race Mode**, **Blink Mode**, **Maze Lab**, **Benchmark Results**, and **Blood Discovery**.

```powershell
python -m app.server 8765
# Cinema Race Arena: http://127.0.0.1:8765/arena.html
# Full Lab:          http://127.0.0.1:8765/#live-race
```

See [`docs/APP_ARCHITECTURE.md`](docs/APP_ARCHITECTURE.md) and [`docs/STAGE8_VISUAL_RACE_ARCHITECTURE.md`](docs/STAGE8_VISUAL_RACE_ARCHITECTURE.md) for architecture, replay vs native separation, and troubleshooting.

## Screenshots & Release Visuals

| Cinema Race Arena — `38% Twisted` (`1280×780`) | Blink `3×3` Burst Mosaic (`1280×780`) |
|---|---|
| ![Cinema Race Arena 38% Twisted](release/screenshots/stage8/dense_arena_38_ready_1280x780.png) | ![Blink 3x3 Burst Mosaic](release/screenshots/stage8/blink_mosaic_done_1280x780.png) |

| Full Lab Overview (`1440×900`) | Live Visual Race — `38% Twisted` (`1440×900`) |
|---|---|
| ![Overview](release/screenshots/stage8/blood_logo_overview_1440x900.png) | ![Live Visual Race](release/screenshots/stage8/dense_liverace_38_1440x900.png) |

| Overview Mobile (`390×844`) | Benchmark Results (`1440×900`) |
|---|---|
| ![Overview Mobile](release/screenshots/stage8/blood_logo_overview_390x844.png) | ![Benchmark Results](release/screenshots/results_1440x900.png) |

![Stage 5 Benchmark Comparison](release/charts/stage5_benchmark_comparison.png)

## Standout Blood 0.0.30 Discoveries

- **No `let mut`:** Locals are mutable until borrowed; the compiler rejects `let mut` with a clear `old_syntax` migration hint.
- **No `while let`:** Pattern-matching loops use `while expr is .Some(v) { .. }`.
- **Call-site ownership:** Functions require explicit `mut x` and `move x` at call sites — no lifetime syntax, no hidden copies.
- **Compile-time effect mocking:** `needs { std.sys.Fs }` swaps in `provide { std.sys.MemFs }` for zero-disk unit tests.
- **Built-in JSON derive & Writer:** `@derive(std.Json)` parsed `ENGINE_PROTOCOL_V1` in 1 line (vs ~140 lines hand-written in dependency-free C++/Rust), and `std.json.Writer.finish` enforces `requires w.depth == 0`.
- **Built-in SplitMix64 & perf intrinsics:** `std.rand.splitmix_mix` matches our reference vectors bit-for-bit, and `std.perf.{now_ns,heap_allocs,buffer_copies}` work natively on Windows.

Full notebook: [`docs/BLOOD_LANGUAGE_DISCOVERY.md`](docs/BLOOD_LANGUAGE_DISCOVERY.md).

## Architecture

```text
algo-rush/
├── core/
│   ├── protocol/ENGINE_PROTOCOL_V1.md      # Stdin/stdout JSON contract
│   ├── workload/maze_generator.py          # Deterministic SplitMix64-v1 generator
│   ├── workload/batch_generator.py         # Shared batch workload + SHA-256 manifest
│   └── validation/validator.py             # Reference BFS & strict solution validator
├── engines/
│   ├── blood/                              # Blood 0.0.30 BFS solver (4 native unit tests)
│   ├── cpp/                                # C++20 BFS solver + generator
│   ├── rust/                               # Rust BFS solver + generator
│   └── python/                             # Python BFS solver
├── experiments/blood/                      # 6 reproducible Blood discovery packages
├── benchmarks/
│   ├── workloads/                          # Pre-generated shared mazes & manifests
│   └── results/latest.json                 # Real measured Race, Blink & Protocol data
├── scripts/run_benchmarks.py               # Cross-language benchmark runner
├── tests/                                  # 40 automated Python + 10 JS replay tests
├── frontend/                               # Full Lab + Cinema Race Arena (zero deps)
└── docs/                                   # Discovery notebook, methodology, log
```

## Build, Test & Run (Windows PowerShell)

```powershell
# 1. Run Blood discovery experiments
Get-ChildItem experiments\blood -Directory | Sort-Object Name | ForEach-Object {
    Push-Location $_.FullName
    & "$PWD\..\..\..\tools\blood\bin\blood.exe" test
    Pop-Location
}

# 2. Build all native solvers
Push-Location engines\blood
& "..\..\tools\blood\bin\blood.exe" test
& "..\..\tools\blood\bin\blood.exe" build -o bfs_solver.exe
Pop-Location

& "C:\Program Files\LLVM\bin\clang++.exe" -O3 -std=c++20 -march=native -o engines\cpp\bfs_solver.exe engines\cpp\bfs_solver.cpp
rustc -C opt-level=3 -C target-cpu=native -o engines\rust\bfs_solver.exe engines\rust\bfs_solver.rs
rustc -C opt-level=3 -C target-cpu=native -C overflow-checks=yes -o engines\rust\bfs_solver_checked.exe engines\rust\bfs_solver.rs

# 3. Run all automated tests (40 Python + 10 JS replay tests)
node tests\test_replay_engine.js
python -m unittest discover -s tests -v

# 4. Run Stage 5 ABBA benchmarks
python -m scripts.stage5_benchmark

# 5. Launch the interactive visual laboratory & Cinema Race Arena
python -m app.server 8765
```

## Limitations & Transparency

- **Early pre-alpha:** Blood `0.0.30` explicitly warns of breaking changes before 1.0, experimental Windows support, and known gaps in its ownership checker.
- **Not a general benchmark:** This tests a single L1/L2-cache-resident integer BFS workload on one machine. It does not measure I/O, networking, concurrency, large allocations, or compile-time scaling.
- **AI-assisted development:** This project was built collaboratively with AI coding assistance (design exploration, Blood API investigation, cross-language implementation, test suite, visualiser, and documentation). All compiler diagnostics, test outputs, and benchmark numbers were executed and verified directly on the local machine.

## Documentation

- [`docs/BLOOD_LANGUAGE_DISCOVERY.md`](docs/BLOOD_LANGUAGE_DISCOVERY.md) — Complete Blood discovery notebook
- [`docs/BENCHMARK_METHODOLOGY.md`](docs/BENCHMARK_METHODOLOGY.md) — Hardware, flags, hashes, timing boundaries, limitations
- [`docs/EXPERIMENT_LOG.md`](docs/EXPERIMENT_LOG.md) — Chronological research log
