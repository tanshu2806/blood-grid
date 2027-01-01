(function () {
  "use strict";

  const R = window.BloodRushReplay;
  if (!R) return;

  const ENGINE_META = {
    blood: { label: "Blood 0.0.30", color: "#ff3b5c", fill: "rgba(255, 59, 92, 0.36)", frontier: "rgba(251, 113, 133, 0.92)" },
    python: { label: "Python 3.13.9", color: "#facc15", fill: "rgba(250, 204, 21, 0.30)", frontier: "rgba(254, 240, 138, 0.92)" },
    cpp: { label: "C++ Clang++ 23.1.7", color: "#38a5ff", fill: "rgba(56, 165, 255, 0.34)", frontier: "rgba(125, 211, 252, 0.92)" },
    rust: { label: "Rust 1.101.0", color: "#ff8c38", fill: "rgba(255, 140, 56, 0.34)", frontier: "rgba(253, 186, 116, 0.92)" },
  };
  const OVERLAP_COLOR = "rgba(168, 85, 247, 0.56)";
  const PATH_COLOR = "#ffffff";

  let currentMaze = null;
  let activeRunId = 0; // Guards against race conditions on rapid restart/config change
  let mode = "side-by-side"; // "side-by-side" | "overlay" | "presentation"
  let configVisible = true;
  let entries = []; // [{ slot, engine, order, replay, cursor, done, nativeResult, canvas, ctx }]
  let playing = false;
  let paused = false;
  let rafId = null;
  let maxVisited = 0;
  let sharedCursor = 0;

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function el(id) {
    return document.getElementById(id);
  }

  function getSelectedEngines() {
    const chosen = [
      el("vrEngA").value,
      el("vrEngB").value,
      el("vrEngC").value,
      el("vrEngD").value,
    ].filter((v) => v && v !== "none");
    // Ensure at least two slots; if user picked same engine twice, allow visual compare cleanly
    return chosen.length >= 2 ? chosen : ["blood", "python"];
  }

  function setStatus(text, tone = "muted") {
    const pill = el("vrStatusPill");
    pill.textContent = text;
    pill.className = `badge ${tone}`;
  }

  function cancelAnim() {
    playing = false;
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
  }

  function updateButtons() {
    const hasEntries = entries.length > 0;
    const allDone = hasEntries && entries.every((e) => e.done);
    el("vrStartBtn").disabled = !currentMaze;
    el("vrPauseBtn").disabled = !playing && !paused;
    el("vrPauseBtn").textContent = paused ? "Resume" : "Pause";
    el("vrStepBtn").disabled = !hasEntries || allDone;
    el("vrInstantBtn").disabled = !hasEntries || allDone;
  }

  async function loadSelectedMaze() {
    cancelAnim();
    paused = false;
    activeRunId++;
    const preset = el("vrPreset").value;
    setStatus("Loading maze…", "warn");
    try {
      let maze;
      if (preset === "seed42") {
        const res = await fetch("/api/maze/load?name=seed42", { cache: "no-store" });
        maze = await res.json();
        if (!res.ok) throw new Error(maze.error || "Failed to load seed42");
      } else if (preset === "dense35") {
        const res = await fetch("/api/maze/generate?width=50&height=50&seed=280&density_bps=3500", { cache: "no-store" });
        maze = await res.json();
        if (!res.ok) throw new Error(maze.error || "Failed to generate dense 35% maze");
      } else if (preset === "twisted38") {
        const res = await fetch("/api/maze/generate?width=50&height=50&seed=173&density_bps=3800", { cache: "no-store" });
        maze = await res.json();
        if (!res.ok) throw new Error(maze.error || "Failed to generate twisted 38% maze");
      } else if (preset === "batch") {
        const idx = Number(el("vrBatchIdx").value || 0);
        const res = await fetch(`/api/maze/load?name=batch&index=${idx}`, { cache: "no-store" });
        maze = await res.json();
        if (!res.ok) throw new Error(maze.error || "Failed to load batch maze");
      } else {
        const w = Number(el("vrWidth").value || 50);
        const h = Number(el("vrHeight").value || 50);
        const seed = Number(el("vrSeed").value || 42);
        const d = Number(el("vrDensity").value || 2800);
        const res = await fetch(`/api/maze/generate?width=${w}&height=${h}&seed=${seed}&density_bps=${d}`, { cache: "no-store" });
        maze = await res.json();
        if (!res.ok) throw new Error(maze.error || "Failed to generate maze");
      }
      currentMaze = maze;
      el("vrWorkloadBadge").textContent = `${maze.width}×${maze.height} · seed ${maze.seed}`;
      el("vrResultBanner").hidden = true;
      buildRaceEntries();
      drawAll();
      updateMetrics();
      setStatus("Ready — press Start Race", "ok");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "blood");
    }
    updateButtons();
  }

  function buildRaceEntries() {
    const selected = getSelectedEngines();
    const useAltOnB = el("vrAltOrderB").checked;
    const arena = el("vrArena");
    arena.innerHTML = "";
    entries = [];
    maxVisited = 0;
    sharedCursor = 0;

    if (mode === "overlay") {
      // Overlay strictly compares Engine A and Engine B on one shared canvas
      const engA = selected[0];
      const engB = selected[1];
      const repA = R.runBfsReplay(currentMaze, { order: "canonical" });
      const repB = R.runBfsReplay(currentMaze, { order: useAltOnB ? "alt" : "canonical" });
      maxVisited = Math.max(repA.visitedOrder.length, repB.visitedOrder.length);

      const panel = document.createElement("div");
      panel.className = "vr-panel vr-panel-overlay";
      panel.innerHTML = `
        <div class="vr-panel-head">
          <div class="vr-panel-title">
            <span class="vr-dot" style="background:${ENGINE_META[engA].color}"></span>${esc(ENGINE_META[engA].label)}
            <span class="muted">vs</span>
            <span class="vr-dot" style="background:${ENGINE_META[engB].color}"></span>${esc(ENGINE_META[engB].label)}
            <span class="badge muted">Overlay Comparison</span>
          </div>
          <span class="badge muted" id="vrOverlayPct">0%</span>
        </div>
        <div class="vr-canvas-wrap"><canvas id="vrOverlayCanvas" width="600" height="600"></canvas></div>
        <div class="legend vr-legend">
          <span><i class="swatch" style="background:${ENGINE_META[engA].fill}"></i> ${esc(ENGINE_META[engA].label)} only</span>
          <span><i class="swatch" style="background:${ENGINE_META[engB].fill}"></i> ${esc(ENGINE_META[engB].label)} only</span>
          <span><i class="swatch" style="background:${OVERLAP_COLOR}"></i> Overlap (both visited)</span>
          <span><i class="swatch" style="background:${PATH_COLOR}"></i> Shortest path</span>
          <span><i class="swatch start"></i> Start</span>
          <span><i class="swatch goal"></i> Goal</span>
        </div>
        <div class="vr-metrics-row" id="vrOverlayMetrics"></div>
      `;
      arena.appendChild(panel);
      const canvas = el("vrOverlayCanvas");
      const ctx = canvas.getContext("2d");

      entries.push(
        { slot: 0, engine: engA, order: "canonical", replay: repA, cursor: 0, done: false, nativeResult: null, canvas, ctx },
        { slot: 1, engine: engB, order: useAltOnB ? "alt" : "canonical", replay: repB, cursor: 0, done: false, nativeResult: null, canvas, ctx },
      );
      arena.className = "vr-arena overlay-mode";
      return;
    }

    // Side-by-side or Presentation Mode (2 to 4 panels)
    const count = mode === "presentation" ? Math.min(selected.length, 4) : selected.length;
    arena.className = `vr-arena grid-${count <= 2 ? "2" : count === 3 ? "3" : "4"}`;
    selected.slice(0, count).forEach((eng, idx) => {
      const meta = ENGINE_META[eng] || ENGINE_META.blood;
      const order = idx === 1 && useAltOnB ? "alt" : "canonical";
      const replay = R.runBfsReplay(currentMaze, { order });
      if (replay.visitedOrder.length > maxVisited) maxVisited = replay.visitedOrder.length;

      const panel = document.createElement("div");
      panel.className = "vr-panel";
      panel.style.borderTopColor = meta.color;
      panel.innerHTML = `
        <div class="vr-panel-head">
          <div class="vr-panel-title">
            <span class="vr-dot" style="background:${meta.color}"></span>
            <strong>${esc(meta.label)}</strong>
            ${order === "alt" ? `<span class="badge warn">alt order</span>` : ""}
          </div>
          <span class="badge muted" id="vrSlotStatus-${idx}">ready</span>
        </div>
        <div class="vr-canvas-wrap"><canvas id="vrCanvas-${idx}" width="520" height="520"></canvas></div>
        <div class="vr-metrics-row" id="vrSlotMetrics-${idx}"></div>
      `;
      arena.appendChild(panel);
      const canvas = el(`vrCanvas-${idx}`);
      entries.push({
        slot: idx,
        engine: eng,
        order,
        replay,
        cursor: 0,
        done: false,
        nativeResult: null,
        canvas,
        ctx: canvas.getContext("2d"),
      });
    });
  }

  function drawBaseGrid(ctx, canvas) {
    const { width, height, grid } = currentMaze;
    const cw = canvas.width / width;
    const ch = canvas.height / height;
    ctx.fillStyle = "#0a0d14";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#232c40";
    for (let y = 0; y < height; y++) {
      const row = grid[y];
      for (let x = 0; x < width; x++) {
        if (row[x] === "#") {
          ctx.fillRect(x * cw, y * ch, Math.max(1, cw - 0.5), Math.max(1, ch - 0.5));
        }
      }
    }
    return { cw, ch };
  }

  function drawEndpoints(ctx, cw, ch) {
    const [sx, sy] = currentMaze.start;
    const [gx, gy] = currentMaze.goal;
    ctx.fillStyle = "#22c55e";
    ctx.fillRect(sx * cw, sy * ch, cw, ch);
    ctx.fillStyle = "#ff3b5c";
    ctx.fillRect(gx * cw, gy * ch, cw, ch);
  }

  function drawSideBySidePanel(entry) {
    const meta = ENGINE_META[entry.engine] || ENGINE_META.blood;
    const { ctx, canvas, replay } = entry;
    const { cw, ch } = drawBaseGrid(ctx, canvas);

    const limit = Math.min(entry.cursor, replay.visitedOrder.length);
    for (let i = 0; i < limit; i++) {
      const [x, y] = replay.visitedOrder[i];
      ctx.fillStyle = i >= limit - 12 ? meta.frontier : meta.fill;
      ctx.fillRect(x * cw, y * ch, Math.max(1, cw - 0.5), Math.max(1, ch - 0.5));
    }

    if (entry.done && replay.found) {
      ctx.fillStyle = PATH_COLOR;
      for (const [x, y] of replay.path) {
        ctx.fillRect(x * cw + 1, y * ch + 1, Math.max(1.6, cw - 2), Math.max(1.6, ch - 2));
      }
    }
    drawEndpoints(ctx, cw, ch);
  }

  function drawOverlay() {
    if (entries.length < 2) return;
    const eA = entries[0];
    const eB = entries[1];
    const { ctx, canvas } = eA;
    const { cw, ch } = drawBaseGrid(ctx, canvas);
    const metaA = ENGINE_META[eA.engine];
    const metaB = ENGINE_META[eB.engine];

    const state = new Uint8Array(currentMaze.width * currentMaze.height);
    const limA = Math.min(eA.cursor, eA.replay.visitedOrder.length);
    const limB = Math.min(eB.cursor, eB.replay.visitedOrder.length);
    for (let i = 0; i < limA; i++) {
      const [x, y] = eA.replay.visitedOrder[i];
      state[y * currentMaze.width + x] |= 1;
    }
    for (let i = 0; i < limB; i++) {
      const [x, y] = eB.replay.visitedOrder[i];
      state[y * currentMaze.width + x] |= 2;
    }

    for (let y = 0; y < currentMaze.height; y++) {
      for (let x = 0; x < currentMaze.width; x++) {
        const s = state[y * currentMaze.width + x];
        if (!s) continue;
        ctx.fillStyle = s === 3 ? OVERLAP_COLOR : s === 1 ? metaA.fill : metaB.fill;
        ctx.fillRect(x * cw, y * ch, Math.max(1, cw - 0.5), Math.max(1, ch - 0.5));
      }
    }

    if (eA.done && eB.done && eA.replay.found) {
      ctx.fillStyle = PATH_COLOR;
      for (const [x, y] of eA.replay.path) {
        ctx.fillRect(x * cw + 1, y * ch + 1, Math.max(1.6, cw - 2), Math.max(1.6, ch - 2));
      }
    }
    drawEndpoints(ctx, cw, ch);
  }

  function drawAll() {
    if (!currentMaze || !entries.length) return;
    if (mode === "overlay") drawOverlay();
    else entries.forEach(drawSideBySidePanel);
  }

  function updateMetrics() {
    if (mode === "overlay" && entries.length >= 2) {
      const eA = entries[0];
      const eB = entries[1];
      const ov = R.computeOverlap(eA.replay.visitedOrder, eA.cursor, eB.replay.visitedOrder, eB.cursor);
      const pct = maxVisited > 0 ? Math.round((Math.min(sharedCursor, maxVisited) / maxVisited) * 100) : 100;
      const pctEl = el("vrOverlayPct");
      if (pctEl) pctEl.textContent = `${pct}% replay`;
      const mEl = el("vrOverlayMetrics");
      if (mEl) {
        mEl.innerHTML = `
          <span><strong>${esc(ENGINE_META[eA.engine].label)} only:</strong> ${ov.onlyA}</span>
          <span><strong>${esc(ENGINE_META[eB.engine].label)} only:</strong> ${ov.onlyB}</span>
          <span><strong>Overlap:</strong> ${ov.overlap}</span>
          <span><strong>Shortest Path:</strong> ${eA.replay.found ? eA.replay.pathLength : "none"}</span>
        `;
      }
      return;
    }

    entries.forEach((e) => {
      const total = Math.max(1, e.replay.visitedOrder.length);
      const pct = Math.min(100, Math.round((e.cursor / total) * 100));
      const disc = Math.min(e.replay.discoveredOrder.length, e.cursor + 12);
      const sEl = el(`vrSlotStatus-${e.slot}`);
      if (sEl) {
        sEl.textContent = e.done ? (e.replay.found ? "replay done" : "unreachable") : playing ? "replaying" : paused ? "paused" : "ready";
        sEl.className = `badge ${e.done ? (e.replay.found ? "ok" : "warn") : "muted"}`;
      }
      const mEl = el(`vrSlotMetrics-${e.slot}`);
      if (mEl) {
        let nativeTag = "pending";
        if (e.nativeResult) {
          if (e.nativeResult.error) nativeTag = "FAIL";
          else nativeTag = `${e.nativeResult.end_to_end_ms.toFixed(1)} ms E2E`;
        }
        mEl.innerHTML = `
          <div class="vr-kv"><span>Explored (replay)</span><strong>${e.cursor} / ${e.replay.visitedOrder.length} (${pct}%)</strong></div>
          <div class="vr-kv"><span>Discovered (replay)</span><strong>${e.done ? e.replay.discoveredOrder.length : disc}</strong></div>
          <div class="vr-kv"><span>Shortest path</span><strong>${e.done ? (e.replay.found ? e.replay.pathLength : "none") : "…"}</strong></div>
          <div class="vr-kv"><span>Real native verify</span><strong>${esc(nativeTag)}</strong></div>
        `;
      }
    });
  }

  async function verifyRealSolvers(runId) {
    if (!currentMaze || !entries.length) return;
    await Promise.all(
      entries.map(async (entry) => {
        try {
          const res = await fetch("/api/maze/solve", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              engine: entry.engine,
              maze: currentMaze,
              include_reference_trace: false,
            }),
          });
          const data = await res.json();
          if (runId !== activeRunId) return;
          if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
          entry.nativeResult = data;
        } catch (err) {
          if (runId !== activeRunId) return;
          entry.nativeResult = { error: err.message };
        }
        updateMetrics();
        if (entries.every((e) => e.done)) showResultBanner();
      })
    );
  }

  function showResultBanner() {
    const banner = el("vrResultBanner");
    const canon = R.runBfsReplay(currentMaze, { order: "canonical" });
    const rows = entries.map((e) => {
      const parity = R.checkParity(canon, e.nativeResult);
      const parityBadge =
        parity.status === "exact"
          ? `<span class="badge ok">Exact match</span>`
          : parity.status === "optimal_alt"
          ? `<span class="badge warn">Optimal (alt path)</span>`
          : parity.status === "error"
          ? `<span class="badge blood">Error</span>`
          : `<span class="badge blood">Mismatch</span>`;
      const nativeMs = e.nativeResult && !e.nativeResult.error ? `${e.nativeResult.end_to_end_ms.toFixed(2)} ms E2E` : (e.nativeResult?.error || "verifying…");
      return `
        <tr>
          <td><span class="vr-dot" style="background:${ENGINE_META[e.engine].color}"></span> ${esc(ENGINE_META[e.engine].label)}</td>
          <td>${e.replay.found ? "FOUND" : "UNREACHABLE"}</td>
          <td>${e.replay.found ? e.replay.pathLength : "—"}</td>
          <td>${e.replay.visitedOrder.length}</td>
          <td>${parityBadge} <span class="muted small">${esc(parity.detail)}</span></td>
          <td>${esc(nativeMs)}</td>
        </tr>`;
    }).join("");

    const allVerified = entries.every((e) => e.nativeResult && !e.nativeResult.error);
    const allAgree = allVerified && entries.every((e) => R.checkParity(canon, e.nativeResult).status !== "mismatch");
    const hasAltOrder = entries.some((e) => e.order === "alt");
    const headline = allVerified
      ? allAgree
        ? canon.found
          ? `Result Verified: All selected engines agree — shortest path = ${canon.pathLength} moves`
          : "Result Verified: All selected engines agree — destination is unreachable"
        : "Parity Alert: One or more engines disagreed with reference BFS"
      : "Replay Complete — Verifying real native engines…";

    banner.innerHTML = `
      <div class="vr-result-head">
        <div>
          <h3>${esc(headline)}</h3>
          <p class="muted small">
            Visual replay is deterministic JavaScript BFS (NOT native execution speed). Real native timings above are single-shot <code>end_to_end</code> (spawn + JSON + BFS + stdout).
            ${hasAltOrder ? " Equal shortest lengths with different cell sequences occur because Engine B used an alternate valid neighbor ordering." : ""}
          </p>
        </div>
        <span class="badge ${allAgree ? "ok" : "warn"}">${allVerified ? (allAgree ? "PARITY PASS" : "CHECK") : "VERIFYING"}</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Engine</th>
              <th>Reachability</th>
              <th>Path Length</th>
              <th>Explored (JS Replay)</th>
              <th>Real Solver Parity</th>
              <th>Real Solver E2E</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    `;
    banner.hidden = false;
  }

  function advance(step) {
    sharedCursor = Math.min(maxVisited, sharedCursor + step);
    let allDone = true;
    entries.forEach((e) => {
      e.cursor = Math.min(sharedCursor, e.replay.visitedOrder.length);
      e.done = e.cursor >= e.replay.visitedOrder.length;
      if (!e.done) allDone = false;
    });
    drawAll();
    updateMetrics();
    if (allDone) {
      cancelAnim();
      paused = false;
      setStatus("Complete — see parity summary below", "ok");
      showResultBanner();
      updateButtons();
    }
    return allDone;
  }

  function startLoop() {
    const runId = activeRunId;
    function tick() {
      if (!playing || runId !== activeRunId) return;
      const speed = Number(el("vrSpeed").value || 18);
      if (!advance(speed)) {
        rafId = requestAnimationFrame(tick);
      }
    }
    playing = true;
    paused = false;
    updateButtons();
    rafId = requestAnimationFrame(tick);
  }

  function startRace() {
    if (!currentMaze) return;
    cancelAnim();
    activeRunId++;
    const runId = activeRunId;
    el("vrResultBanner").hidden = true;
    buildRaceEntries();
    drawAll();
    updateMetrics();
    setStatus("Replaying JS BFS + verifying native solvers…", "warn");
    verifyRealSolvers(runId);
    startLoop();
  }

  function togglePause() {
    if (playing) {
      cancelAnim();
      paused = true;
      setStatus("Paused", "muted");
    } else if (paused) {
      setStatus("Replaying…", "warn");
      startLoop();
    }
    updateButtons();
  }

  function setMode(nextMode) {
    mode = nextMode;
    document.querySelectorAll("[data-vrmode]").forEach((b) => b.classList.toggle("active", b.dataset.vrmode === nextMode));
    const section = el("section-live-race");
    const isPres = nextMode === "presentation";
    section.classList.toggle("presentation-active", isPres);
    configVisible = !isPres;
    el("vrConfigCard").hidden = isPres;
    el("vrToggleConfigBtn").textContent = isPres ? "Show Config" : "Hide Config";
    if (currentMaze) {
      cancelAnim();
      paused = false;
      el("vrResultBanner").hidden = true;
      buildRaceEntries();
      drawAll();
      updateMetrics();
      updateButtons();
    }
  }

  function toggleConfig() {
    configVisible = !configVisible;
    el("vrConfigCard").hidden = !configVisible;
    el("vrToggleConfigBtn").textContent = configVisible ? "Hide Config" : "Show Config";
  }

  function init() {
    if (!el("section-live-race")) return;

    document.querySelectorAll("[data-vrmode]").forEach((btn) => {
      btn.addEventListener("click", () => setMode(btn.dataset.vrmode));
    });
    el("vrToggleConfigBtn").addEventListener("click", toggleConfig);
    el("vrFullscreenBtn").addEventListener("click", () => {
      const target = el("section-live-race");
      if (!document.fullscreenElement) {
        setMode("presentation");
        if (target.requestFullscreen) target.requestFullscreen().catch(() => {});
      } else {
        document.exitFullscreen().catch(() => {});
      }
    });
    el("vrLoadBtn").addEventListener("click", loadSelectedMaze);
    el("vrStartBtn").addEventListener("click", startRace);
    el("vrPauseBtn").addEventListener("click", togglePause);
    el("vrRestartBtn").addEventListener("click", startRace);
    el("vrStepBtn").addEventListener("click", () => {
      cancelAnim();
      paused = true;
      advance(Number(el("vrSpeed").value || 18));
      updateButtons();
    });
    el("vrInstantBtn").addEventListener("click", () => {
      cancelAnim();
      advance(maxVisited + 10);
      if (entries.every((e) => !e.nativeResult)) {
        verifyRealSolvers(activeRunId);
      }
    });
    el("vrResetBtn").addEventListener("click", () => {
      cancelAnim();
      paused = false;
      sharedCursor = 0;
      entries.forEach((e) => { e.cursor = 0; e.done = false; });
      el("vrResultBanner").hidden = true;
      drawAll();
      updateMetrics();
      setStatus("Reset — ready to start", "ok");
      updateButtons();
    });

    ["vrEngA", "vrEngB", "vrEngC", "vrEngD", "vrAltOrderB"].forEach((id) => {
      el(id).addEventListener("change", () => {
        if (!currentMaze) return;
        cancelAnim();
        paused = false;
        el("vrResultBanner").hidden = true;
        buildRaceEntries();
        drawAll();
        updateMetrics();
        updateButtons();
      });
    });

    loadSelectedMaze();
  }

  init();
})();
