(function () {
  "use strict";

  const COLORS = {
    blood: "#ff3b5c",
    rust: "#ff8c38",
    rust_checked: "#ffb070",
    cpp: "#38a5ff",
    python: "#facc15",
  };

  let overviewData = null;
  let allDiscoveries = [];
  let pollTimer = null;
  let labMaze = null;
  let labSolution = null;
  let labExploredCursor = 0;
  let labPlaying = false;
  let labRaf = null;

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function inlineFmt(str) {
    return esc(str)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }

  async function apiGet(url) {
    const res = await fetch(url, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  // Navigation (supports URL hash deep links: #overview, #race, #blink, #mazelab, #results, #discovery)
  const VALID_SECTIONS = new Set(["overview", "live-race", "race", "blink", "mazelab", "results", "discovery"]);
  function showSection(id) {
    const target = VALID_SECTIONS.has(id) ? id : "overview";
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.section === target));
    document.querySelectorAll(".section").forEach((s) => s.classList.toggle("active", s.id === `section-${target}`));
    if (window.location.hash !== `#${target}`) {
      history.replaceState(null, "", `#${target}`);
    }
  }

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => showSection(btn.dataset.section));
  });
  document.querySelectorAll(".quick-card").forEach((btn) => {
    btn.addEventListener("click", () => showSection(btn.dataset.jump));
  });
  const initialHash = window.location.hash.replace(/^#/, "");
  if (VALID_SECTIONS.has(initialHash)) {
    showSection(initialHash);
  }
  window.addEventListener("hashchange", () => {
    const h = window.location.hash.replace(/^#/, "");
    if (VALID_SECTIONS.has(h)) showSection(h);
  });

  // Result tabs
  document.querySelectorAll("[data-rtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-rtab]").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".rtab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`rtab-${btn.dataset.rtab}`).classList.add("active");
    });
  });

  // Generic crisp horizontal SVG bar chart
  function renderSvgBarChart(containerId, items, { valueFmt, unitLabel, showRange = false }) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items.length) {
      el.innerHTML = `<div class="muted small">No measurements available yet.</div>`;
      return;
    }
    const maxVal = Math.max(...items.map((i) => (showRange && i.max != null ? i.max : i.value)), 1e-6);
    const width = 880;
    const rowH = 38;
    const padL = 148;
    const padR = 235;
    const padT = 10;
    const chartW = width - padL - padR;
    const height = padT + items.length * rowH + 22;

    const rows = items
      .map((item, idx) => {
        const y = padT + idx * rowH;
        const barW = Math.max(2, (item.value / maxVal) * chartW);
        const col = COLORS[item.key] || "#94a3b8";
        let rangeSvg = "";
        if (showRange && item.min != null && item.max != null) {
          const xMin = padL + (item.min / maxVal) * chartW;
          const xMax = padL + (item.max / maxVal) * chartW;
          rangeSvg = `
            <line x1="${xMin.toFixed(1)}" y1="${y + 15}" x2="${xMax.toFixed(1)}" y2="${y + 15}" stroke="#e2e8f0" stroke-width="2" opacity="0.85" />
            <line x1="${xMin.toFixed(1)}" y1="${y + 9}" x2="${xMin.toFixed(1)}" y2="${y + 21}" stroke="#e2e8f0" stroke-width="1.5" />
            <line x1="${xMax.toFixed(1)}" y1="${y + 9}" x2="${xMax.toFixed(1)}" y2="${y + 21}" stroke="#e2e8f0" stroke-width="1.5" />
          `;
        }
        return `
          <text x="${padL - 10}" y="${y + 19}" text-anchor="end" fill="#e2e8f0" font-size="12" font-weight="600">${esc(item.label)}</text>
          <rect x="${padL}" y="${y + 6}" width="${chartW}" height="18" rx="5" fill="#181f2e" stroke="#273147" />
          <rect x="${padL}" y="${y + 6}" width="${barW.toFixed(1)}" height="18" rx="5" fill="${col}" opacity="0.92" />
          ${rangeSvg}
          <text x="${padL + chartW + 10}" y="${y + 19}" fill="#cbd5e1" font-family="ui-monospace,Consolas,monospace" font-size="11">${esc(valueFmt(item))}</text>
        `;
      })
      .join("");

    el.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(unitLabel)}">
        ${rows}
        <text x="${padL}" y="${height - 4}" fill="#94a1bd" font-size="10.5">${esc(unitLabel)}</text>
      </svg>
    `;
  }

  // 1. OVERVIEW
  function renderOverview(data) {
    overviewData = data;
    const h = data.historical;
    document.getElementById("overviewBadges").innerHTML = `
      <span class="badge blood">Blood 0.0.30</span>
      <span class="badge ok">100/100 Exact Parity</span>
      <span class="badge">${data.experiments_count} Discovery Cards</span>
      <span class="badge">SplitMix64-v1</span>
    `;

    document.getElementById("languageCards").innerHTML = data.languages
      .map(
        (l) => `
      <div class="lang-card ${esc(l.key)}">
        <div class="name">${esc(l.label)}</div>
        <div class="ver">${esc(l.version)}</div>
        <div class="meta">${esc(l.build)}</div>
        <div class="meta" style="margin-top:4px">Overflow: <code>${esc(l.overflow)}</code></div>
      </div>`
      )
      .join("");

    if (h) {
      document.getElementById("historicalDateBadge").textContent = `Historical · ${h.environment.timestamp_utc.slice(0, 10)}`;
      const bloodRace = h.solver_only.race.blood;
      const bloodBlink = h.solver_only.blink.blood;
      const pyRace = h.solver_only.race.python;
      const cppE2e = h.end_to_end.race_single_maze.cpp;
      document.getElementById("overviewHighlights").innerHTML = [
        ["Source file", data.historical_source],
        ["Blood Race Median (100 mazes)", `${bloodRace.elapsed_ms_stats.median.toFixed(3)} ms (${bloodRace.throughput_mazes_per_sec.toLocaleString()} /s)`],
        ["Python Race Median (100 mazes)", `${pyRace.elapsed_ms_stats.median.toFixed(3)} ms`],
        ["Blood Blink Median (200 ms)", `${bloodBlink.completed_mazes_stats.median.toFixed(0)} mazes`],
        ["Blood Timed Allocs / Copies", `${bloodRace.blood_telemetry.heap_allocs_timed} / ${bloodRace.blood_telemetry.buffer_copies_timed}`],
        ["Fastest Single-Shot E2E", `C++ ${cppE2e.elapsed_ms_stats.median.toFixed(3)} ms (spawn + JSON)`],
      ]
        .map(([k, v]) => `<div class="kv"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`)
        .join("");

      const hw = data.hardware || h.environment;
      document.getElementById("overviewEnv").innerHTML = [
        ["CPU", hw.cpu || h.environment.processor],
        ["OS", hw.os || h.environment.os],
        ["Architecture", hw.architecture || h.environment.architecture],
        ["Batch Workload", `${h.workload.batch_name} (${h.workload.count} mazes: ${h.workload.solvable_count} solvable / ${h.workload.unsolvable_count} unsolvable)`],
        ["Batch JSON SHA-256", `${h.workload.batch_json_sha256.slice(0, 22)}…`],
        ["Cross-Language Parity", data.validation.batch_protocol_parity],
        ["Explored Nodes Parity", data.validation.explored_nodes_parity],
      ]
        .map(([k, v]) => `<div class="kv"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`)
        .join("");

      // Populate Historical Race Bars in Race Mode
      renderHistoricalRaceBars(h);
      // Populate Historical Blink Chart in Blink Mode
      const bItems = Object.entries(h.solver_only.blink)
        .map(([k, v]) => ({
          key: k,
          label: v.language,
          value: v.completed_mazes_stats.median,
          min: v.completed_mazes_stats.min,
          max: v.completed_mazes_stats.max,
        }))
        .sort((a, b) => b.value - a.value);
      renderSvgBarChart("blinkHistoricalChart", bItems, {
        valueFmt: (i) => `${i.value.toFixed(0)} mazes [${i.min.toFixed(0)}–${i.max.toFixed(0)}]`,
        unitLabel: "Completed mazes in 200 ms (whiskers = min/max across 5 ABBA rounds)",
        showRange: true,
      });
    }
  }

  function renderHistoricalRaceBars(h) {
    const entries = Object.entries(h.solver_only.race)
      .map(([k, v]) => ({ key: k, ...v }))
      .sort((a, b) => a.elapsed_ms_stats.median - b.elapsed_ms_stats.median);
    const maxTp = Math.max(...entries.map((e) => e.throughput_mazes_per_sec));
    const barsEl = document.getElementById("raceHistoricalBars");
    barsEl.innerHTML = entries
      .map((e) => {
        const pct = (e.throughput_mazes_per_sec / maxTp) * 100;
        return `
          <div class="bar-row">
            <div class="bar-meta">
              <span><strong>${esc(e.language)}</strong></span>
              <span class="bar-val">${e.elapsed_ms_stats.median.toFixed(3)} ms median · ${e.throughput_mazes_per_sec.toLocaleString()} mazes/s</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" data-target="${pct.toFixed(2)}" data-ms="${e.elapsed_ms_stats.median}" style="width:${pct.toFixed(2)}%;background:${COLORS[e.key] || "#64748b"}"></div>
            </div>
          </div>`;
      })
      .join("");
  }

  document.getElementById("replayHistoricalRaceBtn").addEventListener("click", () => {
    const fills = Array.from(document.querySelectorAll("#raceHistoricalBars .bar-fill"));
    if (!fills.length) return;
    const maxMs = Math.max(...fills.map((f) => Number(f.dataset.ms)));
    const start = performance.now();
    const displayMaxMs = 2400;
    function frame(now) {
      const elapsed = now - start;
      let done = true;
      fills.forEach((f) => {
        const dur = Math.max(120, (Number(f.dataset.ms) / maxMs) * displayMaxMs);
        const p = Math.min(elapsed / dur, 1);
        f.style.width = `${(p * 100).toFixed(1)}%`;
        if (p < 1) done = false;
      });
      if (!done) requestAnimationFrame(frame);
      else setTimeout(() => fills.forEach((f) => (f.style.width = `${f.dataset.target}%`)), 600);
    }
    requestAnimationFrame(frame);
  });

  // 2 & 3. LIVE RACE / BLINK RUNS
  async function loadWorkloads() {
    const data = await apiGet("/api/workloads");
    const opts = data.workloads
      .filter((w) => w.supports_race_blink)
      .map((w) => `<option value="${esc(w.id)}">${esc(w.label)}</option>`)
      .join("");
    document.getElementById("raceWorkload").innerHTML = opts;
    document.getElementById("blinkWorkload").innerHTML = opts;
  }

  function renderRunSnapshot(snap) {
    const isRace = snap.mode === "race";
    const statusId = isRace ? "raceRunStatus" : "blinkRunStatus";
    const savedId = isRace ? "raceSavedBadge" : "blinkSavedBadge";
    const cardsId = isRace ? "raceEngineCards" : "blinkEngineCards";

    const stEl = document.getElementById(statusId);
    if (stEl) stEl.textContent = snap.status + (snap.error ? `: ${snap.error}` : "");

    const savedEl = document.getElementById(savedId);
    if (savedEl && snap.saved_file) savedEl.textContent = `Saved: ${snap.saved_file}`;

    const running = snap.status === "running";
    document.getElementById("raceStartBtn").disabled = running;
    document.getElementById("blinkStartBtn").disabled = running;
    document.getElementById("raceStopBtn").disabled = !running;
    document.getElementById("blinkStopBtn").disabled = !running;

    const enginesEl = document.getElementById(cardsId);
    if (enginesEl && snap.engines) {
      enginesEl.innerHTML = Object.entries(snap.engines)
        .map(([k, info]) => {
          let detail = "waiting in queue";
          if (info.state === "running") detail = "executing native batch…";
          if (info.state === "error") detail = `error: ${info.error}`;
          if (info.state === "completed" && info.result) {
            detail = isRace
              ? `${(info.result.median_ns / 1e6).toFixed(3)} ms · ${info.result.throughput_mazes_per_sec.toLocaleString()} /s`
              : `${info.result.completed_mazes.toLocaleString()} mazes in ${(info.result.elapsed_ns / 1e6).toFixed(1)} ms`;
          }
          return `
            <div class="eng-chip" style="border-top:2px solid ${COLORS[k] || "#64748b"}">
              <div class="top"><span>${esc(k)}</span><span>${esc(info.state)}</span></div>
              <div class="detail">${esc(detail)}</div>
            </div>`;
        })
        .join("");
    }

    const doneList = Object.entries(snap.engines || {})
      .filter(([, v]) => v.state === "completed" && v.result)
      .map(([k, v]) => ({ key: k, ...v.result }));

    if (isRace && doneList.length) {
      doneList.sort((a, b) => a.median_ns - b.median_ns);
      renderSvgBarChart(
        "raceLiveChart",
        doneList.map((d) => ({ key: d.key, label: d.language, value: d.median_ns / 1e6 })),
        { valueFmt: (i) => `${i.value.toFixed(3)} ms median`, unitLabel: "Live solver-only median (ms per 100 mazes — lower is faster)" }
      );
      document.querySelector("#raceLiveTable tbody").innerHTML = doneList
        .map(
          (d) => `
          <tr>
            <td>${esc(d.language)}</td>
            <td>${esc(d.correctness_status)}</td>
            <td>${(d.median_ns / 1e6).toFixed(3)} ms</td>
            <td>${(d.mean_ns / 1e6).toFixed(3)} ms</td>
            <td>${Number(d.throughput_mazes_per_sec).toLocaleString()} /s</td>
            <td>${d.found_count_per_rep} / ${d.mazes_per_rep - d.found_count_per_rep}</td>
            <td>${d.found_count_per_rep}/${d.path_length_sum_per_rep}</td>
          </tr>`
        )
        .join("");
    }

    if (!isRace && doneList.length) {
      doneList.sort((a, b) => b.completed_mazes - a.completed_mazes);
      renderSvgBarChart(
        "blinkLiveChart",
        doneList.map((d) => ({ key: d.key, label: d.language, value: d.completed_mazes })),
        { valueFmt: (i) => `${i.value.toLocaleString()} mazes`, unitLabel: `Live solver-only Blink (${snap.budget_ms} ms budget — higher is faster)` }
      );
    }

    if (!running && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
      loadResultFiles();
    }
  }

  async function startLiveRun(mode) {
    try {
      const payload =
        mode === "race"
          ? {
              mode: "race",
              workload: document.getElementById("raceWorkload").value,
              warmup: Number(document.getElementById("raceWarmup").value),
              reps: Number(document.getElementById("raceReps").value),
            }
          : {
              mode: "blink",
              workload: document.getElementById("blinkWorkload").value,
              warmup: Number(document.getElementById("blinkWarmup").value),
              budget_ms: Number(document.getElementById("blinkBudgetMs").value),
            };
      const snap = await apiPost("/api/run/start", payload);
      renderRunSnapshot(snap);
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = setInterval(async () => {
        try {
          const s = await apiGet("/api/run/status");
          renderRunSnapshot(s);
        } catch (err) {
          console.error(err);
        }
      }, 300);
    } catch (err) {
      alert(err.message);
    }
  }

  document.getElementById("raceStartBtn").addEventListener("click", () => startLiveRun("race"));
  document.getElementById("blinkStartBtn").addEventListener("click", () => startLiveRun("blink"));
  document.getElementById("raceStopBtn").addEventListener("click", () => apiPost("/api/run/stop"));
  document.getElementById("blinkStopBtn").addEventListener("click", () => apiPost("/api/run/stop"));

  // 4. MAZE LAB
  const canvas = document.getElementById("labCanvas");
  const ctx = canvas.getContext("2d");

  function drawLab() {
    if (!labMaze) return;
    const w = labMaze.width;
    const h = labMaze.height;
    const cellW = canvas.width / w;
    const cellH = canvas.height / h;

    ctx.fillStyle = "#0b0e16";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.fillStyle = "#242d40";
    for (let y = 0; y < h; y++) {
      const row = labMaze.grid[y];
      for (let x = 0; x < w; x++) {
        if (row[x] === "#") {
          ctx.fillRect(x * cellW, y * cellH, Math.max(1, cellW - 0.5), Math.max(1, cellH - 0.5));
        }
      }
    }

    const explored = (labSolution && labSolution.reference_explored) || [];
    const limit = Math.min(labExploredCursor, explored.length);
    for (let i = 0; i < limit; i++) {
      const [x, y] = explored[i];
      ctx.fillStyle = i >= limit - 18 ? "rgba(56, 189, 248, 0.72)" : "rgba(56, 189, 248, 0.24)";
      ctx.fillRect(x * cellW, y * cellH, Math.max(1, cellW - 0.5), Math.max(1, cellH - 0.5));
    }

    if (labSolution && labSolution.found && (!explored.length || limit >= explored.length)) {
      ctx.fillStyle = "#fde047";
      for (const [x, y] of labSolution.path) {
        ctx.fillRect(x * cellW + 0.8, y * cellH + 0.8, Math.max(1.5, cellW - 1.6), Math.max(1.5, cellH - 1.6));
      }
    }

    const [sx, sy] = labMaze.start;
    const [gx, gy] = labMaze.goal;
    ctx.fillStyle = "#22c55e";
    ctx.fillRect(sx * cellW, sy * cellH, cellW, cellH);
    ctx.fillStyle = "#ff3b5c";
    ctx.fillRect(gx * cellW, gy * cellH, cellW, cellH);
  }

  function stopLabAnim() {
    labPlaying = false;
    document.getElementById("labPlayBtn").textContent = "Play";
    if (labRaf !== null) cancelAnimationFrame(labRaf);
  }

  async function loadLabMaze() {
    stopLabAnim();
    const preset = document.getElementById("labPreset").value;
    if (preset === "seed42") {
      labMaze = await apiGet("/api/maze/load?name=seed42");
    } else if (preset === "dense35") {
      labMaze = await apiGet("/api/maze/generate?width=50&height=50&seed=280&density_bps=3500");
    } else if (preset === "twisted38") {
      labMaze = await apiGet("/api/maze/generate?width=50&height=50&seed=173&density_bps=3800");
    } else if (preset === "batch") {
      const idx = Number(document.getElementById("labBatchIdx").value);
      labMaze = await apiGet(`/api/maze/load?name=batch&index=${idx}`);
    } else {
      const w = Number(document.getElementById("labWidth").value);
      const h = Number(document.getElementById("labHeight").value);
      const seed = Number(document.getElementById("labSeed").value);
      const d = Number(document.getElementById("labDensity").value);
      labMaze = await apiGet(`/api/maze/generate?width=${w}&height=${h}&seed=${seed}&density_bps=${d}`);
    }
    labSolution = null;
    labExploredCursor = 0;
    drawLab();
  }

  async function solveLabMaze() {
    if (!labMaze) await loadLabMaze();
    stopLabAnim();
    const engine = document.getElementById("labEngine").value;
    const includeTrace = document.getElementById("labIncludeTrace").checked;
    try {
      const sol = await apiPost("/api/maze/solve", {
        engine,
        maze: labMaze,
        include_reference_trace: includeTrace,
      });
      labSolution = sol;
      labExploredCursor = sol.reference_explored ? sol.reference_explored.length : 0;
      drawLab();
      document.getElementById("labStats").innerHTML = `
        <div class="stat"><div class="k">Status (${esc(sol.language)})</div><div class="v">${sol.found ? "FOUND" : "UNREACHABLE"}</div></div>
        <div class="stat"><div class="k">Path Length</div><div class="v">${sol.found ? sol.path_length : "—"}</div></div>
        <div class="stat"><div class="k">End-to-End</div><div class="v">${sol.end_to_end_ms.toFixed(2)} ms</div></div>
        <div class="stat"><div class="k">Validated</div><div class="v">${sol.validated ? "OPTIMAL" : "FAIL"}</div></div>
      `;
      document.getElementById("labTelemetryNote").innerHTML = `<strong>Telemetry source:</strong> ${esc(sol.exploration_telemetry_source)}`;
    } catch (err) {
      alert(err.message);
    }
  }

  document.getElementById("labLoadBtn").addEventListener("click", () => loadLabMaze().catch((e) => alert(e.message)));
  document.getElementById("labSolveBtn").addEventListener("click", solveLabMaze);
  document.getElementById("labPlayBtn").addEventListener("click", () => {
    if (!labSolution || !labSolution.reference_explored) return;
    if (labPlaying) return stopLabAnim();
    if (labExploredCursor >= labSolution.reference_explored.length) labExploredCursor = 0;
    labPlaying = true;
    document.getElementById("labPlayBtn").textContent = "Pause";
    function tick() {
      if (!labPlaying) return;
      labExploredCursor = Math.min(labExploredCursor + Number(document.getElementById("labSpeed").value), labSolution.reference_explored.length);
      drawLab();
      if (labExploredCursor >= labSolution.reference_explored.length) return stopLabAnim();
      labRaf = requestAnimationFrame(tick);
    }
    labRaf = requestAnimationFrame(tick);
  });
  document.getElementById("labStepBtn").addEventListener("click", () => {
    stopLabAnim();
    if (!labSolution || !labSolution.reference_explored) return;
    labExploredCursor = Math.min(labExploredCursor + 20, labSolution.reference_explored.length);
    drawLab();
  });
  document.getElementById("labInstantBtn").addEventListener("click", () => {
    stopLabAnim();
    if (!labSolution || !labSolution.reference_explored) return;
    labExploredCursor = labSolution.reference_explored.length;
    drawLab();
  });
  document.getElementById("labResetBtn").addEventListener("click", () => {
    stopLabAnim();
    labExploredCursor = 0;
    drawLab();
  });

  // 5. BENCHMARK RESULTS EXPLORER
  async function loadResultFiles() {
    const data = await apiGet("/api/results");
    const sel = document.getElementById("resultFileSelect");
    const prev = sel.value;
    sel.innerHTML = data.files
      .map((f) => `<option value="${esc(f.name)}">${esc(f.name)} (${f.kind})</option>`)
      .join("");
    const preferred = data.files.find((f) => f.name.startsWith("stage5_") && f.format === "json");
    sel.value = prev && data.files.some((f) => f.name === prev) ? prev : preferred ? preferred.name : data.files[0]?.name || "";
    if (sel.value) await inspectResultFile(sel.value);
  }

  document.getElementById("blinkBudgetMs").addEventListener("input", (e) => {
    const val = Number(e.target.value);
    const badge = document.getElementById("blinkSavedBadge");
    if (val !== 200) {
      badge.textContent = `Custom budget: ${val} ms (official Stage 5 is 200 ms)`;
      badge.className = "badge warn";
    } else {
      badge.textContent = "Matches official Stage 5 200 ms budget";
      badge.className = "badge muted";
    }
  });

  async function inspectResultFile(name) {
    const data = await apiGet(`/api/results/${encodeURIComponent(name)}`);
    document.getElementById("rawMeta").textContent = name;

    // Reset all panels cleanly so stale charts never remain from a previous file
    const clearMsg = (msg) => `<div class="muted small">${esc(msg)}</div>`;
    document.getElementById("resultsRaceChart").innerHTML = clearMsg("Not available for this file format.");
    document.querySelector("#resultsRaceTable tbody").innerHTML = "";
    document.getElementById("resultsBlinkChart").innerHTML = clearMsg("Not available for this file format.");
    document.querySelector("#resultsBlinkTable tbody").innerHTML = "";
    document.getElementById("resultsE2eChart").innerHTML = clearMsg("Not available for this file format.");
    document.querySelector("#resultsE2eTable tbody").innerHTML = "";

    // Render CSV rows nicely as a preview table if CSV
    if (Array.isArray(data.rows)) {
      const sample = data.rows.slice(0, 120);
      const cols = sample.length ? Object.keys(sample[0]) : [];
      document.getElementById("rawViewer").innerHTML = `<div class="muted small" style="margin-bottom:8px">Showing ${sample.length} of ${data.rows.length} CSV rows.</div>` +
        `<div class="table-wrap"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
        sample.map((r) => `<tr>${cols.map((c) => `<td>${esc(r[c])}</td>`).join("")}</tr>`).join("") +
        `</tbody></table></div>`;
      return;
    }

    document.getElementById("rawViewer").textContent = JSON.stringify(data, null, 2).slice(0, 60000);

    // Handle live run JSON (`blood-rush-live-v1`)
    if (data.schema === "blood-rush-live-v1") {
      const items = Object.entries(data.results || {}).map(([k, v]) => ({ key: k, ...v }));
      if (data.mode === "race" && items.length) {
        items.sort((a, b) => a.median_ns - b.median_ns);
        renderSvgBarChart(
          "resultsRaceChart",
          items.map((e) => ({ key: e.key, label: e.language || e.key, value: e.median_ns / 1e6 })),
          { valueFmt: (i) => `${i.value.toFixed(3)} ms`, unitLabel: "Live solver-only median (ms per 100 mazes)" }
        );
      } else if (data.mode === "blink" && items.length) {
        items.sort((a, b) => b.completed_mazes - a.completed_mazes);
        renderSvgBarChart(
          "resultsBlinkChart",
          items.map((e) => ({ key: e.key, label: e.language || e.key, value: e.completed_mazes })),
          { valueFmt: (i) => `${i.value.toLocaleString()} mazes`, unitLabel: `Live solver-only Blink (${data.config.budget_ms} ms)` }
        );
      }
      return;
    }

    // Handle legacy `latest.json`
    if (Array.isArray(data.race) && Array.isArray(data.blink)) {
      const rSorted = [...data.race].sort((a, b) => a.median_ns - b.median_ns);
      renderSvgBarChart(
        "resultsRaceChart",
        rSorted.map((e) => ({ key: e.key, label: e.label || e.key, value: e.median_ns / 1e6 })),
        { valueFmt: (i) => `${i.value.toFixed(3)} ms`, unitLabel: "Legacy latest.json solver-only median (ms per 100 mazes)" }
      );
      const bSorted = [...data.blink].sort((a, b) => b.completed_mazes - a.completed_mazes);
      renderSvgBarChart(
        "resultsBlinkChart",
        bSorted.map((e) => ({ key: e.key, label: e.label || e.key, value: e.completed_mazes })),
        { valueFmt: (i) => `${i.value.toLocaleString()} mazes`, unitLabel: "Legacy latest.json Blink (200 ms)" }
      );
      return;
    }

    if (data.schema === "blood-rush-stage5-v1") {
      // Solver-only Race
      const rEntries = Object.entries(data.solver_only.race)
        .map(([k, v]) => ({ key: k, ...v }))
        .sort((a, b) => a.elapsed_ms_stats.median - b.elapsed_ms_stats.median);
      renderSvgBarChart(
        "resultsRaceChart",
        rEntries.map((e) => ({
          key: e.key,
          label: e.language,
          value: e.elapsed_ms_stats.median,
          min: e.elapsed_ms_stats.min,
          max: e.elapsed_ms_stats.max,
        })),
        {
          valueFmt: (i) => `${i.value.toFixed(3)} ms [${i.min.toFixed(2)}–${i.max.toFixed(2)}]`,
          unitLabel: "Median ms per 100 mazes (whiskers = min/max across 50 ABBA reps; lower is faster)",
          showRange: true,
        }
      );
      document.querySelector("#resultsRaceTable tbody").innerHTML = rEntries
        .map((e) => {
          const s = e.elapsed_ms_stats;
          return `<tr>
            <td>${esc(e.language)}</td><td>${s.median.toFixed(3)} ms</td><td>${s.mean.toFixed(3)} ms</td>
            <td>${s.min.toFixed(3)}</td><td>${s.max.toFixed(3)}</td><td>${s.stdev.toFixed(3)}</td>
            <td>${e.throughput_mazes_per_sec.toLocaleString()} /s</td><td>${esc(e.overflow_mode)}</td>
          </tr>`;
        })
        .join("");

      // Solver-only Blink
      const bEntries = Object.entries(data.solver_only.blink)
        .map(([k, v]) => ({ key: k, ...v }))
        .sort((a, b) => b.completed_mazes_stats.median - a.completed_mazes_stats.median);
      renderSvgBarChart(
        "resultsBlinkChart",
        bEntries.map((e) => ({
          key: e.key,
          label: e.language,
          value: e.completed_mazes_stats.median,
          min: e.completed_mazes_stats.min,
          max: e.completed_mazes_stats.max,
        })),
        {
          valueFmt: (i) => `${i.value.toFixed(0)} mazes [${i.min.toFixed(0)}–${i.max.toFixed(0)}]`,
          unitLabel: "Mazes solved in 200 ms (whiskers = min/max across 5 ABBA rounds; higher is faster)",
          showRange: true,
        }
      );
      document.querySelector("#resultsBlinkTable tbody").innerHTML = bEntries
        .map((e) => {
          const c = e.completed_mazes_stats;
          return `<tr>
            <td>${esc(e.language)}</td><td>${c.median.toFixed(0)}</td><td>${c.min.toFixed(0)}</td>
            <td>${c.max.toFixed(0)}</td><td>${c.stdev.toFixed(1)}</td><td>${e.elapsed_ms_stats.median.toFixed(2)} ms</td>
          </tr>`;
        })
        .join("");

      // End-to-End
      const eEntries = Object.entries(data.end_to_end.race_single_maze)
        .map(([k, v]) => ({ key: k, ...v, blink: data.end_to_end.blink_single_shot[k] }))
        .sort((a, b) => a.elapsed_ms_stats.median - b.elapsed_ms_stats.median);
      renderSvgBarChart(
        "resultsE2eChart",
        eEntries.map((e) => ({ key: e.key, label: e.language, value: e.elapsed_ms_stats.median })),
        {
          valueFmt: (i) => `${i.value.toFixed(3)} ms`,
          unitLabel: "End-to-end single-maze median (ms; includes spawn + JSON + BFS + stdout)",
        }
      );
      document.querySelector("#resultsE2eTable tbody").innerHTML = eEntries
        .map((e) => {
          const s = e.elapsed_ms_stats;
          return `<tr>
            <td>${esc(e.language)}</td><td>${s.median.toFixed(3)} ms</td><td>${s.mean.toFixed(3)} ms</td>
            <td>${s.stdev.toFixed(3)}</td><td>${e.blink.completed_mazes_stats.median.toFixed(0)} mazes</td>
          </tr>`;
        })
        .join("");
    }
  }

  document.getElementById("resultFileSelect").addEventListener("change", (e) => {
    inspectResultFile(e.target.value).catch((err) => alert(err.message));
  });

  // 6. BLOOD DISCOVERY NOTEBOOK
  function renderDiscoveries() {
    const q = document.getElementById("discSearch").value.trim().toLowerCase();
    const cat = document.getElementById("discCategory").value;
    const filtered = allDiscoveries.filter((d) => {
      if (cat !== "all" && d.category !== cat) return false;
      if (!q) return true;
      return `${d.title} ${d.category} ${d.investigated} ${d.actual} ${d.why_it_matters} ${d.code}`.toLowerCase().includes(q);
    });
    document.getElementById("discCount").textContent = `${filtered.length} / ${allDiscoveries.length} cards`;
    document.getElementById("discoveryGrid").innerHTML = filtered
      .map(
        (d) => `
      <article class="disc-card">
        <div class="disc-head">
          <div>
            <div class="disc-title">${inlineFmt(d.title)}</div>
            <div class="disc-meta">${esc(d.category)} · ${esc(d.evidence)}</div>
          </div>
          <span class="badge ${d.status === "VERIFIED" ? "ok" : "warn"}">${esc(d.status)}</span>
        </div>
        <div class="disc-row"><strong>Investigated:</strong> ${inlineFmt(d.investigated)}</div>
        <div class="disc-row"><strong>Expected:</strong> ${inlineFmt(d.expected)}</div>
        <div class="disc-row"><strong>Actual:</strong> ${inlineFmt(d.actual)}</div>
        <pre class="disc-code"><code>${esc(d.code)}</code></pre>
        <div class="disc-row"><strong>Why it matters:</strong> ${inlineFmt(d.why_it_matters)}</div>
      </article>`
      )
      .join("");
  }

  document.getElementById("discSearch").addEventListener("input", renderDiscoveries);
  document.getElementById("discCategory").addEventListener("change", renderDiscoveries);

  // BOOTSTRAP
  async function boot() {
    const dot = document.getElementById("serverDot");
    const statusText = document.getElementById("serverStatusText");
    try {
      const [ov, disc] = await Promise.all([apiGet("/api/overview"), apiGet("/api/discoveries")]);
      dot.classList.add("ok");
      statusText.textContent = "Backend API online";
      renderOverview(ov);

      allDiscoveries = disc.items || [];
      const cats = Array.from(new Set(allDiscoveries.map((d) => d.category)));
      document.getElementById("discCategory").innerHTML =
        `<option value="all">All categories</option>` + cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
      renderDiscoveries();

      await Promise.all([loadWorkloads(), loadResultFiles(), loadLabMaze()]);
      await solveLabMaze();
    } catch (err) {
      dot.classList.add("err");
      statusText.textContent = "API offline";
      console.error(err);
    }
  }

  boot();
})();
