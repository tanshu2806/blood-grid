# Stage 8 Demo Video Storyboard (Live Visual Race — 60s)

| Timestamp | View | Action | Narration |
|---|---|---|---|
| `0:00–0:08` | **Live Visual Race** (`#live-race`, `1920×1080` Presentation Mode) | Start with Blood vs Python on `50×50`, `seed=42`. Click **Start Race**. | "Watch Blood `0.0.30` and Python explore the exact same deterministic 50×50 maze — paired with real native solver verification." |
| `0:08–0:22` | Mid-race wave expansion | Pause briefly around ~40%, adjust Speed slider, Resume to completion. | "The wave replay is deterministic JavaScript BFS matching our canonical neighbor order so comparisons stay crystal clear." |
| `0:22–0:34` | Completion & Parity Banner | Show white shortest path (`98` moves) and the `PARITY PASS` table (`9.3 ms E2E` Blood vs `113.2 ms E2E` Python). | "Both real engine binaries verified independently via `/api/maze/solve` — exact path parity on `seed=42`!" |
| `0:34–0:48` | **Overlay Comparison** | Toggle *Alternate neighbor order on Engine B*, switch to **Overlay Comparison**, click **Instant**. | "Purple cells show overlap — even when two valid BFS orders explore differently, both still find an optimal 98-move shortest path." |
| `0:48–0:60` | **Blood Discovery & Results** | Jump briefly to `#discovery` (`std.VecDeque` card) and `#results` (Solver-Only vs End-to-End). | "And in real ABBA benchmarks, Blood `0.0.30` sits right alongside Rust and C++ with zero timed heap allocations. Pre-alpha, single workload — built to learn how Blood actually works." |
