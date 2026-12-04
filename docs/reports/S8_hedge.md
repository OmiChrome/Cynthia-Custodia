# S8 robustness hedge: decision **keep v2**

**Plausible mixes** (`tools/robust_mix.py`, `checkpoints/org/plausible_mixes.json`): every equal-weight mix of k opponents (k in 1–6, 8, 9; k divides 1,800) that predicts the 4 calibration board scores within 1 pp RMSE. Calibration rates come from bench1 + bench2 + holdout, 2,500 battles per cell. That gives **8,898 mixes**. Only 17 of them contain `patient`, but those set the worst case.

**Search** (`tools/hedge_pool.py`, `tools/hedge_race.py`): 305 entries around v2:
- 294 one-slot swaps (cost-neutral or cheaper, first known set);
- Sneasel and Ralts leads;
- 8 policy settings, GUARD {0.2, 0.3, 0.4} × PIVOT_PKO {0.45, 0.56, 0.7}.

Successive halving at 100 → 600 → 3,000 battles per variant, with the same seeds for every entry (CRN; seeds 15,000,000+, fastsim on Actions). Ranked by worst case, with fitted S kept within 0.2 pp of v2.

**Final rung (3,000 per variant):**

| entry | fitted S | worst-case mix | patient | gl_ros_sal | turns/win |
|---|:-:|:-:|:-:|:-:|:-:|
| v2 (kept) | 98.76 | 95.98 | 69.7 | 92.0 | 13.1 |
| Weavile → Heracross | 98.45 | 97.46 | 96.9 | 97.9 | 13.1 |
| Ralts → Pichu | 98.43 | 96.52 | 74.5 | 90.5 | 12.6 |
| GUARD 0.2, PIVOT_PKO 0.7 | 98.76 | 95.99 | 69.7 | 92.1 | 13.1 |
| Alakazam → Primeape | 98.97 | 95.82 | 68.9 | 91.8 | 13.1 |

**Decision rule:** adopt only if fitted S drops by ≤ 0.2 pp and the worst case improves by ≥ 1 pp.
- **Heracross** improves the worst case by +1.48 pp, but fitted S drops by **0.31 pp** (SE ≤ 0.15), which fails the first condition. It also misses the 98.6 floor.
- **Policy threshold changes** move nothing by more than 0.05 pp.
- **Keep v2.**

Heracross is the natural fallback if the board ever turns out to weight `patient`. Its gains: patient +27.2, gl_ros_sal +5.9. Its losses: glaceon −2.9, offensive −2.2.

## Follow-up: v2 vs Alakazam → Primeape on the fitted objective (adopted as v2.1)

**Setup:** paired holdout on the original sim, sandboxed, seeds 80,000,000+, the same seeds for both teams.
- 10,000 battles per variant in the fitted mix; 4,000 for the other 6 variants.
- `tools/paired_fit.py` → `checkpoints/org/paired_paired80.json`.

| | v2 | Primeape (v2.1) |
|---|:-:|:-:|
| fitted S | 98.68 | **99.02** |
| worst case (plausible mixes) | 95.72 | 95.81 |
| patient | 68.8 | 69.0 |
| aggressive | 97.3 | **49.1** |
| P(rank 1), bootstrap | 98.3% | 99.98% |

**Decision rule:** adopt if paired dS ≥ +0.15 pp with z ≥ 3, and the worst case falls by no more than 0.3 pp.
- Paired dS = **+0.34 pp, z 4.63** (10,000 paired seeds).
- Worst case moved +0.09 pp.
- **Adopted as v2.1:** `submission/team_v2_1.json` with the unchanged `submission/policy_v2.py`.

**Risk:** the private `aggressive` Cynthia drops from 97.3% to 49.1%. None of the 8,898 plausible board mixes uses `aggressive`, so the worst-case check cannot see it. If the board ever adds `aggressive`, v2 is the safer pick.
