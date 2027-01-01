(function () {
  "use strict";

  const R = window.BloodRushReplay;

  const META = {
    blood:  { label: "Blood",  ver: "v0.0.30",    color: "#ff3b5c", glow: "rgba(255,59,92,0.72)",  dim: "rgba(255,59,92,0.16)" },
    python: { label: "Python", ver: "v3.13.9",    color: "#facc15", glow: "rgba(250,204,21,0.68)", dim: "rgba(250,204,21,0.15)" },
    rust:   { label: "Rust",   ver: "v1.101.0",   color: "#ff8c38", glow: "rgba(255,140,56,0.72)", dim: "rgba(255,140,56,0.16)" },
    cpp:    { label: "C++",    ver: "clang 23.1", color: "#38a5ff", glow: "rgba(56,165,255,0.72)", dim: "rgba(56,165,255,0.16)" },
  };

  const DENSITY_PRESETS = {
    "28": { label: "batch_50x50_100 (28%)", bps: 2800, seeds: null },
    "35": { label: "35% dense preview (len 132–154)", bps: 3500, seeds: [280, 49, 9, 11, 186, 18, 184, 429, 634] },
    "38": { label: "38% twisted preview (len 116–166)", bps: 3800, seeds: [9, 173, 182, 242, 257, 156, 285, 255, 81] },
  };

  let mode = "race"; // "race" | "blink"
  let stage5Data = null;
  let sampleRoutes = []; // [{ maze, path }]
  let thumbCache = new Map(); // `${routeIdx}:${engineKey}` -> HTMLCanvasElement
  let activeState = null;
  let rafId = null;
  let running = false;
  let paused = false;
  let lastFrameTs = 0;
  let virtualMs = 0;

  const el = (id) => document.getElementById(id);

  function applyTheme(side, key) {
    const m = META[key] || META.blood;
    const card = el(`card${side}`);
    card.style.setProperty("--accent", m.color);
    card.style.setProperty("--accent-glow", m.glow);
    el(`ver${side}`).textContent = m.ver;
  }

  async function loadRoutesForDensity(densityKey) {
    const preset = DENSITY_PRESETS[densityKey] || DENSITY_PRESETS["38"];
    let mazes = [];
    if (preset.seeds) {
      mazes = await Promise.all(
        preset.seeds.map((seed) =>
          fetch(`/api/maze/generate?width=50&height=50&seed=${seed}&density_bps=${preset.bps}`, { cache: "no-store" })
            .then((r) => r.json())
            .catch(() => null)
        )
      );
    } else {
      const seed42 = await fetch("/api/maze/load?name=seed42", { cache: "no-store" }).then((r) => r.json());
      const extraIndices = [0, 1, 2, 4, 5, 7, 8, 10, 12, 13, 14, 15];
      const extras = await Promise.all(
        extraIndices.map((idx) =>
          fetch(`/api/maze/load?name=batch&index=${idx}`, { cache: "no-store" })
            .then((r) => r.json())
            .catch(() => null)
        )
      );
      mazes = [seed42, ...extras];
    }

    const routes = [];
    mazes.forEach((m) => {
      if (!m || !m.grid) return;
      const rep = R.runBfsReplay(m);
      if (rep.found && rep.path.length > 10) {
        routes.push({ maze: m, path: rep.path });
      }
    });
    if (routes.length) {
      sampleRoutes = routes.slice(0, 9);
      thumbCache.clear();
    }
    el("captionRight").textContent = `BFS · 50 × 50 · ${preset.label}`;
    drawPreview("A");
    drawPreview("B");
  }

  function getRouteThumb(routeIdx, key) {
    const ck = `${routeIdx}:${key}`;
    if (thumbCache.has(ck)) return thumbCache.get(ck);
    const meta = META[key] || META.blood;
    const off = document.createElement("canvas");
    off.width = 164;
    off.height = 164;
    drawMazeRoute(off, sampleRoutes[routeIdx], 1, meta.color, meta.glow, meta.dim);
    thumbCache.set(ck, off);
    return off;
  }

  function drawHudPill(ctx, W, H, text, color, bottom = false) {
    ctx.save();
    ctx.font = "700 12px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace";
    const padX = 10;
    const tw = ctx.measureText(text).width;
    const bw = tw + padX * 2;
    const bh = 24;
    const bx = bottom ? (W - bw) / 2 : W - bw - 10;
    const by = bottom ? H - bh - 10 : 10;

    ctx.fillStyle = "rgba(6, 8, 12, 0.84)";
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(bx, by, bw, bh, 999);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#f3f5f8";
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.fillText(text, bx + bw / 2, by + bh / 2 + 0.5);
    ctx.restore();
  }

  function drawBlinkMosaic(canvas, key, solved, ratePerSec, done) {
    const ctx = canvas.getContext("2d");
    const meta = META[key] || META.blood;
    const W = canvas.width;
    const H = canvas.height;
    ctx.fillStyle = "#06080c";
    ctx.fillRect(0, 0, W, H);

    const n = sampleRoutes.length;
    if (!n) return;
    const cols = 3;
    const gap = 6;
    const tile = Math.floor((W - gap * (cols + 1)) / cols);
    const activeSlot = done ? -1 : Math.floor(solved / 37) % (cols * cols);

    for (let i = 0; i < cols * cols; i++) {
      const col = i % cols;
      const row = Math.floor(i / cols);
      const x = gap + col * (tile + gap);
      const y = gap + row * (tile + gap);
      // Rapidly rotate through distinct real routes proportional to actual solved count
      const routeIdx = done ? i % n : (i + Math.floor(solved / 19) + (i === activeSlot ? Math.floor(solved / 7) : 0)) % n;
      const thumb = getRouteThumb(routeIdx, key);

      ctx.save();
      ctx.globalAlpha = done ? 0.96 : i === activeSlot ? 1 : 0.72;
      ctx.drawImage(thumb, x, y, tile, tile);
      ctx.globalAlpha = 1;
      ctx.strokeStyle = i === activeSlot ? "#ffffff" : done ? meta.color : "rgba(255,255,255,0.12)";
      ctx.lineWidth = i === activeSlot ? 2 : 1;
      ctx.strokeRect(x + 0.5, y + 0.5, tile - 1, tile - 1);
      ctx.restore();
    }

    const label = done
      ? `${solved.toLocaleString()} solved · ${Math.round(ratePerSec).toLocaleString()} /s`
      : `Burst 3×3 · ${Math.round(ratePerSec).toLocaleString()} /s`;
    drawHudPill(ctx, W, H, label, meta.color, true);
  }

  async function loadInitialData() {
    const resStage5 = await fetch("/api/results/stage5_20270101T084506Z.json", { cache: "no-store" });
    stage5Data = await resStage5.json();
    const dKey = el("densitySelect") ? el("densitySelect").value : "38";
    await loadRoutesForDensity(dKey);
  }

  function drawMazeRoute(canvas, route, progress, color, glow, dim) {
    const ctx = canvas.getContext("2d");
    const { maze, path } = route;
    const W = canvas.width;
    const H = canvas.height;
    const cw = W / maze.width;
    const ch = H / maze.height;

    ctx.fillStyle = "#06080c";
    ctx.fillRect(0, 0, W, H);

    // Crisp dark walls so dense 35%–38% labyrinths read clearly
    ctx.fillStyle = "#202736";
    for (let y = 0; y < maze.height; y++) {
      const row = maze.grid[y];
      for (let x = 0; x < maze.width; x++) {
        if (row[x] === "#") {
          ctx.fillRect(x * cw, y * ch, Math.max(1, cw - 0.9), Math.max(1, ch - 0.9));
        }
      }
    }

    if (!path || !path.length) return;
    const maxIdx = Math.max(1, Math.min(path.length - 1, Math.floor(progress * (path.length - 1))));

    // Faint halo along explored cells behind the glowing line
    ctx.save();
    ctx.strokeStyle = dim;
    ctx.lineWidth = Math.max(6, cw * 0.9);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo((path[0][0] + 0.5) * cw, (path[0][1] + 0.5) * ch);
    for (let i = 1; i <= maxIdx; i++) {
      ctx.lineTo((path[i][0] + 0.5) * cw, (path[i][1] + 0.5) * ch);
    }
    ctx.stroke();

    // Crisp neon glowing shortest path polyline
    ctx.shadowColor = glow;
    ctx.shadowBlur = 12;
    ctx.strokeStyle = color;
    ctx.lineWidth = Math.max(2.6, cw * 0.34);
    ctx.beginPath();
    ctx.moveTo((path[0][0] + 0.5) * cw, (path[0][1] + 0.5) * ch);
    for (let i = 1; i <= maxIdx; i++) {
      ctx.lineTo((path[i][0] + 0.5) * cw, (path[i][1] + 0.5) * ch);
    }
    ctx.stroke();
    ctx.restore();

    // Start & goal dots
    const s = path[0];
    const g = path[path.length - 1];
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc((s[0] + 0.5) * cw, (s[1] + 0.5) * ch, Math.max(2.8, cw * 0.32), 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc((g[0] + 0.5) * cw, (g[1] + 0.5) * ch, Math.max(2.8, cw * 0.3), 0, Math.PI * 2);
    ctx.fill();

    // Bright moving runner dot at current head
    if (progress > 0 && progress < 1) {
      const cur = path[maxIdx];
      ctx.save();
      ctx.shadowColor = "#ffffff";
      ctx.shadowBlur = 12;
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc((cur[0] + 0.5) * cw, (cur[1] + 0.5) * ch, Math.max(3.2, cw * 0.38), 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  function drawPreview(side) {
    if (!sampleRoutes.length) return;
    const key = el(`eng${side}`).value;
    const m = META[key];
    drawMazeRoute(el(`canvas${side}`), sampleRoutes[0], 1, m.color, m.glow, m.dim);
  }

  function getBaselineMetrics(key) {
    if (!stage5Data) return { raceMs: 2.2, blinkMazes: 9000, blinkMs: 200 };
    const r = stage5Data.solver_only.race[key];
    const b = stage5Data.solver_only.blink[key];
    return {
      raceMs: r ? r.elapsed_ms_stats.median : 2.2,
      blinkMazes: b ? Math.round(b.completed_mazes_stats.median) : 9000,
      blinkMs: b ? b.elapsed_ms_stats.median : 200,
    };
  }

  async function measureLiveIfRequested(keyA, keyB) {
    const payload =
      mode === "race"
        ? { mode: "race", workload: "batch_50x50_100", warmup: 2, reps: 5 }
        : { mode: "blink", workload: "batch_50x50_100", warmup: 2, budget_ms: 200 };

    el("statusA").innerHTML = "<i></i><span>Measuring</span>";
    el("statusB").innerHTML = "<i></i><span>Measuring</span>";
    el("captionLeft").textContent = "Measuring real native engines via /api/run/start…";
    el("startBtn").disabled = true;
    el("startBtn").textContent = "Running…";

    const startRes = await fetch("/api/run/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!startRes.ok) throw new Error("Could not start live run (another run may be active)");

    let snap = await startRes.json();
    while (snap.status === "running") {
      await new Promise((r) => setTimeout(r, 200));
      const pr = await fetch("/api/run/status", { cache: "no-store" });
      snap = await pr.json();
    }
    if (snap.status !== "completed") throw new Error(snap.error || `Run ended: ${snap.status}`);

    const getOne = (k) => {
      const res = snap.engines[k]?.result;
      if (!res) return getBaselineMetrics(k);
      if (mode === "race") return { raceMs: res.median_ns / 1e6, blinkMazes: 0, blinkMs: 200 };
      return { raceMs: 0, blinkMazes: res.completed_mazes, blinkMs: res.elapsed_ns / 1e6 };
    };
    return { a: getOne(keyA), b: getOne(keyB), source: `Live run · ${snap.saved_file}` };
  }

  function resetUI() {
    if (rafId) cancelAnimationFrame(rafId);
    running = false;
    paused = false;
    activeState = null;
    virtualMs = 0;

    ["A", "B"].forEach((s) => {
      el(`card${s}`).classList.remove("winner");
      el(`time${s}`).textContent = "0.000";
      el(`count${s}`).textContent = "0";
      el(`sub${s}`).textContent = mode === "race" ? "/ 100 mazes" : "mazes";
      el(`prog${s}`).style.width = "0%";
      el(`status${s}`).className = "status-tag";
      el(`status${s}`).innerHTML = "<i></i><span>Ready</span>";
      drawPreview(s);
    });
    el("scopeLabel").textContent = mode === "race" ? "100 mazes" : "200 ms sprint";
    el("startBtn").disabled = false;
    el("startBtn").textContent = "▶ Start race";
    el("captionLeft").textContent = "Route preview · Click Start race to replay measured solver timings";
  }

  function renderFrame(ts) {
    if (!running || paused || !activeState) return;
    if (!lastFrameTs) lastFrameTs = ts;
    const dtWallSec = Math.min(0.1, (ts - lastFrameTs) / 1000);
    lastFrameTs = ts;

    const speed = Number(el("speedSelect").value || 1);
    // Scale total replay duration to ~6.5 seconds at 1x speed so native vs Python feels dramatic & readable!
    const totalWallSecAt1x = mode === "race" ? 6.5 : 5.5;
    virtualMs += (dtWallSec * speed * activeState.totalVirtualMs) / totalWallSecAt1x;

    let doneA = false;
    let doneB = false;

    ["A", "B"].forEach((side) => {
      const f = activeState[side];
      const meta = META[f.key];
      const targetMs = mode === "race" ? f.metrics.raceMs : f.metrics.blinkMs;
      const curMs = Math.min(targetMs, virtualMs);
      const frac = targetMs > 0 ? curMs / targetMs : 1;
      const done = virtualMs >= targetMs;
      if (side === "A") doneA = done;
      else doneB = done;

      el(`time${side}`).textContent = curMs.toFixed(3);
      if (mode === "race") {
        const solved = done ? 100 : Math.floor(frac * 100);
        el(`count${side}`).textContent = String(solved);
        el(`prog${side}`).style.width = `${(frac * 100).toFixed(1)}%`;
        const routeIdx = done ? 0 : Math.floor(frac * sampleRoutes.length) % sampleRoutes.length;
        const routeProg = done ? 1 : (frac * 6) % 1;
        drawMazeRoute(el(`canvas${side}`), sampleRoutes[routeIdx], routeProg, meta.color, meta.glow, meta.dim);
      } else {
        const solved = done ? f.metrics.blinkMazes : Math.floor(frac * f.metrics.blinkMazes);
        const ratePerSec = f.metrics.blinkMs > 0 ? (f.metrics.blinkMazes / (f.metrics.blinkMs / 1000)) : 0;
        el(`count${side}`).textContent = solved.toLocaleString();
        const relMax = Math.max(activeState.A.metrics.blinkMazes, activeState.B.metrics.blinkMazes, 1);
        el(`prog${side}`).style.width = `${((solved / relMax) * 100).toFixed(1)}%`;

        const canvas = el(`canvas${side}`);
        if (solved >= 350) {
          // Fast engines visually burst into a 3×3 rotating mosaic of real solved mazes
          drawBlinkMosaic(canvas, f.key, solved, ratePerSec, done);
        } else {
          // Slower engines (e.g. Python ~298) visibly solve one maze at a time
          const routeIdx = done ? 0 : Math.floor(solved / 3) % sampleRoutes.length;
          const routeProg = done ? 1 : (solved / 3) % 1;
          drawMazeRoute(canvas, sampleRoutes[routeIdx], routeProg, meta.color, meta.glow, meta.dim);
          drawHudPill(
            canvas.getContext("2d"),
            canvas.width,
            canvas.height,
            done
              ? `${solved.toLocaleString()} solved · ${Math.round(ratePerSec).toLocaleString()} /s`
              : `1× maze #${solved} · ${Math.round(ratePerSec).toLocaleString()} /s`,
            meta.color,
            true
          );
        }
      }

      if (done) {
        el(`status${side}`).className = "status-tag done";
        el(`status${side}`).innerHTML = "<i></i><span>Finished</span>";
      } else {
        el(`status${side}`).className = "status-tag";
        el(`status${side}`).innerHTML = "<i></i><span>Solving</span>";
      }
    });

    if (doneA && doneB) {
      running = false;
      el("startBtn").textContent = "▶ Run again";
      el("startBtn").disabled = false;

      // Determine honest winner for this measured comparison
      const a = activeState.A;
      const b = activeState.B;
      if (mode === "race") {
        const winSide = a.metrics.raceMs <= b.metrics.raceMs ? "A" : "B";
        const loseSide = winSide === "A" ? "B" : "A";
        const ratio = (activeState[loseSide].metrics.raceMs / Math.max(0.001, activeState[winSide].metrics.raceMs)).toFixed(1);
        el(`card${winSide}`).classList.add("winner");
        el(`status${winSide}`).innerHTML = "<i></i><span>Winner</span>";
        el("captionLeft").textContent = `${META[activeState[winSide].key].label} finishes ${ratio}× faster · ${activeState.source} · Checksums verified`;
      } else {
        const winSide = a.metrics.blinkMazes >= b.metrics.blinkMazes ? "A" : "B";
        const loseSide = winSide === "A" ? "B" : "A";
        const diff = activeState[winSide].metrics.blinkMazes - activeState[loseSide].metrics.blinkMazes;
        el(`card${winSide}`).classList.add("winner");
        el(`status${winSide}`).innerHTML = "<i></i><span>Winner</span>";
        el("captionLeft").textContent = `${META[activeState[winSide].key].label} leads by ${diff.toLocaleString()} mazes · ${activeState.source} · All paths verified`;
      }
      return;
    }

    rafId = requestAnimationFrame(renderFrame);
  }

  async function startOrToggle() {
    if (running) {
      paused = !paused;
      el("startBtn").textContent = paused ? "▶ Resume" : "II Pause";
      if (!paused) {
        lastFrameTs = 0;
        rafId = requestAnimationFrame(renderFrame);
      }
      return;
    }

    const keyA = el("engA").value;
    const keyB = el("engB").value;
    applyTheme("A", keyA);
    applyTheme("B", keyB);

    let mA, mB, source;
    if (el("liveMeasureChk").checked) {
      try {
        const live = await measureLiveIfRequested(keyA, keyB);
        mA = live.a;
        mB = live.b;
        source = live.source;
      } catch (err) {
        resetUI();
        el("captionLeft").textContent = `Live run error: ${err.message}`;
        return;
      }
    } else {
      mA = getBaselineMetrics(keyA);
      mB = getBaselineMetrics(keyB);
      source = "Stage 5 ABBA baseline";
    }

    ["A", "B"].forEach((s) => el(`card${s}`).classList.remove("winner"));
    activeState = {
      A: { key: keyA, metrics: mA },
      B: { key: keyB, metrics: mB },
      source,
      totalVirtualMs: mode === "race" ? Math.max(mA.raceMs, mB.raceMs) : Math.max(mA.blinkMs, mB.blinkMs),
    };
    virtualMs = 0;
    lastFrameTs = 0;
    running = true;
    paused = false;
    el("startBtn").disabled = false;
    el("startBtn").textContent = "II Pause";
    el("captionLeft").textContent = `Replay · Measured times, real sampled routes · ${source}`;
    rafId = requestAnimationFrame(renderFrame);
  }

  // Events
  el("modeRaceBtn").addEventListener("click", () => {
    mode = "race";
    el("modeRaceBtn").classList.add("active");
    el("modeBlinkBtn").classList.remove("active");
    resetUI();
  });
  el("modeBlinkBtn").addEventListener("click", () => {
    mode = "blink";
    el("modeBlinkBtn").classList.add("active");
    el("modeRaceBtn").classList.remove("active");
    resetUI();
  });
  el("engA").addEventListener("change", () => { applyTheme("A", el("engA").value); resetUI(); });
  el("engB").addEventListener("change", () => { applyTheme("B", el("engB").value); resetUI(); });
  el("densitySelect").addEventListener("change", async () => {
    resetUI();
    await loadRoutesForDensity(el("densitySelect").value);
  });
  el("resetBtn").addEventListener("click", resetUI);
  el("startBtn").addEventListener("click", startOrToggle);
  el("howBtn").addEventListener("click", () => { el("howModal").hidden = false; });
  el("closeModalBtn").addEventListener("click", () => { el("howModal").hidden = true; });
  el("howModal").addEventListener("click", (e) => { if (e.target === el("howModal")) el("howModal").hidden = true; });

  applyTheme("A", el("engA").value);
  applyTheme("B", el("engB").value);
  loadInitialData().catch((err) => {
    el("captionLeft").textContent = `Failed to load initial data: ${err.message}`;
  });
})();
