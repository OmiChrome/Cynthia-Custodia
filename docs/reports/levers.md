![header](../../assets/docs/levers.png)

# Phase 4 levers (Stage B)

Base team: `0dc6e7` (best L, submitted). All tests are paired on CRN seeds 8,100,000–8,109,999: 10,000 battles per forced lead (6 leads), plus aggressive and patient. Engine: fastsim (bit-exact with vendor/sim).
- Public is the uniform mean over the 6 forced leads.
- z is the paired z of the mean difference over the 60,000 (lead, seed) pairs.
- **Keep rule:** z ≥ 3 and both aggressive and patient ≥ 99%.

Base: public 85.36, aggressive 99.98, patient 99.77.

## Battery 1 (`checkpoints/S3_levers/battery1.json` → `.result.json`)

| lever | public | Δ pp (z) | aggressive | patient | Δ per lead (Spiritomb / Roserade / Gastrodon / Lucario / Milotic / Garchomp) | verdict |
|---|---|---|---|---|---|---|
| allrounder d92ee6 | 85.80 | +0.44 (+3.8) | 99.98 | 99.28 | -4.5 / +3.1 / -4.4 / +14.7 / -4.4 / -1.8 | **KEEP** |
| B3 marill-for-hoothoot | 85.80 | +0.44 (+3.8) | 99.98 | 99.37 | -4.5 / +3.1 / -4.4 / +14.7 / -4.4 / -1.8 | **KEEP** |
| B3 lucario-ans magby | 80.73 | -4.63 (-36.7) | 100.00 | 99.05 | -8.2 / -2.4 / -9.0 / -2.8 / -9.0 / +3.6 | reject |
| B3 gastrodon-ans bellsprout | 72.58 | -12.79 (-89.5) | 99.98 | 97.84 | -19.3 / -0.3 / -19.3 / -6.6 / -19.3 / -11.8 | reject |
| B3 spiritomb-ans magnemite | 83.90 | -1.47 (-18.0) | 99.97 | 99.47 | -0.8 / +1.1 / -0.9 / -1.4 / -0.9 / -5.9 | reject |
| B5 noglis sealeo+magnemite+bellsprout | 47.11 | -38.25 (-157.0) | 95.48 | 97.13 | -64.1 / +3.9 / -63.4 / +22.7 / -63.4 / -65.1 | reject |
| B5 noglis sealeo+rotom | 60.85 | -24.52 (-119.0) | 94.38 | 97.09 | -34.9 / -0.3 / -33.8 / -29.4 / -33.8 / -14.9 | reject |
| B5 noglis sneasel+magnemite+bellsprout | 47.15 | -38.21 (-163.1) | 96.59 | 86.72 | -67.6 / +2.3 / -67.7 / +15.0 / -67.7 / -43.7 | reject |
| B5 nochomp sealeo+grovyle+magnemite | 50.54 | -34.83 (-149.1) | 67.81 | 87.81 | -66.6 / +2.9 / -65.6 / +7.3 / -65.6 / -21.4 | reject |
| B5 nochomp sealeo+rotom | 60.78 | -24.58 (-109.0) | 59.98 | 49.00 | -44.5 / +2.5 / -43.2 / +2.9 / -43.2 / -22.1 | reject |
| B1 scout lead hoppip | 62.43 | -22.94 (-96.6) | 77.81 | 98.83 | -17.1 / -20.8 / +11.8 / -49.3 / -42.2 / -20.0 | reject |
| B1 scout lead togepi | 43.41 | -41.95 (-176.1) | 94.49 | 98.27 | -17.1 / -8.3 / -68.0 / -52.7 / -72.0 / -33.6 | reject |
| B1 scout lead hoothoot | 51.45 | -33.91 (-142.2) | 99.98 | 98.76 | -17.1 / -5.6 / -62.7 / -50.9 / -63.6 / -3.6 | reject |
| B6 slaking IP,FP,EQ,STR | 56.84 | -28.52 (-147.7) | 99.98 | 99.77 | +0.0 / -39.9 / +0.0 / -61.2 / +0.0 / -70.1 | reject |
| B6 slaking IP,EQ,STR,FP | 85.36 | +0.00 (+0.0) | 99.98 | 99.77 | +0.0 / +0.0 / +0.0 / +0.0 / +0.0 / +0.0 | reject |
| B6 garchomp EQ,DC,SURF,FB | 85.36 | +0.00 (+0.0) | 99.98 | 99.77 | +0.0 / +0.0 / +0.0 / +0.0 / +0.0 / +0.0 | reject |
| B6 garchomp DC,EQ,SURF,FB | 85.30 | -0.07 (-1.1) | 96.54 | 97.08 | +0.1 / +0.0 / -0.2 / -0.1 / -0.2 / -0.0 | reject |

**Reading:**
- **The three pillars are indispensable.** Every B5 re-split that drops Gliscor or Garchomp loses 25–38 pp on public; dropping Garchomp also breaks aggressive and patient.
- **Scout leads (B1) lose 23–42 pp.** Slaking has to take the first hit.
- **Earthquake in Slaking's slot 1 is essential** (Fire Punch there costs −28.5 pp). The other orderings tested are behaviourally identical (z = 0) or slightly worse.
- **Fillers matter far more than leave-one-out suggested.** Replacing Hoothoot and Togepi loses 1.5–12.8 pp.
- **The only kept lever is Marill for Hoothoot** (+0.44 pp, z = +3.8). It trades +14.7 pp against a Lucario lead for about −4.5 pp against Spiritomb, Gastrodon and Milotic leads. A trace (seed 8,100,010, Spiritomb lead) shows both versions play identically until our Garchomp falls; the filler that cleans up her weakened Garchomp then decides the game.
- **Next:** a combinatorial filler race (3,000 candidates, `search/race_pub.py`).

## Filler race (B3, combinatorial) and Stage C
- **Filler race:** pillars fixed (Slaking slot 0, Garchomp slot 2, Gliscor slot 4); filler slots 1/3/5 from all 170 species costing ≤ 5 (25,434 budget-feasible triples, 3,000 sampled incl. 48 controls); 5 rungs (60 → 10,000 per label) on GitHub Actions; seeds 8,200,000+.
  - **Winner: Marill / Delibird / Ralts.** Public **89.43** (+4.1 pp), aggressive 99.95, patient 99.45.
  - Runner-up family (Hoothoot / Togepi / Marill): 88.78, strong against a Garchomp lead (91.7).
  - **KEPT.** A paired z is not computed on the same block (different seeds), but the gap is about 10 SE.
- **Stage C gen1** (3,000 neighbours of the top 10, block 83): best **Marill / Delibird / Azurill**, public 89.90, L 96.51 (parent re-measured: 89.66, so +0.24 pp).
- **Stage C gen2** (block 85): best 89.48 vs parent 89.44 (+0.04 pp). **Stop rule met:** gains of < 0.5 pp over 2 generations.
- **Behavioural duplicates dominate neighbourhood mutations:** 1,061 of 1,248 (gen1) and 1,253 of 1,408 (gen2) at rung 2. Most move swaps on rarely used moves change no battle.

## Stage D
- **D1, best team without Slaking:** Alakazam / Garchomp / Starmie / Gliscor / Marill / Feebas family, **L 88.06** (public 70.4, aggressive 99.0, patient 94.7; 10,000 per label, block 86). A Garchomp lead is fatal (11.4%). Two generations; gen1 +0.2 pp over gen0.
- **D2, Pareto / Giratina** (T2, T3core, stretch, adv at 1,000 per config, block 87; L from the race records):
  - The best-L team is also the best-R team, so the front is a single point: `521380` L 96.51, R 85.85 (T2 78.7, Giratina 35.2, T3core 55.1).
  - Best Giratina within 0.5 pp of the best L: 36.5% (a Cleffa variant, L 96.12). Best Giratina overall among the top 20: 37.0% (L 95.83).
  - Giratina stays at 33–37% for every team that keeps the pillars.
- **D3, turns:** among teams within 0.3 pp of the best L, average turns in wins on public are 12.28–12.29. Turn count does not separate them.
