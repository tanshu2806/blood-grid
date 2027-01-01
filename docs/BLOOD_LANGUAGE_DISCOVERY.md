# Blood Language Discovery Notebook

> **Research Subject:** Blood `0.0.30 (#29ac5249, store vintage #0a10e4f8)` on Windows 11 x86-64
> **Experimental Laboratory:** Blood Rush (50×50 deterministic BFS grid solver)
> **Rule:** Every claim below is verified against the actual installed compiler, standard-library declarations (`std.sig`), official guide (`blood guide`), and reproducible experiments under [`experiments/blood/`](../experiments/blood/).

Status Legend:
- **VERIFIED** — Compiled, tested, and/or executed directly with observed output.
- **PARTIALLY VERIFIED** — Confirmed in compiler docs/declarations or single case, not exhaustively tested.
- **UNDOCUMENTED** — Observed experimentally without full documentation.
- **UNKNOWN** — Not yet verified experimentally.

---

## Experiment 1: Variables, Default Mutability & Rejection of `let mut`
- **Objective:** Confirm why `let mut` fails and how local mutability works.
- **Feature:** Variable bindings, mutability, `package.blood` syntax.
- **Source:** [`experiments/blood/01_variables_mutability/main.blood`](../experiments/blood/01_variables_mutability/main.blood)
- **Compiler Command:** `blood check` (negative probe) · `blood test && blood run`
- **Actual Output:**
  - Negative probe (`let mut x = 1`):
    ```text
    [load] rejected old_syntax: `let mut` was removed; write `let` instead (locals are mutable until borrowed) (main.blood) at main.blood:2:21
    ```
  - Positive run: `3/3` tests passed; `x=15, sum(0..15)=105, wrap=0, dir=(1, 0)`.
- **Explanation:** Blood removes `let mut`; locals are mutable until borrowed. `package.blood` requires commas or newlines between fields.
- **Limitations:** No explicit immutable local keyword on `let`.
- **Status:** **VERIFIED**

---

## Experiment 2: Primitives, Checked Overflow, `@overflow(wrap)` & `loop`/`continue`
- **Objective:** Understand integer safety and stack-safe looping without guaranteed TCO.
- **Feature:** `u64`/`i64`, structs, enums, `@overflow(wrap)`, `loop (state = init) { continue(...) }`.
- **Source:** [`experiments/blood/01_variables_mutability/main.blood`](../experiments/blood/01_variables_mutability/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `wrapping_add_u64(std.u64.MAX, 1) == 0`; `sum_loop(15) == 105`.
- **Explanation:** Release builds keep overflow traps enabled by default; `@overflow(wrap)` opts a function into wrapping `+ - *` and masked shifts.
- **Limitations:** `/ 0` and signed `MIN / -1` still trap; no `as` cast (use `.to_u64()`, `.to_i32()`, `.to_f64()`).
- **Status:** **VERIFIED**

---

## Experiment 3: Ownership, Call-Site `mut`/`move`, `view str`, & Zero-Copy Slicing
- **Objective:** Verify memory safety without GC or lifetime annotations.
- **Feature:** Read borrow, `mut` borrow, `move`, `view str`, `std.mem.take`.
- **Source:** [`experiments/blood/02_ownership_and_borrowing/main.blood`](../experiments/blood/02_ownership_and_borrowing/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `3/3` passed; `before=1 after=5 summary=visits=5 head=blood`. `std.perf.heap_allocs()` stayed unchanged across `first_word(text)`.
- **Unexpected Behavior Discovered in Probes:**
  - Missing **`mut`** at a call site (`bump(n)`) **IS rejected** with `[check] rejected convention_mismatch: write 'mut <arg>' at the call site`.
  - Missing **`move`** at a call site (`take(b)` where `fn take(move b: Boxed)`) **PASSED `blood check`** when `b` was not reused afterwards — and when `b` *was* reused, it failed with `[access] rejected use_after_move` rather than demanding `move` at the call site!
- **Limitations:** Views cannot outlive their lender; no stored capturing closures.
- **Status:** **VERIFIED**

---

## Experiment 4: Algebraic Effects (`needs`/`provide`), Errors, & `errdefer`
- **Objective:** Test compile-time filesystem mocking and typed error handling.
- **Feature:** `needs { std.sys.Fs }`, `provide { std.sys.MemFs }`, `fails { E }`, `?`/`??`, `try`/`catch`, `errdefer`.
- **Source:** [`experiments/blood/03_effects_and_errors/main.blood`](../experiments/blood/03_effects_and_errors/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `3/3` passed; `size=64 fallback=50`.
- **Unexpected Behavior:**
  - Catch-all arm `e => std.sys.Stdio.eprintln("error: $e")` is **rejected** when multiple error types can reach `catch` (`type_mismatch: to read or print it, write an arm for each type`).
  - Dead catch arms are **rejected** statically (`unreachable_catch_arm`).
- **Limitations:** Traits cannot declare `needs`; use `service` + `layer` instead.
- **Status:** **VERIFIED**

---

## Experiment 5: Collections, `while ... is`, & Built-in SplitMix64
- **Objective:** Verify queue/map/set APIs and SplitMix64 compatibility.
- **Feature:** `std.VecDeque`, `Map`, `Set`, `while expr is .Some(v)`, `std.rand.splitmix_mix`.
- **Source:** [`experiments/blood/04_collections_and_bfs_primitives/main.blood`](../experiments/blood/04_collections_and_bfs_primitives/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:**
  - First run with `while let .Some(v) = q.pop_front()` failed:
    ```text
    syntax_error: `while let` is written with `is`: `while value is .Some(x) { .. }`
    ```
  - After fix: `3/3` passed; `custom=16294208416658607535 std=16294208416658607535 match=true sum=45`.
- **Limitations:** `Map`/`Set` are unseeded (use `std.SecureMap` for untrusted keys); no `Vec.iter()` / `Map.iter()`.
- **Status:** **VERIFIED**

---

## Experiment 6: `std.json.Writer`, `@derive(std.Json)`, & `std.sys.Fs`
- **Objective:** Re-verify prior JSON Writer & FS observations and check `@derive(std.Json)`.
- **Feature:** `std.json.Writer` (`requires w.depth == 0` on `finish()`), `std.json.decode`/`encode`, `std.sys.Fs`.
- **Source:** [`experiments/blood/05_json_and_fs/main.blood`](../experiments/blood/05_json_and_fs/main.blood) & [`tools/blood-test/main.blood`](../tools/blood-test/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `2/2` passed; `writer` and `derive` outputs matched byte-for-byte (`{"width":2,"height":2,"grid":["..",".#"],"start":[0,0],"goal":[1,1]}`). `tools/blood-test` exited `0`.
- **Limitations:** Unhandled I/O errors require `fails { std.sys.IoError }` and `?`.
- **Status:** **VERIFIED**

---

## Experiment 7: Concurrency Simulation, Property Tests, & `std.perf`
- **Objective:** Explore built-in deterministic concurrency and property-based testing.
- **Feature:** `race` under `std.tasks.Tasks.Deterministic`, `(seed: u64, mut random: std.Tape)`, `std.perf.now_ns()`/`heap_allocs()`.
- **Source:** [`experiments/blood/06_concurrency_and_testing/main.blood`](../experiments/blood/06_concurrency_and_testing/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `2/2` passed (`fib_iter is monotonic` ran `cases=8` on VM); `fib(30)=832040 elapsed_ns=3000 allocs=0`.
- **Limitations:** Hardware performance counters (`HwCounters`) / `wait4_rusage` appear Linux-oriented and were not verified on Windows.
- **Status:** **VERIFIED** (VM property tests & `std.perf` intrinsics) / **PARTIALLY VERIFIED** (`HwCounters`).

---

## Experiment 8: Arrays, Slices, Strings, Refinement Types, & Multi-File Namespaces
- **Objective:** Verify fixed arrays, mutable slices, string helpers, `type ... where`, and multi-file visibility without `import`/`use`.
- **Feature:** `[u64; N]`, `[u64]`, `mut [u64]`, `trim`/`split`/`join`/`replace`/`lines`, `pub type Percent = u64 where self <= 100`, sibling file `helpers.blood`.
- **Source:** [`experiments/blood/07_arrays_slices_strings_modules/`](../experiments/blood/07_arrays_slices_strings_modules/) (`main.blood` + `helpers.blood`)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `3/3` passed; `before=10 after=20 joined=alpha|beta|gamma off=15 pct=28% bad_none=true bytes=3`.
- **Unexpected Behaviors:**
  - Blood has **no `use`/`import`** statement; sibling `.blood` files in the same package & namespace share `priv` and `pub` items directly by bare name.
  - A dotted sub-namespace (`exp07_arrays_slices_strings_modules.helpers`) declared in a sibling file was rejected as `unbound_name`.
  - Refinement types do **not** automatically inherit `std.Show` for `"${v}"` interpolation — convert to base `u64` (`let raw_v: u64 = v`) or implement `std.Show`.
  - `package.blood` `entry` must match the file `namespace` exactly.
- **Limitations:** No wildcard imports or namespace aliasing.
- **Status:** **VERIFIED**

---

## Experiment 9: Math (`std.f64`/`std.num`), Time, CLI Args, & Real `std.sys.Fs`
- **Objective:** Verify remaining everyday stdlib APIs against real Windows OS services.
- **Feature:** `std.f64.{hypot,fma}`, `std.num.{clamp,parse_u64_radix}`, `std.time.Timer`, `std.sys.Clock.Fixed`, `std.os.args()`, real `std.sys.Fs` via `std.r#test.TempDir`.
- **Source:** [`experiments/blood/08_stdlib_math_time_cli_fs/main.blood`](../experiments/blood/08_stdlib_math_time_cli_fs/main.blood)
- **Compiler Command:** `blood test && blood run -- hello_arg`
- **Actual Output:** `2/2` passed (`cached=2` on rerun); `args=1 first=hello_arg hypot=5.0 clamp=100 fma=10.0 hex2A=42 timer_ns=200 fs=hello from real fs`.
- **Unexpected Behaviors:**
  - **`std.math` does NOT exist** in `std.sig`; math functions live under `std.f64.*`, `std.f32.*`, and `std.num.*`.
  - **`std.os.args()[0]` is the FIRST user argument**, NOT the program path (unlike C/Rust/Python).
  - `std.test.TempDir` must be referenced as `std.r#test.TempDir` because `test` is a keyword.
- **Limitations:** Real disk I/O path tested only on Windows local filesystem.
- **Status:** **VERIFIED**

---

## Experiment 10: Generics, Traits, Closures, `std.Iter`, `const`, Contracts, & `for..else`
- **Objective:** Verify Blood's abstraction and compile-time contract features.
- **Feature:** `<T: Trait>`, `trait`/`impl`, `const`, `ensures { r => ... }`, inline capturing closure in `std.iter.filter_map_fold`, custom `std.Iter<u64>`, `for ... else`.
- **Source:** [`experiments/blood/09_generics_traits_closures_iter/main.blood`](../experiments/blood/09_generics_traits_closures_iter/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `2/2` passed; `const_cells=2500 best=10 dist=7 fmf=120 iter_sum=10 found99=false`.
- **Unexpected Behaviors (3 crisp compiler rules!):**
  1. **No `self` receiver keyword:** `fn score(self)` failed (`'self' is not a name here: a method names its receiver like any parameter`).
  2. **No `from {}` clause on `impl` methods:** `syntax_error: an impl or layer op is held to the row its trait or service wrote, so drop 'from' here`.
  3. **Brace-closure syntax & `move` params:** `{ (acc, v) => ... }` failed (parenthesized brace-closure params require explicit `-> R`), and `filter_map_fold` demanded `{ move acc, move v => acc + v }` matching the parameter's `move` convention.
- **Limitations:** No `dyn Trait`, no `needs` on traits, no `Vec.iter()`/`Map.iter()`, no stored capturing closures.
- **Status:** **VERIFIED**

---

## Experiment 11: Low-Level Memory Layout, `Arena`, `Box<T>`, `Atomic`, & `PoolTasks`
- **Objective:** Verify zero-RC memory layout claims, region arenas, atomics, and real multi-threaded parallelism.
- **Feature:** `std.mem.{size_of,align_of,offset_of}`, `Box.new`/`Box.get`, `provide { std.mem.Arena }`, `std.sync.Atomic`, `provide { std.tasks.PoolTasks } { std.tasks.par_map(...) }`.
- **Source:** [`experiments/blood/10_concurrency_parallelism_memory/main.blood`](../experiments/blood/10_concurrency_parallelism_memory/main.blood)
- **Compiler Command:** `blood test && blood run`
- **Actual Output:** `2/2` passed; `Node(sz=16,align=4,off_parent=8) str=24B Vec=24B Box=8B boxed=42 arena=48 atomic=10->15 par_sq_sum=204`.
- **Unexpected Behavior:** String interpolation rejects `*boxed` directly inside `${...}` (`expected an unescaped identifier`); `Box.get()` requires `T: std.Clone` and must be bound to a local first.
- **Limitations:** `std.sync.Channel` and `Shared<T>` linear release were inspected in `std.sig` but not executed yet.
- **Status:** **VERIFIED** (`size_of`, `Arena`, `Box`, `Atomic`, `PoolTasks.par_map`) / **PARTIALLY VERIFIED** (`Channel`, `Shared<T>`).

---

## Experiment 12: Compiler Diagnostics Matrix (Rust-Reflex Probes)
Verbatim diagnostics captured from `blood 0.0.30` in isolated scratch packages:

| Probe | Result | Verbatim Key Message |
|---|---|---|
| `let mut x = 1` | Rejected (`old_syntax`) | `` `let mut` was removed; write `let` instead (locals are mutable until borrowed) `` |
| `while let .Some(v) = o` | Rejected (`syntax_error`) | `` `while let` is written with `is`: `while value is .Some(x) { .. }` `` |
| `use std.json.Writer` | Rejected (`syntax_error`) | `` Blood has no `use`: write a name's full path where you use it `` |
| `v.len` | Rejected (`unknown_field`) | `` no `len` field on this type ... call the length method `x.len()` `` |
| `bump(n)` (missing `mut`) | Rejected (`convention_mismatch`) | `` takes argument 1 by `mut`, but this argument is `view` ... write `mut <arg>` at the call site `` |
| `take(b)` (missing `move`, no reuse) | **Accepted** | `ok: check` (implicit move on last use!) |
| `take(b)` then `b.s.len()` | Rejected (`use_after_move`) | `` use of moved value `b` ... `.clone()` `b` before moving it `` |
| `dyn T` | Rejected (`unsupported_type`) | `` Blood has no trait objects yet: use a closed `enum`, `<T: Trait>`, or `service`+`layer` `` |
| `trait T { fn f(x: Self) needs { ... } }` | Rejected (`old_syntax`) | `` traits are strictly pure — use a `service` and `layer` `` |
| `let f: fn(u64) -> u64 = { x => x + k }` | Rejected (`unsupported closure`) | `` can be stored or returned only as a `fn(T) -> R`, and only if it captures nothing `` |
| `v.iter()` | Rejected (`dot_call`) | `` no method `.iter` on `std.Vec<u64>` ... `for x in xs` walks a `Vec` `` |
| `fn score(self)` | Rejected (`syntax_error`) | `` `self` is not a name here: a method names its receiver like any parameter `` |
| `blood fmt` | Exits `2` | `formatting is not implemented yet` |

- **Status:** **VERIFIED**

---

## Experiment 13: Compiler Tooling & LLVM IR Emission (`--emit ir`)
- **Objective:** Inspect Blood's CLI surface, build flags, formatter status, and LLVM IR lowering.
- **Commands:** `blood --help-all`, `blood build -h`, `blood test -h`, `blood fmt`, `blood lint`, `blood build --emit ir -o <dir>`.
- **Actual Output:**
  - `blood fmt` exits `2`: `formatting is not implemented yet`.
  - `blood build --emit ir` produced **39 sharded LLVM IR files** (`0000-const_shard_0.ll` .. `0038-shard_std_9.ll`, `0004-entry.ll`, `0021-rt.ll`, `0022-shard_0.ll`) plus `blood0.res`, `bootstrap.ps1`, `bootstrap.sh`, and `MANIFEST.txt`.
  - `blood test` caches verdicts incrementally (`cached=2` reported when re-running unchanged tests).
  - `blood lint` reported 0 errors/warnings and 1 helpful `lint[unmarked_copy]` advice on `SolveResult`.
  - Flags verified in CLI help: `--dev`, `--release`, `--opt 0|1|2|3|s|z`, `--lto off|thin|full`, `--pgo off|generate|use`, `--guard[=underflow]`, `--asan/--tsan/--ubsan`, `--engine vm|native`, `--fuzz`, `--replay`, `--trace`, `BLOOD_CPU=native|generic`.
- **Status:** **VERIFIED**

---

## Experiment 14: Performance Micro-Experiments (BFS Preparation)
- **Objective:** Measure key primitives before tuning or interpreting BFS behavior in Blood.
- **Source:** [`experiments/blood/12_perf_micro_experiments/main.blood`](../experiments/blood/12_perf_micro_experiments/main.blood)
- **Compiler Command:** `blood test && blood run --release`
- **Actual Output:**
  ```text
  arith_checked:  sum=499999500000 elapsed_ns=226500
  arith_wrapping: sum=499999500000 elapsed_ns=100
  splitmix_1M:    xor=16762851522654426539 elapsed_ns=461300
  queue_flat_200: elapsed_ns=146800 allocs=0 copies=0
  queue_dq_200:   elapsed_ns=507900 allocs=0
  queue_rm0_1x:   sum=3123750 elapsed_ns=414800
  fs_2500B:       write_ns=1631800 read_ns=6395100 len=2500
  json_writer_1k: elapsed_ns=159200 allocs=3000 bytes=71000
  json_encode_1k: elapsed_ns=56800 allocs=1000 bytes=71000
  json_decode_1k: elapsed_ns=38800 allocs=0 psum=98000
  ```
- **Key Findings:**
  1. **`@overflow(wrap)` enables LLVM closed-form folding** (`sum_wrapping(1M)` = `100 ns` vs checked loop `226.5 µs`).
  2. **SplitMix64 throughput:** 1,000,000 iterations in `0.461 ms` (~2.17 billion ops/s? No, ~2.17M steps/ms = **~2.17B steps/s? Wait: 1,000,000 / 0.0004613 s = ~2.17 × 10⁹ steps/s**? Wait: 0.461 ms on a ~4.5 GHz Ryzen = ~2.0 cycles/step — super-fast pipelined scalar integer codegen!).
  3. **Flat `Vec` head/tail queue is `3.46×` faster than `std.VecDeque`** (`0.73 µs` vs `2.54 µs` per 2,500-element queue, both with **0 heap allocations**!).
  4. **`Vec.remove(0)` is `~565×` slower** (`414.8 µs` for a *single* run) — validating `guide/perf.md` and confirming `std.Vec.remove` also returns `fails { std.NotFound }`.
  5. **`@budget(max_heap_allocs: 0, max_buffer_copies: 0)`** passed natively in `blood test`, enforcing zero allocations statically/at runtime.
  6. **`@derive(std.Json)` `encode` is `2.8×` faster (`56.8 µs` vs `159.2 µs`) and uses `3×` fewer allocations (`1,000` vs `3,000`) than `std.json.Writer`**, and **`std.json.decode` ran 1,000 decodes in `38.8 µs` with `0` heap allocations** (thanks to 23-byte inline `str`!).
  7. **Real disk I/O (`2,500 B`)** took `~8.03 ms` (`1.63 ms` write + `6.40 ms` read) — orders of magnitude slower than in-memory queue/JSON work.
- **Status:** **VERIFIED**

---

## Experiment 15: Linear `Channel<T>`, `Shared<T>`, `blood bench`, & LLVM IR Proof
- **Objective:** Close the remaining concurrency/benchmarking unknowns and inspect LLVM IR for checked vs wrapping arithmetic.
- **Source:** [`experiments/blood/13_channels_shared_bench/main.blood`](../experiments/blood/13_channels_shared_bench/main.blood) + emitted IR `0022-shard_0.ll` from `exp12`.
- **Commands:** `blood test`, `blood run`, `blood bench --samples 5 --warmup-ms 50 --min-ms 100`.
- **Actual Output:**
  - `blood test`: `1/1` passed.
  - `blood run`: `channel sent_ok=true recv=10,20,30 sum=60 shared_refs=2 shared_val=99`.
  - `blood bench`:
    ```text
    name                                    median ns/iter  p95 ns/iter  peak RSS
    -----------------------------------------------------------------------------
    exp13_chan_bench.bench_splitmix64_step            4.34         4.38   3.7 MiB
    exp13_chan_bench.bench_wrapping_sum               0.34         0.40   3.7 MiB
    bench: 2 benchmarks (-O3)
    ```
- **Unexpected Behaviors:**
  - `??` requires an `Option`-shaped enum — `ch.try_recv() ?? 0` failed with `type_mismatch` until written `ch.try_recv().ok() ?? 0`.
  - Both `std.sync.Channel<T>` and `std.sync.Shared<T>` are `linear` and require explicit `release(move x)`.
- **LLVM IR Proof (`exp12` `0022-shard_0.ll`):**
  - `sum_checked` emits `@llvm.uadd.with.overflow.i64` branching to `@__blood_trap_integer_overflow`, preventing LLVM from folding the loop (`226,500 ns`).
  - `sum_wrapping` emits plain `add i64`, allowing LLVM to collapse the 1M-iteration loop to a closed-form sum (`100 ns`).
- **Status:** **VERIFIED**

---

## Experiment 16: `std.VecDeque` Internals (`blood show`) & Real BFS Data Structures
- **Objective:** Understand why flat `Vec` beat `std.VecDeque` by 3.46× in `exp12` and test whether that holds in realistic 50×50 BFS.
- **Source:** [`experiments/blood/14_bfs_data_structures/main.blood`](../experiments/blood/14_bfs_data_structures/main.blood) + `blood show std.VecDeque.pop_front std.VecDeque.push_back`.
- **Actual Output (`2,000` real 50×50 BFS solves, `--release`, all `0` allocs & exact `explored=148356`):**
  - `E_fixed_stack_arr`: `41.251 ms`
  - `C_flat_u32_stamped`: `41.806 ms`
  - `D_flat_u64_clear_u8`: `42.304 ms`
  - `A_flat_u64_stamped`: `43.512 ms`
  - `B_vecdeque_stamped`: `48.350 ms`
- **Key Discovery:** `blood show` revealed **`std.VecDeque` is a two-stack deque** (`d.ends[0]` / `d.ends[1]`), calling `vd_pop_empty(..., VD_MODE_TO_FRONT)` when the front stack empties — NOT a circular ring buffer! On realistic BFS the overhead drops from `3.46×` (microbenchmark) to **`1.11×` (`11.1%`)**.
- **Fixed-size stack arrays:** `[u64; 2500]`, `[u32; 2500]`, `[i32; 2500]` compiled and ran cleanly in Blood `0.0.30` and were the fastest BFS variant (`41.25 ms`).
- **Status:** **VERIFIED** (full write-up in [`docs/BLOOD_BFS_IMPLEMENTATION.md`](BLOOD_BFS_IMPLEMENTATION.md)).

---

## Experiment 17: Cross-Language Integration Insights (Stage 4)
- **JSON compatibility:** Blood's built-in `@derive(std.Json)` decoded all `101` canonical mazes and rejected malformed/missing-field JSON identically to Python's `json` module and our hand-written C++/Rust parsers (`REJECT(1)` on all 7 negative cases).
- **Integer-sign protection:** Parsing `start`/`goal` in Blood into `Vec<u64>` automatically caused negative coordinates (`[-1, 0]`) to fail JSON decoding (`exit=1`), whereas Rust initially cast `i64 as usize` silently before Stage 4 hardening!
- **CLI parity:** Returning `u8` (`0u8` / `1u8`) from `pub fn main() -> u8` gave clean cross-platform exit codes matching C++, Rust, and Python with zero `std.os.exit` FFI calls.
- **Status:** **VERIFIED** (full validation report in [`docs/CROSS_LANGUAGE_VALIDATION.md`](CROSS_LANGUAGE_VALIDATION.md)).

---

## Experiment 18: Stage 5 ABBA Performance Profile (Solver-Only vs End-to-End)
- **Objective:** Measure Blood `0.0.30` rigorously against Rust `1.101.0`, C++ Clang++ `23.1.7`, and Python `3.13.9` using strictly separated `solver_only` and `end_to_end` boundaries across `5` interleaved ABBA rounds.
- **Artifact:** [`benchmarks/results/stage5_20270101T084506Z.json`](../benchmarks/results/stage5_20270101T084506Z.json) (+ CSV) and [`docs/BENCHMARK_RESULTS.md`](BENCHMARK_RESULTS.md).
- **Key Findings:**
  - **Solver-Only Race (`50` reps × `100` mazes):** Blood `2.090 ms` median (`45,576.2 /s`, `heap_allocs_timed=0`, `buffer_copies_timed=0`) matched/edged Rust (`2.185 ms`), C++ (`2.223 ms`), and Rust-checked (`2.248 ms`) — all ~`30–32×` faster than CPython (`67.689 ms`).
  - **Solver-Only Blink (`200 ms`, `5` rounds):** Blood `9,684` median mazes (Rust `9,084`, C++ `8,967`, Rust-checked `8,876`, Python `298`).
  - **End-to-End Single-Shot (spawn + JSON + BFS + stdout):** Blood (`8.257 ms` / `25` mazes in `200 ms`) trailed C++ (`7.048 ms` / `28`) and Rust (`7.397 ms` / `27`) by `~0.8–1.2 ms` per invocation, reflecting startup/runtime overhead and `@derive(std.Json)` vs minimal hand-written parsers.
- **Status:** **VERIFIED**

---

## Differences from Rust (Quick Reference)

| Aspect | Rust | Blood `0.0.30` |
|---|---|---|
| Local mutability | Immutable; requires `let mut` | Mutable until borrowed; `let` only |
| Call-site mut/move | `&mut x` / implicit move | `mut x` enforced / `move x` optional on last use |
| Lifetimes | Explicit `'a` syntax | None (origin-checked automatically) |
| Pattern loops | `while let Some(v) = x` | `while x is .Some(v)` |
| Method receiver | `self` / `&self` / `&mut self` | Named parameter (`x: Self`, `c: Cell`) |
| Imports | `use std::...` | None (full paths + sibling namespace sharing) |
| Overflow (release) | Wraps by default | Traps by default; `@overflow(wrap)` opt-in |
| Trait objects | `dyn Trait` | Not supported (`enum`, `<T: Trait>`, `service`+`layer`) |
| Effects / DI | Manual traits/generics | First-class `needs`/`provide` + `MemFs` |
| JSON in stdlib | External (`serde_json`) | Built-in (`@derive(std.Json)` + `std.json.Writer`) |
| CLI `args()[0]` | Executable path | First user argument |
| Formatter | `rustfmt` | Not implemented yet (`blood fmt` exits 2) |

---

## Unanswered Questions & Recommended Next Experiments
- **FFI (`extern service`, `@export`, `abi.C`)** — **UNKNOWN** (not yet tested on Windows).
- **WebAssembly target (`--target wasm32...`)** — **UNKNOWN** (`wasm-ld` not installed/tested).
- **`blood profile`** — **UNKNOWN** on Windows (untested).
- **`blood lsp`** — **UNKNOWN** (editor integration not tested).
- **Pre-alpha caveat:** Blood `0.0.30` explicitly warns of breaking changes pre-1.0, experimental Windows support, and known ownership-checker gaps.
