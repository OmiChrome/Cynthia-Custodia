# 📚 Docs

Everything behind the [main README](../README.md). `reports/` at the repo root is a symlink to `docs/reports/`, so old paths still work.

## Start here
- [Final verification (holdout, original simulator)](reports/FINAL_v2.md): the submitted team's scores, CIs and how it was picked.
- [Session 3 / Phase 4 summary](reports/SESSION3.md) and the [last targeted search (Session 4)](reports/SESSION4.md).
- [STATE.md](../STATE.md): project status and how to resume.

## Reports
| File | What's inside |
|---|---|
| [SESSION1.md](reports/SESSION1.md) | Fast simulator, parity, exploit audit, opponent pool |
| [SESSION2.md](reports/SESSION2.md) | Phase 3 search: CP-SAT, racing, surrogate, MAP-Elites |
| [SESSION3.md](reports/SESSION3.md) | Phase 4: cracking public Cynthia (filler repurposing) |
| [SESSION4.md](reports/SESSION4.md) | Final Roserade-answer race and filler move-order sweep |
| [SESSION5.md](reports/SESSION5.md) | Generalization check on 100 fresh unseen opponents |
| [FINAL.md](reports/FINAL.md), [FINAL_v2.md](reports/FINAL_v2.md) | Holdout verifications (seeds 10M+ and 20M+) |
| [PHASE3_PLAN.md](reports/PHASE3_PLAN.md), [PHASE4_PLAN.md](reports/PHASE4_PLAN.md) | The plans as agreed |
| [parity.md](reports/parity.md) | fastsim vs vendor/sim: bit-exact parity |
| [exploits.md](reports/exploits.md), [mechanics.md](reports/mechanics.md) | Engine and AI audit, pilot decision rules |
| [levers.md](reports/levers.md), [analysis.md](reports/analysis.md) | Lever tests, per-lead and luck analysis |
| [candidates.md](reports/candidates.md), [pool.md](reports/pool.md), [adversary.md](reports/adversary.md) | Species pruning, opponent pool, adversarial Cynthias |
| [findings.json](reports/findings.json), [breakpoints.json](reports/breakpoints.json) | Machine-readable findings |

## Technical notes
- Commit co-authorship: [COMMITS.md](COMMITS.md).
- Project brief: [CLAUDE.md](../CLAUDE.md). Actions shard jobs: [jobs/README.md](../jobs/README.md).
- Charts: `python tools/make_charts.py` (data in `assets/final_scores.json`). README counter: `python tools/readme_counter.py`.
