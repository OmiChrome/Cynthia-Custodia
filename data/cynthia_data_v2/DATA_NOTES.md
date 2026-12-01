# Cynthia's Gauntlet: Data Package

Built from PokeAPI CSV data (`data/v2/csv`, https://github.com/PokeAPI/pokeapi), using **Generation 4 rules and values** for all Gen 1–4 Pokémon and moves.

## Files
| File | Contents |
|---|---|
| `pokemon.csv` | 505 rows: 493 base species + 12 Gen 4 alternate forms (Deoxys x3, Wormadam x2, Shaymin Sky, Giratina Origin, Rotom x5). Gen 4 base stats, types, BST, legendary/mythical flags, baby flags, `fully_evolved`, and `is_default_form`. |
| `moves.csv` | 467 moves with Gen 4 type, category (`physical`, `special`, `status`), base power, accuracy, PP, priority, plus structured effects (ailments, flinch chance, stat changes, multi-hits, drain, healing, crit rate). |
| `learnsets.csv` | Which Pokémon can learn which move in Gen 4 (Diamond/Pearl, Platinum, HeartGold/SoulSilver combined), pre-filtered to the 201 simulator-supported moves, including method (level-up, TM/HM, tutor, egg). |
| `type_chart.csv` | Gen 4 type effectiveness matrix across 17 types (no Fairy type; Steel resists Ghost and Dark). |
| `costs.csv` | Official team builder point costs (1 to 14 points per Pokémon). Total team budget cap is strictly **40 points**. |

## Tournament Legality Rules
1. **6 Unique Pokémon:** Teams must contain exactly 6 Pokémon. No duplicate species.
2. **4 Supported Moves Each:** Every Pokémon must carry exactly 4 legal Gen 4 moves supported by the simulator engine.
3. **40-Point Budget Cap:** Sum of costs of all 6 Pokémon from `costs.csv` must be $\le 40$.
4. **Base Forms Only:** Must have `is_default_form == 1` in `pokemon.csv`. Alternate forms are prohibited.
5. **No Legendaries or Mythicals:** Pokémon with `is_legendary == 1` or `is_mythical == 1` are banned.
6. **Standard Battle Conditions:** All Pokémon are normalized to Level 50, Hardy nature (neutral), 31 IVs across all stats, and 0 EVs. Held items, abilities, and weather effects are unmodelled.

## How Gen 4 values were recovered
PokeAPI stores current values plus "past" tables. For each Pokémon/move, values from after Gen 4 were reverted using `pokemon_stats_past`, `pokemon_types_past`, `move_changelog` and `type_efficacy_past`.
Spot checks: Pikachu BST 300, Clefairy Normal, Gardevoir Psychic, Thunderbolt power 95, Air Slash PP 20, Charm/Sweet Kiss/Moonlight Normal.

## Engine & Simulator Notes
- **Hidden Power** is set to Dark type, base power 70 (all IVs are 31 in Gen 4).
- **Struggle** is in `moves.csv` (typeless, base power 50, 25% max HP recoil) and triggers automatically when all moves are out of PP.
- **Physical/Special split**: Gen 4 category per move (`physical`, `special`, `status`).
- Unsupported moves (unmodelled complex effects like Protect, Substitute, Baton Pass) are defined in `config/unsupported_moves.json`.

## Licence
PokeAPI is under the BSD-3-Clause licence: Copyright (c) 2013-2023 Paul Hallett and PokéAPI contributors. Keep this notice when redistributing. Pokémon and Pokémon character names are trademarks of Nintendo.
