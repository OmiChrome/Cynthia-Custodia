![header](../../assets/docs/SESSION5.png)

# Session 5: generalization check (unseen opponents)

**Verdict: e96a49 stays final.** The adoption rule was fixed in advance: highest G among teams with L ≥ 95.5, adopted only if G beats e96a49 by ≥ 1 pp with z ≥ 3. The best challenger gained +0.76 pp (z +10.4): real, but under the 1 pp bar. No vendor/sim verification and no v1.1 release were needed.

## Fresh pool
- 100 Cynthia teams from `tools/pool_fresh.py` (generator seed 40,000,000), none of them a T1/T2/T3 team: `pool/fresh/`.
- Archetypes, 20 each: offense, bulky, speed, mono-type, balanced.
- Cost: 90 teams at 34–60 points, 10 uncapped (legendaries allowed).
- Moves: auto-built from the supported Gen 4 learnsets (best STAB per type, then coverage).
- AI parameters: each one drawn uniformly between the min and max found across all 8 variant files; style drawn from the 7 styles seen there.
- Evaluation: 31 teams (top 30 S2–S4 finalists by search L, plus e96a49 and the no-Slaking team) × 100 opponents × 1,000 battles = 3.1M battles on GitHub Actions, fastsim (bit-exact), CRN seeds 40,000,000–40,000,999.

## Results (G = mean win rate over the 100 fresh opponents; worst25 = mean over the hardest 25)
| team | L (search) | G | worst25 | ΔG vs e96a49 (paired, pp) | z |
|---|---|---|---|---|---|
| `0c794f` | 96.43 | 73.04 | 22.43 | +0.76 | +10.4 |
| `d29d11` | 96.14 | 72.91 | 21.31 | +0.63 | +10.4 |
| `9b3c6f` | 96.33 | 72.90 | 22.05 | +0.61 | +8.8 |
| `a9fcf4` | 96.16 | 72.71 | 21.25 | +0.42 | +6.2 |
| `eb3af5` | 96.28 | 72.52 | 21.46 | +0.23 | +3.0 |
| `a9587b` | 96.17 | 72.52 | 21.46 | +0.23 | +3.0 |
| `e96a49` (e96a49) | 96.38 | 72.29 | 18.99 | +0.00 | +0.0 |
| `85b340` (no_slaking) | (holdout 88.27) | 66.22 | 16.68 | -6.07 | -38.5 |

- All 30 finalists have L ≥ 95.5 (search), so G alone decides. The spread is tiny (72.3–73.0) because the finalists are near-variants of one design.
- **e96a49 by fresh archetype:**

| archetype | teams | win % |
|---|---|---|
| balanced | 18 | 87.4 |
| balanced (uncapped) | 2 | 42.4 |
| bulky | 18 | 75.2 |
| bulky (uncapped) | 2 | 13.1 |
| mono | 18 | 88.0 |
| mono (uncapped) | 2 | 80.5 |
| offense | 18 | 62.1 |
| offense (uncapped) | 2 | 99.6 |
| speed | 18 | 61.5 |
| speed (uncapped) | 2 | 11.7 |

- Weak spots: fast offense (speed 61.5%, offense 62.1%) and uncapped bulky/speed teams with legendaries (11–13%). Our design is tuned to Cynthia's bulky-balanced core, not to hyper-offense.
- Files: `checkpoints/S5_G/results.json` (per opponent), `tools/s5_generalization.py`.
