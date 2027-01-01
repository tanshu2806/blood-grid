# Blood Rush — Demo Video Storyboard (75 Seconds)

> **Purpose:** Concise, honest research-focused demo video showcasing **what we discovered about Blood `0.0.30`** using the live Blood Rush visual laboratory.

| Time | Scene | Screen / Action | Narration Focus |
|---|---|---|---|
| `0:00–0:08` | Hook | **Maze Lab** (`#mazelab`) showing `maze_50_seed42.json` solved by Blood with the yellow shortest path (`len = 98`). | "I explored Blood `0.0.30` — a pre-alpha language designed with AI agents in mind — by building an interactive BFS lab against Python, C++, and Rust." |
| `0:08–0:20` | Overview | **Overview** (`#overview`) showing all 4 compiler versions, hardware, SHA-256 hashes, and `100/100` parity badge. | "Same deterministic SplitMix64 mazes, same canonical neighbor order, strict validation — every language matched all 100 mazes identically." |
| `0:20–0:36` | Blood Discovery | **Blood Discovery** (`#discovery`), filter by *Collections & BFS*, highlight `std.VecDeque` two-stack discovery & `@overflow(wrap)` IR fold. | "Reading stdlib source via `blood show` revealed `std.VecDeque` is a two-stack deque — not a ring buffer. And `@overflow(wrap)` drops trap IR so LLVM folds a 1M sum from `226.5 µs` to `100 ns`." |
| `0:36–0:50` | Live Race & Blink | **Race Mode** (`#race`), click **Start Live Race** (show honest `queued → running → completed`), then switch to **Blink Mode** (`#blink`). | "Honest batch telemetry — zero fake per-maze progress. All three LLVM-backed native binaries sit right around `2.1–2.25 ms` per 100 mazes, ~30–32× faster than CPython." |
| `0:50–1:05` | Timing Boundaries | **Benchmark Results** (`#results`): flip between *Solver-Only Race* and *End-to-End Protocol*. | "Include process spawn and JSON parsing and C++/Rust edge Blood by ~1 ms — proving why solver-only and end-to-end timings must never be mixed." |
| `1:05–1:15` | Honest Wrap | Return to **Overview** / `release/diagrams/blood_discovery_highlights.png`. | "Blood `0.0.30` is early pre-alpha (`blood fmt` isn't built yet), and this is one BFS workload — not a full benchmark — but it's a genuinely thoughtful language." |
