![header](../../assets/docs/SESSION4.png)

# Session 4 report: last targeted search, final ship

**Verdict: no team beat `e96a49`, so it stays final** (adoption rule fixed in advance: paired public ≥ +0.3 pp with z ≥ 3 and higher L).
Step 2 (a new holdout check) was skipped because there was no new team. The final numbers stay those in [FINAL_v2.md](FINAL_v2.md): L 96.51, public 89.86, aggressive 99.98, patient 99.67 (holdout seeds 20M+, 50,000 per variant, original vendor/sim).

## 1a. Roserade-answer filler race (Actions, search block 90 = seeds 9,000,000+)
- 4,779 candidates: pillars and move orders fixed. 1–2 fillers swapped for cheap (1–4 point) Fire, Poison, Steel, Psychic or Flying mons, keeping at least one current Ice/priority filler. Budget exactly 40.
- Rungs 60 → 240 → 1,000 → 4,000 → 10,000 per label (6 forced public leads + aggressive + patient), CRN seeds.
- After each rung: 4,779 → 1,875 → 360 → 106 → 38 → 10 finalists.

| team (rung 5, 10,000 per lead) | L | public | Spiritomb | Roserade | Gastrodon | Lucario | Milotic | Garchomp |
|---|---|---|---|---|---|---|---|---|
| **e96a49 (current)** | **96.51** | **89.86** | 90.5 | 97.5 | 90.6 | 86.4 | 90.6 | 83.5 |
| 86903e (Togepi + Budew for Delibird + Azurill) | 96.46 | 89.84 | 85.6 | 97.0 | 86.3 | 90.2 | 86.3 | **93.6** |
| 8083bf (Ralts for Azurill) | 96.32 | 89.60 | 90.5 | 97.5 | 90.5 | 86.4 | 90.5 | 82.2 |

- **Finding:** Togepi + Budew close the Garchomp-lead hole (83.5 → 93.6) and also lift the Lucario lead (+3.8). But they lose about 5 pp each on the Spiritomb, Gastrodon and Milotic leads. Net public −0.02 pp. The hole just moves; it is not a free fix.

## 1b. Exhaustive filler move order (Actions, block 91 = seeds 9,100,000+)
- All 24³ = 13,824 move orders of the 3 fillers (Marill, Delibird, Azurill).
- Rung 1 (60 per label): 13,824 → 10,368.
- Rung 2 (240 per label, 19.9M battles): only **2 behaviour classes** (identical win/loss vectors on all 1,920 battles).
  - The current order is in the larger, better class (6,912 orders, public 90.00).
  - The other class (3,456 orders) is −0.19 pp (z −1.4).
- **Filler move order is solved; the current order is already optimal.** (`checkpoints/S4/moveorder_rung2.json`, `tools/s4_moveorder_rung2.py`)
- Ops note: collecting the 19.9M-row run got the collector OOM-killed, so `tools/shard_collect_lowmem.py` verifies and ingests one shard at a time.

## Compute
- Session 4: 7 Actions runs, 41.7M battles simulated on Actions (33.1M new rows; the rest were re-runs of cached seeds), 1,617 runner-minutes.
- **Project grand total: 98,754,175 battles** (S1 4,335,980 + S2/S3 local 16,356,615 + Actions 78,061,580); **5,246 Actions minutes** over 36 runs.
