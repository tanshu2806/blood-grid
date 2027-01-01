# Stage 5 Benchmark Results

> **Artifact Files (Timestamped, Preserved):**
> - JSON: [`benchmarks/results/stage5_20270101T084506Z.json`](../benchmarks/results/stage5_20270101T084506Z.json)
> - CSV: [`benchmarks/results/stage5_20270101T084506Z.csv`](../benchmarks/results/stage5_20270101T084506Z.csv)
>
> **Methodology:** See [`docs/BENCHMARK_METHODOLOGY.md`](BENCHMARK_METHODOLOGY.md).
> **Correctness Status:** `PASS` on every recorded repetition (`70/6960` for batch; `found=true, len=98` for standalone `seed=42`).

---

## 1. Solver-Only RACE Mode (`100` mazes/rep, `50` ABBA reps/engine)

*Primary metric: **Median** elapsed time for 100 mazes (lower is faster).*

| Engine | Median (ms) | Mean (ms) | Min (ms) | Max (ms) | Stdev (ms) | Throughput (mazes/s) | Speedup vs Python |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Blood `0.0.30`** (checked, `x86-64-v3`) | **2.090** | 2.194 | 2.015 | 2.855 | 0.218 | 45,576.2 | **32.4×** |
| **Rust `1.101.0`** (`-O3 native`) | **2.185** | 2.217 | 2.149 | 3.005 | 0.128 | 45,107.1 | **31.0×** |
| **C++ Clang++ `23.1.7`** (`-O3 -march=native`) | **2.223** | 2.245 | 2.187 | 2.779 | 0.088 | 44,546.1 | **30.4×** |
| **Rust `1.101.0`** (`-O3 native, checked`) | **2.248** | 2.273 | 2.206 | 2.704 | 0.086 | 43,989.2 | **30.1×** |
| **Python `3.13.9`** (CPython) | **67.689** | 67.923 | 65.865 | 72.966 | 1.131 | 1,472.2 | 1.0× |

Blood timed runtime telemetry (`std.perf`): **`heap_allocs_timed = 0`**, **`buffer_copies_timed = 0`** across all `5,000` maze solves.

---

## 2. Solver-Only BLINK Mode (`200 ms` budget, `5` ABBA rounds/engine)

*Higher completed maze count is faster. Pool recycled cyclically (`99 → 0`).*

| Engine | Median Mazes | Min | Max | Stdev |
|---|---:|---:|---:|---:|
| **Blood `0.0.30`** (checked) | **9,684** | 9,530 | 9,739 | 86.8 |
| **Rust `1.101.0`** (unchecked) | **9,084** | 8,118 | 9,196 | 456.0 |
| **C++ Clang++ `23.1.7`** | **8,967** | 8,191 | 9,034 | 351.2 |
| **Rust `1.101.0`** (checked) | **8,876** | 8,614 | 8,900 | 120.9 |
| **Python `3.13.9`** | **298** | 283 | 304 | 8.0 |

---

## 3. End-to-End Single-Shot Protocol (`maze_50_seed42.json`, Spawn + JSON + BFS + Stdout)

*Includes full process startup, stdin JSON transfer, parsing, validation, BFS, serialization, and stdout read.*

| Engine | Single-Maze Median (ms) | Mean (ms) | Stdev (ms) | End-to-End Blink (`200 ms`, median) |
|---|---:|---:|---:|---:|
| **C++ Clang++ `23.1.7`** | **7.048** | 7.333 | 1.139 | **28 mazes** (`[28, 28]`) |
| **Rust `1.101.0`** | **7.397** | 7.783 | 1.226 | **27 mazes** (`[26, 28]`) |
| **Rust (checked)** | **7.461** | 7.678 | 0.739 | **27 mazes** (`[26, 27]`) |
| **Blood `0.0.30`** | **8.257** | 8.417 | 0.951 | **25 mazes** (`[25, 26]`) |
| **Python `3.13.9`** | **94.013** | 93.527 | 2.432 | **3 mazes** (`[3, 3]`) |

---

## 4. Analysis & Key Takeaways

1. **Blood vs Rust vs C++ (Solver-Only):** All three LLVM-backed native binaries cluster tightly within **`~2.09–2.25 ms` per 100 mazes** (~`21–22.5 µs/maze`, ~`44k–45.6k mazes/s`). Blood's `2.090 ms` median leads Rust (`2.185 ms`) by `~4.3%` and C++ (`2.223 ms`) by `~6.0%` *in this run* — even with overflow checks enabled — though Blood's stdev (`0.218 ms`) is wider than C++'s (`0.088 ms`) and Rust-checked's (`0.086 ms`), and in an earlier 6-round ABBA probe C++ (`2.240 ms`), Rust (`2.242 ms`), and Blood (`2.262 ms`) were within `1.3%`. **Avoid over-interpreting small sub-10% gaps**: the meaningful finding is that **Blood `0.0.30` competes directly in the Rust/C++ native performance tier while retaining overflow checks and zero heap allocations**.
2. **Blood vs Python:** Across both Race and Blink solver-only modes, Blood is **~32× faster** than CPython (`67.689 ms` vs `2.090 ms`; `298` vs `9,684` mazes in 200 ms), primarily reflecting native compiled machine code + flat unboxed arrays vs interpreted bytecode + `collections.deque` + boxed Python integers.
3. **End-to-End Flips the Order:** When process spawn and JSON parsing are included, **C++ (`7.05 ms` / `28` mazes)** and **Rust (`7.40 ms` / `27` mazes)** beat **Blood (`8.26 ms` / `25` mazes)** by `~0.8–1.2 ms` per invocation. That extra ~1 ms comes from startup/runtime initialization plus Blood's `@derive(std.Json)` decoder and `std.json.Writer` vs our leaner hand-written C++/Rust parsers.
4. **Why Timing Boundaries Matter:** For native engines, end-to-end single-shot execution (`7.0–8.3 ms`) is **~330–400× slower** than solving one 50×50 maze in memory (`~0.021–0.022 ms`). Measuring only subprocess time would completely obscure BFS algorithm performance.
5. **Variability:** Native Blink rounds for Rust (`8,118–9,196`) and C++ (`8,191–9,034`) each saw one lower-boost outlier round out of 5, underscoring why reporting **median + min/max/stdev** across ABBA rounds is essential on laptops.

## 5. Exact Reproduction Commands

```powershell
# Verify cross-language compatibility first
python -m scripts.validate_all

# Run the full Stage 5 ABBA benchmark suite (writes new timestamped JSON + CSV)
python -m scripts.stage5_benchmark

# Run all unit tests including benchmark harness verification
python -m unittest discover -s tests -v
```
