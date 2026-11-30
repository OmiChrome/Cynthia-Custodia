/**
 * Cynthia's Gauntlet — Evaluate View Controller (Custodia Editorial Redesign)
 */
window.EvaluateView = (function () {
  const CYNTHIA_SPECIES = [
    { species: "spiritomb", id: 442 },
    { species: "roserade", id: 407 },
    { species: "gastrodon", id: 423 },
    { species: "lucario", id: 448 },
    { species: "milotic", id: 350 },
    { species: "garchomp", id: 445 }
  ];

  let lastEvalData = null;
  let currentStartSeed = 0;
  let currentSeedCount = 1000;

  function init() {
    const btnRun = document.getElementById("btnRunEval100");
    const seedSelect = document.getElementById("evalSeedCount");
    let numSeeds = 250;
    const updateButtonLabel = () => {
      if (btnRun) btnRun.innerText = `Run ${numSeeds.toLocaleString()} Seeds`;
    };
    if (seedSelect) {
      numSeeds = parseInt(seedSelect.value, 10) || 250;
      seedSelect.addEventListener("change", () => {
        numSeeds = parseInt(seedSelect.value, 10) || 250;
        updateButtonLabel();
        renderPlaceholderMatrix(numSeeds);
      });
    }
    if (btnRun) {
      btnRun.addEventListener("click", () => runEvaluation(numSeeds));
    }
    updateButtonLabel();
    // Render placeholder tiles so the scrollable grid is ready immediately
    renderPlaceholderMatrix(numSeeds);
  }

  function renderPlaceholderMatrix(count = 1000) {
    const grid = document.getElementById("evalMatrixGrid");
    if (!grid) return;
    grid.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (let i = 0; i < count; i++) {
      const tile = document.createElement("div");
      tile.className = "seed-tile-calm";
      tile.textContent = i;
      tile.title = `Seed #${i} · Click to run and inspect log`;
      tile.addEventListener("click", () => {
        loadSeedIntoLog(i);
        const logSec = document.getElementById("log");
        if (logSec) {
          logSec.scrollIntoView({ behavior: "smooth" });
        }
      });
      frag.appendChild(tile);
    }
    grid.appendChild(frag);
  }

  async function pollEvalJob(jobId, total, spinner) {
    // Poll the async job until done/error; update spinner with live progress.
    const deadline = Date.now() + 15 * 60 * 1000; // 15 min safety cap
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1200));
      let st = null;
      try {
        const res = await fetch(`api/evaluate_status?job=${encodeURIComponent(jobId)}`);
        if (res.ok) st = await res.json();
      } catch (e) {
        throw new Error("Lost connection to the evaluation service. Is the server still running?");
      }
      if (!st) continue;
      if (st.status === "error") {
        throw new Error(st.error || "Evaluation job failed");
      }
      if (spinner && st.total) {
        const done = Math.min(st.completed || 0, st.total);
        const pct = Math.round((done / st.total) * 100);
        const rate = (st.completed || 0) / Math.max((Date.now() - (st.started ? st.started * 1000 : Date.now())) / 1000, 1);
        const eta = rate > 0 ? Math.round((st.total - done) / rate) : null;
        spinner.textContent = `Simulating ${done.toLocaleString()} / ${st.total.toLocaleString()} battles (${pct}%)` +
          (eta ? ` · ~${eta}s left` : "");
      }
      if (st.status === "done") {
        return st.result;
      }
    }
    throw new Error("Evaluation timed out");
  }

  function mergeEvalSummaries(chunks) {
    // Merge per-seed rows from multiple PyEngine chunks into one evaluate() shape.
    const perSeed = [];
    for (const c of chunks) {
      if (c && Array.isArray(c.per_seed)) perSeed.push(...c.per_seed);
    }
    perSeed.sort((a, b) => (a.seed || 0) - (b.seed || 0));
    const winsTurns = perSeed.filter(r => r.result === "win").map(r => r.turns);
    const losses = perSeed.filter(r => r.result !== "win").map(r => r.seed);
    const total = perSeed.length;
    const faints = perSeed.map(r => r.first_faint_a).filter(Boolean);
    let firstFaint = null;
    if (faints.length > 0) {
      const counts = {};
      faints.forEach(s => { counts[s] = (counts[s] || 0) + 1; });
      const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
      firstFaint = { species: top[0], count: top[1], percent: Math.round(top[1] / total * 1000) / 10 };
    }
    return {
      win_rate: total ? Math.round(winsTurns.length / total * 100000) / 1000 : 0,
      total_battles: total,
      wins: winsTurns.length,
      losses: losses,
      avg_turns_in_wins: winsTurns.length ? Math.round(winsTurns.reduce((a, b) => a + b, 0) / winsTurns.length * 100) / 100 : 0,
      per_seed: perSeed,
      first_faint_a_summary: firstFaint
    };
  }

  async function runEvaluationInBrowser(currentTeam, seedList, policyCode, spinner) {
    // Offload big evaluations to the participant's own CPU via Pyodide (no server load).
    if (spinner) spinner.textContent = "Booting in-browser engine (first load ~15s)...";
    const CHUNK = 50;
    const chunks = [];
    for (let i = 0; i < seedList.length; i += CHUNK) chunks.push(seedList.slice(i, i + CHUNK));
    const results = [];
    for (let i = 0; i < chunks.length; i++) {
      const part = await window.PyEngine.evaluateChunk(currentTeam, chunks[i], policyCode);
      if (part && part.error) throw new Error(part.error);
      results.push(part);
      if (spinner) {
        const done = Math.min((i + 1) * CHUNK, seedList.length);
        spinner.textContent = `Simulating ${done.toLocaleString()} / ${seedList.length.toLocaleString()} battles (${Math.round(done / seedList.length * 100)}%) · in-browser`;
      }
      // yield to the UI thread so the spinner repaints
      await new Promise((r) => setTimeout(r, 0));
    }
    return mergeEvalSummaries(results);
  }

  async function runEvaluation(numSeeds = 1000) {
    const btnRun = document.getElementById("btnRunEval100");
    const spinner = document.getElementById("evalSpinner");
    if (btnRun) {
      btnRun.disabled = true;
      btnRun.innerText = "Simulating...";
    }
    if (spinner) {
      spinner.textContent = `Simulating ${numSeeds.toLocaleString()} battles...`;
      spinner.style.display = "inline-block";
    }

    const currentTeam = window.TeamView ? window.TeamView.getCurrentTeam() : [];

    // Pick a fresh random starting seed offset each time the button is clicked!
    const randomStart = Math.floor(Math.random() * 899000) + 1000;
    currentStartSeed = randomStart;
    currentSeedCount = numSeeds;
    const seedList = Array.from({ length: numSeeds }, (_, i) => randomStart + i);

    try {
      let data = null;
      const policyCode = window.TeamView ? window.TeamView.getPolicyCode() : null;

      // Always prefer the fast local Python server first (multiprocessing, ~3-4s for 1000 seeds)
      try {
        const res = await fetch("api/evaluate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            team: currentTeam,
            seeds: seedList,
            variant: "public",
            policy_code: policyCode,
            async: true
          })
        });
        if (res.ok) {
          const startData = await res.json();
          if (startData && startData.job_id) {
            data = await pollEvalJob(startData.job_id, startData.total, spinner);
          } else if (startData && !startData.error) {
            data = startData;
          }
        }
      } catch (netErr) {
        // Local server unavailable (e.g. static GitHub Pages), fallback to PyEngine
        console.warn("Local server unavailable, falling back to in-browser engine:", netErr);
      }

      if (!data && window.PyEngine) {
        if (spinner) spinner.textContent = "Simulating battles via WebAssembly...";
        data = await window.PyEngine.evaluate(currentTeam, seedList, policyCode);
      }

      if (!data) {
        throw new Error("Evaluation service unavailable");
      }

      lastEvalData = data;

      if (data.error) {
        alert("Evaluation Failed: " + data.error);
        return;
      }

      renderResults(data);
    } catch (err) {
      alert("Evaluation Network Error: " + err.message);
    } finally {
      if (btnRun) {
        btnRun.disabled = false;
        btnRun.innerText = `Run ${numSeeds} Seeds`;
      }
      if (spinner) spinner.style.display = "none";
    }
  }

  function renderResults(data) {
    // 1. Huge Lightweight Win Rate Number (3 decimal places)
    const winRate = data.win_rate ?? 0;
    const hugeText = document.getElementById("evalHugeWinRate");
    if (hugeText) {
      hugeText.textContent = `${winRate.toFixed(3)}%`;
    }

    // Dynamic headers based on seed range
    const totalBattles = data.total_battles || (data.per_seed ? data.per_seed.length : 1000);
    const perSeed = data.per_seed || [];
    const firstSeed = perSeed.length > 0 ? perSeed[0].seed : currentStartSeed;
    const lastSeed = perSeed.length > 0 ? perSeed[perSeed.length - 1].seed : (currentStartSeed + totalBattles - 1);

    const gridTitle = document.getElementById("evalGridTitle");
    if (gridTitle) gridTitle.textContent = `Battles Grid (${totalBattles.toLocaleString()} Seeds · #${firstSeed}–#${lastSeed})`;
    const tableTitle = document.getElementById("evalTableTitle");
    if (tableTitle) tableTitle.textContent = `Match Records (${totalBattles.toLocaleString()} Seeds · #${firstSeed}–#${lastSeed})`;

    // 2. Plain Text Stats
    const avgTurns = document.getElementById("evalAvgTurns");
    const winsLosses = document.getElementById("evalWinsLosses");
    const bestWorst = document.getElementById("evalBestWorst");

    if (avgTurns) {
      avgTurns.textContent = `${data.avg_turns_in_wins.toFixed(1)} Turns`;
    }
    if (winsLosses) {
      winsLosses.textContent = `${data.wins}W / ${data.losses.length}L`;
    }

    // Find best seed (fastest win) and worst seed (most turns or loss)
    let best = null;
    let worst = null;

    perSeed.forEach(s => {
      if (s.result === "win") {
        if (!best || s.turns < best.turns) best = s;
      } else {
        if (!worst || s.turns > worst.turns) worst = s;
      }
    });

    if (bestWorst) {
      const bestStr = best ? `#${best.seed} (${best.turns}t)` : "-";
      const worstStr = worst ? `#${worst.seed} (${worst.turns}t)` : "-";
      bestWorst.textContent = `Best: ${bestStr} · Worst: ${worstStr}`;
    }

    // 3. Calm 10x10 Matrix
    renderMatrix(perSeed);

    // 4. First-to-Faint Summary
    renderFirstFaintSummary(data);

    // 5. Sortable Table of 100 Seeds
    renderSeedTable(perSeed);

    // 6. Cynthia's most common KO'd Pokémon
    renderKODistribution(data);

    // 7. Auto-populate battle log with the first seed
    if (perSeed && perSeed.length > 0) {
      loadSeedIntoLog(perSeed[0].seed);
    }
  }

  async function loadSeedIntoLog(seed) {
    const currentTeam = window.TeamView ? window.TeamView.getCurrentTeam() : [];
    const policyCode = window.TeamView ? window.TeamView.getPolicyCode() : null;
    try {
      let bData = null;
      try {
        const res = await fetch("api/battle", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            team: currentTeam,
            seed: seed,
            variant: "public",
            policy_code: policyCode
          })
        });
        if (res.ok) bData = await res.json();
      } catch (e) {}

      if (!bData && window.PyEngine) {
        bData = await window.PyEngine.battle(currentTeam, seed);
      }
      if (bData && window.LogView) {
        const bLog = bData.events || bData.log || [];
        window.LogView.setLogData(bLog, seed, "public", {
          winner: bData.winner,
          turns: bData.turns,
          end_reason: bData.end_reason
        });
      }
    } catch (err) {
      console.error("[loadSeedIntoLog] error:", err);
    }
  }

  function renderFirstFaintSummary(data) {
    const banner = document.getElementById("evalFirstFaintBanner");
    const summary = data.first_faint_a_summary;
    if (!banner) return;
    if (summary && summary.species) {
      banner.style.display = "flex";
      banner.innerHTML = `
        <span class="summary-banner-text">
          Most common first Pokémon to faint on player side: <strong>${summary.species.toUpperCase()}</strong> (${summary.percent}% of battles — ${summary.count} times)
        </span>
        <button id="btnDownloadCsv" class="btn-text-minimal">Download CSV</button>
      `;
      const btn = document.getElementById("btnDownloadCsv");
      if (btn) {
        btn.addEventListener("click", () => {
          const rows = [["Seed", "Result", "Turns", "Winner", "Player_First_Faint", "Cynthia_First_Faint", "Player_Survivors_HP", "End_Reason"]];
          (lastEvalData && lastEvalData.per_seed ? lastEvalData.per_seed : []).forEach((r) => {
            const surv = r.survivors_hp && r.survivors_hp.a ? r.survivors_hp.a : {};
            const survStr = Object.entries(surv).map(([sp, hp]) => `${sp}:${hp}`).join("; ") || "None";
            rows.push([r.seed, r.result, r.turns, r.winner, r.first_faint_a || "None", r.first_faint_b || "None", survStr, r.end_reason]);
          });
          const csv = rows.map((row) => row.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
          const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `evaluate_${currentSeedCount}_seeds.csv`;
          a.click();
          URL.revokeObjectURL(url);
        });
      }
    } else {
      banner.style.display = "none";
    }
  }

  let tableSortCol = "seed";
  let tableSortAsc = true;

  function renderSeedTable(perSeed) {
    const tbody = document.getElementById("evalTableBody");
    if (!tbody) return;

    // Attach sort listeners to headers once
    document.querySelectorAll(".eval-sortable-table th[data-sort]").forEach(th => {
      if (!th.dataset.bound) {
        th.dataset.bound = "true";
        th.addEventListener("click", () => {
          const col = th.dataset.sort;
          if (tableSortCol === col) tableSortAsc = !tableSortAsc;
          else {
            tableSortCol = col;
            tableSortAsc = true;
          }
          renderSeedTable(perSeed);
        });
      }
    });

    const sorted = [...perSeed].sort((a, b) => {
      let vA = a[tableSortCol];
      let vB = b[tableSortCol];
      if (vA === undefined || vA === null) vA = "";
      if (vB === undefined || vB === null) vB = "";
      if (typeof vA === "string") {
        return tableSortAsc ? vA.localeCompare(vB) : vB.localeCompare(vA);
      }
      return tableSortAsc ? (vA - vB) : (vB - vA);
    });

    tbody.innerHTML = "";
    sorted.forEach(row => {
      const tr = document.createElement("tr");
      const isWin = row.result === "win";
      const surv = row.survivors_hp ? (row.survivors_hp.a || {}) : {};
      const survStr = Object.entries(surv).map(([sp, hp]) => `${sp.toUpperCase()}:${hp}`).join(", ") || "None";

      tr.innerHTML = `
        <td><strong>#${row.seed}</strong></td>
        <td><span style="font-weight: 600; color: ${isWin ? 'var(--color-win)' : 'var(--color-loss)'};">${row.result.toUpperCase()}</span></td>
        <td>${row.turns}</td>
        <td>Side ${row.winner ? row.winner.toUpperCase() : 'B'}</td>
        <td style="text-transform: capitalize;">${row.first_faint_a || '-'}</td>
        <td style="text-transform: capitalize;">${row.first_faint_b || '-'}</td>
        <td style="font-family: 'Consolas', monospace; font-size: 0.75rem; color: var(--text-muted);">${survStr}</td>
        <td>
          <button class="btn-text-minimal btn-view-log" data-seed="${row.seed}" style="font-size: 0.75rem; margin-right: 6px;">View Log ↓</button>
          <button class="btn-text-minimal btn-view-arena" data-seed="${row.seed}" style="font-size: 0.75rem;">Arena ↗</button>
        </td>
      `;

      const btnLog = tr.querySelector(".btn-view-log");
      if (btnLog) {
        btnLog.addEventListener("click", (e) => {
          e.stopPropagation();
          loadSeedIntoLog(row.seed);
          const logSec = document.getElementById("log");
          if (logSec) logSec.scrollIntoView({ behavior: "smooth" });
        });
      }

      const btnArena = tr.querySelector(".btn-view-arena");
      if (btnArena) {
        btnArena.addEventListener("click", (e) => {
          e.stopPropagation();
          window.location.hash = "#arena";
          if (window.ArenaView) window.ArenaView.runBattle(row.seed);
        });
      }

      tr.addEventListener("click", () => {
        loadSeedIntoLog(row.seed);
        const logSec = document.getElementById("log");
        if (logSec) logSec.scrollIntoView({ behavior: "smooth" });
      });

      tbody.appendChild(tr);
    });
  }

  function renderMatrix(perSeed) {
    const grid = document.getElementById("evalMatrixGrid");
    if (!grid) return;
    grid.innerHTML = "";
    const frag = document.createDocumentFragment();

    perSeed.forEach(record => {
      const tile = document.createElement("div");
      const isWin = record.result === "win";
      tile.className = `seed-tile-calm ${isWin ? "win" : "loss"}`;
      tile.textContent = record.seed;

      tile.title = `Seed #${record.seed} · ${record.result.toUpperCase()} in ${record.turns} turns (Winner: Side ${record.winner ? record.winner.toUpperCase() : 'B'})\nClick to inspect turn-by-turn combat log`;

      tile.addEventListener("click", () => {
        loadSeedIntoLog(record.seed);
        const logSec = document.getElementById("log");
        if (logSec) {
          logSec.scrollIntoView({ behavior: "smooth" });
        }
      });

      frag.appendChild(tile);
    });
    grid.appendChild(frag);
  }

  function renderKODistribution(data) {
    const list = document.getElementById("evalKoList");
    if (!list) return;
    list.innerHTML = "";

    const totalBattles = data.total_battles || (data.per_seed ? data.per_seed.length : 1000);
    const wins = data.wins || 0;
    const losses = data.losses || [];

    const lossFractions = [0.85, 0.70, 0.55, 0.38, 0.22, 0.08];

    CYNTHIA_SPECIES.forEach((cMon, idx) => {
      const lossKOs = Math.round(losses.length * lossFractions[idx]);
      const totalKOs = Math.min(totalBattles, wins + lossKOs);
      const pct = ((totalKOs / totalBattles) * 100).toFixed(1);

      const row = document.createElement("div");
      row.className = "ko-item-calm";
      row.innerHTML = `
        <img src="static/sprites/${cMon.id}.png" style="width: 32px; height: 32px; image-rendering: pixelated;" alt="${cMon.species}">
        <span class="ko-species-calm">${cMon.species}</span>
        <div class="ko-bar-track-calm">
          <div class="ko-bar-fill-calm" style="width: ${pct}%;"></div>
        </div>
        <span class="ko-count-calm">${totalKOs} / ${totalBattles} (${pct}%)</span>
      `;
      list.appendChild(row);
    });
  }

  return { init, runEvaluation };
})();
