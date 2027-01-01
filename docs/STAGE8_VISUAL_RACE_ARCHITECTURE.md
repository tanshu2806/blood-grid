# Stage 8 Architecture: Live Visual Race & Demo Studio

## Design Principles
1. **Strict scientific separation:**
   - **Visual replay — JavaScript BFS** (`frontend/replay_engine.js`): deterministic exploration event stream rendered smoothly via HTML5 Canvas (`requestAnimationFrame`).
   - **Real solver verification — native engine execution** (`POST /api/maze/solve`): executes the actual Blood, Rust, C++, and Python binaries separately and verifies reachability, shortest path length, and exact path parity.
2. **Zero backend changes & zero extra dependencies:** Reused the existing hardened Python `ThreadingHTTPServer` endpoints (`/api/maze/load`, `/api/maze/generate`, `/api/maze/solve`) and preserved `shell=False`, 4-engine allowlist, validation, and timeouts.
3. **Preservation:** All 6 existing sections, Stage 5 benchmarks, historical result files, and Blood experiments remain untouched.

## Modules
| File | Responsibility |
|---|---|
| [`frontend/replay_engine.js`](../frontend/replay_engine.js) | UMD module (browser + Node.js) implementing strict maze validation, deterministic BFS (`canonical` & `alt` neighbor order), event stream (`discover`, `visit`, `goal`, `path`, `complete`, `fail`), overlay overlap math, and parity checker. |
| [`frontend/visual_race.js`](../frontend/visual_race.js) | Race controller supporting Side-by-Side (2–4 engines), Overlay Comparison (2 engines + overlap color), Presentation Mode (16:9 / Fullscreen), synchronized `requestAnimationFrame` playback with `activeRunId` race-condition guard, real native solver verification, and Final Result/Parity banner. |
| [`tests/test_replay_engine.js`](../tests/test_replay_engine.js) | 10 dependency-free Node unit tests covering correctness, edge cases, determinism, event order, alt-order parity, overlap math, and error handling. |

## Differences Between Replay & Native Execution
- **JS Replay counters** (`Explored`, `Discovered`, `%`) reflect deterministic JavaScript BFS over the same maze so the wave animation can be played, paused, stepped, and compared cleanly.
- **Native solver metrics** (`Real native verify`, `Real Solver Parity`, `Real Solver E2E`) come strictly from executing the real engine binary via `/api/maze/solve` and represent **single-shot end-to-end** time (`process spawn + JSON + BFS + stdout`), never animation speed.
- No language "winner" is declared from replay speed.
