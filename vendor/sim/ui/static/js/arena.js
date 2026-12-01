/**
 * Cynthia's Gauntlet — Gen 4 Battle Arena Controller (Authentic GBA/DS Experience)
 * Ripped Diamond/Pearl Backgrounds & Platforms + Real-time 6-Pokémon Party Roster
 */
window.ArenaView = (function () {
  let battleLog = [];
  let snapshots = [];
  let currentStep = 0;
  let isPlaying = false;
  let isBattleLoading = false;
  let playInterval = null;
  let playbackSpeed = 1.0; // 1x, 2x, 4x, 100x (skip)
  let currentSeed = Math.floor(Math.random() * 900000) + 1;
  const ARENA_THEME = "grassland";
  const ARENA_TIME = "day";
  const ARENA_VARIANT = "public";
  let autoHideTimer = null;

  // Diamond & Pearl Battle Assets Manifest
  let dpManifest = null;
  const THEMES = ["grassland", "forest", "mountain", "ocean", "snow", "cave", "indoor"];
  const TIMES = ["day", "afternoon", "night"];

  // Sprite idle animation alternator (600ms)
  let idleFrame = 1;
  let idleTimer = null;
  let currentOppId = 442; // Spiritomb
  let currentPlayerId = 297; // Default lead Hariyama

  // Active party state
  let currentPartyState = [];

  function formatName(name) {
    if (!name) return "";
    const s = String(name).trim();
    return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
  }

  function formatMove(move) {
    if (!move) return "";
    return String(move).split("-").map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(" ");
  }

  function getMatchupLine(leadSpecies = null) {
    const oppName = "Spiritomb";
    let lead = leadSpecies;
    if (!lead) {
      const team = window.TeamView ? window.TeamView.getCurrentTeam() : [];
      lead = (team && team[0]) ? (team[0].species || team[0].pokemon || "Lucario") : "Lucario";
    }
    return `Cynthia leads with ${oppName}. Your lead: ${formatName(lead)}. Press RUN.`;
  }

  // DOM Elements cache
  let dom = {};

  async function init() {
    cacheDom();
    setupEventListeners();
    setupIdleAnimation();
    await loadDpManifest();
    setArenaBackground();
    updateSeedDisplay(currentSeed);
    renderDefaultView();
    renderCynthiaPanel(ARENA_VARIANT);
  }

  function cacheDom() {
    dom = {
      arenaHero3D: document.getElementById("arenaHero3D"),
      arenaScreen: document.getElementById("arenaScreen"),
      arenaStage: document.getElementById("arenaStage"),
      arenaBgContainer: document.getElementById("arenaBgContainer"),
      arenaBgCurrent: document.getElementById("arenaBgCurrent"),
      arenaBgNext: document.getElementById("arenaBgNext"),
      platformOpponent: document.getElementById("platformOpponent"),
      platformPlayer: document.getElementById("platformPlayer"),
      imgPlatOpponent: document.getElementById("imgPlatOpponent"),
      imgPlatPlayer: document.getElementById("imgPlatPlayer"),
      spriteOpponent: document.getElementById("spriteOpponent"),
      spritePlayer: document.getElementById("spritePlayer"),
      oppPlate: document.getElementById("plateOpponent"),
      playerPlate: document.getElementById("platePlayer"),
      nameOpponent: document.getElementById("nameOpponent"),
      namePlayer: document.getElementById("namePlayer"),
      hpFillOpponent: document.getElementById("hpFillOpponent"),
      hpFillPlayer: document.getElementById("hpFillPlayer"),
      numericHpOpponent: document.getElementById("numericHpOpponent"),
      numericHpPlayer: document.getElementById("numericHpPlayer"),
      expFillOpponent: document.getElementById("expFillOpponent"),
      expFillPlayer: document.getElementById("expFillPlayer"),
      oppBalls: document.getElementById("oppBalls") || document.getElementById("opponentBalls"),
      playerBalls: document.getElementById("playerBalls"),
      dialogText: document.getElementById("dialogText"),
      dialogSpeedToggle: document.getElementById("dialogSpeedToggle"),
      dialogSpeedButtons: document.querySelectorAll(".dialog-speed-btn"),
      // Classic Command Box
      cmdRun: document.getElementById("cmdRun"),
      cmdPlay: document.getElementById("cmdPlay"),
      cmdPlayLabel: document.getElementById("cmdPlayLabel"),
      cmdStep: document.getElementById("cmdStep"),
      cmdReset: document.getElementById("cmdReset"),
      cmdItems: document.querySelectorAll(".cmd-item"),
      // End overlay
      endOverlay: document.getElementById("endOverlay"),
      endTitle: document.getElementById("endTitle"),
      endCloseBtn: document.getElementById("endCloseBtn"),
      btnWatchAgain: document.getElementById("btnWatchAgain"),
      btnNextSeed: document.getElementById("btnNextSeed"),
      btnOpenLog: document.getElementById("btnOpenLog")
    };
  }

  async function loadDpManifest() {
    try {
      const res = await fetch("static/dp_battle/manifest.json");
      if (res.ok) {
        dpManifest = await res.json();
      }
    } catch (e) {
      console.warn("DP battle manifest not found, falling back to CSS arenas:", e);
      dpManifest = null;
    }
  }

  let lastAppliedPlayerId = null;
  let lastAppliedOppId = null;
  let lastAppliedFrame = null;
  const preloadedImages = new Map();

  function preloadSprite(url) {
    if (!url || preloadedImages.has(url)) return;
    const img = new Image();
    img.src = url;
    preloadedImages.set(url, img);
  }

  function preloadCurrentPokemonFrames() {
    if (currentPlayerId) {
      preloadSprite(`static/sprites/back/${currentPlayerId}.png`);
    }
    if (currentOppId) {
      preloadSprite(`static/sprites/${currentOppId}.png`);
    }
  }

  let isArenaInView = true;

  function isArenaActive() {
    if (document.hidden) return false;
    return isArenaInView;
  }

  function setupIdleAnimation() {
    if (idleTimer) clearInterval(idleTimer);
    preloadCurrentPokemonFrames();
    idleTimer = setInterval(() => {
      if (!isArenaActive()) return;
      idleFrame = idleFrame === 1 ? 2 : 1;
      updateSpriteSources();
    }, 600);
  }

  function updateSpriteSources(force = false) {
    if (!dom.spriteOpponent || !dom.spritePlayer) return;
    preloadCurrentPokemonFrames();

    if (
      !force &&
      lastAppliedPlayerId === currentPlayerId &&
      lastAppliedOppId === currentOppId &&
      lastAppliedFrame === idleFrame
    ) {
      return;
    }

    const oppSrc = `static/sprites/${currentOppId}.png`;
    const playerSrc = `static/sprites/back/${currentPlayerId}.png`;

    dom.spriteOpponent.src = oppSrc;
    dom.spritePlayer.src = playerSrc;

    lastAppliedPlayerId = currentPlayerId;
    lastAppliedOppId = currentOppId;
    lastAppliedFrame = idleFrame;
  }

  /**
   * Sets the pinned Diamond & Pearl battle background (grassland day) and authentic platforms.
   * Falls back silently to CSS arenas if images or manifest are missing.
   */
  function setArenaBackground() {
    if (!dom.arenaScreen) return;

    const arenaKey = `${ARENA_THEME}_${ARENA_TIME}`;
    const arenaData = (dpManifest && dpManifest.arenas) ? dpManifest.arenas[arenaKey] : null;

    if (arenaData && dom.arenaBgCurrent && dom.arenaBgNext) {
      dom.arenaScreen.classList.remove("dp-fallback", "arena-grass", "arena-cave", "arena-seaside", "arena-night");

      const newBgSrc = `static/dp_battle/${arenaData.bg}`;
      const newPlatESrc = `static/dp_battle/${arenaData.plat_e}`;
      const newPlatPSrc = `static/dp_battle/${arenaData.plat_p}`;

      // Update platforms
      if (dom.imgPlatOpponent) dom.imgPlatOpponent.src = newPlatESrc;
      if (dom.imgPlatPlayer) dom.imgPlatPlayer.src = newPlatPSrc;

      // Smooth crossfade on background
      if (dom.arenaBgCurrent.getAttribute("src") !== newBgSrc) {
        dom.arenaBgNext.src = newBgSrc;
        dom.arenaBgNext.onload = () => {
          dom.arenaBgNext.style.opacity = "1";
          dom.arenaBgCurrent.style.opacity = "0";
          setTimeout(() => {
            dom.arenaBgCurrent.src = newBgSrc;
            dom.arenaBgCurrent.style.opacity = "1";
            dom.arenaBgNext.style.opacity = "0";
          }, 400);
        };
      }
    } else {
      // Silent CSS Fallback
      dom.arenaScreen.classList.add("dp-fallback", "arena-grass");
      dom.arenaScreen.classList.remove("arena-cave", "arena-seaside", "arena-night");
    }
  }

  function setActiveCmd(cmdId) {
    if (!dom.cmdItems) return;
    dom.cmdItems.forEach(item => {
      if (item.id === cmdId) item.classList.add("active");
      else item.classList.remove("active");
    });
  }

  function setSeed(newSeed) {
    currentSeed = newSeed;
    updateSeedDisplay(currentSeed);
    updateUrlHash();
    runBattle(currentSeed);
  }

  function updateSeedDisplay(seed) {
    const formatted = String(seed).padStart(4, "0");
    if (dom.hudSeedLabel) dom.hudSeedLabel.textContent = `SEED ${formatted}`;
    if (dom.hudSeedInput) dom.hudSeedInput.value = seed;
  }

  function updateUrlHash() {
    const team = window.TeamView ? window.TeamView.getCurrentTeam() : [];
    const teamParam = (team && team.length === 6) ? `&team=${encodeURIComponent(JSON.stringify(team))}` : "";
    const hash = `#arena?seed=${currentSeed}${teamParam}`;
    history.replaceState(null, "", hash);
  }

  function restoreState(params = {}) {
    if (params.seed !== undefined && params.seed !== null && params.seed !== "") {
      currentSeed = parseInt(params.seed, 10);
    }
    updateSeedDisplay(currentSeed);
    setArenaBackground();
    updateUrlHash();
    renderDefaultView();
  }

  function startAutoHideTimer() {
    if (autoHideTimer) clearTimeout(autoHideTimer);
    if (!isPlaying) return;
    autoHideTimer = setTimeout(() => {
      if (isPlaying && dom.arenaScreen) {
        dom.arenaScreen.classList.add("hud-dimmed");
      }
    }, 3000);
  }

  function resetAutoHide() {
    if (dom.arenaScreen) dom.arenaScreen.classList.remove("hud-dimmed");
    if (isPlaying) {
      startAutoHideTimer();
    }
  }

  function stopAutoHide() {
    if (autoHideTimer) clearTimeout(autoHideTimer);
    if (dom.arenaScreen) dom.arenaScreen.classList.remove("hud-dimmed");
  }

  function setupEventListeners() {
    // Auto-hide activity listeners
    window.addEventListener("mousemove", resetAutoHide, { passive: true });
    window.addEventListener("keydown", resetAutoHide, { passive: true });

    // Battle Command Box Actions (RUN, PLAY/PAUSE, STEP, RESET)
    if (dom.cmdRun) {
      dom.cmdRun.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        setActiveCmd("cmdRun");
        const nextSeed = Math.floor(Math.random() * 900000) + 1;
        setSeed(nextSeed);
      });
    }

    if (dom.cmdPlay) {
      dom.cmdPlay.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        setActiveCmd("cmdPlay");
        if (battleLog.length === 0) {
          runBattle(currentSeed);
        } else if (currentStep >= battleLog.length - 1) {
          goToStep(0);
          play();
        } else {
          togglePlayPause();
        }
      });
    }

    if (dom.cmdStep) {
      dom.cmdStep.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        setActiveCmd("cmdStep");
        if (battleLog.length === 0) {
          runBattle(currentSeed);
        } else {
          pause();
          step(1);
        }
      });
    }

    if (dom.cmdReset) {
      dom.cmdReset.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        setActiveCmd("cmdReset");
        pause();
        goToStep(0);
      });
    }

    // Speed text toggle (1x · 2x · 4x · Skip)
    if (dom.dialogSpeedButtons) {
      dom.dialogSpeedButtons.forEach(btn => {
        btn.addEventListener("click", () => {
          dom.dialogSpeedButtons.forEach(b => b.classList.remove("active-speed"));
          btn.classList.add("active-speed");
          playbackSpeed = parseFloat(btn.dataset.speed || "1.0");
          if (isPlaying) {
            pause();
            play();
          }
        });
      });
    }

    // Result Overlay Close X
    if (dom.endCloseBtn) {
      dom.endCloseBtn.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
      });
    }

    // Dismiss Result Overlay when clicking outside the card
    if (dom.endOverlay) {
      dom.endOverlay.addEventListener("click", (e) => {
        if (e.target === dom.endOverlay) {
          dom.endOverlay.classList.add("hidden");
        }
      });
    }

    // Result Overlay Buttons (if present)
    if (dom.btnWatchAgain) {
      dom.btnWatchAgain.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        goToStep(0);
        play();
      });
    }

    if (dom.btnNextSeed) {
      dom.btnNextSeed.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        const nextSeed = Math.floor(Math.random() * 900000) + 1;
        setSeed(nextSeed);
      });
    }

    if (dom.btnOpenLog) {
      dom.btnOpenLog.addEventListener("click", () => {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        jumpToLog(currentStep);
      });
    }

    // Thin Timeline Drag/Click Scrubbing
    setupTimelineScrubbing();

    // IntersectionObserver to enable shortcuts only when arena is at least 50% in view
    const arenaEl = document.getElementById("arena");
    if (arenaEl && "IntersectionObserver" in window) {
      const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
          isArenaInView = entry.isIntersecting && entry.intersectionRatio >= 0.5;
        });
      }, { threshold: [0, 0.5, 1.0] });
      observer.observe(arenaEl);
    }

    // Keyboard Shortcuts
    window.addEventListener("keydown", (e) => {
      if (!isArenaInView) return;
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;

      if (e.code === "Space") {
        e.preventDefault();
        setActiveCmd("cmdPlay");
        if (battleLog.length === 0) runBattle(currentSeed);
        else togglePlayPause();
      } else if (e.code === "ArrowLeft") {
        e.preventDefault();
        setActiveCmd("cmdReset");
        pause();
        step(-1);
      } else if (e.code === "ArrowRight") {
        e.preventDefault();
        setActiveCmd("cmdStep");
        if (battleLog.length === 0) runBattle(currentSeed);
        else {
          pause();
          step(1);
        }
      } else if (e.code === "BracketLeft") {
        e.preventDefault();
        setSeed(Math.max(0, currentSeed - 1));
      } else if (e.code === "BracketRight") {
        e.preventDefault();
        setSeed(currentSeed + 1);
      } else if (e.code === "KeyR") {
        e.preventDefault();
        const nextSeed = Math.floor(Math.random() * 900000) + 1;
        setSeed(nextSeed);
      } else if (e.code === "KeyS") {
        e.preventDefault();
        if (battleLog.length > 0) goToStep(battleLog.length - 1);
      } else if (e.key === "?") {
        e.preventDefault();
        if (dom.hudHelpCard) dom.hudHelpCard.classList.toggle("hidden");
      } else if (e.code === "Escape") {
        if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
        if (dom.hudHelpCard) dom.hudHelpCard.classList.add("hidden");
      }
    });
  }

  function jumpToLog(stepIndex = null) {
    const logSection = document.getElementById("log");
    if (logSection) {
      logSection.scrollIntoView({ behavior: "smooth" });
    }
    if (stepIndex !== null && stepIndex !== undefined && window.LogView && window.LogView.selectRowByStep) {
      window.LogView.selectRowByStep(stepIndex);
    }
  }

  // Thin Timeline Drag & Click Scrubbing
  let isDraggingTimeline = false;
  function setupTimelineScrubbing() {
    if (!dom.arenaTimeline) return;

    function scrub(e) {
      if (!battleLog || battleLog.length <= 1) return;
      const rect = dom.arenaTimeline.getBoundingClientRect();
      const clientX = e.clientX || (e.touches && e.touches[0] ? e.touches[0].clientX : 0);
      const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      const targetStep = Math.round(ratio * (battleLog.length - 1));
      goToStep(targetStep);
    }

    dom.arenaTimeline.addEventListener("mousedown", (e) => {
      isDraggingTimeline = true;
      pause();
      scrub(e);
    });

    window.addEventListener("mousemove", (e) => {
      if (isDraggingTimeline) {
        scrub(e);
      }
    });

    window.addEventListener("mouseup", () => {
      isDraggingTimeline = false;
    });

    dom.arenaTimeline.addEventListener("touchstart", (e) => {
      isDraggingTimeline = true;
      pause();
      scrub(e);
    }, { passive: true });

    window.addEventListener("touchmove", (e) => {
      if (isDraggingTimeline) {
        scrub(e);
      }
    }, { passive: true });

    window.addEventListener("touchend", () => {
      isDraggingTimeline = false;
    });
  }

  function updateTimelineUI() {
    if (!dom.timelineProgress || !dom.timelineHandle) return;
    const total = battleLog && battleLog.length > 1 ? battleLog.length - 1 : 1;
    const pct = battleLog && battleLog.length > 0 ? (currentStep / total) * 100 : 0;
    dom.timelineProgress.style.width = `${pct}%`;
    dom.timelineHandle.style.left = `${pct}%`;
  }

  function renderKoTicks() {
    if (!dom.timelineTicks) return;
    dom.timelineTicks.innerHTML = "";
    if (!battleLog || battleLog.length <= 1) return;
    const total = battleLog.length - 1;
    battleLog.forEach((ev, idx) => {
      if (ev.type === "faint") {
        const tick = document.createElement("div");
        tick.className = "timeline-tick";
        const pct = (idx / total) * 100;
        tick.style.left = `${pct}%`;
        tick.title = `${formatName(ev.pokemon)} fainted`;
        dom.timelineTicks.appendChild(tick);
      }
    });
  }

  // Slide-Up Challenger Party Drawer
  function togglePartyDrawer(forceOpen = null) {
    if (!dom.partyDrawer) return;
    const isOpen = !dom.partyDrawer.classList.contains("hidden");
    const shouldOpen = forceOpen !== null ? forceOpen : !isOpen;
    if (shouldOpen) {
      dom.partyDrawer.classList.remove("hidden");
      if (dom.cmdParty) dom.cmdParty.classList.add("active");
    } else {
      dom.partyDrawer.classList.add("hidden");
      if (dom.cmdParty) dom.cmdParty.classList.remove("active");
    }
  }

  function renderPartyDrawerCards(party) {
    if (!dom.partyDrawerGrid) return;
    dom.partyDrawerGrid.innerHTML = "";
    if (!party || party.length === 0) return;

    const living = party.filter(p => p.status !== "fainted" && p.hp > 0).length;
    if (dom.partyLivingCount) {
      dom.partyLivingCount.textContent = `${living} / ${party.length} Ready`;
    }

    party.forEach((mon, idx) => {
      const card = document.createElement("div");
      card.id = `partyDrawerCard_${idx}`;
      const isFainted = mon.status === "fainted" || mon.hp <= 0;
      card.className = `party-drawer-card ${isFainted ? "fainted" : ""}`;

      const maxHp = mon.maxHp > 0 ? mon.maxHp : 100;
      const hp = Math.max(0, Math.min(maxHp, mon.hp));
      const pct = Math.max(0, Math.min(100, (hp / maxHp) * 100));

      let statusText = "OK";
      let statusClass = "status-ok";
      if (isFainted) {
        statusText = "FAINT";
        statusClass = "status-faint";
      } else if (mon.ailment) {
        statusText = mon.ailment.toUpperCase().slice(0, 4);
        statusClass = "status-ailment";
      }

      let hpColor = "var(--hp-green)";
      if (pct <= 20) hpColor = "var(--hp-red)";
      else if (pct <= 50) hpColor = "var(--hp-yellow)";

      const movesList = (mon.moves || []).map(m => {
        return `<li class="party-move-item">${formatMove(m)}</li>`;
      }).join("");

      card.innerHTML = `
        <div class="party-card-top">
          <span class="party-card-name" title="${formatName(mon.species)}">${formatName(mon.species)}</span>
          <span class="party-card-status ${statusClass}">${statusText}</span>
        </div>
        <div class="party-card-hp-track">
          <div class="party-card-hp-fill" style="width: ${pct}%; background-color: ${hpColor};"></div>
        </div>
        <div class="party-card-hp-text">${hp}/${maxHp}</div>
        <div class="party-card-moves-popover">
          <div class="party-moves-title">MOVES</div>
          <ul class="party-moves-list">
            ${movesList || '<li class="party-move-item">-</li>'}
          </ul>
        </div>
      `;

      card.addEventListener("click", () => {
        showPlayerPokemon(mon.species, mon.id);
        if (dom.partyDrawerGrid) {
          dom.partyDrawerGrid.querySelectorAll(".party-drawer-card").forEach(c => c.classList.remove("active"));
        }
        card.classList.add("active");
      });

      dom.partyDrawerGrid.appendChild(card);
    });
  }

  function updatePartyDrawerCards(party) {
    if (!party || !dom.partyDrawerGrid) return;
    currentPartyState = party;

    const living = party.filter(p => p.status !== "fainted" && p.hp > 0).length;
    if (dom.partyLivingCount) {
      dom.partyLivingCount.textContent = `${living} / ${party.length} Ready`;
    }

    party.forEach((mon, idx) => {
      const card = document.getElementById(`partyDrawerCard_${idx}`);
      if (!card) return;

      const isFainted = mon.status === "fainted" || mon.hp <= 0;
      card.classList.toggle("fainted", isFainted);

      const maxHp = mon.maxHp > 0 ? mon.maxHp : 100;
      const hp = Math.max(0, Math.min(maxHp, mon.hp));
      const pct = Math.max(0, Math.min(100, (hp / maxHp) * 100));

      let hpColor = "var(--hp-green)";
      if (pct <= 20) hpColor = "var(--hp-red)";
      else if (pct <= 50) hpColor = "var(--hp-yellow)";

      const fill = card.querySelector(".party-card-hp-fill");
      if (fill) {
        fill.style.width = `${pct}%`;
        fill.style.backgroundColor = hpColor;
      }

      const hpText = card.querySelector(".party-card-hp-text");
      if (hpText) {
        hpText.textContent = `${hp}/${maxHp}`;
      }

      const statusBadge = card.querySelector(".party-card-status");
      if (statusBadge) {
        let statusText = "OK";
        let statusClass = "status-ok";
        if (isFainted) {
          statusText = "FAINT";
          statusClass = "status-faint";
        } else if (mon.ailment) {
          statusText = mon.ailment.toUpperCase().slice(0, 4);
          statusClass = "status-ailment";
        }
        statusBadge.className = `party-card-status ${statusClass}`;
        statusBadge.textContent = statusText;
      }
    });
  }

  function syncWithTeam(team) {
    pause();
    battleLog = [];
    snapshots = [];
    currentStep = 0;
    if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
    clearConfetti();
    renderDefaultView();
  }

  function onRouteEnter() {
    if (isBattleLoading || isPlaying || battleLog.length > 0) {
      return;
    }
    renderDefaultView();
  }

  function getPokemonMaxHp(species) {
    const db = window.POKEMON_DB || {};
    const spKey = (species || "").toLowerCase().trim();
    const mon = db[spKey];
    const baseHp = (mon && mon.stats && mon.stats.hp) ? mon.stats.hp : 80;
    return Math.floor((2 * baseHp + 31) * 50 / 100) + 60;
  }

  /**
   * Initializes default view matching the user's configured team
   */
  function renderDefaultView() {
    const team = window.TeamView ? window.TeamView.getCurrentTeam() : [];
    const lead = (team && team[0]) ? team[0] : { species: "lucario" };
    const leadSpecies = (lead.species || lead.pokemon || "lucario").toLowerCase().trim();
    const db = window.POKEMON_DB || {};
    const leadData = db[leadSpecies] || {};
    const leadId = leadData.id || 448; // Lucario
    const maxHp = getPokemonMaxHp(leadSpecies);

    currentPlayerId = leadId;
    currentOppId = 442; // Spiritomb
    updateSpriteSources();

    if (dom.namePlayer) dom.namePlayer.textContent = leadSpecies.toUpperCase();
    if (dom.nameOpponent) dom.nameOpponent.textContent = "SPIRITOMB";
    if (dom.hpFillPlayer) dom.hpFillPlayer.style.width = "100%";
    if (dom.hpFillOpponent) dom.hpFillOpponent.style.width = "100%";
    if (dom.numericHpPlayer) dom.numericHpPlayer.textContent = `${maxHp} / ${maxHp}`;
    const oppHp = getPokemonMaxHp("spiritomb") || 125;
    if (dom.numericHpOpponent) dom.numericHpOpponent.textContent = `${oppHp} / ${oppHp}`;
    if (dom.expFillPlayer) dom.expFillPlayer.style.width = "75%";
    if (dom.expFillOpponent) dom.expFillOpponent.style.width = "75%";
    if (dom.cmdPlayLabel) dom.cmdPlayLabel.textContent = "PLAY";

    renderBalls(dom.oppBalls, [false, false, false, false, false, false]);
    renderBalls(dom.playerBalls, [false, false, false, false, false, false]);

    // Build initial party state for Challenger Team
    const partyToUse = (team && team.length === 6) ? team : [
      { species: "lucario", moves: ["aura-sphere", "dragon-pulse", "shadow-claw", "extreme-speed"] },
      { species: "medicham", moves: ["brick-break", "strength", "swift", "vacuum-wave"] },
      { species: "quagsire", moves: ["aqua-tail", "earthquake", "stone-edge", "surf"] },
      { species: "bibarel", moves: ["aqua-tail", "cut", "shock-wave", "surf"] },
      { species: "staraptor", moves: ["aerial-ace", "air-cutter", "u-turn", "wing-attack"] },
      { species: "pikachu", moves: ["brick-break", "quick-attack", "shock-wave", "slam"] }
    ];

    const initialParty = partyToUse.map((mon, idx) => {
      const sp = (mon.species || mon.pokemon || "").toLowerCase().trim();
      const mData = db[sp] || {};
      const mHp = getPokemonMaxHp(sp);
      return {
        index: idx,
        species: sp,
        id: mData.id || 0,
        types: mData.types || ["normal"],
        maxHp: mHp,
        hp: mHp,
        status: idx === 0 ? "active" : "bench",
        moves: mon.moves || []
      };
    });
    currentPartyState = initialParty;
    renderPartyDrawerCards(initialParty);
    updateTimelineUI();

    typewriterMessage(getMatchupLine(leadSpecies), 15);
  }

  const CYNTHIA_PUBLIC_ROSTER = [
    { species: "spiritomb", id: 442, types: ["ghost", "dark"], stats: { hp: 125, atk: 112, def: 128, spa: 112, spd: 128, spe: 55 }, moves: ["dark-pulse", "shadow-ball", "silver-wind", "psychic"] },
    { species: "roserade", id: 407, types: ["grass", "poison"], stats: { hp: 135, atk: 90, def: 85, spa: 145, spd: 125, spe: 110 }, moves: ["sludge-bomb", "energy-ball", "shadow-ball", "extrasensory"] },
    { species: "gastrodon", id: 423, types: ["water", "ground"], stats: { hp: 186, atk: 103, def: 88, spa: 112, spd: 102, spe: 59 }, moves: ["earthquake", "surf", "ice-beam", "sludge-bomb"] },
    { species: "lucario", id: 448, types: ["fighting", "steel"], stats: { hp: 145, atk: 130, def: 90, spa: 135, spd: 90, spe: 110 }, moves: ["close-combat", "aura-sphere", "flash-cannon", "extreme-speed"] },
    { species: "milotic", id: 350, types: ["water"], stats: { hp: 170, atk: 80, def: 99, spa: 120, spd: 145, spe: 101 }, moves: ["hydro-pump", "surf", "ice-beam", "dragon-pulse"] },
    { species: "garchomp", id: 445, types: ["dragon", "ground"], stats: { hp: 183, atk: 150, def: 115, spa: 100, spd: 105, spe: 122 }, moves: ["earthquake", "dragon-claw", "stone-edge", "brick-break"] }
  ];

  function renderCynthiaPanel(variant = "public") {
    const grid = document.getElementById("cynthiaGrid");
    if (!grid) return;

    grid.innerHTML = CYNTHIA_PUBLIC_ROSTER.map(mon => {
      const typesHtml = mon.types.map(t => `<span class="party-type-badge type-${t}">${t}</span>`).join("");
      const movesHtml = mon.moves.map(m => `<div class="fullbleed-move-item">${m.toUpperCase()}</div>`).join("");
      const stats = mon.stats;
      const statsList = [
        { label: "HP", val: stats.hp, color: "var(--stat-hp)" },
        { label: "ATK", val: stats.atk, color: "var(--stat-atk)" },
        { label: "DEF", val: stats.def, color: "var(--stat-def)" },
        { label: "SPA", val: stats.spa, color: "var(--stat-spa)" },
        { label: "SPD", val: stats.spd, color: "var(--stat-spd)" },
        { label: "SPE", val: stats.spe, color: "var(--stat-spe)" }
      ];
      const statsHtml = `
        <div class="fullbleed-stats-drawer">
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
      return `
        <div class="fullbleed-card" data-species="${mon.species}" data-id="${mon.id}" style="cursor: pointer;">
          <img class="fullbleed-sprite" src="static/sprites/${mon.id}.png" alt="${mon.species}">
          <div class="fullbleed-name">${mon.species.toUpperCase()}</div>
          <div class="fullbleed-types">${typesHtml}</div>
          <div class="fullbleed-stats">HP ${mon.stats.hp} · SPE ${mon.stats.spe}</div>
          <div class="fullbleed-moves">${movesHtml}</div>
          ${statsHtml}
        </div>
      `;
    }).join("");

    grid.querySelectorAll(".fullbleed-card").forEach(card => {
      card.addEventListener("click", () => {
        const sp = card.getAttribute("data-species");
        const id = parseInt(card.getAttribute("data-id"), 10);
        showOpponentPokemon(sp, id);
      });
    });
  }

  function showBattleError() {
    if (!dom.dialogText) return;
    if (typewriterTimer) clearTimeout(typewriterTimer);
    dom.dialogText.innerHTML = `Could not run the battle. The in-browser Python engine may still be loading (first load takes 10-20s) - wait a moment, then Retry. <button id="btnDialogRetry" class="dialog-retry-btn">Retry</button>`;
    const retryBtn = document.getElementById("btnDialogRetry");
    if (retryBtn) {
      retryBtn.addEventListener("click", () => {
        const nextSeed = Math.floor(Math.random() * 900000) + 1;
        setSeed(nextSeed);
      });
    }
  }

  async function runBattle(seedOverride = null) {
    if (dom.endOverlay) dom.endOverlay.classList.add("hidden");
    clearConfetti();

    let team = window.TeamView ? window.TeamView.getCurrentTeam() : null;
    if (!team || !Array.isArray(team) || team.length !== 6) {
      if (window.TeamView && window.TeamView.DEFAULT_TEAM) {
        team = window.TeamView.DEFAULT_TEAM;
      } else {
        team = [
          { species: "lucario", moves: ["aura-sphere", "dragon-pulse", "shadow-claw", "extreme-speed"] },
          { species: "medicham", moves: ["brick-break", "strength", "swift", "vacuum-wave"] },
          { species: "quagsire", moves: ["aqua-tail", "earthquake", "stone-edge", "surf"] },
          { species: "bibarel", moves: ["aqua-tail", "cut", "shock-wave", "surf"] },
          { species: "staraptor", moves: ["aerial-ace", "air-cutter", "u-turn", "wing-attack"] },
          { species: "pikachu", moves: ["brick-break", "quick-attack", "shock-wave", "slam"] }
        ];
      }
      if (window.TeamView && window.TeamView.setCurrentTeam) {
        window.TeamView.setCurrentTeam(team);
      }
    }

    const seed = seedOverride !== null ? seedOverride : currentSeed;
    currentSeed = seed;
    updateSeedDisplay(seed);

    const variant = ARENA_VARIANT;

    setArenaBackground();
    updateUrlHash();

    typewriterMessage(`Starting battle with Seed #${seed}...`, 10);
    isBattleLoading = true;

    try {
      let data = null;
      try {
      const policyCode = window.TeamView ? window.TeamView.getPolicyCode() : null;
        const res = await fetch("api/battle", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ team, seed, variant, policy_code: policyCode })
        });
        if (res.ok) {
          data = await res.json();
        }
      } catch (netErr) {
        // Backend unreachable, fallback to PyEngine
      }

      if (!data && window.PyEngine) {
        try {
          typewriterMessage("Simulating battle via WebAssembly...", 10);
          const policyCode = window.TeamView ? window.TeamView.getPolicyCode() : null;
          data = await window.PyEngine.battle(team, seed, policyCode);
        } catch (pyErr) {
          console.error("PyEngine battle failed:", pyErr);
        }
      }

      if (!data) {
        throw new Error("Battle service unavailable");
      }
      isBattleLoading = false;

      if (data.error) {
        if (data.error === "illegal_team" && window.TeamView) {
          const defTeam = window.TeamView.DEFAULT_TEAM || [
            { species: "lucario", moves: ["aura-sphere", "dragon-pulse", "shadow-claw", "extreme-speed"] },
            { species: "medicham", moves: ["brick-break", "strength", "swift", "vacuum-wave"] },
            { species: "quagsire", moves: ["aqua-tail", "earthquake", "stone-edge", "surf"] },
            { species: "bibarel", moves: ["aqua-tail", "cut", "shock-wave", "surf"] },
            { species: "staraptor", moves: ["aerial-ace", "air-cutter", "u-turn", "wing-attack"] },
            { species: "pikachu", moves: ["brick-break", "quick-attack", "shock-wave", "slam"] }
          ];
          window.TeamView.setCurrentTeam(defTeam);
          typewriterMessage("Team was invalid. Reset to legal default team. Press RUN.", 15);
          return;
        }
        showBattleError();
        return;
      }

      battleLog = data.log || [];
      buildSnapshots(team, battleLog);

      renderKoTicks();
      if (snapshots[0]) {
        renderPartyDrawerCards(snapshots[0].partyA);
      }
      updateTimelineUI();

      // Pass rich debug log to LogView tab
      if (window.LogView) {
        window.LogView.setLogData(battleLog, seed, variant, {
          winner: data.winner,
          turns: data.turns,
          end_reason: data.end_reason
        });
      }

      renderCynthiaPanel(variant);

      goToStep(0);
      play();
    } catch (err) {
      console.error("[runBattle CATCH ERROR]", err);
      isBattleLoading = false;
      showBattleError();
    }
  }

  function buildSnapshots(teamA, log) {
    snapshots = [];
    const db = window.POKEMON_DB || {};

    const leadA = teamA[0] || {};
    const leadSpecies = (leadA.species || leadA.pokemon || "lucario").toLowerCase().trim();
    const leadData = db[leadSpecies] || {};
    const leadId = leadData.id || 448;
    const leadHp = getPokemonMaxHp(leadSpecies);

    // Initial state with full party of 6 tracked
    let partyA = teamA.map((mon, idx) => {
      const sp = (mon.species || mon.pokemon || "").toLowerCase().trim();
      const mData = db[sp] || {};
      const mHp = getPokemonMaxHp(sp);
      return {
        index: idx,
        species: sp,
        id: mData.id || 0,
        types: mData.types || ["normal"],
        maxHp: mHp,
        hp: mHp,
        status: idx === 0 ? "active" : "bench",
        moves: mon.moves || []
      };
    });

    let state = {
      activeA: { species: leadSpecies, id: leadId, hp: leadHp, maxHp: leadHp },
      activeB: { species: "spiritomb", id: 442, hp: 125, maxHp: 125 },
      faintedA: [false, false, false, false, false, false],
      faintedB: [false, false, false, false, false, false],
      teamAOrder: teamA.map(m => (m.species || m.pokemon || "").toLowerCase().trim()),
      teamBOrder: ["spiritomb", "roserade", "gastrodon", "lucario", "milotic", "garchomp"],
      partyA: JSON.parse(JSON.stringify(partyA))
    };

    log.forEach((ev) => {
      state = JSON.parse(JSON.stringify(state));

      // Update active ID and species from any event that carries pokemon_id
      if (ev.pokemon_id && ev.pokemon) {
        if (ev.side === "a") {
          state.activeA.id = ev.pokemon_id;
          state.activeA.species = ev.pokemon;
        } else if (ev.side === "b") {
          state.activeB.id = ev.pokemon_id;
          state.activeB.species = ev.pokemon;
        }
      }

      const monSpecies = (ev.pokemon || "").toLowerCase();

      if (ev.type === "switch") {
        const monId = ev.pokemon_id || (db[monSpecies] && db[monSpecies].id) || 0;
        const maxHp = getPokemonMaxHp(monSpecies);
        if (ev.side === "a") {
          state.activeA.species = monSpecies;
          state.activeA.id = monId;
          const partyMon = state.partyA.find(m => m.species === monSpecies);
          state.activeA.hp = partyMon ? partyMon.hp : maxHp;
          state.activeA.maxHp = partyMon ? partyMon.maxHp : maxHp;

          state.partyA.forEach(m => {
            if (m.species === monSpecies) {
              m.status = "active";
            } else if (m.status === "active") {
              m.status = "bench";
            }
          });
        } else {
          state.activeB.species = monSpecies;
          state.activeB.id = monId;
          state.activeB.hp = maxHp;
          state.activeB.maxHp = maxHp;
        }
      } else if (ev.type === "forced_switch") {
        // forced_switch only signals that replacement is required; no new pokemon on field yet
      } else if (ev.type === "move_used") {
        const monId = ev.pokemon_id || (db[monSpecies] && db[monSpecies].id) || 0;
        if (ev.side === "a") {
          state.activeA.species = monSpecies;
          if (monId) state.activeA.id = monId;
        } else {
          state.activeB.species = monSpecies;
          if (monId) state.activeB.id = monId;
        }
      } else if (ev.type === "damage" || ev.type === "heal") {
        if (ev.side === "a") {
          state.activeA.hp = ev.hp_after !== undefined ? ev.hp_after : state.activeA.hp;
          if (ev.hp_max !== undefined) state.activeA.maxHp = ev.hp_max;
          if (monSpecies) state.activeA.species = monSpecies;
          if (ev.pokemon_id) state.activeA.id = ev.pokemon_id;

          const partyMon = state.partyA.find(m => m.species === monSpecies);
          if (partyMon) {
            partyMon.hp = ev.hp_after;
            if (ev.hp_max !== undefined) partyMon.maxHp = ev.hp_max;
          }
        } else {
          state.activeB.hp = ev.hp_after !== undefined ? ev.hp_after : state.activeB.hp;
          if (ev.hp_max !== undefined) state.activeB.maxHp = ev.hp_max;
          if (monSpecies) state.activeB.species = monSpecies;
          if (ev.pokemon_id) state.activeB.id = ev.pokemon_id;
        }
      } else if (ev.type === "faint") {
        if (ev.side === "a") {
          state.activeA.hp = 0;
          const idxA = monSpecies ? state.teamAOrder.indexOf(monSpecies) : -1;
          if (idxA !== -1) state.faintedA[idxA] = true;
          else {
            const firstUnfainted = state.faintedA.indexOf(false);
            if (firstUnfainted !== -1) state.faintedA[firstUnfainted] = true;
          }

          const partyMon = monSpecies ? state.partyA.find(m => m.species === monSpecies) : null;
          if (partyMon) {
            partyMon.hp = 0;
            partyMon.status = "fainted";
          }
        } else {
          state.activeB.hp = 0;
          const idxB = monSpecies ? state.teamBOrder.indexOf(monSpecies) : -1;
          if (idxB !== -1) state.faintedB[idxB] = true;
          else {
            const firstUnfainted = state.faintedB.indexOf(false);
            if (firstUnfainted !== -1) state.faintedB[firstUnfainted] = true;
          }
        }
      }

      snapshots.push(state);
    });
  }

  function goToStep(index, animate = false) {
    if (!battleLog || battleLog.length === 0) return;
    currentStep = Math.max(0, Math.min(index, battleLog.length - 1));

    updateTimelineUI();

    const snap = snapshots[currentStep];
    const event = battleLog[currentStep];

    if (dom.endOverlay && event && event.type !== "battle_end") {
      dom.endOverlay.classList.add("hidden");
    }

    if (snap) {
      currentOppId = snap.activeB.id || currentOppId;
      currentPlayerId = snap.activeA.id || currentPlayerId;
      updateSpriteSources();

      if (dom.nameOpponent) dom.nameOpponent.textContent = snap.activeB.species.toUpperCase();
      if (dom.namePlayer) dom.namePlayer.textContent = snap.activeA.species.toUpperCase();

      updateHpBar(dom.hpFillOpponent, dom.numericHpOpponent, snap.activeB.hp, snap.activeB.maxHp);
      updateHpBar(dom.hpFillPlayer, dom.numericHpPlayer, snap.activeA.hp, snap.activeA.maxHp);

      // Animate EXP bar subtly
      if (dom.expFillPlayer) {
        const expPct = 50 + ((currentStep * 7) % 50);
        dom.expFillPlayer.style.width = `${expPct}%`;
      }
      if (dom.expFillOpponent) {
        const expPctOpp = 45 + ((currentStep * 9) % 50);
        dom.expFillOpponent.style.width = `${expPctOpp}%`;
      }

      renderBalls(dom.oppBalls, snap.faintedB);
      renderBalls(dom.playerBalls, snap.faintedA);

      // Update Challenger Party Drawer Cards
      if (snap.partyA) {
        updatePartyDrawerCards(snap.partyA);
      }
    }

    if (event) {
      handleEventDisplay(event, animate);
    }
  }

  function updateHpBar(fillEl, numEl, hp, maxHp) {
    if (!fillEl) return;
    const safeMax = maxHp > 0 ? maxHp : 100;
    const safeHp = Math.max(0, Math.min(safeMax, hp));
    const pct = Math.max(0, Math.min(100, (safeHp / safeMax) * 100));
    fillEl.style.width = `${pct}%`;

    if (pct > 50) fillEl.style.backgroundColor = "var(--hp-green)";
    else if (pct > 20) fillEl.style.backgroundColor = "var(--hp-yellow)";
    else fillEl.style.backgroundColor = "var(--hp-red)";

    if (numEl) {
      numEl.textContent = `${safeHp}/ ${safeMax}`;
    }
  }

  function renderBalls(container, faintedList) {
    if (!container) return;
    container.innerHTML = "";
    (faintedList || [false, false, false, false, false, false]).forEach(fainted => {
      const dot = document.createElement("div");
      dot.className = `pokeball-dot ${fainted ? "fainted" : ""}`;
      container.appendChild(dot);
    });
  }

  function handleEventDisplay(e, animate = true) {
    clearAnimations();

    let msg = "";
    if (e.type === "turn_start") {
      msg = `Turn ${e.turn}.`;
    } else if (e.type === "switch") {
      msg = `${formatName(e.pokemon)} entered the battle.`;
      if (animate) spawnPoof(e.side === "a" ? "player" : "opponent");
    } else if (e.type === "forced_switch") {
      msg = e.side === "a" ? "Choose next Pokémon." : "Cynthia is choosing next Pokémon.";
    } else if (e.type === "move_used") {
      msg = `${formatName(e.pokemon)} used ${formatMove(e.move)}.`;
      if (animate) {
        if (e.side === "a" && dom.spritePlayer) dom.spritePlayer.classList.add("anim-lunge-player");
        else if (dom.spriteOpponent) dom.spriteOpponent.classList.add("anim-lunge-opponent");
      }
    } else if (e.type === "damage") {
      if (e.effectiveness === 0) {
        msg = "No effect.";
      } else {
        let prefix = "";
        if (e.hit_index && e.total_hits) {
          prefix = `Hit ${e.hit_index}/${e.total_hits}. `;
        }
        msg = `${prefix}${formatName(e.pokemon)} took ${e.amount} damage.`;
        if (e.crit) {
          msg += " Critical hit.";
          if (animate) triggerCrit();
        }
        if (e.effectiveness > 1.0) {
          msg += " Super effective.";
        } else if (e.effectiveness < 1.0 && e.effectiveness > 0) {
          msg += " Not very effective.";
        }
      }

      if (animate) {
        const targetSide = e.side === "a" ? "player" : "opponent";
        const targetSprite = e.side === "a" ? dom.spritePlayer : dom.spriteOpponent;
        if (targetSprite) {
          targetSprite.classList.remove("anim-hit-shake");
          void targetSprite.offsetWidth;
          targetSprite.classList.add("anim-hit-shake");
          setTimeout(() => {
            targetSprite.classList.remove("anim-hit-shake");
          }, 450);
        }
        spawnDamageNumber(targetSide, e.amount, e.crit);
      }
    } else if (e.type === "heal") {
      msg = `${formatName(e.pokemon)} restored ${e.amount} HP.`;
      if (animate) {
        const targetSide = e.side === "a" ? "player" : "opponent";
        spawnHealNumber(targetSide, e.amount);
      }
    } else if (e.type === "miss") {
      msg = `${formatName(e.pokemon)}'s attack missed.`;
    } else if (e.type === "struggle") {
      msg = `${formatName(e.pokemon)} used Struggle.`;
    } else if (e.type === "faint") {
      msg = `${formatName(e.pokemon)} fainted.`;
      if (animate) {
        if (e.side === "a" && dom.spritePlayer) dom.spritePlayer.classList.add("anim-faint-player");
        else if (dom.spriteOpponent) dom.spriteOpponent.classList.add("anim-faint-opponent");
      }
    } else if (e.type === "battle_end") {
      const won = e.winner === "a";
      msg = won ? "Victory." : "Defeat.";
      showBattleEndOverlay(won, e);
    } else {
      msg = `${formatName(e.pokemon || "")} ${e.type}.`;
    }

    const logLinkHtml = `<a href="#log" class="dialog-log-link" data-step="${currentStep}">log</a>`;
    typewriterMessage(msg, 18 / playbackSpeed, logLinkHtml);
  }

  function triggerCrit() {
    const target = dom.arenaStage || dom.arenaScreen;
    if (!target) return;
    target.classList.add("crit-active");
    setTimeout(() => {
      target.classList.remove("crit-active");
    }, 450);
  }

  function spawnDamageNumber(side, amount, isCrit) {
    const el = document.createElement("div");
    el.className = "floating-dmg";
    el.textContent = `-${amount}${isCrit ? "!" : ""}`;
    if (isCrit) el.style.color = "#facc15";

    if (side === "player") {
      el.style.left = "230px";
      el.style.bottom = "240px";
    } else {
      el.style.right = "210px";
      el.style.top = "120px";
    }

    dom.arenaScreen.appendChild(el);
    setTimeout(() => el.remove(), 800);
  }

  function spawnHealNumber(side, amount) {
    const el = document.createElement("div");
    el.className = "floating-dmg floating-heal";
    el.textContent = `+${amount}`;
    el.style.color = "#4ade80";

    if (side === "player") {
      el.style.left = "230px";
      el.style.bottom = "240px";
    } else {
      el.style.right = "210px";
      el.style.top = "120px";
    }

    dom.arenaScreen.appendChild(el);
    setTimeout(() => el.remove(), 800);
  }

  function spawnPoof(side) {
    const poof = document.createElement("div");
    poof.className = "poof-burst";
    if (side === "player") {
      poof.style.left = "210px";
      poof.style.bottom = "190px";
    } else {
      poof.style.right = "200px";
      poof.style.top = "120px";
    }
    dom.arenaScreen.appendChild(poof);
    setTimeout(() => poof.remove(), 400);
  }

  function clearAnimations() {
    if (dom.spritePlayer) {
      dom.spritePlayer.classList.remove("anim-lunge-player", "anim-hit-shake", "anim-faint-player");
    }
    if (dom.spriteOpponent) {
      dom.spriteOpponent.classList.remove("anim-lunge-opponent", "anim-hit-shake", "anim-faint-opponent");
    }
  }

  // Typewriter Engine
  let typewriterTimer = null;
  function typewriterMessage(text, speedMs = 15, suffixHtml = "") {
    if (!dom.dialogText) return;
    if (typewriterTimer) clearTimeout(typewriterTimer);

    const formattedText = text.replace(/\n/g, "<br>");

    function attachLogClick() {
      const link = dom.dialogText.querySelector(".dialog-log-link");
      if (link) {
        link.addEventListener("click", (evt) => {
          evt.preventDefault();
          const stepIdx = parseInt(link.dataset.step || currentStep, 10);
          jumpToLog(stepIdx);
        });
      }
    }

    if (playbackSpeed > 10) {
      dom.dialogText.innerHTML = formattedText + (suffixHtml ? " " + suffixHtml : "");
      attachLogClick();
      return;
    }

    dom.dialogText.innerHTML = "";
    let i = 0;
    let currentHtml = "";

    function tick() {
      if (i < text.length) {
        if (text.charAt(i) === "\n") {
          currentHtml += "<br>";
        } else {
          currentHtml += text.charAt(i);
        }
        dom.dialogText.innerHTML = currentHtml;
        i++;
        typewriterTimer = setTimeout(tick, Math.max(3, speedMs));
      } else {
        if (suffixHtml) {
          dom.dialogText.innerHTML += " " + suffixHtml;
          attachLogClick();
        }
      }
    }
    tick();
  }

  // Playback Loop
  function play() {
    if (isPlaying) return;
    isPlaying = true;
    if (dom.cmdPlayLabel) dom.cmdPlayLabel.textContent = "PAUSE";
    setActiveCmd("cmdPlay");
    startAutoHideTimer();

    const intervalMs = Math.max(10, Math.floor(650 / playbackSpeed));
    playInterval = setInterval(() => {
      if (currentStep < battleLog.length - 1) {
        step(1, true);
      } else {
        pause();
      }
    }, intervalMs);
  }

  function pause() {
    isPlaying = false;
    if (playInterval) clearInterval(playInterval);
    if (dom.cmdPlayLabel) dom.cmdPlayLabel.textContent = "PLAY";
    stopAutoHide();
  }

  function togglePlayPause() {
    if (isPlaying) pause();
    else play();
  }

  function step(dir, animate = true) {
    if (battleLog.length === 0) return;
    const target = currentStep + dir;
    if (target >= 0 && target < battleLog.length) {
      goToStep(target, animate);
    }
  }

  function showBattleEndOverlay(won, event) {
    if (!dom.endOverlay) return;
    dom.endOverlay.classList.remove("hidden");

    if (dom.endTitle) {
      dom.endTitle.textContent = won ? "Victory." : "Defeat.";
    }
  }

  function showPlayerPokemon(species, dexId) {
    if (!species) return;
    const sClean = species.toLowerCase().trim();
    const id = dexId || (POKEMON_DB && POKEMON_DB[sClean] ? POKEMON_DB[sClean].id : 297);
    currentPlayerId = id;

    // Reset battle playback to idle state
    isPlaying = false;
    currentStep = 0;
    if (dom.cmdPlay) {
      dom.cmdPlay.textContent = "PLAY";
      dom.cmdPlay.classList.remove("active");
    }

    // Force update sprite sources immediately
    updateSpriteSources(true);

    // Update Player Plate
    const maxHp = getPokemonMaxHp(sClean);
    if (dom.namePlayer) dom.namePlayer.textContent = sClean.toUpperCase();
    if (dom.hpFillPlayer) dom.hpFillPlayer.style.width = "100%";
    if (dom.numericHpPlayer) dom.numericHpPlayer.textContent = `${maxHp} / ${maxHp}`;
    if (dom.expFillPlayer) dom.expFillPlayer.style.width = "75%";

    // Update Matchup dialogue line
    const oppLead = "Spiritomb";
    const myLead = formatName(sClean);
    typewriterMessage(`Cynthia leads with ${oppLead}. Your lead: ${myLead}. Press RUN.`);

    // Smooth scroll to arena
    if (window.lenis) {
      window.lenis.scrollTo("#arena");
    } else {
      const arenaEl = document.getElementById("arena");
      if (arenaEl) arenaEl.scrollIntoView({ behavior: "smooth" });
    }
  }

  function showOpponentPokemon(species, dexId) {
    if (!species) return;
    const sClean = species.toLowerCase().trim();
    const id = dexId || (POKEMON_DB && POKEMON_DB[sClean] ? POKEMON_DB[sClean].id : 442);
    currentOppId = id;

    // Reset battle playback to idle state
    isPlaying = false;
    currentStep = 0;
    if (dom.cmdPlay) {
      dom.cmdPlay.textContent = "PLAY";
      dom.cmdPlay.classList.remove("active");
    }

    // Force update sprite sources immediately
    updateSpriteSources(true);

    // Update Opponent Plate
    const maxHp = getPokemonMaxHp(sClean) || 125;
    if (dom.nameOpponent) dom.nameOpponent.textContent = sClean.toUpperCase();
    if (dom.hpFillOpponent) dom.hpFillOpponent.style.width = "100%";
    if (dom.numericHpOpponent) dom.numericHpOpponent.textContent = `${maxHp} / ${maxHp}`;
    if (dom.expFillOpponent) dom.expFillOpponent.style.width = "75%";

    // Update Matchup dialogue line
    const oppName = formatName(sClean);
    const myLead = dom.namePlayer ? dom.namePlayer.textContent : "Lucario";
    typewriterMessage(`Cynthia sends out ${oppName}! Your lead: ${myLead}. Press RUN.`);

    // Smooth scroll to arena
    if (window.lenis) {
      window.lenis.scrollTo("#arena");
    } else {
      const arenaEl = document.getElementById("arena");
      if (arenaEl) arenaEl.scrollIntoView({ behavior: "smooth" });
    }
  }

  function clearConfetti() {
    // No confetti per spec
  }

  return {
    init,
    runBattle,
    play,
    pause,
    step,
    goToStep,
    jumpToStep: goToStep,
    syncWithTeam,
    renderDefaultView,
    togglePartyDrawer,
    showBattleEndOverlay,
    showPlayerPokemon,
    showOpponentPokemon,
    onRouteEnter,
    setArenaBackground,
    restoreState,
    updateUrlHash,
    setSeed
  };
})();
