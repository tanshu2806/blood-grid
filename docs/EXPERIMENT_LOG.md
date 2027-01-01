# Experiment Log

Chronological log of all meaningful experiments conducted during the **Blood Rush** research project.

---

## Entry 1 — Repository & Toolchain Audit
- **Found:** Existing `core/protocol/ENGINE_PROTOCOL_V1.md`, `core/workload/MAZE_GENERATOR_SPEC_V1.md`, `core/workload/maze_generator.py`, C++ and Rust **maze generators only** (no BFS solvers yet), `tools/blood` (`0.0.30` Windows x86-64), and `tools/blood-test` with an uncommitted edit fixing `let mut` and adding `fails { std.sys.IoError }`.
- **Verified:** Existing `tests/test_maze_generator.py` passed `11/11` tests; `tests/compare_generators.py` confirmed Python, C++, and Rust generators agree on `seed=42`.
- **Key Discovery:** `g++` on `PATH` is MinGW GCC 6.3.0 (2016), **but** modern `clang++ 23.1.7` is installed at `C:\Program Files\LLVM\bin\clang++.exe`. Using Clang++ 23.1.7 ensures a fair modern LLVM comparison across Blood, Rust, and C++.

## Entry 2 — Blood 0.0.30 Language Discovery Suite
- Created 6 independent reproducible packages under `experiments/blood/`:
  1. `01_variables_mutability` — `3/3` tests passed; captured exact `let mut` refusal diagnostic (`old_syntax`).
  2. `02_ownership_and_borrowing` — `3/3` tests passed; verified `mut`/`move` call-site annotations and zero-allocation `view str`.
  3. `03_effects_and_errors` — `3/3` tests passed; verified `provide { std.sys.MemFs }` and `errdefer`.
  4. `04_collections_and_bfs_primitives` — First run hit `syntax_error` on `while let` (Blood requires `while expr is .Some(v)`). Fixed and passed `3/3`; confirmed `std.rand.splitmix_mix` matches `MAZE_GENERATOR_SPEC_V1` bit-for-bit.
  5. `05_json_and_fs` — `2/2` tests passed; confirmed both `std.json.Writer` and `@derive(std.Json)` round-trip byte-identically.
  6. `06_concurrency_and_testing` — `2/2` tests passed; verified `Tasks.Deterministic` `race`, property-based test shrinking in VM (`cases=8`), and Windows `std.perf.now_ns()`/`heap_allocs()`.

## Entry 3 — Deterministic Batch Workload & Cross-Language BFS Solvers
- Built `core/validation/validator.py` and `core/workload/batch_generator.py`.
- Generated `batch_50x50_100` (100 mazes, 50×50, 28% obstacles, seeds `1000..1099`: 70 solvable, 30 unsolvable, `path_length_sum = 6960`).
- Implemented equivalent BFS solvers in Blood (`engines/blood/main.blood`), Rust (`engines/rust/bfs_solver.rs`), C++ (`engines/cpp/bfs_solver.cpp`), and Python (`engines/python/bfs_solver.py`) using identical neighbor order (Right, Down, Left, Up), flat FIFO queue, generation-stamped `visited` array, and full path reconstruction.
- **Bug caught by automated tests:** C++ `JsonParser` held a `const std::string&` to a temporary `buf.str()`. Fixed by binding `const std::string input = buf.str();`.
- **Result:** All **25/25** automated Python + cross-language parity tests passed, plus **4/4** Blood native unit tests passed.

## Entry 4 — First Full Cross-Language Race & Blink Benchmark
- Ran `python -m scripts.run_benchmarks` (`warmup=5`, `reps=25`, `budget=200 ms`):
  - C++ Clang++ 23.1.7 (`-O3 -march=native`): Race median **3.224 ms** (`30,958.0 /s`), Blink **5,874 mazes**, Proto **10.358 ms**.
  - Rust 1.101.0 (`-O3 target-cpu=native`): Race median **3.236 ms** (`30,836.8 /s`), Blink **6,204 mazes**, Proto **11.057 ms**.
  - Blood 0.0.30 (default release, **checked overflow**): Race median **3.283 ms** (`30,100.7 /s`), Blink **6,189 mazes**, Proto **11.822 ms**.
  - Rust 1.101.0 (`-O3 overflow-checks=yes`): Race median **3.324 ms** (`30,213.2 /s`), Blink **6,112 mazes**, Proto **10.916 ms**.
  - Python 3.13.9 (CPython): Race median **102.503 ms** (`973.1 /s`), Blink **190 mazes**, Proto **125.565 ms**.
- **Blood Runtime Telemetry:** `heap_allocs_timed = 0`, `buffer_copies_timed = 0` in both Race and Blink modes!
- **Insight:** Separating startup + JSON (`PROTO`) from the pre-loaded BFS kernel revealed that process spawn + JSON is ~300× slower than solving a single 50×50 maze in native code.

## Entry 5 — Phase 7 Investigation (Compiler Flags, Clock Resolution & Binary Sizes)
- Binary sizes recorded on Windows x86-64:
  - Rust (`bfs_solver.exe`): `232,960 B`
  - Blood (`bfs_solver.exe`): `318,464 B`
  - C++ Clang++ (`bfs_solver.exe`): `376,320 B`
- **Blood `--opt 3` + `BLOOD_CPU=native`:** Race median `3.271 ms`, mean `3.358 ms`, throughput `29,777.3 mazes/s` (`heap_allocs_timed=0`, `buffer_copies_timed=0`) — essentially tied with default release (`3.283 ms`), indicating scalar BFS is already well-optimized under Blood's default `x86-64-v3` release settings.
- **Old MinGW GCC 6.3.0 (`-O3 -std=c++14`):** Race median `3.306 ms`, mean `3.341 ms`, throughput `29,926.9 mazes/s`, with noticeably coarser timer jitter (`2.42–4.48 ms` swings across identical reps, e.g., `3000000`, `3003000`, `3005000`, `3001000`) compared to Clang++ 23.1.7, Rust, and Blood. Another reason using Clang++ 23.1.7 for the primary C++ baseline matters.
- **Conclusion:** For this L1/L2-resident integer BFS kernel, modern LLVM backends (Blood `0.0.30`, Rust `1.101.0`, Clang++ `23.1.7`) converge within ~2% of each other (~3.22–3.28 ms per 100 mazes). The most interesting Blood finding is not raw speed alone — it is achieving Rust/C++-class native speed **while keeping overflow checks enabled, zero hidden allocations, built-in JSON derive, and compile-time effect mocking (`MemFs`)**.

## Entry 6 — Interleaved ABBA Verification, LLVM IR Inspection & `exp13`
- **Interleaved ABBA Race verification** (`6` alternating forward/reverse rounds × `15` reps = `90` timed reps per engine, all matching checksum `70/6960`):
  - C++ Clang++ 23.1.7 (`-O3 -march=native`): median **2.240 ms**, mean 2.270 ms, range `[2.198, 2.407] ms`
  - Rust 1.101.0 (`-O3 target-cpu=native`): median **2.242 ms**, mean 2.250 ms, range `[2.180, 2.334] ms`
  - Blood 0.0.30 (default release, **checked overflow**): median **2.262 ms**, mean 2.274 ms, range `[2.237, 2.327] ms`
  - Rust 1.101.0 (`-O3 overflow-checks=yes`): median **2.270 ms**, mean 2.270 ms, range `[2.210, 2.358] ms`
  - **Insight:** All four native LLVM-backed builds sit within **1.3% (0.030 ms)** of each other — proving why interleaved ABBA matters on a boost-clocked laptop!
- **LLVM IR proof (`exp12` `0022-shard_0.ll`):** Verified `sum_checked` emits `@llvm.uadd.with.overflow.i64` + `@__blood_trap_integer_overflow`, while `sum_wrapping` emits plain `add i64` enabling closed-form folding (`100 ns` vs `226.5 µs`).
- **`exp13_channels_shared_bench`:** Verified linear `std.sync.Channel<T>`, linear atomic-RC `std.sync.Shared<T>`, and native `blood bench` (`4.34 ns/iter` SplitMix64, `0.34 ns/iter` wrapping sum, `3.7 MiB` peak RSS) on Windows 11.
- **Browser check note:** Re-attempted Chrome DevTools connection, but `C:\Users\ASUS\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` was still absent (no default-profile DevTools port open).
