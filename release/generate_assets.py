"""Generate publication-grade charts & diagrams from real Stage 5 JSON data."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
STAGE5_PATH = ROOT / "benchmarks" / "results" / "stage5_20270101T084506Z.json"
CHARTS_DIR = ROOT / "release" / "charts"
DIAG_DIR = ROOT / "release" / "diagrams"

COLORS = {
    "blood": "#e11d48",
    "rust": "#f97316",
    "rust_checked": "#fb923c",
    "cpp": "#38bdf8",
    "python": "#facc15",
}


def build_benchmark_chart() -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(STAGE5_PATH.read_text(encoding="utf-8"))

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4), facecolor="#0b0e16")
    fig.suptitle(
        "BLOOD RUSH — Stage 5 ABBA Measurements (Real Data, Strictly Separated Timing Boundaries)",
        color="#f8fafc", fontsize=14, fontweight="bold", y=0.98
    )

    for ax in axes:
        ax.set_facecolor("#121722")
        ax.tick_params(colors="#cbd5e1", labelsize=9)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("bottom", "left"):
            ax.spines[sp].set_color("#2e3a52")

    # Panel 1: Solver-Only Race (native zoomed + Python annotated)
    ax = axes[0]
    race = sorted(data["solver_only"]["race"].items(), key=lambda kv: kv[1]["elapsed_ms_stats"]["median"])
    labels = [v["language"] for _, v in race]
    medians = [v["elapsed_ms_stats"]["median"] for _, v in race]
    cols = [COLORS[k] for k, _ in race]
    y = range(len(labels))
    ax.barh(y, medians, color=cols, height=0.6)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("Median ms per 100 mazes (lower = faster)", color="#94a3b8", fontsize=9)
    ax.set_title("Solver-Only Race (50 ABBA reps)", color="#f8fafc", fontsize=11, fontweight="bold")
    for idx, val in enumerate(medians):
        ax.text(val + 1.0, idx, f"{val:.3f} ms", va="center", color="#e2e8f0", fontsize=8.5, family="monospace")
    ax.set_xlim(0, max(medians) * 1.24)

    # Panel 2: Solver-Only Blink (200 ms)
    ax = axes[1]
    blink = sorted(data["solver_only"]["blink"].items(), key=lambda kv: -kv[1]["completed_mazes_stats"]["median"])
    bl = [v["language"] for _, v in blink]
    bm = [v["completed_mazes_stats"]["median"] for _, v in blink]
    bmin = [v["completed_mazes_stats"]["median"] - v["completed_mazes_stats"]["min"] for _, v in blink]
    bmax = [v["completed_mazes_stats"]["max"] - v["completed_mazes_stats"]["median"] for _, v in blink]
    bc = [COLORS[k] for k, _ in blink]
    y2 = range(len(bl))
    ax.barh(y2, bm, color=bc, height=0.6, xerr=[bmin, bmax], ecolor="#e2e8f0", capsize=3)
    ax.set_yticks(list(y2))
    ax.set_yticklabels(bl)
    ax.invert_yaxis()
    ax.set_xlabel("Mazes solved in 200 ms (higher = faster)", color="#94a3b8", fontsize=9)
    ax.set_title("Solver-Only Blink (5 ABBA rounds)", color="#f8fafc", fontsize=11, fontweight="bold")
    for idx, val in enumerate(bm):
        ax.text(val + 160, idx, f"{val:.0f}", va="center", color="#e2e8f0", fontsize=8.5, family="monospace")
    ax.set_xlim(0, max(bm) * 1.18)

    # Panel 3: End-to-End Single-Shot Protocol
    ax = axes[2]
    e2e = sorted(data["end_to_end"]["race_single_maze"].items(), key=lambda kv: kv[1]["elapsed_ms_stats"]["median"])
    el = [v["language"] for _, v in e2e]
    em = [v["elapsed_ms_stats"]["median"] for _, v in e2e]
    ec = [COLORS[k] for k, _ in e2e]
    y3 = range(len(el))
    ax.barh(y3, em, color=ec, height=0.6)
    ax.set_yticks(list(y3))
    ax.set_yticklabels(el)
    ax.invert_yaxis()
    ax.set_xlabel("Median ms per maze incl. spawn + JSON", color="#94a3b8", fontsize=9)
    ax.set_title("End-to-End Protocol (10 reps)", color="#f8fafc", fontsize=11, fontweight="bold")
    for idx, val in enumerate(em):
        ax.text(val + 1.5, idx, f"{val:.2f} ms", va="center", color="#e2e8f0", fontsize=8.5, family="monospace")
    ax.set_xlim(0, max(em) * 1.24)

    fig.text(
        0.5, 0.015,
        "Windows 11 x86-64 · AMD Ryzen 7 7435HS · Batch SHA-256: 10456b50...f4f5f · Blood 0.0.30 (checked, 0 timed allocs) vs Rust 1.101.0 vs Clang++ 23.1.7 vs Python 3.13.9 · Not a comprehensive language benchmark.",
        ha="center", color="#94a3b8", fontsize=8
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.93])
    fig.savefig(CHARTS_DIR / "stage5_benchmark_comparison.png", dpi=160, facecolor="#0b0e16")
    plt.close(fig)


def build_architecture_diagram() -> None:
    DIAG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 6.2), facecolor="#0b0e16")
    ax.set_facecolor("#0b0e16")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")

    ax.text(50, 48.5, "BLOOD RUSH — System Architecture", ha="center", color="#f8fafc", fontsize=15, fontweight="bold")
    ax.text(50, 45.7, "Reproducible BFS research lab comparing Blood 0.0.30, Python, C++, and Rust", ha="center", color="#94a3b8", fontsize=10)

    def box(x, y, w, h, title, sub, edge="#334155", fill="#121722"):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
                           linewidth=1.6, edgecolor=edge, facecolor=fill)
        ax.add_patch(p)
        ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", color="#f8fafc", fontsize=10, fontweight="bold")
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center", color="#94a3b8", fontsize=8)

    # Top row: Workloads -> Engines -> Validator/Results
    box(4, 29, 21, 11, "Deterministic Workloads", "SplitMix64-v1 · SHA-256\n50x50 seed42 + 100-maze batch", "#38bdf8")
    box(33, 35, 16, 6.5, "Blood 0.0.30", "@derive(std.Json)\nchecked · 0 allocs", "#e11d48")
    box(52, 35, 16, 6.5, "Rust 1.101.0", "-O3 target-cpu=native\ndefault + checked", "#f97316")
    box(33, 26.5, 16, 6.5, "C++ Clang++ 23.1.7", "-O3 -std=c++20\n-march=native", "#38bdf8")
    box(52, 26.5, 16, 6.5, "Python 3.13.9", "CPython + deque\nreference BFS", "#facc15")
    box(75, 29, 21, 11, "Validator & Artifacts", "ENGINE_PROTOCOL_V1\n100/100 exact parity\nJSON + CSV (read-only)", "#22c55e")

    # Bottom row: Local API Server -> 6-section Frontend
    box(16, 7, 30, 11, "Safe Python API Server", "app/server.py · 127.0.0.1\n4-engine allowlist · shell=False\nsingle-run lock · Stop / Timeout", "#e11d48")
    box(54, 7, 32, 11, "6-Section Visual Lab UI", "Overview · Race · Blink\nMaze Lab · Benchmark Results\nBlood Discovery (15 cards)", "#818cf8")

    arrow_kw = dict(arrowstyle="->", color="#64748b", lw=1.6, mutation_scale=13)
    ax.annotate("", xy=(32.5, 34), xytext=(25.8, 34), arrowprops=arrow_kw)
    ax.annotate("", xy=(74.5, 34), xytext=(68.8, 34), arrowprops=arrow_kw)
    ax.annotate("", xy=(38, 18.8), xytext=(45, 25.8), arrowprops=arrow_kw)
    ax.annotate("", xy=(76, 18.8), xytext=(84, 28.3), arrowprops=arrow_kw)
    ax.annotate("", xy=(53.3, 12.5), xytext=(46.8, 12.5), arrowprops=arrow_kw)

    fig.savefig(DIAG_DIR / "architecture_diagram.png", dpi=160, facecolor="#0b0e16", bbox_inches="tight")
    plt.close(fig)


def build_discovery_graphic() -> None:
    DIAG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 6.6), facecolor="#0b0e16")
    ax.set_facecolor("#0b0e16")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")

    ax.text(50, 52.5, "What We Discovered About Blood 0.0.30", ha="center", color="#f8fafc", fontsize=15, fontweight="bold")
    ax.text(50, 49.5, "Verified experimentally on Windows 11 across 14 reproducible Blood packages", ha="center", color="#e11d48", fontsize=9.8, fontweight="bold")

    cards = [
        ("No let mut / No while let", "Locals are mutable until borrowed.\nPattern loops use while x is .Some(v).\nCrisp diagnostics suggest exact fixes."),
        ("Compile-Time Effect Mocking", "needs { std.sys.Fs } swaps in\nprovide { std.sys.MemFs } cleanly\nfor zero-disk deterministic tests."),
        ("std.VecDeque Is Two-Stack", "blood show revealed two Vec stacks\n(not a ring buffer): 3.46x slower in\nmicrobench, 1.11x in real 50x50 BFS."),
        ("Release Overflow Checks + IR", "Default release keeps overflow traps.\n@overflow(wrap) drops trap IR,\nfolding 1M sum: 226.5 us -> 100 ns."),
        ("Built-in JSON & Zero-Alloc", "1-line @derive(std.Json) decode;\nWriter.finish enforces depth == 0.\nstd.perf verified 0/0 allocs/copies."),
        ("Pre-Alpha Realities", "No blood fmt yet, no dyn Trait,\nno use imports, no std.math.\nargs()[0] is first user argument."),
    ]
    positions = [(4, 30), (35.5, 30), (67, 30), (4, 10), (35.5, 10), (67, 10)]
    for (x, y), (title, body) in zip(positions, cards):
        p = FancyBboxPatch((x, y), 29, 15, boxstyle="round,pad=0.6,rounding_size=1.2",
                           linewidth=1.5, edgecolor="#e11d48" if x == 4 else "#334155", facecolor="#121722")
        ax.add_patch(p)
        ax.text(x + 14.5, y + 11.4, title, ha="center", va="center", color="#f8fafc", fontsize=10, fontweight="bold")
        ax.text(x + 14.5, y + 5.6, body, ha="center", va="center", color="#cbd5e1", fontsize=8.6, linespacing=1.45)

    ax.text(50, 3.8, "Full 11-field research notebook: docs/BLOOD_LANGUAGE_DISCOVERY.md  ·  Blood 0.0.30 is early pre-alpha", ha="center", color="#94a3b8", fontsize=8.5)
    fig.savefig(DIAG_DIR / "blood_discovery_highlights.png", dpi=160, facecolor="#0b0e16", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    build_benchmark_chart()
    build_architecture_diagram()
    build_discovery_graphic()
    print("Generated release charts and diagrams.")
