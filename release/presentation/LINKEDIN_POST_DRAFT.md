# LinkedIn Post Draft (Stage 7 — Not Published)

> **Status:** Draft for human review only. **Not published, committed, or pushed.**

I wanted to actually understand **Blood** — an early pre-alpha systems language designed with AI coding agents in mind — rather than just reading its README.

So I built **Blood Rush**: a reproducible, interactive laboratory comparing **Blood 0.0.30, Rust 1.101.0, C++ (Clang++ 23.1.7), and Python 3.13.9** on the exact same deterministic **50×50 BFS** grid workload (`splitmix64-v1`, 100 mazes, 70 solvable / 30 unsolvable, `100/100` exact path parity, `148,356` explored nodes matched).

**What actually surprised me about Blood `0.0.30`:**
- **No `let mut`, no `while let`, no `use` imports, no `self` keyword:** diagnostics tell you the exact replacement syntax immediately (`while x is .Some(v)`).
- **Compile-time effect mocking:** `needs { std.sys.Fs }` swaps in `provide { std.sys.MemFs }` cleanly for zero-disk unit tests.
- **`std.VecDeque` isn't a ring buffer:** inspecting stdlib source via `blood show` showed it's a two-stack deque — `3.46×` slower than a flat `Vec` in a push-all/pop-all microbenchmark, yet only `1.11×` slower in realistic 50×50 BFS.
- **Overflow checks stay on in release:** emitted LLVM IR confirmed `@llvm.uadd.with.overflow.i64` trap branches block loop folding; opting into `@overflow(wrap)` collapses a 1M sum loop from `226.5 µs` to `100 ns`.
- **Built-in JSON & allocation telemetry:** `@derive(std.Json)` parsed the protocol in 1 line, and `std.perf.{heap_allocs,buffer_copies}` verified **0 allocations / 0 copies** in the BFS hot loop.
- **Real pre-alpha edges:** `blood fmt` isn't implemented yet, no `dyn Trait`, no `std.math` (it's in `std.f64`/`std.num`), and `std.os.args()[0]` is the first user argument.

**Measured numbers on this single 50×50 BFS workload** (Windows 11, Ryzen 7 7435HS, 5 ABBA rounds × 10 reps = 50 reps/engine):
- **Solver-only Race median (100 mazes):** Blood `2.090 ms` · Rust `2.185 ms` · C++ `2.223 ms` · Rust-checked `2.248 ms` · Python `67.689 ms`
- **Solver-only Blink (200 ms median):** Blood `9,684` · Rust `9,084` · C++ `8,967` · Rust-checked `8,876` · Python `298`
- **End-to-end single-shot (spawn + JSON + BFS + stdout):** C++ `7.048 ms` · Rust `7.397 ms` · Rust-checked `7.461 ms` · Blood `8.257 ms` · Python `94.013 ms`

Notice how the order flips when startup + JSON are included — and how all three LLVM-backed native compilers cluster within a few percent on the kernel itself! This is **one L1/L2-cache-resident BFS workload on one laptop**, not a comprehensive language benchmark.

*(Transparency: I collaborated with AI coding agents across the experiments, tests, visualizer, and docs — every compiler output, test run, and benchmark number was executed and verified locally.)*

What new systems language or compiler design choice has caught your eye lately?

#ProgrammingLanguages #SystemsEngineering #Rust #Cpp #Python #Compilers #SoftwareEngineering #AI
