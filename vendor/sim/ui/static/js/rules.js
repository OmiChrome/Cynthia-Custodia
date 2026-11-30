/**
 * Cynthia's Gauntlet — Rules View Controller (Custodia Editorial Redesign)
 */
window.RulesView = (function () {
  const RULES = [
    {
      num: "01 FORMAT & LEVEL",
      title: "6v6 Singles Normalized to Level 50",
      desc: "Standard Generation 4 singles battle rules. All Pokémon are strictly normalized to Level 50. Nature is neutral (Hardy), IVs are fixed at 31 across all stats, and EVs are 0 for maximum competitive consistency."
    },
    {
      num: "02 BUDGET & SPECIES CLAUSE",
      title: "Strict Budget Cap & Unique Pokémon",
      desc: "Every challenger team must not exceed the total points budget defined in mechanics configuration (costs range from 1 to 14 points based on base stats and tier strength). All 6 Pokémon must be unique species (no duplicate Pokémon), in their standard base form, and non-legendary / non-mythical only."
    },
    {
      num: "03 DETERMINISTIC RNG",
      title: "Reproducible Single-Stream Battle RNG",
      desc: "All random operations (speed ties, accuracy, critical hits, damage variance) are drawn from a single seeded linear pseudo-random generator. Identical seeds and action sequences produce identical battle outcomes."
    },
    {
      num: "04 MOVE LEGALITY & PP",
      title: "4 Supported Moves with Accurate PP Tracking",
      desc: "Each Pokémon must carry exactly 4 distinct Gen 4 legal moves supported by the simulator engine. Power Points (PP) are tracked accurately. If all moves deplete to 0 PP, the Pokémon is forced into Struggle (50 base power, 25% max HP recoil)."
    },
    {
      num: "05 PURE COMBAT",
      title: "No Held Items, Abilities, Weather, or Hazards",
      desc: "Combat focuses purely on typing, move coverage, and turn sequencing. Held items are prohibited, passive abilities and weather conditions are unmodelled, and no field hazards (Stealth Rock, Spikes) are active."
    },
    {
      num: "06 200-TURN MATCH LIMIT",
      title: "Decisive Battle Ceiling",
      desc: "If a match reaches 200 turns without all 6 of Cynthia's Pokémon fainting, the encounter immediately concludes as a loss for the challenger to prevent infinite stall loops."
    },
    {
      num: "07 FULL TRANSPARENCY",
      title: "Complete Combat Log & Seed Visibility",
      desc: "Every battle records a fully inspectable, replayable event log tracking turn-by-turn combat events, exact HP changes, move accuracy, critical hits, damage rolls, and seed execution."
    },
    {
      num: "08 TOURNAMENT EVALUATION",
      title: "1,000-Seed Benchmark & Tie-Breakers",
      desc: "Teams are benchmarked across 1,000 deterministic seeds (0–999). Scores are ranked strictly by overall win rate (calculated to 3 decimal places). Ties are broken by the lowest average turn count across winning matches."
    }
  ];

  function init() {
    const container = document.getElementById("rulesList");
    if (!container) return;
    container.innerHTML = "";
    RULES.forEach(r => {
      const card = document.createElement("div");
      card.className = "rule-editorial-card";
      card.innerHTML = `
        <div class="rule-editorial-num">${r.num}</div>
        <h3 class="rule-editorial-title">${r.title}</h3>
        <p class="rule-editorial-desc">${r.desc}</p>
      `;
      container.appendChild(card);
    });
  }

  return { init };
})();
