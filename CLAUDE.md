# Cynthia's Gauntlet: Team Optimization Project Brief

> **Kickoff prompt (paste this into the new Claude Code session):**
> Read `CLAUDE.md` in full before doing anything. You are the lead engineer and orchestrator for this project. Follow the phases in order, run independent workstreams in parallel with sub-agents, checkpoint everything to the GitHub repo `OmiChrome/Cynthia-Custodia`, and never spend GPU time unless Section 9 says it is justified. **Ask the user before any GPU use.** Start with Phase 0.

---

## 1. Goal in one line

Find the `team.json` (6 Pokémon × 4 moves, ≤ 40 points) with the **highest win rate against Cynthia when played by the organizers' default policy**, robust to every known Cynthia variant and to unseen ones. The current best public team scores about **70%**. We want as close to 100% as we can measure.

## 2. The game (what you must know)

- **Simulator:** the organizers' pure-Python Gen 4 singles engine (`CynthiaXCustodia.zip`), extracted into `vendor/sim/`. Treat it as **read-only ground truth.** Never edit it. Any faster copy must match it.
- **Battle:** 6v6 singles, level 50, IV 31, EV 0, neutral nature. **No abilities, no items, no weather.** PP is tracked, Struggle is used at 0 PP, and the 200-turn limit counts as a loss. A single seeded RNG drives everything.
- **Team rules:** exactly 6 different species, base forms, Gen 1–4, no legendary or mythical. 4 moves each, from the Gen 4 learnset and **not** in `config/unsupported_moves.json`. Total cost ≤ 40, from `cynthia_data/costs.csv`; cost = `max(1, round((BST-150)/40))`, ranging 1–14. Check with `engine/validator.py`.
- **Scoring (final rulebook, team only):** 1000 battles per variant × 3 variants (`public`, plus the hidden `aggressive` and `patient`). Score = mean of the 3 win rates. **No custom policy is submitted.** Our team is always played by `engine/baseline_policy.py`.
- **Slot 0 is the lead.** Order matters.

### Running a battle (ground truth)
```python
from engine.runner import run_battle
r = run_battle(team_list, seed=s, variant="public")   # policy=None!
win = (r["winner"] == "a"); turns = r["turns"]
```
⚠️ **Never pass `policy=`.** When a policy is given, the runner silently swaps `public` for the `policy` variant (a Giratina team). That is why the competitors' "98%" claims are not comparable to the official score.

### The two AIs
- **Our pilot (baseline):** level 3, `search_depth=1`, `node_budget=50`, `p_predict=0`. It picks the move with the highest expected damage, prefers a guaranteed KO, uses priority when slower and in danger, and saves low-PP moves. **It switches only when a Pokémon faints**, and then picks the bench member with the best type matchup.
- **Cynthia:** level 6, `search_depth=0`, `node_budget=500`. She switches tactically based on `switch_threshold`, `switch_cooldown`, `danger_threshold` and `aggression`, and protects her "closer" (Garchomp). Variants with `shuffle_lead` reorder her team per seed using `random.Random(f"lead-{variant}-{seed}")`.
- The budgets count **nodes, not time** (verify that `time_budget_ms` is unused), so results do not depend on machine speed.

### Variant files (the opponent pool)
- `variants/`: `public`, `offensive`, `defensive`, `speed`, `status` (all the Spiritomb/Roserade/Gastrodon/Lucario/Milotic/Garchomp team with different AI parameters), and `policy` (Giratina team).
- `variants_private/`: `aggressive` (Salamence, Infernape, Electivire, Tyranitar, Metagross, Gengar) and `patient` (Gliscor, Skarmory, Vaporeon, Umbreon, Forretress, Hippowdon). **These are the hidden scoring variants.** The user confirms we may use them.

### Measured baselines (300 battles/variant, seeds 50000–50299, default policy)
| Team | public | aggressive | patient | mean |
|---|---|---|---|---|
| shiroanon/MEOMEOW | 34% | 100% | 76% | **70%** |
| DataSage-Parth/Cynthia-Gauntlet | 52% | 69% | 73% | **64%** |
| examples/best_team.json | ~3% | 0% | 0% | ~1% |

**Public Cynthia is the bottleneck.** Most of the margin comes from cracking her.

## 3. Profiling facts (already measured)

- About 0.1–0.5 s per battle in CPython. In a 20-battle profile, **95% of the time is the AIs**: `ai_core.expected_damage` → `damage.calculate_damage` runs **about 21,000 times per battle** (16 rolls × every move/matchup, recomputed every turn), and `copy.deepcopy` takes about 15%.
- `expected_damage` is close to a pure function of (attacker stats/types, defender stats/types, move, stages, burn). **Memoizing it is the single biggest cheap win.**
- RNG is CPython `random.Random(seed)` (Mersenne Twister). It calls `random()`, `randint()` and `choice()`. A port to another language must reproduce CPython exactly: `init_by_array` seeding from the int's 32-bit words, `random()` = 53-bit from two 32-bit outputs, and `randint`/`choice` via `_randbelow` (`getrandbits(k)` rejection sampling). The order of draws is documented at the top of `engine/battle.py`.

## 4. Strategy decided from the research (do not re-litigate)

1. **CPU, not GPU, for simulation.** The AIs are branchy, rule-based searches. GPU/JAX ports suffer from warp divergence and weeks of rewrite. Reported GPU Pokémon engines ("PokeJAX", "Jaxcalibur", "Chronoquazicalar") are **unverified, so do not depend on them.** Speed path: **(a)** memoize plus remove deepcopy in Python (hours), then **(b)** a Rust + PyO3 + rayon port of the engine and both AIs, **only if (a) is not enough**.
2. **Search, not brute force:** prune → matchup tables → warm-start (ILP/CP-SAT) → memetic / iterated local search, with **common random numbers (CRN)** and **successive halving** → a LightGBM surrogate to pre-screen mutations → a MAP-Elites archive for diversity.
3. **Robustness:** optimize the official mean, plus a CVaR/worst-case term over an opponent pool that includes synthetic Cynthias.
4. **Exploits:** systematically audit the engine and the AIs for anything the default pilot and the 40-point table undervalue (Section 6).

## 5. Phases

### Phase 0: Repo setup and checkpoint system (do first)
- Push the simulator into `vendor/sim/` **unchanged** (record the zip's SHA256). Keep the repo **private** while working; the simulator is the organizers' code.
- Layout:
```
vendor/sim/            original simulator (read-only)
fastsim/               fast engine (Python-memoized, later Rust)
tools/                 eval, parity, search scripts (CLI only, no web UI)
pool/                  opponent pool definitions (json)
results/               append-only JSONL: one line per (team_hash, variant, seed) battle
checkpoints/           search state (population, archive, surrogate, RNG state)
reports/               markdown findings, one per experiment
STATE.md               single source of truth: what is done, running, next
```
- **Checkpoint rules (non-negotiable):**
  - Every job is **idempotent and resumable**: before running a (team_hash, variant, seed), check `results/` and skip it if it is already there.
  - Search loops save `checkpoints/<run>/gen_XXXX.json` (or pickle plus JSON metadata) every generation or rung, and at least **every 10 minutes**.
  - `git add results checkpoints reports STATE.md && git commit && git push` at least **every 15 minutes** and at the end of every phase. Use a small `tools/checkpoint.sh`. Shard large files (> 50 MB) or compress them (zstd). Use Git LFS if needed.
  - On Kaggle/Colab: write to the working dir, then push to GitHub with a token stored as a **Kaggle/Colab secret**. Never commit tokens. Assume any session can die at any moment.
  - Update `STATE.md` after every meaningful step, so a fresh session can resume from it alone.
- Seeds: **search seeds** 0–999,999. **Final holdout seeds** 10,000,000+, never used during search. Use **identical seed lists across teams** (CRN).

### Phase 1: Fast evaluator with exact parity (workstream A)
1. `tools/eval.py --team X.json --variants public,aggressive,patient --n 1000 --seed-start S --workers K` prints per-variant win rate, 95% CI and average turns in wins, and appends to `results/`.
2. `fastsim` v1: the same Python engine, plus memoized `expected_damage`/`calculate_damage` (LRU or dict keyed on immutable tuples), plus deepcopy replaced by a cheap struct copy. **Parity test:** for 2,000 seeds × 4 teams × all variants, compare winner, turns and the full battle log against `vendor/sim`. It must match **100%, bit-exact.** Report the speedup.
3. Only if Phase 3 needs more throughput than about 100k battles/hour on the available cores: **Rust port** (PyO3 + rayon, flat `Copy` state structs, exact CPython MT19937 port). Use the same parity gate plus golden RNG traces (log every draw for 1,000 fuzzed battles that are rich in edge-case moves). No parity, no use.

### Phase 2: Knowledge base (workstreams B, C, D in parallel)
**B. Exploit auditor.** Read every line of `battle.py`, `damage.py`, `ai_core.py`, `ai_search.py`, `cynthia.py` and `baseline_policy.py`. For each hypothesis, run a micro-experiment and write `reports/exploits.md` with the evidence. Section 6 has the starting list.

**C. Candidate pruning and matchup tables.**
- For every legal species: compute stats, cost, speed tier, and its "pilot-optimal" move set. Drop moves the greedy pilot will misuse; keep moves that are dominated in no situation (STAB, coverage, priority, accuracy, PP).
- Prune species that are dominated (another species at ≤ cost with ≥ stats on the axes that matter and a superset of useful coverage). Target: about **40–80 species**, each with 2–5 candidate move sets.
- Build **1v1 tables** with the real AIs (a 1v1 battle mode in fastsim): P(win), expected HP left and turns, for every candidate set vs every Pokémon in the opponent pool. Also 2v1/2v2 for the top cores, if cheap.

**D. Opponent pool** (`pool/`).
- Tier 1 (official, weight it like the score): `public`, `aggressive`, `patient`.
- Tier 2 (known): `offensive`, `defensive`, `speed`, `status`, `policy`.
- Tier 3 (synthetic, for future-proofing): about 20–50 Cynthia configs. Pair strong uncapped Gen 1–4 teams built with sensible movesets (her 2 real teams, plus OU-style DPP teams, plus mono-threat teams such as all-Dragon, all-Steel or fast special) with AI parameters sampled from the ranges in the variant files. Add **adversarial Cynthias**: once the search has a best team, evolve opponent teams to beat it (one-sided double oracle), and add the winners to Tier 3.
- **Objective:** `J = 0.70·mean(Tier1) + 0.15·mean(Tier2) + 0.15·CVaR25(Tier3)`. Always report Tier 1 separately; it is the real score.

### Phase 3: Team search (workstream E, after Phase 1 parity and Phase 2 C/D)
1. **Warm starts:** CP-SAT/ILP over the 1v1 tables. Maximize coverage of the pool's Pokémon under cost ≤ 40, with 6 unique species and a constraint that every opponent Pokémon has ≥ 1 or 2 good answers. Also seed with MEOMEOW, DataSage, and Slaking-based cores.
2. **Memetic search with racing:**
   - Population of about 100–200. Mutations: swap a species (budget-repaired), swap a move, swap the lead/order, swap a move set.
   - Each generation: successive halving with rungs of 60 → 240 → 1,000 → 4,000 battles (stratified across the pool, CRN seeds); keep the top third per rung. Accept local-search moves by **paired** comparison on shared seeds (McNemar / paired z).
   - Rotate seed blocks every few generations so we do not overfit to the seeds.
3. **Surrogate:** after about 2,000 evaluated teams, train LightGBM on (species bag, move-type bag, cost, speed profile, summed 1v1-table features) → win rate per tier. Each generation, generate 50k valid mutations, score them with the surrogate plus an uncertainty bonus (bootstrap ensemble), and send only the top about 200 to the simulator. Retrain every generation.
4. **MAP-Elites archive** (pyribs or hand-rolled). Descriptors: number of 1–2-point slots and the physical/special split, or average speed. This keeps diverse archetypes alive.
5. **Order/lead tuning:** for the top 20 teams, test all 6 leads (and full orders if the replacement logic ever uses ties) with 4,000 battles each, using CRN.

### Phase 4: Final validation (workstream F: an independent verifier agent that did not build the team)
- Run the top 5 teams on **fresh holdout seeds**: **10,000 battles per variant** for Tier 1 (95% CI about ±0.6%), and 2,000 per variant for Tier 2/3. Use the **original `vendor/sim`**, not fastsim.
- Run the official validator on the winner, and write `submission/team.json` plus `reports/FINAL.md` (scores per variant, CI, average turns in wins, robustness table, how it was found).

## 6. Exploit hypotheses to test (workstream B)

1. **Slaking without Truant:** 670 BST for 13 points, and it acts every turn. Test it as the core.
2. **Cynthia loses her abilities too:** Gengar has no Levitate (Ground hits it); Gastrodon has no Storm Drain; Spiritomb is still Ghost/Dark with no weakness, so plan for it.
3. **Cost table blind spots:** cost depends only on BST, so look for species whose BST hides one elite stat (speed or attack) or perfect typing. 1-point fillers: babies, Pichu (Volt Tackle), Ralts, Magikarp, Feebas.
4. **Fixed-damage moves** (Seismic Toss, Night Shade = 50 damage, Sonic Boom, Dragon Rage = 40) on 1–2-point mons: they ignore stats. Check how the pilot's expected-damage scoring values them (it may under- or over-pick them).
5. **OHKO moves** (Sheer Cold, Fissure, Horn Drill, Guillotine: 30% at equal level). Are they supported? How does the pilot score them? Could a cheap mon spam them?
6. **Priority moves** (Ice Shard, Aqua Jet, Mach Punch, Bullet Punch, Shadow Sneak, Quick Attack, Extreme Speed, Vacuum Wave): the pilot is priority-aware when in danger.
7. **High-crit moves**, **multi-hit moves** (check the hit-count distribution), **drain** (sustain over long fights), **damaging moves with stat raises** (Ancient Power, Silver Wind, Metal Claw, Charge Beam): do the boosts stack and persist? **Flinch** with faster mons (Air Slash, Iron Head, Rock Slide, Bite). **Paralysis chance** to slow Cynthia's Garchomp.
8. **Pilot trap moves:** low-accuracy, high-power moves (Blizzard, Focus Blast, Thunder, Stone Edge, Hydro Pump) where the expected-damage scoring picks them but they lose games. Also low-PP moves in long games.
9. **Cynthia switch-AI weaknesses:** can our lead/order force her into switch loops (free damage on her switch-ins), or bait her closer logic? Can a team make her `danger_threshold` logic misfire?
10. **Replacement logic:** after a faint, our pilot picks the bench member with the best type matchup. Design the bench so that pick is always right (clear answers per threat).
11. **Engine bugs:** anything asymmetric between sides, wrong immunities, status or stage edge cases, turn-order or speed-tie handling, Struggle, PP accounting. Document anything that favors us with a reproducible seed.
12. **Turns:** the tie-break is fewer turns in won battles (older rulebook). Prefer faster wins when the win rate is tied.

## 7. Sub-agent plan (swarm)

| Agent | Starts | Inputs | Output |
|---|---|---|---|
| A. Speed & parity | Phase 1 | vendor/sim | `fastsim/`, `tools/eval.py`, `reports/parity.md` (must be 100%) |
| B. Exploit auditor | now | vendor/sim | `reports/exploits.md` with a seed-reproducible experiment for each finding |
| C. Pruning & matchups | now (Python), re-run on fastsim | data CSVs, pool | `data/candidates.json`, `data/matchups_1v1.parquet` |
| D. Opponent pool | now | variants, data | `pool/*.json`, `reports/pool.md` |
| E. Search orchestrator | after A + C + D | everything | `checkpoints/`, `reports/search_*.md`, top-20 list |
| F. Independent verifier | Phase 4 | top teams only | `reports/FINAL.md`, `submission/team.json` |

- Each agent gets **this whole file** plus its own row. Each must update `STATE.md` and push checkpoints.
- Agents that run experiments in parallel use **separate output files** (`results/<agent>_<run>.jsonl`) to avoid git conflicts. Pull and rebase before pushing.
- The orchestrator reviews each report before moving to the next phase. Claims need numbers, seeds and CIs.

## 8. Compute plan

- **Here / local (4 cores):** development, parity tests, small experiments.
- **Kaggle CPU sessions (4 vCPU each, 12 h):** the bulk of the battles. Run several notebooks or kernels in parallel, each on its own seed and team shard, and push results to GitHub. Check Kaggle's current concurrent-session limit before relying on it.
- **Colab:** spare CPU capacity only.
- Throughput target after Phase 1: report battles/hour/core and size the search to fit (roughly: total battles ≈ teams × average rung battles).

## 9. GPU policy (ask the user first, every time)

- **Do not use GPU for battle simulation.** It is not worth it for this engine (see Section 4).
- **The only justified GPU use:** training a large set-based surrogate (DeepSets or Set Transformer) if LightGBM's held-out error is clearly worse **and** we have more than about 50k evaluated teams. Even then, first show the user the LightGBM vs neural validation numbers and the expected GPU-hours. Otherwise, a CPU is fine.
- When proposing GPU use, say: what job, why a CPU can't do it, estimated hours, and expected gain.

## 10. Rules of conduct

- Never modify `vendor/sim`. The final number must come from the original simulator.
- No claim without a number: win rate, CI, N, seed range.
- Keep everything CLI-only; no web UI.
- Credit external code and ideas in `reports/` (VGC-Bench, Reis et al. 2023, the Hearthstone DSA-ME paper arXiv:2112.03534, Hyperband/successive halving, irace, pyribs, LightGBM, OR-Tools).
- If something here is wrong when checked against the code, trust the code. Note the correction in `STATE.md` and carry on.
