# Stage 7 Final Acceptance Report

> **Date:** 2027-01-01 · **Project:** Blood Rush · **Scope:** Final QA, Visual Polish & Release Preparation
> **Publication Status:** Ready for human review (**not** committed, pushed, deployed, or published).

## Acceptance Matrix

| Area | Status | Evidence |
|---|---|---|
| Repository Audit | **PASS** | Inspected `app/`, `frontend/`, `engines/`, `experiments/blood/`, `scripts/`, `tests/`, `benchmarks/results/`, `docs/`, `README.md`. |
| Backend & Security Verification | **PASS** | 4-engine allowlist, `shell=False`, `127.0.0.1` binding, path-traversal `400` block, `python_executable` scrubbing, `409` concurrency lock, `stop()` idle/active fix + cancellation lock-release test. |
| Benchmark Integrity | **PASS** | Historical SHA-256 verified unchanged (`stage5_20270101T084506Z.{json,csv}`, `latest.json`); Solver-Only & End-to-End strictly separated; custom Blink budget warns when `!= 200 ms`. |
| Desktop / Laptop / Tablet Visual QA | **PASS** | Real headless Chrome PNGs inspected for all 6 sections (`1440×900`) + `1366×768` + `768×1024`. Zero 404s (added inline SVG favicon), zero clipped SVG labels, inline `<code>` formatting in Discovery cards. |
| Mobile (`390×844`) Visual QA | **PASS** (with note) | Compact wrapped top nav renders cleanly; Chromium headless on Windows applies a minimum ~500px layout viewport inside a 390px crop, causing slight right-edge clipping in `overview_390x844.png` / `mazelab_390x844.png`. Verify on a physical mobile device / DevTools emulation before public announcement. |
| Interactive Functional QA | **PASS** | All 6 sections exercised via API & headless Chrome (`POST /api/maze/solve` executed live with Blood; Race cancel + lock release verified; live Blink verified; JSON/CSV/legacy result views verified without stale charts). |
| Blood Discovery Card Audit | **PASS** | All `15/15` discovery card evidence paths verified existing on disk; `EXPERIMENTAL` vs `VERIFIED` distinguished clearly. |
| Automated Test Suite | **PASS** | `node --check frontend/app.js` exit `0`; `python -m unittest discover -s tests -v` → **`Ran 40 tests in 3.165s — OK`**. |
| Public Presentation Package | **PASS** | Created `release/{screenshots,charts,diagrams,demo,presentation}/` with 10 real PNG screenshots, 3-panel matplotlib chart, architecture diagram, discovery highlights graphic, demo storyboard, and transparent LinkedIn post draft. |
| Publication / Push / Deploy | **NOT APPLICABLE** | Intentionally withheld pending explicit user permission. |

## Issues Discovered & Fixed in Stage 7
1. **Stale charts when switching result files** (`frontend/app.js`): now clears/updates panels cleanly for `stage5_*.json`, `stage5_*.csv` (rendered as table!), `live_*.json`, and `latest.json`.
2. **Idle `stop()` reporting `stopping: true`** (`app/server.py`): now returns `stopping: false` unless a run is actively executing.
3. **Missing `/favicon.ico` 404** (`frontend/index.html`): added inline SVG diamond favicon.
4. **SVG chart right-edge label clipping** (`frontend/app.js`): widened chart canvas (`880px`, `padR=235`) so min/max range whiskers never clip.
5. **Raw markdown backticks in Discovery cards** (`frontend/app.js`): added safe `inlineFmt()` escaping HTML before rendering `<code>` and `<strong>`.
6. **Raw CPU ID string** (`app/server.py`): exposed human-readable `AMD Ryzen 7 7435HS (8 cores / 16 logical)`.
7. **Responsive CSS cascade bug** (`frontend/style.css`): moved `@media (max-width: 920px)` after base `.sidebar`/`.nav` rules and fixed `minmax(0, ...)` grid tracks.
8. **Backticks in matplotlib discovery graphic** (`release/generate_assets.py`): cleaned for crisp rendering.

## Remaining Limitations
- Verify `390×844` mobile layout in real mobile/DevTools device emulation (headless Chrome on Windows enforces a wider internal layout floor).
- Live batch binaries report honest per-engine completion totals (no per-maze progress streaming).
- Benchmark findings represent one single-threaded `50×50` BFS workload on one Windows 11 laptop — **not** a comprehensive language benchmark.
- Blood `0.0.30` is early pre-alpha with experimental Windows support (`blood fmt` not implemented yet).
