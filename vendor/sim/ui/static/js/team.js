/**
 * Cynthia's Gauntlet — Team View Controller (Custodia Editorial Redesign)
 */
window.TeamView = (function () {
  const STORAGE_KEY = "cynthia_gauntlet_team";
  const POLICY_KEY = "cynthia_gauntlet_policy";

  const EXAMPLE_POLICY = `def choose_move(state):
    """Greedy example: highest expected damage = power x accuracy x STAB x effectiveness."""
    legal = state.get("legal_actions", [])
    if not legal:
        return {"action": "struggle"}

    move_actions = [a for a in legal if a.get("action") == "move"]
    switch_actions = [a for a in legal if a.get("action") == "switch"]
    if not move_actions:
        return switch_actions[0] if switch_actions else {"action": "struggle"}
    if any(a.get("action") == "struggle" for a in legal):
        return {"action": "struggle"}

    own = state.get("active_pokemon", {})
    opp_types = state.get("opponent_active", {}).get("types", [])
    own_types = own.get("types", [])
    moves = own.get("moves", [])

    def eff(move_type, def_types):
        mult = 1.0
        for d in def_types:
            t = move_type
            if t in ("fighting", "ghost") and d == "ghost":
                return 0.0
            if t == "normal" and d == "ghost":
                return 0.0
            if t == "electric" and d == "ground":
                return 0.0
            if t == "ground" and d == "flying":
                return 0.0
        return mult

    best, best_score = move_actions[0], -1.0
    for a in move_actions:
        m = moves[a.get("index", 0)] if a.get("index", 0) < len(moves) else None
        if not m:
            continue
        power = m.get("power") or 0
        acc = (m.get("accuracy") or 100) / 100.0
        stab = 1.5 if m.get("type") in own_types else 1.0
        score = power * acc * stab * eff(m.get("type", "normal"), opp_types)
        if score > best_score:
            best_score, best = score, a
    return best
`;

  function getSavedPolicy() {
    try {
      const saved = localStorage.getItem(POLICY_KEY);
      return saved && saved.trim() ? saved : null;
    } catch (e) {
      return null;
    }
  }

  let currentPolicy = getSavedPolicy();

  function getPolicyCode() {
    return currentPolicy;
  }

  function hasPolicy() {
    return !!(currentPolicy && currentPolicy.trim());
  }

  function updatePolicyBadge() {
    const badge = document.getElementById("policyStatusBadge");
    if (!badge) return;
    if (hasPolicy()) {
      badge.style.display = "";
      badge.className = "budget-status-pill legal";
      badge.textContent = "Custom Policy Active";
    } else {
      badge.style.display = "none";
    }
  }

  const DEFAULT_TEAM = [
    {
      species: "lucario",
      moves: ["aura-sphere", "dragon-pulse", "shadow-claw", "extreme-speed"]
    },
    {
      species: "medicham",
      moves: ["brick-break", "strength", "swift", "vacuum-wave"]
    },
    {
      species: "quagsire",
      moves: ["aqua-tail", "earthquake", "stone-edge", "surf"]
    },
    {
      species: "bibarel",
      moves: ["aqua-tail", "cut", "shock-wave", "surf"]
    },
    {
      species: "staraptor",
      moves: ["aerial-ace", "air-cutter", "u-turn", "wing-attack"]
    },
    {
      species: "pikachu",
      moves: ["brick-break", "quick-attack", "shock-wave", "slam"]
    }
  ];

  function getSavedTeam() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        let list = null;
        if (Array.isArray(parsed) && parsed.length > 0) list = parsed;
        else if (parsed.pokemon && Array.isArray(parsed.pokemon)) list = parsed.pokemon;
        if (list && list.length === 6) {
          const first = (list[0].species || list[0].pokemon || "").toLowerCase().trim();
          if (first === "snorlax") {
            try { localStorage.removeItem(STORAGE_KEY); } catch (e) {}
            return DEFAULT_TEAM;
          }
          return list;
        }
      }
    } catch (e) { }
    return DEFAULT_TEAM;
  }

  let currentTeam = getSavedTeam();

  async function init() {
    setupDrawer();
    setupPolicyDrawer();
    updatePolicyBadge();
    renderTeamGrid();
    const isLegal = await validateAndUpdateCost();
    if (!isLegal) {
      console.warn("Saved team failed validation. Resetting to default legal team.");
      setTeam(DEFAULT_TEAM);
    } else {
      // Sync with Arena on initial load
      if (window.ArenaView && window.ArenaView.syncWithTeam) {
        window.ArenaView.syncWithTeam(currentTeam);
      }
    }
  }

  function getCurrentTeam() {
    if (!currentTeam || !Array.isArray(currentTeam)) {
      currentTeam = DEFAULT_TEAM;
    }
    return currentTeam;
  }

  function setCurrentTeam(newTeam) {
    setTeam(newTeam);
  }

  function setTeam(newTeam) {
    let normalized = newTeam;
    if (newTeam && typeof newTeam === "object" && !Array.isArray(newTeam)) {
      if (Array.isArray(newTeam.pokemon)) normalized = newTeam.pokemon;
    }
    if (!Array.isArray(normalized)) return;

    currentTeam = normalized.map(item => {
      const sp = item.species || item.pokemon || "";
      const mv = Array.isArray(item.moves) ? item.moves : [];
      return { species: sp.toLowerCase().trim(), moves: mv.map(m => String(m).toLowerCase().trim()) };
    });

    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(currentTeam));
    } catch (e) { }

    renderTeamGrid();
    validateAndUpdateCost();

    // Immediately notify Arena view!
    if (window.ArenaView && window.ArenaView.syncWithTeam) {
      window.ArenaView.syncWithTeam(currentTeam);
    }

    // Notify Pokemon Selector and external listeners
    window.dispatchEvent(new CustomEvent("teamUpdated", { detail: currentTeam }));
  }

  function renderTeamGrid() {
    const grid = document.getElementById("teamGrid");
    if (!grid) return;
    grid.innerHTML = "";

    const db = window.POKEMON_DB || {};
    const moveDb = window.MOVES_DB || {};

    currentTeam.forEach((mon, idx) => {
      const spKey = (mon.species || "").toLowerCase().trim();
      const monData = db[spKey] || {
        id: 0,
        name: mon.species || "Unknown",
        types: ["normal"],
        cost: 0,
        stats: { hp: 100, atk: 100, def: 100, spa: 100, spd: 100, spe: 100 }
      };

      const card = document.createElement("div");
      card.className = "fullbleed-card";

      // Types HTML
      const typesHtml = (monData.types || ["normal"])
        .map(t => `<span class="party-type-badge type-${t}">${t}</span>`)
        .join("");

      // Base Stats Bars HTML
      const stats = monData.stats || { hp: 80, atk: 80, def: 80, spa: 80, spd: 80, spe: 80 };
      const statsList = [
        { label: "HP", val: stats.hp, color: "var(--stat-hp)" },
        { label: "ATK", val: stats.atk, color: "var(--stat-atk)" },
        { label: "DEF", val: stats.def, color: "var(--stat-def)" },
        { label: "SPA", val: stats.spa, color: "var(--stat-spa)" },
        { label: "SPD", val: stats.spd, color: "var(--stat-spd)" },
        { label: "SPE", val: stats.spe, color: "var(--stat-spe)" }
      ];
      const statsContainerId = `stats-drawer-${idx}`;
      const statsHtml = `
        <div id="${statsContainerId}" class="fullbleed-stats-drawer">
          ${statsList.map(s => {
            const pct = Math.min(100, (s.val / 150) * 100);
            return `
              <div class="stat-bar-row">
                <span class="stat-bar-name">${s.label}</span>
                <div class="stat-bar-track">
                  <div class="stat-bar-fill" style="width: ${pct}%; background: ${s.color};"></div>
                </div>
                <span class="stat-bar-val">${s.val}</span>
              </div>
            `;
          }).join("")}
        </div>
      `;

      // Moves HTML
      const movesHtml = (mon.moves || []).map(mKey => {
        const mClean = String(mKey).toLowerCase().trim();
        const mData = moveDb[mClean] || { name: mClean, type: "normal", power: "-", accuracy: "-", pp: 0, category: "physical" };
        const pwr = mData.power ? mData.power : "-";
        return `<div class="fullbleed-move-item" title="${mData.name || mClean} · ${pwr} PWR">${(mData.name || mClean).toUpperCase()}</div>`;
      }).join("");

      card.innerHTML = `
        <img class="fullbleed-sprite" src="static/sprites/${monData.id}.png" alt="${monData.name}" onerror="this.src='static/sprites/0.png'">
        <div class="fullbleed-name">${(monData.name || mon.species).toUpperCase()}</div>
        <div class="fullbleed-cost-badge">Cost: ${monData.cost} pts</div>
        <div class="fullbleed-types">${typesHtml}</div>
        <div class="fullbleed-stats">HP ${stats.hp} · SPE ${stats.spe}</div>
        <div class="fullbleed-moves">${movesHtml}</div>
        ${statsHtml}
      `;

      card.style.cursor = "pointer";
      card.title = `Click to show ${(monData.name || mon.species).toUpperCase()} on the battleground`;
      card.addEventListener("click", (evt) => {
        if (evt.target.closest("button") || evt.target.closest("input")) return;
        if (window.ArenaView && window.ArenaView.showPlayerPokemon) {
          window.ArenaView.showPlayerPokemon(mon.species, monData.id);
        }
      });

      grid.appendChild(card);
    });
  }

  async function validateAndUpdateCost() {
    const costText = document.getElementById("budgetLabel");
    const costFill = document.getElementById("budgetBarFill");
    const errorList = document.getElementById("teamDrawerErrors");
    const largeVal = document.getElementById("budgetLargeVal");
    const legalBadge = document.getElementById("budgetLegalBadge");

    try {
      let data = null;
      try {
        const res = await fetch("api/validate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ team: currentTeam })
        });
        if (res.ok) data = await res.json();
      } catch (e) {}

      if (!data && window.PyEngine) {
        data = await window.PyEngine.validate(currentTeam);
      }
      if (!data) throw new Error("Validation unavailable");

      const cost = data.cost ?? 0;
      const cap = data.budget_cap;
      const pct = cap ? Math.min(100, (cost / cap) * 100) : 0;

      if (largeVal) {
        largeVal.textContent = cost;
      }

      if (legalBadge) {
        if (cost <= cap && data.is_legal) {
          legalBadge.className = "budget-status-pill legal";
          legalBadge.textContent = "Legal Team";
        } else {
          legalBadge.className = "budget-status-pill illegal";
          legalBadge.textContent = "Invalid Budget";
        }
      }

      if (costFill) {
        costFill.style.width = pct + "%";
        if (cost <= cap && data.is_legal) {
          costFill.style.backgroundColor = "var(--color-ink)";
        } else {
          costFill.style.backgroundColor = "var(--color-loss)";
        }
      }

      if (costText) {
        costText.textContent = `Budget: ${cost} / ${cap} pts ${data.is_legal ? "[Legal]" : "[Invalid]"}`;
      }

      if (errorList) {
        if (!data.is_legal && data.errors && data.errors.length > 0) {
          errorList.style.display = "block";
          errorList.innerHTML = "<strong>Validation Errors:</strong><ul>" +
            data.errors.map(e => `<li>${e}</li>`).join("") + "</ul>";
        } else {
          errorList.style.display = "none";
          errorList.innerHTML = "";
        }
      }

      return data.is_legal;
    } catch (e) {
      if (largeVal) largeVal.textContent = "--";
      return false;
    }
  }

  function setupDrawer() {
    const drawer = document.getElementById("editTeamDrawer");
    const openBtn = document.getElementById("btnOpenEditDrawer");
    const closeBtn = document.getElementById("btnCloseEditDrawer");
    const saveBtn = document.getElementById("btnSaveTeam");
    const validateBtn = document.getElementById("btnValidateDrawer");
    const textarea = document.getElementById("teamJsonEditor");
    const errorBox = document.getElementById("teamDrawerErrors");

    if (openBtn && drawer && textarea) {
      openBtn.addEventListener("click", () => {
        textarea.value = JSON.stringify(currentTeam, null, 2);
        drawer.classList.add("open");
      });
    }

    if (closeBtn && drawer) {
      closeBtn.addEventListener("click", () => {
        drawer.classList.remove("open");
      });
    }

    if (validateBtn && textarea) {
      validateBtn.addEventListener("click", async () => {
        try {
          const parsed = JSON.parse(textarea.value);
          let data = null;
          try {
            const res = await fetch("api/validate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ team: parsed })
            });
            if (res.ok) data = await res.json();
          } catch (e) {}

          if (!data && window.PyEngine) {
            data = await window.PyEngine.validate(parsed);
          }
          if (!data) throw new Error("Validation unavailable");

          if (data.is_legal) {
            errorBox.style.display = "block";
            errorBox.style.backgroundColor = "var(--color-win-subtle)";
            errorBox.style.borderColor = "var(--color-win)";
            errorBox.style.color = "var(--color-win)";
            errorBox.innerHTML = `Team is Legal! Total Cost: ${data.cost} / ${data.budget_cap} pts`;
          } else {
            errorBox.style.display = "block";
            errorBox.style.backgroundColor = "var(--color-loss-subtle)";
            errorBox.style.borderColor = "var(--color-loss)";
            errorBox.style.color = "var(--color-loss)";
            errorBox.innerHTML = "<strong>Errors:</strong> " + (data.errors || []).join(", ");
          }
        } catch (err) {
          errorBox.style.display = "block";
          errorBox.style.backgroundColor = "var(--color-loss-subtle)";
          errorBox.style.borderColor = "var(--color-loss)";
          errorBox.style.color = "var(--color-loss)";
          errorBox.textContent = "JSON Parse Error: " + err.message;
        }
      });
    }

    if (saveBtn && textarea) {
      saveBtn.addEventListener("click", async () => {
        try {
          const parsed = JSON.parse(textarea.value);
          let data = null;
          try {
            const res = await fetch("api/validate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ team: parsed })
            });
            if (res.ok) data = await res.json();
          } catch (e) {}

          if (!data && window.PyEngine) {
            data = await window.PyEngine.validate(parsed);
          }
          if (!data) throw new Error("Validation unavailable");

          if (!data.is_legal) {
            alert("Cannot save team: " + (data.errors || []).join("\n"));
            return;
          }
          setTeam(parsed);
          drawer.classList.remove("open");
        } catch (err) {
          alert("Invalid JSON: " + err.message);
        }
      });
    }
  }

  function setupPolicyDrawer() {
    const drawer = document.getElementById("policyDrawer");
    const openBtn = document.getElementById("btnOpenPolicyDrawer");
    const closeBtn = document.getElementById("btnClosePolicyDrawer");
    const textarea = document.getElementById("policyCodeEditor");
    const statusBox = document.getElementById("policyDrawerStatus");
    const checkBtn = document.getElementById("btnCheckPolicy");
    const saveBtn = document.getElementById("btnSavePolicy");
    const clearBtn = document.getElementById("btnClearPolicy");
    const exampleBtn = document.getElementById("btnLoadPolicyExample");
    if (!drawer || !openBtn || !closeBtn || !textarea) return;

    function setStatus(html, ok) {
      if (!statusBox) return;
      statusBox.style.display = html ? "block" : "none";
      statusBox.style.backgroundColor = ok ? "var(--color-win-subtle)" : "var(--color-loss-subtle)";
      statusBox.style.borderColor = ok ? "var(--color-win)" : "var(--color-loss)";
      statusBox.style.color = ok ? "var(--color-win)" : "var(--color-loss)";
      statusBox.innerHTML = html;
    }

    openBtn.addEventListener("click", () => {
      textarea.value = currentPolicy || "";
      setStatus("");
      drawer.classList.add("open");
    });
    closeBtn.addEventListener("click", () => drawer.classList.remove("open"));

    if (exampleBtn) exampleBtn.addEventListener("click", () => {
      textarea.value = EXAMPLE_POLICY;
      setStatus("");
    });

    if (clearBtn) clearBtn.addEventListener("click", () => {
      textarea.value = "";
      currentPolicy = null;
      try { localStorage.removeItem(POLICY_KEY); } catch (e) {}
      updatePolicyBadge();
      setStatus("Policy cleared. The built-in baseline policy will play your team.", true);
    });

    if (checkBtn) checkBtn.addEventListener("click", async () => {
      const code = textarea.value;
      if (!code.trim()) {
        setStatus("Policy is empty.", false);
        return;
      }
      setStatus("Checking policy (security scan + sample turns)...");
      try {
        const res = await fetch("api/check_policy", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ policy_code: code })
        });
        const data = await res.json();
        if (data.error) {
          setStatus("<strong>Check failed:</strong> " + data.error, false);
        } else if (data.valid) {
          setStatus(`Policy is valid! Latencies (normal / switch / struggle): ${data.latencies_ms.join(" / ")} ms`, true);
        } else {
          setStatus("<strong>Policy rejected:</strong><ul>" + (data.errors || []).map(e => `<li>${e}</li>`).join("") + "</ul>", false);
        }
      } catch (err) {
        setStatus("Could not reach the policy checker: " + err.message, false);
      }
    });

    if (saveBtn) saveBtn.addEventListener("click", async () => {
      const code = textarea.value;
      if (!code.trim()) {
        clearBtn && clearBtn.click();
        drawer.classList.remove("open");
        return;
      }
      setStatus("Checking policy before saving...");
      try {
        const res = await fetch("api/check_policy", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ policy_code: code })
        });
        const data = await res.json();
        if (data.error || !data.valid) {
          const errs = data.errors || [data.error || "Unknown error"];
          setStatus("<strong>Cannot save — policy rejected:</strong><ul>" + errs.map(e => `<li>${e}</li>`).join("") + "</ul>", false);
          return;
        }
        currentPolicy = code;
        try { localStorage.setItem(POLICY_KEY, code); } catch (e) {}
        updatePolicyBadge();
        setStatus(`Policy saved and active! Latencies: ${data.latencies_ms.join(" / ")} ms`, true);
      } catch (err) {
        setStatus("Could not reach the policy checker: " + err.message, false);
      }
    });
  }

  return { init, getCurrentTeam, setCurrentTeam, validateAndUpdateCost, getPolicyCode, hasPolicy, DEFAULT_TEAM };
})();
