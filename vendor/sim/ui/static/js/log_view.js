/**
 * Cynthia's Gauntlet — Battle Log & Damage Breakdown Formula Inspector
 */
window.LogView = (function () {
  let currentLog = [];
  let currentSeed = 42;
  let currentVariant = "public";
  let activeFilterSide = "all";
  let activeFilterMon = "all";
  let onlyKOs = false;
  let onlyCritsMisses = false;

  let filteredItems = [];
  let renderedCount = 0;
  const CHUNK_SIZE = 200;
  let selectedRow = null;

  let dom = {};

  const STAT_TO_STAGE = {
    atk: "attack",
    def: "defense",
    spa: "sp_atk",
    spd: "sp_def",
    spe: "speed",
  };

  function init() {
    cacheDom();
    setupEventListeners();
  }

  function cacheDom() {
    dom = {
      viewLog: document.getElementById("log"),
      logSummarySeed: document.getElementById("logSummarySeed"),
      logSummaryOutcome: document.getElementById("logSummaryOutcome"),
      logSummaryMeta: document.getElementById("logSummaryMeta"),
      filterSide: document.getElementById("filterSide"),
      filterMon: document.getElementById("filterMon"),
      checkOnlyKOs: document.getElementById("checkOnlyKOs"),
      checkOnlyCrits: document.getElementById("checkOnlyCrits"),
      logTableBody: document.getElementById("logTableBody"),
      logShowMoreContainer: document.getElementById("logShowMoreContainer"),
      btnLogShowMore: document.getElementById("btnLogShowMore"),
      btnCopyTextLog: document.getElementById("btnCopyTextLog"),
      btnDownloadTxt: document.getElementById("btnDownloadTxt"),
      btnDownloadJson: document.getElementById("btnDownloadJson"),
      // Breakdown panel
      dmgBreakdownPanel: document.getElementById("dmgBreakdownPanel"),
      breakdownEmptyHint: document.getElementById("breakdownEmptyHint"),
      breakdownContent: document.getElementById("breakdownContent"),
      formulaText: document.getElementById("formulaText"),
      breakdownVariables: document.getElementById("breakdownVariables")
    };
  }

  function setupEventListeners() {
    if (dom.filterSide) {
      dom.filterSide.addEventListener("change", (e) => {
        activeFilterSide = e.target.value;
        applyFilters();
      });
    }
    if (dom.filterMon) {
      dom.filterMon.addEventListener("change", (e) => {
        activeFilterMon = e.target.value;
        applyFilters();
      });
    }
    if (dom.checkOnlyKOs) {
      dom.checkOnlyKOs.addEventListener("change", (e) => {
        onlyKOs = e.target.checked;
        applyFilters();
      });
    }
    if (dom.checkOnlyCrits) {
      dom.checkOnlyCrits.addEventListener("change", (e) => {
        onlyCritsMisses = e.target.checked;
        applyFilters();
      });
    }

    if (dom.btnCopyTextLog) {
      dom.btnCopyTextLog.addEventListener("click", copyTextLog);
    }
    if (dom.btnDownloadTxt) {
      dom.btnDownloadTxt.addEventListener("click", downloadTxtLog);
    }
    if (dom.btnDownloadJson) {
      dom.btnDownloadJson.addEventListener("click", () => {
        const payload = { seed: currentSeed, variant: currentVariant, log: currentLog };
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `battle_seed_${currentSeed}.json`;
        a.click();
        URL.revokeObjectURL(url);
      });
    }

    // Event delegation on logTableBody: single click listener
    if (dom.logTableBody) {
      dom.logTableBody.addEventListener("click", (e) => {
        const tr = e.target.closest("tr[data-step-index]");
        if (tr) {
          selectRowElement(tr);
        }
      });
    }

    if (dom.btnLogShowMore) {
      dom.btnLogShowMore.addEventListener("click", () => {
        renderNextChunk();
      });
    }
  }

  function setLogData(rawLog, seed, variant, resultMeta = {}) {
    currentLog = rawLog || [];
    currentSeed = seed;
    currentVariant = variant;

    if (dom.logSummarySeed) {
      dom.logSummarySeed.textContent = `Seed #${seed} (${variant})`;
    }
    if (dom.logSummaryOutcome) {
      const winner = resultMeta.winner ? (resultMeta.winner === "a" ? "Victory (Player)" : "Defeat (Cynthia)") : "-";
      dom.logSummaryOutcome.textContent = `${winner} in ${resultMeta.turns || '-'} Turns`;
      dom.logSummaryOutcome.style.color = resultMeta.winner === "a" ? "var(--hp-green)" : "var(--hp-red)";
    }
    if (dom.logSummaryMeta) {
      dom.logSummaryMeta.textContent = `End Reason: ${resultMeta.end_reason || 'all_opponents_fainted'} | Total Events: ${currentLog.length}`;
    }

    populateMonDropdown();
    applyFilters();
  }

  function populateMonDropdown() {
    if (!dom.filterMon) return;
    const mons = new Set();
    currentLog.forEach(e => {
      if (e.pokemon) mons.add(e.pokemon.toLowerCase());
      if (e.defender_species) mons.add(e.defender_species.toLowerCase());
    });

    dom.filterMon.innerHTML = `<option value="all">All Pokémon</option>`;
    Array.from(mons).sort().forEach(m => {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m.toUpperCase();
      dom.filterMon.appendChild(opt);
    });
  }

  function applyFilters() {
    if (!dom.logTableBody) return;
    dom.logTableBody.innerHTML = "";
    selectedRow = null;
    renderedCount = 0;
    filteredItems = [];

    currentLog.forEach((ev, idx) => {
      // 1. Filter Side
      if (activeFilterSide !== "all") {
        if (ev.side && ev.side !== activeFilterSide) return;
      }
      // 2. Filter Mon
      if (activeFilterMon !== "all") {
        const p1 = (ev.pokemon || "").toLowerCase();
        const p2 = (ev.defender_species || "").toLowerCase();
        if (p1 !== activeFilterMon && p2 !== activeFilterMon) return;
      }
      // 3. Filter Only KOs
      if (onlyKOs) {
        if (ev.type !== "faint") return;
      }
      // 4. Filter Crits / Misses
      if (onlyCritsMisses) {
        const isCrit = ev.crit || ev.crit_result;
        const isMiss = ev.type === "miss" || ev.hit === false;
        if (!isCrit && !isMiss) return;
      }

      filteredItems.push({ ev, idx });
    });

    if (filteredItems.length === 0) {
      dom.logTableBody.innerHTML = `<tr><td colspan="11" style="text-align: center; color: var(--text-muted); padding: 24px;">No events match selected filters.</td></tr>`;
      if (dom.logShowMoreContainer) dom.logShowMoreContainer.style.display = "none";
      return;
    }

    renderNextChunk();
  }

  function renderNextChunk() {
    if (!dom.logTableBody) return;
    const nextLimit = Math.min(renderedCount + CHUNK_SIZE, filteredItems.length);
    const fragment = document.createDocumentFragment();

    for (let i = renderedCount; i < nextLimit; i++) {
      const { ev, idx } = filteredItems[i];
      const tr = createRowElement(ev, idx);
      fragment.appendChild(tr);
    }

    dom.logTableBody.appendChild(fragment);
    renderedCount = nextLimit;

    if (dom.logShowMoreContainer) {
      if (renderedCount < filteredItems.length) {
        dom.logShowMoreContainer.style.display = "flex";
        if (dom.btnLogShowMore) {
          dom.btnLogShowMore.textContent = `Show more (${filteredItems.length - renderedCount} remaining)`;
        }
      } else {
        dom.logShowMoreContainer.style.display = "none";
      }
    }
  }

  function createRowElement(ev, idx) {
    const tr = document.createElement("tr");
    tr.dataset.stepIndex = idx;
    tr.dataset.turn = ev.turn || 0;

    const sideStr = ev.side ? (ev.side === "a" ? "Player" : "Cynthia") : "-";
    const sideBadgeClass = ev.side === "a" ? "log-side-a" : (ev.side === "b" ? "log-side-b" : "");

    let hitMiss = "-";
    if (ev.type === "miss") hitMiss = "<span style='color: #f87171;'>MISS</span>";
    else if (ev.hit === true) hitMiss = "<span style='color: #4ade80;'>HIT</span>";

    let critStr = "-";
    if (ev.crit || ev.crit_result) {
      critStr = `<span class="log-crit-badge">CRIT!</span>`;
    }

    let dmgStr = "-";
    if (ev.type === "heal") {
      dmgStr = `<span class="log-heal-badge" style="color: #4ade80; font-weight: 600;">+${ev.amount}</span>`;
    } else if (ev.amount !== undefined) {
      dmgStr = `<span class="log-dmg-badge">-${ev.amount}</span>`;
    }

    let hpStr = "-";
    if (ev.hp_after !== undefined && ev.hp_max !== undefined) {
      hpStr = `${ev.hp_after}/${ev.hp_max}`;
    }

    let effStr = "-";
    if (ev.effectiveness !== undefined) {
      if (ev.effectiveness === 0) effStr = `<span class="log-eff-badge eff-zero">0.0x</span>`;
      else if (ev.effectiveness > 1.0) effStr = `<span class="log-eff-badge eff-super">${ev.effectiveness}x</span>`;
      else if (ev.effectiveness < 1.0) effStr = `<span class="log-eff-badge eff-not">${ev.effectiveness}x</span>`;
      else effStr = `1.0x`;
    }

    let note = ev.order_reason || "";
    if (ev.note) note = (note ? note + " " : "") + ev.note;
    if (ev.hit_index && ev.total_hits) note = (note ? note + " " : "") + `[Hit ${ev.hit_index}/${ev.total_hits}]`;
    if (ev.type === "forced_switch") note = "Forced replacement";
    if (ev.type === "battle_end") note = `Battle ended: ${ev.reason}`;

    let moveDisplay = ev.move || ev.move_name || "-";
    if (ev.hit_index && ev.total_hits && ev.type === "damage") {
      moveDisplay += ` (${ev.hit_index}/${ev.total_hits})`;
    }

    tr.innerHTML = `
      <td><strong>#${ev.turn}</strong></td>
      <td><span class="log-side-badge ${sideBadgeClass}">${sideStr}</span></td>
      <td style="font-weight: 600; text-transform: uppercase;">${ev.pokemon || "-"}</td>
      <td><code>${ev.type}</code></td>
      <td style="text-transform: uppercase;">${moveDisplay}</td>
      <td>${hitMiss}</td>
      <td>${critStr}</td>
      <td>${dmgStr}</td>
      <td>${hpStr}</td>
      <td>${effStr}</td>
      <td style="font-size: 0.7rem; color: var(--text-muted);">${note}</td>
    `;
    return tr;
  }

  function selectRowElement(tr) {
    if (selectedRow) {
      selectedRow.classList.remove("selected-turn");
    }
    selectedRow = tr;
    selectedRow.classList.add("selected-turn");

    const idx = parseInt(tr.dataset.stepIndex, 10);
    const ev = currentLog[idx];
    if (ev) {
      if (ev.amount !== undefined || ev.type === "damage") {
        showDamageBreakdown(ev);
      }
      if (window.ArenaView && window.ArenaView.goToStep) {
        window.ArenaView.goToStep(idx, true);
      }
    }
  }

  function selectRowByStep(stepIndex) {
    const targetFilteredIdx = filteredItems.findIndex(item => item.idx === stepIndex);
    if (targetFilteredIdx >= 0) {
      while (renderedCount <= targetFilteredIdx && renderedCount < filteredItems.length) {
        renderNextChunk();
      }
    }
    if (dom.logTableBody) {
      const tr = dom.logTableBody.querySelector(`tr[data-step-index="${stepIndex}"]`);
      if (tr) {
        selectRowElement(tr);
        tr.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }
  }

  function showDamageBreakdown(ev) {
    if (!dom.breakdownContent || !dom.breakdownEmptyHint) return;
    dom.breakdownEmptyHint.style.display = "none";
    dom.breakdownContent.style.display = "flex";

    const pwr = ev.move_power || 50;
    const isCrit = ev.crit || ev.crit_result || false;
    const critMult = isCrit ? 2.0 : 1.0;
    const roll = ev.damage_roll || 92;
    const rollPct = (roll / 100.0).toFixed(2);
    const stab = ev.stab_multiplier || (ev.stab === "yes" ? 1.5 : 1.0);
    const eff = ev.type_effectiveness !== undefined ? ev.type_effectiveness : (ev.effectiveness !== undefined ? ev.effectiveness : 1.0);
    const burn = ev.burn_modifier || 1.0;

    const isSpecial = (ev.move_category || "").toLowerCase() === "special";
    const atkKey = isSpecial ? STAT_TO_STAGE.spa : STAT_TO_STAGE.atk;
    const defKey = isSpecial ? STAT_TO_STAGE.spd : STAT_TO_STAGE.def;

    const atkStage = ev.attacker_stages ? (ev.attacker_stages[atkKey] ?? 0) : 0;
    const defStage = ev.defender_stages ? (ev.defender_stages[defKey] ?? 0) : 0;

    dom.formulaText.textContent = 
`Damage = floor(floor(floor((2 * 50 / 5 + 2) * ${pwr} * A / D) / 50) * ${burn}) + 2
x Crit (${critMult.toFixed(1)}) x Roll (${rollPct}) x STAB (${stab.toFixed(1)}) x Type (${eff.toFixed(1)})
= ${ev.amount} HP lost`;

    dom.breakdownVariables.innerHTML = `
      <div class="variable-item"><span class="variable-label">Attacker:</span><span class="variable-val">${(ev.attacker_name || ev.pokemon || "").toUpperCase()}</span></div>
      <div class="variable-item"><span class="variable-label">Defender:</span><span class="variable-val">${(ev.defender_name || ev.defender_species || "").toUpperCase()}</span></div>
      <div class="variable-item"><span class="variable-label">Move Power:</span><span class="variable-val">${pwr} PWR</span></div>
      <div class="variable-item"><span class="variable-label">Category:</span><span class="variable-val">${(ev.move_category || "physical").toUpperCase()}</span></div>
      <div class="variable-item"><span class="variable-label">Order Reason:</span><span class="variable-val">${ev.order_reason || "faster"}</span></div>
      <div class="variable-item"><span class="variable-label">Accuracy Roll:</span><span class="variable-val">${ev.accuracy_roll || "-"}/${ev.effective_accuracy || "-"}</span></div>
      <div class="variable-item"><span class="variable-label">Crit Check:</span><span class="variable-val">${isCrit ? "YES (x2.0)" : "No (x1.0)"}</span></div>
      <div class="variable-item"><span class="variable-label">Damage Roll:</span><span class="variable-val">${roll} / 100</span></div>
      <div class="variable-item"><span class="variable-label">STAB Modifier:</span><span class="variable-val">${stab}x</span></div>
      <div class="variable-item"><span class="variable-label">Type Effectiveness:</span><span class="variable-val">${eff}x</span></div>
      <div class="variable-item"><span class="variable-label">Burn Modifier:</span><span class="variable-val">${burn}x</span></div>
      <div class="variable-item"><span class="variable-label">HP Before / After:</span><span class="variable-val">${ev.hp_before !== undefined ? ev.hp_before : (ev.hp_after + ev.amount)} -> ${ev.hp_after}</span></div>
    `;
  }

  function generateTextLog() {
    const lines = [];
    lines.push(`=== Cynthia's Gauntlet Battle Log ===`);
    lines.push(`Seed: ${currentSeed} | Variant: ${currentVariant}`);
    lines.push(`Total Events: ${currentLog.length}`);
    lines.push("-".repeat(50));

    currentLog.forEach(e => {
      const t = e.turn || 0;
      const side = e.side ? (e.side === "a" ? "Player (A)" : "Cynthia (B)") : "";
      if (e.type === "turn_start") lines.push(`\n--- Turn ${t} ---`);
      else if (e.type === "switch") lines.push(`[${side}] Sent out ${String(e.pokemon).toUpperCase()}!`);
      else if (e.type === "move_used") lines.push(`[${side}] ${String(e.pokemon).toUpperCase()} used ${String(e.move).toUpperCase()} (PP: ${e.pp_left})`);
      else if (e.type === "miss") lines.push(`[${side}] Attack missed!`);
      else if (e.type === "damage") {
        const crit = e.crit ? " [CRITICAL HIT!]" : "";
        const eff = e.effectiveness !== undefined && e.effectiveness !== 1.0 ? ` (${e.effectiveness}x)` : "";
        const hitInfo = (e.hit_index && e.total_hits) ? ` [Hit ${e.hit_index}/${e.total_hits}]` : "";
        lines.push(`[${side}] ${String(e.pokemon).toUpperCase()} took ${e.amount} dmg${crit}${eff}${hitInfo} (HP: ${e.hp_after}/${e.hp_max})`);
      }
      else if (e.type === "heal") {
        lines.push(`[${side}] ${String(e.pokemon).toUpperCase()} restored ${e.amount} HP! (HP: ${e.hp_after}/${e.hp_max})`);
      }
      else if (e.type === "faint") lines.push(`[${side}] ${String(e.pokemon).toUpperCase()} fainted!`);
      else if (e.type === "battle_end") lines.push(`\n[Battle Over] Winner: Side ${String(e.winner).toUpperCase()} via ${e.reason}`);
    });

    return lines.join("\n");
  }

  function copyTextLog() {
    const txt = generateTextLog();
    navigator.clipboard.writeText(txt).then(() => {
      if (dom.btnCopyTextLog) {
        const orig = dom.btnCopyTextLog.textContent;
        dom.btnCopyTextLog.textContent = "Copied!";
        setTimeout(() => dom.btnCopyTextLog.textContent = orig, 1800);
      }
    });
  }

  function downloadTxtLog() {
    const txt = generateTextLog();
    const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `battle_seed_${currentSeed}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return { init, setLogData, showDamageBreakdown, selectRowByStep };
})();
