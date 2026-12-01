# Job specs for the Actions shard runner

A job spec is a JSON file committed to the branch you dispatch. `.github/workflows/shard.yml` runs it as up to
20 parallel shards; each shard runs a contiguous slice of the seeds for every team and every variant (common
random numbers), uploads one artifact, and `tools/shard_collect.py` merges the artifacts into the results store.

## Format

```json
{
  "name": "smoke",
  "engine": "fast",
  "teams_file": "submission/team.json",
  "variants": ["public", "public_lead:gastrodon"],
  "seed_start": 30000000,
  "n": 400,
  "shards": 4
}
```

| key | type | meaning |
|---|---|---|
| `name` | str, `[A-Za-z0-9][A-Za-z0-9_.-]{0,79}` | run name. Battles are stored under run `name`; names starting `official_` count as the official class, all others as search. |
| `engine` | `"fast"` or `"vendor"` | `fast` = fastsim (bit-exact with the original, see fastsim/README.md); `vendor` = the ORIGINAL `vendor/sim` (use for holdout checks). |
| `teams` **or** `teams_file` | list / repo path | Inline: a list of teams, each a list of 6 `{species, moves}` (4 moves each), slot 0 = lead. `teams_file` may hold one team (`{"pokemon": [...]}` or a bare list of mons) or a list of teams. Teams are canonicalised and hashed with `tools/common.team_hash` (order-sensitive). |
| `variants` | list of labels | Any label `tools/variants_ext.run_any` accepts: the official names (`public`, `aggressive`, `patient`, `offensive`, `defensive`, `speed`, `status`, `policy`), `public_lead:<mon>` (Cynthia's forced lead; mon in spiritomb, roserade, gastrodon, lucario, milotic, garchomp), or `file:<repo path to a config json>`. |
| `seed_start`, `n` | int | seeds `seed_start .. seed_start+n-1` are used for every (team, variant). |
| `shards` | int, 1..20 | number of parallel shards (at most `n`). Dispatch input `shards` overrides it. |

Validation is strict (`tools/shard_run.py plan`): a spec outside `jobs/` or with a bad label, team or shard count is
refused before any shard starts.

## Sharding

Shard `i` of `K` runs seeds `[seed_start + n*i//K, seed_start + n*(i+1)//K)`. The union over shards is exactly the
seed range, with no overlap (tests/test_shards.py). Within a shard, rows are ordered seed-major, then team, then
variant, so reruns are deterministic.

## Rows and metadata (`shard-<i>` artifact)

- `rows.jsonl.gz`: one JSON object per battle:
  `{"team_hash", "variant", "seed", "win" (0/1), "turns", "end_reason", "engine", "run"}`.
  `variant` is the stored label (`file:<stem>` for configs).
- `meta.json`: `name, shard, of, battles, engine, nproc, workers, seconds, python, runner, host, spec, seed_start, n,
  seed_lo, seed_hi, variants, teams, team_hashes, run_id, ts`. `nproc` is the core count the shard saw; `workers` is the
  process count it used (= nproc).

Each shard first runs a 20-battle parity smoke (fastsim vs vendor/sim, full debug log) and fails fast on any mismatch.

## Dispatch, collect, check

```bash
# dispatch (the spec must already be committed on the ref; the GitHub REST API takes a JSON body)
gh api -X POST repos/OmiChrome/Cynthia-Custodia/actions/workflows/shard.yml/dispatches --input - <<< \
  '{"ref": "claude/lucid-pascal-1zhtkj", "inputs": {"spec": "jobs/smoke.json"}}'

# collect the newest successful run with that spec name (or --run-id <id>; add --dry-run to verify only)
python3 tools/shard_collect.py --latest smoke

# local check with the same engine path (no Actions): 4 shards, all cores
for i in 0 1 2 3; do python3 tools/shard_run.py run --spec jobs/smoke.json --shard $i --of 4 --out shard_out/smoke-$i; done

# minutes for the record
python3 tools/actions_minutes.py total
```

`shard_collect.py` refuses a run unless all shards are present and consistent, every row matches its shard's meta,
the (team, variant, seed) keys are unique, and the coverage equals the spec at the run's commit. It ingests each run
once (`checkpoints/actions/ingested.json`), counts the new battles as simcount kind `actions`, and logs the run's
Actions minutes (`checkpoints/actions/minutes.jsonl`).

## Files in this directory

- `smoke.json`: the Phase 4 end-to-end proof (submission/team.json, public and public_lead:gastrodon, 400 seeds from 30,000,000, 4 shards).
- `example_inline.json`: template with inline teams (MEOMEOW, two variants, 50 seeds, 2 shards).
- `example_vendor_holdout.json`: holdout check on the ORIGINAL engine (`engine: vendor`), 40 seeds from 10,000,000.
