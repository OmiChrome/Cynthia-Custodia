/**
 * Pokemon Selector component for Cynthia's Gauntlet.
 *
 * Implements:
 * 1. Infinite scrolling list with Gen headers (IntersectionObserver)
 * 2. Search & Generation filter tabs
 * 3. Row layout with lazy-loaded top-4 attack chips
 * 4. Move picker detail panel (desktop side panel, mobile bottom sheet) with 4-move constraint
 * 5. 6 Team slots with replace-in-slot and budget meter
 * 6. Full synchronization with TeamView and /api/validate
 */

(function () {
  "use strict";

  // State
  let currentOffset = 0;
  const PAGE_LIMIT = 40;
  let currentGen = "all";
  let currentSearch = "";
  let isLoading = false;
  let hasMore = true;
  let lastRenderedGen = null;
  let activeSlotIndex = null; // Index 0-5 when user clicks a slot to replace

  // Caches
  const movesCache = new Map(); // identifier -> Array of moves
  const movesPromises = new Map();
  const pokemonMetaMap = new Map(); // identifier -> mon object
  let currentDetailMon = null;
  let detailSelectedMoves = new Set();
  let currentTeamData = [];
  let currentBudgetCap = 0;
  let currentTotalCost = 0;

  // DOM Elements
  let dom = {};

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function init() {
    dom = {
      container: document.getElementById("teamSelector"),
      slotsContainer: document.getElementById("selectorTeamSlots"),
      slotHint: document.getElementById("selectorSlotHint"),
      genTabs: document.getElementById("selectorGenTabs"),
      searchInput: document.getElementById("selectorSearchInput"),
      listContainer: document.getElementById("selectorListContainer"),
      list: document.getElementById("selectorList"),
      sentinel: document.getElementById("selectorSentinel"),
      detailPanel: document.getElementById("selectorDetailPanel"),
      detailContent: document.getElementById("detailPanelContent"),
    };

    if (!dom.container || !dom.list) {
      console.warn("Pokemon selector elements not found in DOM.");
      return;
    }

    setupIntersectionObserver();
    setupEventListeners();

    // Initial load from TeamView
    if (window.TeamView && window.TeamView.getCurrentTeam) {
      currentTeamData = [...window.TeamView.getCurrentTeam()];
    }

    updateBudgetAndSlots();
    loadPokemonChunk(true);

    // Listen for external team updates (e.g. from JSON drawer or reset)
    window.addEventListener("teamUpdated", (evt) => {
      if (evt.detail) {
        currentTeamData = [...evt.detail];
        updateBudgetAndSlots();
        refreshRowStates();
      }
    });
  }

  // -------------------------------------------------------------------------
  // Infinite Scroll & Fetching
  // -------------------------------------------------------------------------
  let observer = null;

  function setupIntersectionObserver() {
    if (!dom.sentinel) return;
    observer = new IntersectionObserver(
      (entries) => {
        const first = entries[0];
        if (first.isIntersecting && !isLoading && hasMore) {
          loadPokemonChunk(false);
        }
      },
      {
        root: dom.listContainer,
        rootMargin: "300px",
        threshold: 0.1,
      }
    );
    observer.observe(dom.sentinel);
  }

  // Lazy observer for row move chips
  let chipObserver = null;
  function setupChipObserver() {
    if (chipObserver) chipObserver.disconnect();
    chipObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const rowMovesEl = entry.target;
            const ident = rowMovesEl.getAttribute("data-pokemon");
            if (ident) {
              loadTopMovesForChips(ident, rowMovesEl);
              chipObserver.unobserve(rowMovesEl);
            }
          }
        });
      },
      {
        root: dom.listContainer,
        rootMargin: "150px",
        threshold: 0.05,
      }
    );
  }

  // -------------------------------------------------------------------------
  // Static-hosting support (GitHub Pages has no /api backend).
  // Prefer prebuilt JSON from tools/build_static.py, fall back to the local server API.
  // -------------------------------------------------------------------------
  let staticPokedexPromise = null;
  let staticMovesPromise = null;

  function loadStaticJson(path) {
    return fetch(path).then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status} for ${path}`);
      return res.json();
    });
  }

  function getStaticPokedex() {
    if (!staticPokedexPromise) {
      staticPokedexPromise = loadStaticJson("static/data/pokedex.json").catch((e) => {
        staticPokedexPromise = null;
        throw e;
      });
    }
    return staticPokedexPromise;
  }

  function getStaticMoves() {
    if (!staticMovesPromise) {
      staticMovesPromise = loadStaticJson("static/data/moves_by_species.json").catch((e) => {
        staticMovesPromise = null;
        throw e;
      });
    }
    return staticMovesPromise;
  }

  function movePowerSortKey(p) {
    if (typeof p === "number") return p;
    if (p === "OHKO") return 200;
    if (typeof p === "string") {
      const n = parseInt(p, 10);
      return Number.isNaN(n) ? 0 : n;
    }
    return 0;
  }

  async function fetchPokedexPage(params) {
    const offset = parseInt(params.get("offset") || "0", 10) || 0;
    const limit = parseInt(params.get("limit"), 10) || PAGE_LIMIT;
    const q = (params.get("q") || "").trim().toLowerCase();
    const gen = params.get("gen");
    try {
      const all = await getStaticPokedex();
      let items = all;
      if (gen && gen !== "all") items = items.filter((p) => String(p.gen) === gen);
      if (q) {
        items = items.filter(
          (p) =>
            String(p.identifier).toLowerCase().includes(q) ||
            String(p.name || "").toLowerCase().includes(q)
        );
      }
      const page = items.slice(offset, offset + limit);
      const next = offset + page.length;
      return {
        pokemon: page,
        total: items.length,
        offset,
        limit,
        next_offset: next < items.length ? next : null,
      };
    } catch (staticErr) {
      const res = await fetch(`api/pokedex?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }
  }

  async function fetchMovesData(identifier) {
    try {
      const all = await getStaticMoves();
      const list = all[identifier];
      if (!Array.isArray(list)) throw new Error("unknown species");
      return list
        .slice()
        .sort(
          (a, b) =>
            movePowerSortKey(b.power) - movePowerSortKey(a.power) ||
            String(a.name).localeCompare(String(b.name))
        );
    } catch (staticErr) {
      const res = await fetch(`api/pokedex/${encodeURIComponent(identifier)}/moves`);
      if (!res.ok) throw new Error("Failed to load moves");
      return res.json();
    }
  }

  async function loadPokemonChunk(reset = false) {
    if (isLoading) return;
    if (reset) {
      currentOffset = 0;
      hasMore = true;
      lastRenderedGen = null;
      dom.list.innerHTML = "";
    }

    if (!hasMore) return;
    isLoading = true;

    const params = new URLSearchParams({
      offset: currentOffset,
      limit: PAGE_LIMIT,
      q: currentSearch.trim(),
    });
    if (currentGen !== "all") {
      params.set("gen", currentGen);
    }

    try {
      const data = await fetchPokedexPage(params);
      const items = data.pokemon || data.results || [];

      if (items.length === 0 && reset) {
        dom.list.innerHTML = `<div class="selector-empty-msg">No eligible Pokémon match your search.</div>`;
        hasMore = false;
        isLoading = false;
        return;
      }

      renderChunk(items);

      items.forEach((mon) => {
        pokemonMetaMap.set(mon.identifier, mon);
      });

      if (data.next_offset !== null && data.next_offset !== undefined) {
        currentOffset = data.next_offset;
      } else {
        hasMore = false;
      }
    } catch (err) {
      console.error("Error loading pokedex items:", err);
      if (reset) {
        dom.list.innerHTML = `<div class="selector-error-msg">Failed to load Pokémon list. Please retry.</div>`;
      }
    } finally {
      isLoading = false;
    }
  }

  // -------------------------------------------------------------------------
  // Chunk Rendering & Row Layout
  // -------------------------------------------------------------------------
  function renderChunk(items) {
    let chunkHtml = "";
    const genNames = {
      1: "Generation 1 (Kanto)",
      2: "Generation 2 (Johto)",
      3: "Generation 3 (Hoenn)",
      4: "Generation 4 (Sinnoh)",
    };

    items.forEach((mon) => {
      // Generation Header (when gen changes and we are not filtered to a single gen)
      if (currentGen === "all" && mon.gen !== lastRenderedGen) {
        chunkHtml += `
          <div class="selector-gen-header">
            <span class="gen-header-title">${escapeHtml(genNames[mon.gen] || `Generation ${mon.gen}`)}</span>
          </div>
        `;
        lastRenderedGen = mon.gen;
      }

      const isOnTeam = isMonOnTeam(mon.identifier);
      const budgetStatus = checkBudget(mon);

      let rowClass = "selector-row";
      if (isOnTeam) rowClass += " on-team";
      else if (budgetStatus.isOver) rowClass += " over-budget";

      const typesHtml = (mon.types || [])
        .map((t) => `<span class="party-type-badge type-${escapeHtml(t)}">${escapeHtml(t)}</span>`)
        .join("");

      const stats = mon.stats || mon.base_stats || {};
      const statsSummary = `HP ${stats.hp || 0} · ATK ${stats.atk || 0} · SPE ${stats.spe || 0}`;

      let badgeHtml = "";
      if (isOnTeam) {
        badgeHtml = `<span class="selector-status-badge on-team">On Team</span>`;
      } else if (budgetStatus.isOver) {
        badgeHtml = `<span class="selector-status-badge over-budget">Over budget by ${budgetStatus.overPts} pts</span>`;
      }

      chunkHtml += `
        <div class="${rowClass}" data-pokemon="${escapeHtml(mon.identifier)}" tabindex="0">
          <div class="selector-row-left">
            <img class="selector-row-sprite" loading="lazy" src="static/sprites/${mon.id}.png" alt="${escapeHtml(mon.name)}" onerror="this.src='static/sprites/0.png'">
            <div class="selector-row-meta">
              <div class="selector-row-name-line">
                <span class="selector-row-dex">#${String(mon.id).padStart(3, "0")}</span>
                <span class="selector-row-name">${escapeHtml(mon.name)}</span>
                <span class="selector-row-cost">${mon.cost} pts</span>
              </div>
              <div class="selector-row-subline">
                <div class="selector-row-types">${typesHtml}</div>
                <div class="selector-row-stats">${escapeHtml(statsSummary)}</div>
              </div>
            </div>
          </div>

          <div class="selector-row-center">
            <div class="selector-row-moves" data-pokemon="${escapeHtml(mon.identifier)}">
              <span class="move-chip-placeholder">Loading top attacks...</span>
            </div>
          </div>

          <div class="selector-row-right">
            ${badgeHtml}
            ${
              isOnTeam
                ? `<button class="btn-selector-action btn-remove-team" data-action="remove" data-pokemon="${escapeHtml(mon.identifier)}" title="Remove from team">Remove</button>`
                : `<button class="btn-selector-action btn-select-mon" data-action="select" data-pokemon="${escapeHtml(mon.identifier)}">Select</button>`
            }
          </div>
        </div>
      `;
    });

    const tempDiv = document.createElement("div");
    tempDiv.innerHTML = chunkHtml;

    // Observe newly added move chip containers
    if (!chipObserver) setupChipObserver();
    tempDiv.querySelectorAll(".selector-row-moves").forEach((el) => {
      chipObserver.observe(el);
    });

    while (tempDiv.firstChild) {
      dom.list.appendChild(tempDiv.firstChild);
    }
  }

  // -------------------------------------------------------------------------
  // Top 4 Attacks Fetching & Caching for Row Chips
  // -------------------------------------------------------------------------
  async function fetchPokemonMoves(identifier) {
    if (movesCache.has(identifier)) {
      return movesCache.get(identifier);
    }
    if (movesPromises.has(identifier)) {
      return movesPromises.get(identifier);
    }

    const p = fetchMovesData(identifier)
      .then((data) => {
        const moves = Array.isArray(data) ? data : data.moves || [];
        movesCache.set(identifier, moves);
        movesPromises.delete(identifier);
        return moves;
      })
      .catch((err) => {
        console.warn(`Could not load moves for ${identifier}:`, err);
        movesPromises.delete(identifier);
        return [];
      });

    movesPromises.set(identifier, p);
    return p;
  }

  async function loadTopMovesForChips(identifier, containerEl) {
    const moves = await fetchPokemonMoves(identifier);
    if (!containerEl || !containerEl.isConnected) return;

    if (!moves || moves.length === 0) {
      containerEl.innerHTML = `<span class="move-chip-placeholder">No moves</span>`;
      return;
    }

    // Filter damaging/top moves first (sorted by power)
    const attackMoves = moves.filter((m) => m.power !== null && m.power !== undefined);
    const movesToShow = (attackMoves.length >= 4 ? attackMoves : moves).slice(0, 4);

    containerEl.innerHTML = movesToShow
      .map((m) => {
        const pwr = m.power !== null && m.power !== undefined ? ` ${m.power}` : "";
        return `<span class="move-chip type-${escapeHtml(m.type)}" title="${escapeHtml(m.name)} (${m.type})">${escapeHtml(m.name)}${escapeHtml(pwr)}</span>`;
      })
      .join("");
  }

  // -------------------------------------------------------------------------
  // Budget & Team Slot Calculations
  // -------------------------------------------------------------------------
  function isMonOnTeam(identifier) {
    return currentTeamData.some((item) => (item.species || "").toLowerCase().trim() === identifier.toLowerCase().trim());
  }

  function getMonCost(identifier) {
    const meta = pokemonMetaMap.get(identifier);
    if (meta && meta.cost !== undefined) return meta.cost;
    const db = window.POKEMON_DB || {};
    const entry = db[identifier.toLowerCase().trim()];
    if (entry && entry.cost !== undefined) return entry.cost;
    return 0;
  }

  function checkBudget(candidateMon) {
    const candCost = candidateMon.cost !== undefined ? candidateMon.cost : getMonCost(candidateMon.identifier);

    // If candidate is already on team, adding it again is blocked by duplicates rule, but cost isn't added
    if (isMonOnTeam(candidateMon.identifier)) {
      return { isOver: false, overPts: 0 };
    }

    let projectedCost = currentTotalCost;
    if (activeSlotIndex !== null && activeSlotIndex >= 0 && activeSlotIndex < currentTeamData.length) {
      // Swapping in active slot: subtract old mon's cost
      const oldMon = currentTeamData[activeSlotIndex];
      const oldCost = getMonCost(oldMon.species);
      projectedCost = currentTotalCost - oldCost + candCost;
    } else {
      // Adding new mon
      projectedCost = currentTotalCost + candCost;
    }

    if (projectedCost > currentBudgetCap) {
      return { isOver: true, overPts: projectedCost - currentBudgetCap };
    }
    return { isOver: false, overPts: 0 };
  }

  function refreshRowStates() {
    if (!dom.list) return;
    const rows = dom.list.querySelectorAll(".selector-row");
    rows.forEach((row) => {
      const ident = row.getAttribute("data-pokemon");
      const mon = pokemonMetaMap.get(ident);
      if (!mon) return;

      const onTeam = isMonOnTeam(ident);
      const budgetStatus = checkBudget(mon);

      row.classList.remove("on-team", "over-budget");
      if (onTeam) row.classList.add("on-team");
      else if (budgetStatus.isOver) row.classList.add("over-budget");

      const rightEl = row.querySelector(".selector-row-right");
      if (rightEl) {
        let badgeHtml = "";
        if (onTeam) {
          badgeHtml = `<span class="selector-status-badge on-team">On Team</span>`;
        } else if (budgetStatus.isOver) {
          badgeHtml = `<span class="selector-status-badge over-budget">Over budget by ${budgetStatus.overPts} pts</span>`;
        }

        const btnHtml = onTeam
          ? `<button class="btn-selector-action btn-remove-team" data-action="remove" data-pokemon="${escapeHtml(mon.identifier)}" title="Remove from team">Remove</button>`
          : `<button class="btn-selector-action btn-select-mon" data-action="select" data-pokemon="${escapeHtml(mon.identifier)}">Select</button>`;

        rightEl.innerHTML = `${badgeHtml}${btnHtml}`;
      }
    });
  }

  // -------------------------------------------------------------------------
  // Team Slots UI (6 Slots at the top of the selector)
  // -------------------------------------------------------------------------
  async function updateBudgetAndSlots() {
    // Validate team to get exact cost and budget cap
    try {
      let valData = null;
      try {
        const res = await fetch("api/validate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ team: currentTeamData }),
        });
        if (res.ok) valData = await res.json();
      } catch (netErr) {}

      if (!valData && window.PyEngine) {
        valData = await window.PyEngine.validate(currentTeamData);
      }

      if (valData) {
        currentTotalCost = valData.cost ?? 0;
        currentBudgetCap = valData.budget_cap || 0;
      }
    } catch (e) {
      // Fallback local sum
      let sum = 0;
      currentTeamData.forEach((m) => {
        sum += getMonCost(m.species);
      });
      currentTotalCost = sum;
    }

    renderTeamSlots();
    refreshRowStates();
  }

  function renderTeamSlots() {
    if (!dom.slotsContainer) return;

    let slotsHtml = "";
    const db = window.POKEMON_DB || {};

    for (let i = 0; i < 6; i++) {
      const member = currentTeamData[i];
      const isActive = activeSlotIndex === i;
      let slotClass = "selector-team-slot";
      if (isActive) slotClass += " active-slot";

      if (member && member.species) {
        const spKey = member.species.toLowerCase().trim();
        const monData = db[spKey] || pokemonMetaMap.get(spKey) || {
          id: 0,
          cost: getMonCost(spKey),
        };
        const cost = getMonCost(spKey);
        const name = member.species.toUpperCase();

        slotsHtml += `
          <div class="${slotClass}" data-slot="${i}">
            <div class="slot-header">
              <span class="slot-num">Slot ${i + 1}${isActive ? " (Active)" : ""}</span>
              <button class="slot-remove-btn" data-action="remove-slot" data-slot="${i}" title="Remove Pokémon">&times;</button>
            </div>
            <img class="slot-sprite" src="static/sprites/${monData.id || 0}.png" alt="${name}" onerror="this.src='static/sprites/0.png'">
            <div class="slot-mon-name">${escapeHtml(name)}</div>
            <div class="slot-mon-cost">${cost} pts</div>
          </div>
        `;
      } else {
        slotClass += " empty";
        slotsHtml += `
          <div class="${slotClass}" data-slot="${i}">
            <div class="slot-header">
              <span class="slot-num">Slot ${i + 1}${isActive ? " (Target)" : ""}</span>
            </div>
            <div class="slot-empty-plus">+</div>
            <div class="slot-empty-label">Empty Slot</div>
          </div>
        `;
      }
    }

    dom.slotsContainer.innerHTML = slotsHtml;

    if (dom.slotHint) {
      if (activeSlotIndex !== null) {
        const mem = currentTeamData[activeSlotIndex];
        const sp = mem ? mem.species.toUpperCase() : "Empty Slot";
        dom.slotHint.textContent = `Replacing Slot ${activeSlotIndex + 1} (${sp}). Pick a Pokémon below, or click slot again to deselect.`;
        dom.slotHint.classList.add("highlight");
      } else {
        dom.slotHint.textContent = "Click any slot to swap/replace, or select a Pokémon below.";
        dom.slotHint.classList.remove("highlight");
      }
    }
  }

  function toggleActiveSlot(slotIdx) {
    if (activeSlotIndex === slotIdx) {
      activeSlotIndex = null;
    } else {
      activeSlotIndex = slotIdx;
    }
    renderTeamSlots();
    refreshRowStates();
  }

  function removeSlot(slotIdx) {
    if (slotIdx >= 0 && slotIdx < currentTeamData.length) {
      currentTeamData.splice(slotIdx, 1);
      if (activeSlotIndex === slotIdx) activeSlotIndex = null;
      applyTeamChange();
    }
  }

  function removePokemonFromTeam(identifier) {
    const idx = currentTeamData.findIndex((m) => (m.species || "").toLowerCase().trim() === identifier.toLowerCase().trim());
    if (idx !== -1) {
      removeSlot(idx);
    }
  }

  // -------------------------------------------------------------------------
  // Detail Panel (Move Picker)
  // -------------------------------------------------------------------------
  async function openDetailPanel(identifier) {
    let mon = pokemonMetaMap.get(identifier);
    if (!mon) {
      // Create minimal mon entry
      mon = {
        identifier: identifier,
        name: identifier.charAt(0).toUpperCase() + identifier.slice(1),
        id: 0,
        cost: getMonCost(identifier),
        types: ["normal"],
      };
    }
    currentDetailMon = mon;
    detailSelectedMoves.clear();

    dom.detailPanel.classList.add("open");
    dom.detailContent.innerHTML = `
      <div class="detail-loading-spinner">
        <div class="loading-label">Loading moves for ${escapeHtml(mon.name)}...</div>
      </div>
    `;

    const moves = await fetchPokemonMoves(identifier);

    // If this mon is already on team, pre-select its existing moves
    const existingTeamMon = currentTeamData.find((m) => (m.species || "").toLowerCase().trim() === identifier.toLowerCase().trim());
    if (existingTeamMon && Array.isArray(existingTeamMon.moves) && existingTeamMon.moves.length === 4) {
      existingTeamMon.moves.forEach((m) => detailSelectedMoves.add(String(m).toLowerCase().trim()));
    } else {
      // Pre-tick the 4 highest-power moves with DIFFERENT types
      const usedTypes = new Set();
      // Pass 1: highest power with unique types
      for (const m of moves) {
        if (detailSelectedMoves.size >= 4) break;
        if (m.power !== null && m.power !== undefined && !usedTypes.has(m.type)) {
          detailSelectedMoves.add(m.identifier);
          usedTypes.add(m.type);
        }
      }
      // Pass 2: fill remaining slots with highest-power moves
      if (detailSelectedMoves.size < 4) {
        for (const m of moves) {
          if (detailSelectedMoves.size >= 4) break;
          detailSelectedMoves.add(m.identifier);
        }
      }
    }

    renderDetailPanel(mon, moves);
  }

  function renderDetailPanel(mon, moves) {
    const budgetStatus = checkBudget(mon);
    const isOnTeam = isMonOnTeam(mon.identifier);
    const canAdd = !budgetStatus.isOver || isOnTeam;

    const typesHtml = (mon.types || [])
      .map((t) => `<span class="party-type-badge type-${escapeHtml(t)}">${escapeHtml(t)}</span>`)
      .join("");

    let actionLabel = "Add to Team";
    if (isOnTeam) {
      actionLabel = "Update Moves";
    } else if (activeSlotIndex !== null) {
      const oldMon = currentTeamData[activeSlotIndex];
      const oldName = oldMon ? oldMon.species.toUpperCase() : `Slot ${activeSlotIndex + 1}`;
      actionLabel = `Replace ${oldName}`;
    }

    const movesListHtml = moves
      .map((m) => {
        const isChecked = detailSelectedMoves.has(m.identifier);
        const pwr = m.power !== null && m.power !== undefined ? m.power : "—";
        const acc = m.accuracy !== null && m.accuracy !== undefined ? `${m.accuracy}%` : "—";
        const cat = m.category || "physical";

        return `
          <label class="detail-move-row ${isChecked ? "checked" : ""}" data-move="${escapeHtml(m.identifier)}">
            <input type="checkbox" class="detail-move-checkbox" value="${escapeHtml(m.identifier)}" ${isChecked ? "checked" : ""}>
            <div class="detail-move-meta">
              <div class="detail-move-name-line">
                <span class="detail-move-name">${escapeHtml(m.name)}</span>
                <span class="party-type-badge type-${escapeHtml(m.type)}">${escapeHtml(m.type)}</span>
                <span class="move-cat-badge ${escapeHtml(cat)}">${escapeHtml(cat)}</span>
              </div>
              <div class="detail-move-stats">
                <span>Power: <strong>${escapeHtml(pwr)}</strong></span>
                <span>Acc: <strong>${escapeHtml(acc)}</strong></span>
                <span>PP: <strong>${m.pp || 0}</strong></span>
              </div>
            </div>
          </label>
        `;
      })
      .join("");

    dom.detailContent.innerHTML = `
      <div class="detail-panel-header">
        <div class="detail-header-left">
          <img class="detail-sprite" src="static/sprites/${mon.id}.png" alt="${escapeHtml(mon.name)}" onerror="this.src='static/sprites/0.png'">
          <div class="detail-title-wrap">
            <h3 class="detail-title">${escapeHtml(mon.name)}</h3>
            <div class="detail-badges">${typesHtml} <span class="detail-cost-pill">${mon.cost} pts</span></div>
          </div>
        </div>
        <button id="btnCloseDetailPanel" class="detail-close-btn" aria-label="Close">&times;</button>
      </div>

      <div class="detail-instruction-bar">
        <span class="instruction-text">Select exactly 4 moves:</span>
        <span id="detailMovesCounter" class="moves-counter ${detailSelectedMoves.size === 4 ? "valid" : "invalid"}">
          ${detailSelectedMoves.size} / 4
        </span>
      </div>

      <div class="detail-moves-scroll" data-lenis-prevent>
        ${movesListHtml}
      </div>

      <div class="detail-actions-bar">
        ${
          !canAdd
            ? `<div class="detail-budget-warning">Cannot add: over budget by ${budgetStatus.overPts} pts.</div>`
            : ""
        }
        <button id="btnDetailApply" class="btn-detail-apply" ${detailSelectedMoves.size === 4 && canAdd ? "" : "disabled"}>
          ${escapeHtml(actionLabel)}
        </button>
      </div>
    `;

    // Close button
    const closeBtn = document.getElementById("btnCloseDetailPanel");
    if (closeBtn) {
      closeBtn.addEventListener("click", closeDetailPanel);
    }

    // Apply button
    const applyBtn = document.getElementById("btnDetailApply");
    if (applyBtn) {
      applyBtn.addEventListener("click", () => {
        applySelectedPokemonWithMoves(mon, Array.from(detailSelectedMoves));
      });
    }

    // Move row checkboxes with Event Delegation
    const movesScroll = dom.detailContent.querySelector(".detail-moves-scroll");
    if (movesScroll) {
      movesScroll.addEventListener("change", (evt) => {
        const checkbox = evt.target.closest(".detail-move-checkbox");
        if (!checkbox) return;
        const moveVal = checkbox.value;

        if (checkbox.checked) {
          if (detailSelectedMoves.size >= 4) {
            checkbox.checked = false;
            flashCounterError();
            return;
          }
          detailSelectedMoves.add(moveVal);
        } else {
          detailSelectedMoves.delete(moveVal);
        }

        updateDetailCounterAndButton(canAdd);
      });
    }
  }

  function flashCounterError() {
    const counter = document.getElementById("detailMovesCounter");
    if (counter) {
      counter.classList.add("flash-error");
      setTimeout(() => counter.classList.remove("flash-error"), 400);
    }
  }

  function updateDetailCounterAndButton(canAdd) {
    const counter = document.getElementById("detailMovesCounter");
    const applyBtn = document.getElementById("btnDetailApply");
    const size = detailSelectedMoves.size;

    if (counter) {
      counter.textContent = `${size} / 4`;
      if (size === 4) {
        counter.className = "moves-counter valid";
      } else {
        counter.className = "moves-counter invalid";
      }
    }

    if (applyBtn) {
      applyBtn.disabled = size !== 4 || !canAdd;
    }
  }

  function closeDetailPanel() {
    dom.detailPanel.classList.remove("open");
    currentDetailMon = null;
  }

  // -------------------------------------------------------------------------
  // Team Mutator and Synchronization
  // -------------------------------------------------------------------------
  function applySelectedPokemonWithMoves(mon, movesList) {
    const newEntry = {
      species: mon.identifier.toLowerCase().trim(),
      moves: movesList.map((m) => String(m).toLowerCase().trim()),
    };

    const existingIdx = currentTeamData.findIndex((m) => (m.species || "").toLowerCase().trim() === newEntry.species);

    if (existingIdx !== -1) {
      // Update existing moves
      currentTeamData[existingIdx].moves = newEntry.moves;
    } else if (activeSlotIndex !== null && activeSlotIndex >= 0 && activeSlotIndex < 6) {
      // Replace at selected active slot
      if (activeSlotIndex < currentTeamData.length) {
        currentTeamData[activeSlotIndex] = newEntry;
      } else {
        currentTeamData.push(newEntry);
      }
      activeSlotIndex = null;
    } else {
      // Insert in first empty slot or append (up to 6)
      if (currentTeamData.length < 6) {
        currentTeamData.push(newEntry);
      } else {
        // All 6 full, replace slot 0
        currentTeamData[0] = newEntry;
      }
    }

    closeDetailPanel();
    applyTeamChange();
  }

  function applyTeamChange() {
    // Sync through TeamView
    if (window.TeamView && window.TeamView.setCurrentTeam) {
      window.TeamView.setCurrentTeam(currentTeamData);
    } else {
      try {
        localStorage.setItem("cynthia_draft_team", JSON.stringify(currentTeamData));
      } catch (e) {}
    }

    updateBudgetAndSlots();
  }

  // -------------------------------------------------------------------------
  // Event Listeners (Event Delegation)
  // -------------------------------------------------------------------------
  function setupEventListeners() {
    // 1. Generation Tabs
    if (dom.genTabs) {
      dom.genTabs.addEventListener("click", (evt) => {
        const tab = evt.target.closest(".selector-gen-tab");
        if (!tab) return;
        const gen = tab.getAttribute("data-gen");
        if (gen === currentGen) return;

        dom.genTabs.querySelectorAll(".selector-gen-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");

        currentGen = gen;
        loadPokemonChunk(true);
      });
    }

    // 2. Search Input with debounce
    if (dom.searchInput) {
      let debounceTimer = null;
      dom.searchInput.addEventListener("input", (evt) => {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
          const val = evt.target.value.trim();
          if (val !== currentSearch) {
            currentSearch = val;
            loadPokemonChunk(true);
          }
        }, 220);
      });
    }

    // 3. Container click delegation for rows & actions
    if (dom.listContainer) {
      dom.listContainer.addEventListener("click", (evt) => {
        const removeBtn = evt.target.closest("[data-action='remove']");
        if (removeBtn) {
          evt.stopPropagation();
          const ident = removeBtn.getAttribute("data-pokemon");
          removePokemonFromTeam(ident);
          return;
        }

        const selectBtn = evt.target.closest("[data-action='select']");
        if (selectBtn) {
          evt.stopPropagation();
          const ident = selectBtn.getAttribute("data-pokemon");
          openDetailPanel(ident);
          return;
        }

        const row = evt.target.closest(".selector-row");
        if (row) {
          const ident = row.getAttribute("data-pokemon");
          openDetailPanel(ident);
        }
      });
    }

    // 4. Team Slots click delegation
    if (dom.slotsContainer) {
      dom.slotsContainer.addEventListener("click", (evt) => {
        const removeBtn = evt.target.closest("[data-action='remove-slot']");
        if (removeBtn) {
          evt.stopPropagation();
          const slotIdx = parseInt(removeBtn.getAttribute("data-slot"), 10);
          removeSlot(slotIdx);
          return;
        }

        const slot = evt.target.closest(".selector-team-slot");
        if (slot) {
          const slotIdx = parseInt(slot.getAttribute("data-slot"), 10);
          toggleActiveSlot(slotIdx);
        }
      });
    }

    // Keyboard support: Close detail panel on Escape
    document.addEventListener("keydown", (evt) => {
      if (evt.key === "Escape" && dom.detailPanel && dom.detailPanel.classList.contains("open")) {
        closeDetailPanel();
      }
    });
  }

  // Export
  window.PokemonSelector = {
    init,
    openDetailPanel,
    updateBudgetAndSlots,
  };

  // Auto-init on DOMContentLoaded or if already ready
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
