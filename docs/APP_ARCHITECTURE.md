# Blood Rush Visual Laboratory Architecture (Stage 6)

## Overview
A zero-dependency local web laboratory serving an interactive 6-section UI backed by a safe Python stdlib HTTP/JSON server (`app/server.py`).

## Components
- **Backend:** [`app/server.py`](../app/server.py) (`ThreadingHTTPServer`, zero external dependencies)
  - Strictly allowlists 4 executables: `blood`, `python`, `cpp`, `rust` (`shell=False`, per-process timeouts).
  - Global lock prevents concurrent benchmark runs from corrupting timings (`HTTP 409`).
  - Scrubs local machine paths (`python_executable`) from API payloads.
  - Historical files (`stage5_*`, `latest.json`) are strictly read-only; live runs save to `live_<timestamp>.json`.
- **Discovery Data:** [`app/discoveries_data.py`](../app/discoveries_data.py) — 15 structured, verified Blood `0.0.30` cards backed by `experiments/blood/`.
- **Frontend:** [`frontend/index.html`](../frontend/index.html), [`frontend/style.css`](../frontend/style.css), [`frontend/app.js`](../frontend/app.js)
  - Sections: **Overview**, **Race Mode**, **Blink Mode**, **Maze Lab**, **Benchmark Results**, **Blood Discovery**.
  - Zero external CDN fonts/frameworks; responsive SVG charts and HTML5 Canvas maze player.

## Running Locally

```powershell
# Start the local laboratory server
python -m app.server 8765

# Open in browser
start http://127.0.0.1:8765/
```

## REST API Reference

| Method & Path | Purpose |
|---|---|
| `GET /api/overview` | Project metadata, 4 language configs, hardware, Stage 5 highlights, validation summary |
| `GET /api/discoveries` | 15 structured Blood `0.0.30` discovery cards |
| `GET /api/workloads` | Supported canonical workloads & SHA-256 hashes |
| `GET /api/results` | List historical Stage 5 & saved live result files |
| `GET /api/results/<name>` | Load validated JSON or parsed CSV rows (allowlisted filename regex) |
| `GET /api/maze/generate?width=50&height=50&seed=42&density_bps=2800` | Generate deterministic SplitMix64-v1 maze |
| `GET /api/maze/load?name=seed42\|batch&index=0` | Load canonical maze from disk |
| `POST /api/maze/solve` | Solve maze with real selected engine (`blood`/`python`/`cpp`/`rust`), validated against reference BFS |
| `POST /api/run/start` | Start live `race` or `blink` run across all 4 engines (single-run locked) |
| `GET /api/run/status` | Poll honest engine-level state (`queued`/`running`/`completed`/`stopped`/`error`) |
| `POST /api/run/stop` | Terminate active subprocess and mark run `stopped` |

## Limitations & Transparency
- **Honest telemetry:** Batch solver binaries do not emit per-maze live progress; the UI shows real per-engine state transitions only.
- **Exploration trace:** Official solver binaries emit `{found, path, path_length}` only. The optional wave animation in **Maze Lab** uses Python reference BFS computed *after* engine timing completes and is explicitly labeled as such.
- **Local-only:** Designed for local developer exploration on `127.0.0.1` — not intended for public internet deployment.

## Troubleshooting
- **Port in use:** Pass another port (`python -m app.server 8766`).
- **Missing native binary:** Rebuild with `blood build -o bfs_solver.exe`, `clang++ -O3 -std=c++20 -march=native`, or `rustc -C opt-level=3 -C target-cpu=native`.
- **Historical file unchanged check:** Run `python -m unittest tests/test_app_server.py -v`.
