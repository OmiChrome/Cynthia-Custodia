<div align="center">

# 🌸 Cynthia Custodia

### We took a 69% team to **96.5%** against Cynthia. Here's how.

![win rate](https://img.shields.io/badge/win%20rate-96.5%25-D9607F?style=for-the-badge)
![battles](https://img.shields.io/badge/battles%20simulated-102.7M-4E3A5C?style=for-the-badge)
![holdout](https://img.shields.io/badge/holdout-verified%20✓-EBCB82?style=for-the-badge&labelColor=231A1F)

</div>

---

## 🃏 The team

> Slot 1 leads. **Move order matters**: the AI picks the first move when two moves tie.

| | Pokémon | Cost | Moves (in order) | Role |
|:-:|---|:-:|---|---|
| <img src="assets/sprites/slaking.png" width="64"> | **Slaking** | 13 | Ice Punch · Earthquake · Fire Punch · Strength | The tank. Leads, takes the first hits, and never loafs (no abilities in this engine). |
| <img src="assets/sprites/marill.png" width="64"> | **Marill** | 2 | Double-Edge · Surf · Ice Beam · Aqua Jet | Cheap finisher with priority (Aqua Jet) and Ice coverage. |
| <img src="assets/sprites/garchomp.png" width="64"> | **Garchomp** | 11 | Surf · Earthquake · Dragon Claw · Fire Blast | Main sweeper; answers her Garchomp and Lucario. |
| <img src="assets/sprites/delibird.png" width="64"> | **Delibird** | 4 | Ice Shard · Water Pulse · Brick Break · Seed Bomb | Ice Shard (a priority move) snipes her weakened Garchomp. |
| <img src="assets/sprites/gliscor.png" width="64"> | **Gliscor** | 9 | Earthquake · Fire Fang · Ice Fang · Guillotine | Second wall; immune to Electric, hits Ground and Ice. |
| <img src="assets/sprites/azurill.png" width="64"> | **Azurill** | 1 | Body Slam · Headbutt · Surf · Blizzard | 1-point cleaner; Blizzard finishes off Dragons late. |

**Total cost: 40 / 40.** Copy-paste [`submission/team.json`](submission/team.json):

```json
{"pokemon": [
  {"species": "slaking",  "moves": ["ice-punch", "earthquake", "fire-punch", "strength"]},
  {"species": "marill",   "moves": ["double-edge", "surf", "ice-beam", "aqua-jet"]},
  {"species": "garchomp", "moves": ["surf", "earthquake", "dragon-claw", "fire-blast"]},
  {"species": "delibird", "moves": ["ice-shard", "water-pulse", "brick-break", "seed-bomb"]},
  {"species": "gliscor",  "moves": ["earthquake", "fire-fang", "ice-fang", "guillotine"]},
  {"species": "azurill",  "moves": ["body-slam", "headbutt", "surf", "blizzard"]}
]}
```

## 🏆 The score

<img src="assets/score.gif" alt="Win rate per Cynthia variant: ours vs MEOMEOW, DataSage and the starter example" width="100%">

| Cynthia variant | **Ours** | MEOMEOW | DataSage | Starter example |
|---|:-:|:-:|:-:|:-:|
| public | **89.9%** | 34% | 52% | 3% |
| aggressive | **99.98%** | 100% | 69% | 0% |
| patient | **99.7%** | 76% | 73% | 0% |
| **official score (mean)** | **96.5%** | 70% | 64% | 1% |

Ours: 50,000 battles per variant on fresh seeds (20,000,000+), original simulator, ±0.09 pp. Others: 300 battles per variant.

## 📈 The glow-up

<img src="assets/glowup.gif" alt="Best win rate vs battles simulated, with the breaking points" width="100%">

**69 → 90.6** Slaking + an optimizer-built core · **→ 92.6** racing · **→ 95.1** surrogate-guided search · **→ 96.5** cheap fillers that finish her off.

```mermaid
flowchart LR
  A[1v1 tables] --> B[CP-SAT warm start] --> C[MAP-Elites + racing] --> D[LightGBM surrogate] --> E[filler race] --> F[holdout check]
```

## 💔 Where we still lose

<img src="assets/where_we_lose.png" alt="Public win rate by Cynthia's lead, and the luck vs skill split of our losses" width="100%">

- When Cynthia leads with **Garchomp** (83.9%), her Roserade cleans up our Water fillers late; that is the last real hole.
- Our last search tried 4,779 filler fixes: Togepi + Budew lift the Garchomp lead to 93.6%, but they lose about 5 pp on three other leads. The hole moves; it doesn't close.
- **63% of our public losses are crits and misses.** Without them we would hit about **98.7%**.

## 💡 Top 5 findings

- 🦥 **Slaking has no Truant here.** 670 base stats for 13 points, and it attacks every turn; removing any of our 3 big Pokémon costs 25–42 pp.
- 🧊 **Move order is part of the team.** The AI can't see HP, and ties go to the first move; Fire Punch first instead of Ice Punch first = **−28.5 pp** public.
- 🍼 **1–4 point babies decide the public fight.** Aqua Jet, Ice Shard and Blizzard finish her weakened Garchomp: **+4.6 pp** public.
- 🎯 **Scout leads backfire.** Leading with a cheap sacrifice loses 23–42 pp; Slaking must lead and soak the first hits.
- 🪤 **The "98%" claims online used the wrong Cynthia.** Passing a custom policy swaps public Cynthia for a Giratina team; the real official score is the 3-variant mean.

## 🔢 By the numbers

<!-- COUNTER -->
| 🧮 battles simulated | **102,719,177** |
|---|---|
| ☁️ on GitHub Actions | 82,026,578 (80%) |
| ⏱️ Actions minutes | 5,672 over 53 workflow runs (1,097 runner jobs, 4 vCPU each) |
| 🆕 unseen opponents (100 fresh teams) | 72.3% win (worst quarter of opponents: 19.0%) |
| 🔒 final check | 50,000 battles per official variant on fresh seeds, original simulator |
<!-- /COUNTER -->

## ▶️ How to run

```bash
pip install -r requirements-ci.txt
```

```bash
python tools/eval.py --team submission/team.json --variants public,aggressive,patient --n 1000 --engine vendor
```

```bash
python tools/make_charts.py
```

## 📖 Words we use

| Term | Meaning |
|---|---|
| **public / aggressive / patient** | The 3 Cynthia variants the organizers score. Public is her real team; the other two are hidden teams. |
| **L** | The official score: average win rate over public, aggressive and patient. |
| **R** | Our robustness score: 60% L + 25% T2 + 15% T3 core. It checks the team also beats Cynthias it was not tuned for. |
| **G** | Generalization: average win rate against 100 brand-new Cynthia teams that were never used in the search. |
| **T2 / T3** | Extra test opponents: T2 = the organizers' other known variants (incl. a Giratina team); T3 = 27 made-up Cynthias. |
| **pp** | Percentage points: 85% → 90% is +5 pp. |
| **lead / forced lead** | The first Pokémon sent out. A forced lead fixes which of her 6 Pokémon she opens with, so we can score each matchup. |
| **pillar / filler** | Pillars: the 3 expensive Pokémon (Slaking, Garchomp, Gliscor). Fillers: the cheap 1–4 point ones. |
| **priority move** | A move that always goes first (Aqua Jet, Ice Shard). |
| **crit / miss** | A critical hit (double damage) or a move missing; both are random luck. |
| **holdout** | Fresh random seeds never used during the search, so the final score can't be overfitted. |
| **seed / CRN** | A seed fixes all the randomness of one battle. Common random numbers (CRN) means every team plays the same seeds, so comparisons are fair. |
| **paired comparison, z** | Compare two teams battle-by-battle on the same seeds; z ≥ 3 means the gain is almost surely real. |
| **racing** | Give every team a few battles, keep the best third, give them more battles, and repeat. |
| **surrogate (LightGBM)** | A fast ML model that predicts a team's win rate, so only promising teams get simulated. |
| **CP-SAT / MAP-Elites** | CP-SAT: an optimizer that built the first strong team from 1v1 results. MAP-Elites: a search that keeps many different team styles alive. |
| **fastsim** | Our faster, bit-exact copy of the organizers' simulator (verified on 84,500 battles, 0 mismatches). |
| **Actions shard** | One of up to 20 parallel GitHub Actions machines running battles for free. |

## 🙏 Credits

- Simulator, data and sprites: the **Cynthia's Gauntlet** organizers (`vendor/sim`, unchanged).
- Ideas: successive halving / Hyperband, irace, MAP-Elites (pyribs, DSA-ME arXiv:2112.03534), VGC-Bench, Reis et al. 2023.
- Libraries: OR-Tools (CP-SAT), LightGBM, NumPy, pandas, matplotlib. Compute: GitHub Actions.

📚 Everything in detail (plans, reports, verification, technical notes): **[docs/](docs/README.md)**
