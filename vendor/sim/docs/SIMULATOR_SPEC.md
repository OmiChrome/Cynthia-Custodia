# Cynthia's Gauntlet: Simulator Specification

Everything the builder needs. `Cynthias_Gauntlet_Rulebook.md` is the public rulebook. This file is the engineering context behind it.

## 1. Project summary
An online hackathon (24-27 Nov 2026, IIT Madras students only, teams of 1-4) where participants build a **team of 6 Pokémon** (and optionally a **battle policy**) to beat **Cynthia**, a scripted bot, in a **custom Python simulator**. Organizers (the Custodia devs) run every submission on **100 hidden seeds** across Cynthia's variants. **Score = win rate.** Simulator is published on the Custodia website before the event and **frozen** once it starts.

## 2. Decisions already made (do not change)
- Pure **headless engine**. No graphics or animations. Output is a result plus a text log.
- Python 3.10+, standard library plus numpy and pandas at most.
- **Gen 4 rules** for all Gen 1-4 Pokémon and moves. **6v6 singles, Level 50.**
- **No abilities, items, weather, doubles.** PP is tracked.
- **No EVs.** IV 31, EV 0, neutral nature.
- Team size 6, one policy per team, policy is optional (baseline policy used if missing).
- All randomness through **one seeded RNG**. Same seed + same inputs = same result on every machine.
- Cynthia has **2-3 variants**: one public (team visible), others hidden.
- Submissions are GitHub repos with `team.json`, optional `policy.py`, `README.md`.

## 3. Final decisions (set as constants in a config file, do not hardcode)
| Item | Final value |
|---|---|
| Budget cap | 40 points (organizers may tune before launch, so keep it configurable) |
| Moves per Pokémon | 4 |
| Duplicate species | not allowed |
| Alternate forms | not allowed (`is_default_form = 1` only) |
| Legendary/Mythical | banned (`is_legendary` or `is_mythical` = 1) |
| Turn limit | 200, reaching it = loss |
| Policy time limit | 1 second per turn |
| Crash/timeout/illegal action | baseline policy plays that turn, battle continues |
| Tie-break | lower average turns in won battles ranks higher |
| Final evaluation | 100 hidden seeds, split equally across the public variant and two hidden variants |
| Variants | `public`, `aggressive`, `patient` (hidden variants not published) |
| Submission | uploaded `team.json` (+ optional `policy.py`) plus a GitHub repo that must match, made public after submission |

## 4. Data files (`data/`)
Built from PokéAPI CSVs with Gen 4 values recovered from its "past" tables. Notices in `data/DATA_NOTES.md`.
- `pokemon.csv`: `pokemon_id, species_id, identifier, name, is_default_form, generation, type1, type2, hp, attack, defense, sp_atk, sp_def, speed, bst, is_legendary, is_mythical, is_baby, fully_evolved`. 505 rows. `type2` blank if single-typed. Use `identifier` in `team.json`.
- `moves.csv`: `move_id, identifier, name, introduced_gen, type, category, power, accuracy, pp, priority, target, effect_category, ailment, ailment_chance, flinch_chance, stat_changes, stat_chance, min_hits, max_hits, drain, healing, crit_rate, needs_special_handling, learnable_in_gen4`. 467 moves. `stat_changes` is like `attack:+2;defense:-1`. Blank power/accuracy means status or never-miss.
- `learnsets.csv`: `pokemon, move, methods, min_level`. Uses `identifier` values. Gen 4 learnsets combined across DP, Pt, HGSS.
- `type_chart.csv`: `attacking_type, defending_type, damage_factor` (0, 50, 100, 200). 17 types, no Fairy.
- `costs.csv`: `pokemon_id, identifier, name, bst, is_legendary, is_mythical, cost`. **Draft** formula `max(1, round((BST-150)/40))`.

`effect_category` counts among usable moves:
- `damage`: 187 moves
- `unique`: 67 moves
- `damage-ailment`: 56 moves
- `net-good-stats`: 42 moves
- `ailment`: 30 moves
- `damage-lower`: 27 moves
- `damage-raise`: 15 moves
- `heal`: 10 moves
- `field-effect`: 9 moves
- `whole-field-effect`: 9 moves
- `damage-heal`: 6 moves
- `ohko`: 4 moves
- `force-switch`: 2 moves
- `swagger`: 2 moves

**Recommended v1 supported set:** categories `damage`, `damage-ailment`, `ailment`, `net-good-stats`, `damage-lower`, `damage-raise`, `heal`, `damage-heal`, `ohko`. **Unsupported in v1:** `unique`, `field-effect`, `whole-field-effect`, `force-switch`, `swagger`, and every move with `needs_special_handling = 1` except those listed in section 6. Put the unsupported moves in `config/unsupported_moves.json`; the validator must reject teams that use them, and the final supported list gets published in the rulebook.

## 5. Core mechanics (Gen 4)
Implement these, put every constant in `config/mechanics.json`, and **verify damage numbers against a known Gen 4 damage calculator** with tests.

**Stats (Level 50, IV 31, EV 0, neutral nature):**
- HP = floor((2*B + 31) * 50 / 100) + 50 + 10
- Other stat = floor((2*B + 31) * 50 / 100) + 5

**Stat stages:** -6..+6. Attack/Defense/SpA/SpD/Speed multiplier = (2+s)/2 for s>=0, 2/(2-s) for s<0. Accuracy/evasion use 3-based stages: (3+s)/3 or 3/(3-s).

**Damage (Gen 4 order, floor at each step):**
1. base = floor(floor(floor(2*L/5 + 2) * Power * A / D) / 50)
2. apply burn (x0.5 if attacker burned and move physical)
3. base = base + 2
4. critical hit x2 (crit stages: 0 = 1/16, 1 = 1/8, 2 = 1/4, 3 = 1/3, 4+ = 1/2)
5. random factor: integer 85..100, divided by 100
6. STAB x1.5 (move type matches a Pokémon type)
7. type effectiveness: multiply both defender types, 0 means immune
Physical uses Attack/Defense, special uses Sp. Atk/Sp. Def, from the move's `category`. A critical hit ignores the attacker's negative Attack/SpA stages and the defender's positive Defense/SpD stages.

**Turn order:** switches first, then moves by priority bracket, then by effective Speed (paralysis x0.25). Speed ties broken by the seeded RNG.
**Accuracy:** hit if rand(1..100) <= accuracy * accuracy-stage / evasion-stage. Blank accuracy never misses.
**PP:** each move use costs 1 PP. With no PP on any move, the Pokémon uses Struggle (typeless, power 50, 1/4 of max HP recoil to user).
**Switching:** takes the turn, happens before moves. After a faint, the owner chooses the replacement before the next turn.

**Status (simplified Gen 4, constants in config):**
- Burn: 1/8 max HP per turn, halves physical damage. Poison: 1/8 max HP per turn. Toxic (badly poisoned): N/16 max HP, N increases each turn.
- Paralysis: Speed x0.25, 25% chance to be fully paralysed each turn.
- Sleep: random duration, cannot move. Freeze: 20% thaw chance each turn, fire moves thaw.
- Confusion: 2-5 turns, 50% chance to hit self with a 40-power typeless physical hit.
- Flinch: only if the target has not moved yet this turn.
- One major status at a time. Fire/Electric/Poison/Steel etc. immunities where the move data says so (document each).
- Stat changes, drain (`drain` percent of damage, negative = recoil), healing (`healing` percent of max HP), multi-hit (`min_hits`..`max_hits`), crit rate (`crit_rate` stage boost).
- Ailment moves: apply `ailment` with `ailment_chance` (0 on pure status moves with the ailment means 100%).

## 6. Moves needing special handling (v1 minimum)
- Fixed damage: Sonic Boom (20), Dragon Rage (40), Seismic Toss and Night Shade (damage = level = 50).
- OHKO moves (Guillotine, Horn Drill, Fissure, Sheer Cold): 30% accuracy at equal level, ignore stages.
- **Hidden Power** is already Dark, power 70 in the data.
- **Curse** is `???` type in Gen 4 and behaves differently for Ghost users: **unsupported in v1**.
- Everything else with `needs_special_handling = 1` (Counter, Mirror Coat, Bide, Flail, Reversal, Return, Frustration, Low Kick, Magnitude, Present, etc.): **unsupported in v1**, banned by the validator.
- **Struggle** is built into the engine, never on a team.

## 7. Team file format (`team.json`)
```json
{
  "team_name": "Example",
  "pokemon": [
    {"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "swords-dance"]}
  ]
}
```
`species` and `moves` use the `identifier` columns. Exactly 6 Pokémon.

## 8. Policy interface (`policy.py`)
```python
def choose_move(state: dict) -> dict:
    # return {"action": "move", "index": 0..3}  or  {"action": "switch", "index": 0..5}
```
`state` contains: own active Pokémon (species, types, stats, current HP, status, stat stages, moves with PP, accuracy, power, type, category), own bench (same detail), opponent active Pokémon (**public info only**: species, types, HP percent, status, stat stages, known moves used so far), turn number, and battle history. **It must never contain hidden seeds, Cynthia's unrevealed team, her variant name, or her internal state.** After a faint the policy is asked to choose a switch. Include `legal_actions` in the state so a policy cannot return an illegal action by accident.

**Baseline policy:** pick the legal move with the highest expected damage; switch only if forced.

## 9. Cynthia bot
- Fixed team of 6, level 50. Suggested template: Spiritomb, Roserade, Gastrodon, Lucario, Milotic, Garchomp (her Gen 4 team). Pick 4 moves each from legal learnsets using only the **v1 supported moves**. The organizer will adjust.
- **Behaviour:** choose the move with the highest expected damage (damage x accuracy x type factor). May switch when at a clear type disadvantage, subject to a cooldown.
- **Variants** are parameter files in `variants/*.json`, for example: `switch_threshold`, `switch_cooldown`, `status_priority`, `lead_order`, and optionally a different team. Ship `public.json` and two hidden variants, `aggressive` (never switches, favours big hits) and `patient` (switches readily, favours status). The hidden files are **not** committed to the public repo.
- Deterministic for a given seed.
- For variants with "shuffle_lead": true, Cynthia's team is re-ordered per seed using a deterministic permutation generated by random.Random(f"lead-{variant}-{seed}").

## 10. Commands to provide
```
python -m sim.validate team.json
python -m sim.run_battle --team team.json --policy policy.py --variant public --seed 7 --log
python -m sim.evaluate --team team.json --policy policy.py --variant public --seeds 0-99
```
`evaluate` prints win rate, average turns in won battles, and crashes/forfeits. The organizer-only runner takes `--hidden` with the hidden variants and seeds.

## 11. Security (organizers run participant code)
- Run each `policy.py` in a **subprocess** with a hard per-turn timeout and a total time cap.
- Organizers should run it inside a **container with no network, restricted filesystem, and memory/CPU limits**.
- Scan the policy for obvious forbidden imports (`socket`, `requests`, `subprocess`, `os.system`, file access), but do **not** rely on that alone.
- Exceptions, timeouts, or illegal actions follow the fallback rule in section 3.

## 12. Repository layout
```
sim/            engine.py, battle.py, damage.py, effects.py, state.py, validate.py, evaluate.py, cynthia.py, rng.py
config/         mechanics.json, unsupported_moves.json
variants/       public.json (hidden ones kept private)
data/           pokemon.csv, moves.csv, learnsets.csv, type_chart.csv, costs.csv, DATA_NOTES.md
policies/       baseline.py
examples/       team_example.json
tests/          test_stats.py, test_damage.py, test_turn_order.py, test_effects.py, test_determinism.py, test_validate.py
README.md       how to run, plus PokéAPI licence notice
```

## 13. Tests that must pass
- Stat formula matches hand calculations for several Pokémon.
- Damage matches a known Gen 4 calculator for at least 10 cases (STAB, resisted, super effective, crit, burn, immunity).
- Same seed gives identical battle logs across two runs and across processes.
- Validator rejects: duplicate species, over budget, move not in learnset, unsupported move, wrong team size.
- A deliberately crashing and a deliberately slow policy are handled by the fallback rule.
- The baseline team with the baseline policy **loses** to public Cynthia most of the time, and a hand-built strong team beats her most of the time (balance check; report win rates).

## 14. Build order (about six days of work)
1. Data loader, stat formula, damage formula, RNG, with tests.
2. Battle loop: turn order, accuracy, PP, switching, fainting, Struggle.
3. Effects (v1 set), then fixed-damage and OHKO moves.
4. Validator, `team.json` parsing, cost table.
5. Cynthia bot and variants, baseline policy, policy sandbox.
6. Evaluator, CLI, logs, README, balance testing, bug fixing.
**Freeze the simulator before 24 Nov.** After that, fixes are announced publicly with a version number.
