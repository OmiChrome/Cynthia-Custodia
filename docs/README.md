![header](../assets/docs/README.png)

# 📚 Docs

Everything behind the [main README](../README.md). `reports/` at the repo root is a symlink to `docs/reports/`, so old paths still work.

## Results
- [FINAL_v2.md](reports/FINAL_v2.md): holdout verification (seeds 20M+) of the submitted team: scores, CIs, how it was picked.
- [FINAL.md](reports/FINAL.md): the earlier holdout verification (seeds 10M+).
- [SESSION3.md](reports/SESSION3.md): Phase 4, cracking public Cynthia with filler repurposing.
- [SESSION5.md](reports/SESSION5.md): generalization check on 100 fresh unseen opponents.
- [analysis.md](reports/analysis.md): first-pass per-lead and luck analysis.

## Plans
- [PHASE3_PLAN.md](reports/PHASE3_PLAN.md): Phase 3 (find the best team), as agreed.
- [PHASE4_PLAN.md](reports/PHASE4_PLAN.md): Phase 4 (crack public Cynthia), as agreed.

## Engine & audits
- [SESSION1.md](reports/SESSION1.md): Phases 0-2: fast simulator, parity, exploit audit, opponent pool.
- [parity.md](reports/parity.md): fastsim vs vendor/sim, bit-exact parity.
- [exploits.md](reports/exploits.md): engine and AI audit, with seed-reproducible experiments.
- [mechanics.md](reports/mechanics.md): pilot and Cynthia replicas, phantom-KO, move order, leads.
- [levers.md](reports/levers.md): Phase 4 lever tests.

## Search
- [SESSION2.md](reports/SESSION2.md): Phase 3 search: CP-SAT, racing, surrogate, MAP-Elites.
- [SESSION4.md](reports/SESSION4.md): last targeted search: Roserade-answer race and filler move-order sweep.
- [candidates.md](reports/candidates.md): species pruning and 1v1 matchup tables.
- [pool.md](reports/pool.md): opponent pool and the robust objective.
- [adversary.md](reports/adversary.md): adversarial Cynthias (one-sided double oracle vs our top 5).

## Ops
- [findings.json](reports/findings.json), [breakpoints.json](reports/breakpoints.json): machine-readable findings.
- [COMMITS.md](COMMITS.md): commit co-authorship rules.
- [jobs/README.md](../jobs/README.md): Actions shard jobs.
- [STATE.md](../STATE.md): project status and how to resume.
- Charts: `python tools/make_charts.py`. README counter: `python tools/readme_counter.py`.

**Policy (optional backup submission)**: [submission/policy.py](../submission/policy.py), built by `tools/build_policy.py`.
