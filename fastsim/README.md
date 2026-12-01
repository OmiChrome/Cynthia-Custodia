# fastsim — behavior-identical fast copy of `vendor/sim/engine`

`fastsim` is a copy of the organizers' engine with only behavior-preserving optimizations.
It reads all game data (CSVs, `config/*.json`, `variants*/`) from `vendor/sim/` (absolute paths,
any working directory). Parity with the vendor engine is checked bit-for-bit by
`tools/parity.py` (winner, turns, end_reason, survivors_hp, first faints, fallbacks and the
full `debug=True` log); see `reports/parity.md` for the current status and speedups.
**The final score must still come from `vendor/sim`.**

## API

```python
import sys; sys.path.insert(0, "<repo root>")
from fastsim.runner import run_battle, run_battle_teams, make_cynthia

# 1. Drop-in for engine.runner.run_battle (same signature, same return dict). NEVER pass policy=.
r = run_battle(team, seed=s, variant="public")          # team: path | {"pokemon": [...]} | [...]
win = r["winner"] == "a"; turns = r["turns"]

# 2. Custom / synthetic Cynthia: variant may be a JSON path or a config dict (same schema as
#    vendor/sim/variants/*.json). Nothing is written to disk for a dict.
r = run_battle(team, seed=s, variant="pool/tier3/t3_dragons.json")
r = run_battle(team, seed=s, variant={"variant": "my-synth", "team": [...], "style": "defensive", ...})
#    Battle(variant=...) / the lead-shuffle string use the config's own "variant" field
#    (fallback: file stem; for a dict: sha1 of json.dumps(cfg, sort_keys=True)) -- the same
#    convention as tools/custom_variant.py on the vendor engine. Do not name a synthetic config
#    "public" or "policy" ("policy" turns on boss mode; "public" changes the debug log).

# 3. Low-level, NO validation (1v1 / 2v2 tables, partial teams, banned mons...):
r = run_battle_teams(team_a=[{"species": "slaking", "moves": [...]}],
                     team_b=[{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"]}],
                     seed=s, variant_cfg="public")      # AI params from a variant (name | path | dict)
#    team_b=None -> the variant's own team, ordered by team_for_seed(seed) (lead shuffle).
#    team_b is used in the given order (no shuffle). validate=True re-enables the validator.
```

String variants: a string ending in `.json` or containing `/` is treated as a path (relative
paths are tried against the CWD, then the repo root); anything else is an official variant
name looked up in `vendor/sim/variants{,_private}/` exactly as the vendor does.

## What was changed (all behavior-preserving)

| Where | Change |
|---|---|
| `damage.calculate_damage` | Steps 1–4 (everything before the damage roll) memoized on a key holding every input they read: attacker/defender (identifier, types, 6 base stats), move (identifier, type, category, power, accuracy, crit_rate, min/max hits), the stat stages actually read, burn, crit, level, config and type chart. Steps 5–7 (roll, STAB, effectiveness) are applied per call with the original arithmetic and order. |
| `ai_core.expected_damage` | Whole result memoized on the same kind of key (plus the accuracy/evasion stages it reads and crit stage); the cold path is the original code. |
| `ai_core.resolve_move` / `get_effective_speed` / `can_ko` | Cache raw identifier -> data `Move`; skip building stats dicts that are discarded; species-unknown inputs fall back to the original code path (same exceptions). |
| `stats.calc_stats`, `stage_multiplier`, `TypeChart.type_effectiveness` | Memoized (calc_stats still returns a fresh dict each call). |
| `ai_search.simulate_turn_outcome` | `copy.deepcopy` of the three state parts replaced by copy-on-write: only the containers the function mutates are copied (mon dicts, their `moves` list and move dicts, the bench list, the switched-in mon). |
| data / variants | One shared `GameData` per process (vendor loads 4 identical copies); variant JSON text cached (keyed by path + mtime) and re-parsed per bot; team validation memoized per team. |

Not changed: RNG calls and their order, every arithmetic expression, `round`/`int`/`floor`,
tie-breaks, the battle log, the `policy` variant's boss mode (still reads `GAUNTLET_BOSS_*`).
Caches are process-local and bounded (cleared when large); they never hold mutable battle state.
The memo keys assume the shared `GameData` objects are never mutated (they are frozen dataclasses).

## Checking

```bash
python tools/parity.py run --seeds 0:200 --workers 2        # 5 teams x 8 variants
python tools/parity.py run --seeds 0:300 --custom           # synthetic dict/path configs
python tools/parity.py summary
python -m pytest -q tests/test_fastsim.py
```
