<img src="assets/hero.svg" width="100%">

<p align="center">🎮 <b>Official simulator:</b> <a href="https://cynthias-gauntlet.onrender.com/">cynthias-gauntlet.onrender.com</a> (by the organizers, Custodia x WiTS)</p>

<p align="center"><a href="https://omichrome.github.io/Cynthia-Custodia/"><img src="https://img.shields.io/badge/%F0%9F%8C%B8%20Live%20site-omichrome.github.io%2FCynthia--Custodia-F08FA8?style=for-the-badge&labelColor=3A2540" alt="🌸 Live site"></a></p>

<table>
<tr>
<td align="center" width="300">
<img src="assets/inspo/poster.jpg" width="260"><br>
<sub>Poster: Custodia x WiTS</sub>
</td>
<td>

### We took a 69% team to **96.5%** vs Cynthia. Here's how.

![win rate](https://img.shields.io/badge/win%20rate-96.5%25-F08FA8?style=for-the-badge&labelColor=3A2540)
![battles simulated](https://img.shields.io/badge/battles%20simulated-110.9M-D8B46A?style=for-the-badge&labelColor=3A2540)
![holdout verified](https://img.shields.io/badge/holdout-verified%20%E2%9C%93-3A2540?style=for-the-badge&labelColor=F08FA8)
![policy](https://img.shields.io/badge/with%20policy-P%2085.0%25-F6C1CE?style=for-the-badge&labelColor=3A2540)
[![Official simulator](https://img.shields.io/badge/Official%20simulator-cynthias--gauntlet.onrender.com-F08FA8?style=for-the-badge&labelColor=3A2540)](https://cynthias-gauntlet.onrender.com/)

</td>
</tr>
</table>

<img src="assets/panels/divider_1.gif" width="100%">

## 🃏 The team

<img src="assets/panels/team.gif" width="100%">

| Sprite | Pokémon | Cost | Moves (in order) | Role |
|:-:|---|:-:|---|---|
| <img src="assets/sprites/anim/slaking.gif" width="96"> | **Slaking** | 13 | Ice Punch · Earthquake · Fire Punch · Strength | Tank lead. No Truant in this engine, so it attacks every turn. |
| <img src="assets/sprites/anim/marill.gif" width="96"> | **Marill** | 2 | Double-Edge · Surf · Ice Beam · Aqua Jet | Priority Aqua Jet finisher. |
| <img src="assets/sprites/anim/garchomp.gif" width="96"> | **Garchomp** | 11 | Surf · Earthquake · Dragon Claw · Fire Blast | Main sweeper. |
| <img src="assets/sprites/anim/delibird.gif" width="96"> | **Delibird** | 4 | Ice Shard · Water Pulse · Brick Break · Seed Bomb | Ice Shard sniper. |
| <img src="assets/sprites/anim/gliscor.gif" width="96"> | **Gliscor** | 9 | Earthquake · Fire Fang · Ice Fang · Guillotine | Second wall. Electric-immune. |
| <img src="assets/sprites/anim/azurill.gif" width="96"> | **Azurill** | 1 | Body Slam · Headbutt · Surf · Blizzard | 1-point cleaner. |

Total cost: 40 / 40. Slaking leads, and move order is part of the build. Copy-paste from [`submission/team.json`](submission/team.json):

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

<img src="assets/panels/divider_2.gif" width="100%">

## 📈 The glow-up

<img src="assets/glowup.gif" width="100%">

- **69.2%** · MEOMEOW, the best known team before us (4.3M battles).
- **90.6%** · CP-SAT warm start from the 1v1 tables (4.6M battles).
- **92.6%** · Racing: a Slaking + Garchomp + Gliscor core with cheap fillers (9.5M battles).
- **95.1%** · Move-order tie-break: Ice Punch in slot 1 (12.0M battles).
- **96.5%** · Holdout-verified filler swap: Marill, Delibird, Azurill (65.5M battles).

<img src="assets/panels/divider_3.gif" width="100%">

## 🏆 The score

<img src="assets/score.gif" width="100%">

| Cynthia variant | **Ours** | MEOMEOW | DataSage | Starter |
|---|:-:|:-:|:-:|:-:|
| public | **89.86%** | 34% | 52% | 3% |
| aggressive | **99.98%** | 100% | 69% | 0% |
| patient | **99.67%** | 76% | 73% | 0% |
| **official score (mean)** | **96.51%** | 70.0% | 64.67% | 1.0% |

Ours: 50,000 battles per variant on fresh seeds (20,000,000+), original simulator, 95% CI on L 96.42–96.6.
MEOMEOW, DataSage and the starter: 300 battles per variant on seeds 50,000+.

**Bonus round: a custom policy** ([docs/POLICY.md](docs/POLICY.md)). Passing a policy swaps public Cynthia for her Giratina boss team, so we score P = mean(Giratina, aggressive, patient) instead of L.

| with a policy (holdout, original sim, seeds 50M+) | P |
|---|:-:|
| our team, no policy | 78.3% |
| our team + DataSage's policy | 71.6% |
| our team + MEOMEOW's policy | 84.2% |
| our team + **our policy** | **84.0%** (tie with MEOMEOW on the same seeds) |
| **`team_with_policy.json` + our policy** | **85.0%** (+0.9 pp vs MEOMEOW, z 3.6) |

**v2: the organizers' real setup** ([docs/POSTMORTEM.md](docs/POSTMORTEM.md#4-v2-team--policy-for-the-real-setup)). The leaderboard turned out to run team + policy against the public roster without the Giratina swap. `submission/team_v2.json` + `submission/policy_v2.py`, holdout seeds 60,000,000+, original simulator, policies sandboxed:

| entry (S = fitted board mix, 1,800-battle board score) | battles / variant | **S** | turns per win (public) |
|---|:-:|:-:|:-:|
| **v2: Swinub lead (sacrifice) + our v2 policy** | 10,000 | **98.81 ± 0.11** | 12.7 |
| same team, Slaking lead (no sacrifice) + our v2 policy | 4,000 | 97.16 ± 0.26 | 13.6 |
| Twinkle (team + policy) | 2,000 | 97.42 | 11.8 |
| MEOMEOW (team + policy) | 2,000 | 97.38 | 15.5 |
| DataSage (team + policy) | 2,000 | 97.36 | 13.7 |
| board #1 today | | 98.11 | |

**v2.1** (`submission/team_v2_1.json`, Alakazam → Primeape, same policy): on a paired holdout (seeds 80,000,000+, same seeds, 10,000 battles per fitted variant) it scores **99.02** against v2's 98.68 (+0.34 pp, z 4.63), with the worst case over plausible board mixes +0.09 pp (95.81). Rank 1 with probability 99.98%. Trade-off: the private `aggressive` Cynthia drops from 97.3% to 49.1%; no plausible board mix uses it.

Bootstrapping 1,800-battle board samples from our holdout: **rank 1 with probability 99.6%**.

**Which file to submit** (both with `submission/policy_v2.py`, public roster without the Giratina swap). Generalization: 100 unseen Cynthia teams (Session 5 fresh pool), 500 battles each, seeds 90,000,000+, original simulator, sandboxed:

| pick | team | fitted S | mean G | worst-25% G | aggressive | patient |
|---|---|:-:|:-:|:-:|:-:|:-:|
| **Leaderboard pick** (v2.1) | `submission/team_v2_1.json` | 98.97 | 71.32 | 27.42 | 46.6 | 71.0 |
| v2 | `submission/team_v2.json` | 98.76 | 79.36 | 44.99 | 97.0 | 67.8 |
| **Safe pick** (Heracross for Weavile) | `submission/team_safe.json` | 98.45 | **82.77** | **49.97** | 98.8 | 98.0 |

Fitted S is from S8 (3,000 battles per variant, same seeds for all three). Use the Leaderboard pick if the test is the board's known mix. Use the Safe pick for unknown tests: it gives up 0.5 pp of fitted S for +11.45 pp mean G. The weak spot is the hidden `patient` Cynthia (68.9%), which the board mix does not seem to use.

<img src="assets/panels/divider_4.gif" width="100%">

## 🎭 Cynthia's teams

<img src="assets/panels/cynthia_teams.gif" width="100%">

Public Cynthia runs Spiritomb, Roserade, Gastrodon, Lucario, Milotic and Garchomp. The hidden aggressive and patient teams are scored too.

<img src="assets/panels/divider_5.gif" width="100%">

## 🔢 By the numbers

<img src="assets/sessions.svg" width="100%">

<!-- COUNTER -->
| 🧮 battles simulated (grand total) | **110,877,349** |
|---|---|
| ⏱️ Actions minutes | 7,708 over 112 workflow runs (2,336 runner jobs) |
| 🧠 unique teams checked | **53,235** |
| 🔒 holdout size | 50,000 battles per official variant, seeds 20,000,000+, original simulator |
| 🆕 fresh-pool G | **72.3%** over 100 unseen Cynthia teams (worst quarter: 19.0%) |
<!-- /COUNTER -->

**Combinatorics**

- Legal species: 458. With 4 legal supported moves: 443.
- Six-species sets with cost ≤ 40: 6.72 x 10^12.
- Full team space: 1.27 x 10^47.
- Pruned space: 4.07 x 10^14.
- Unique teams checked: 53,235, which is 1 in 10^42.4 of the space.
- Brute force at 3,000 battles per team and 716 battles/s: 1.68 x 10^40 years, about 1.22 x 10^30 times the age of the universe (13,800,000,000 years).

<img src="assets/funnel.png" width="100%">

<img src="assets/mosaic.gif" width="100%">

<img src="assets/panels/divider_6.gif" width="100%">

## 💥 Top 5 exploits

- 🦥 **Slaking has no Truant here.** 670 BST for 13 points, and it attacks every turn. Losing a pillar costs 25–42 pp.
- 🧊 **Move order is part of the team.** The AI can't see HP and ties go to the first slot. Fire Punch first instead of Ice Punch: −28.5 pp public.
- 🍼 **1–4 point babies decide public.** Aqua Jet, Ice Shard and Blizzard finish her weakened Garchomp: +4.6 pp public.
- 🎯 **Scout leads backfire.** Leading with a cheap sacrifice loses 23–42 pp.
- 🪤 **The "98%" claims used the wrong Cynthia.** Passing a policy swaps public for Giratina mode.

<img src="assets/panels/divider_7.gif" width="100%">

## 🕳️ Where we still lose

<img src="assets/where_we_lose.png" width="100%">

- Her Garchomp lead is the last real hole: we win 83.9% of those games.
- 63% of our public losses are crits and misses. Without that luck, the L ceiling is 98.7.

<img src="assets/panels/divider_8.gif" width="100%">

## 🎬 Battle replay

<img src="assets/replay.gif" width="100%">

Seed 1000, 10 turns, public Cynthia. Real log from the fastsim event log, parity-checked against `vendor/sim`.

## 🧭 How we searched

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/flow_dark.svg">
  <img src="assets/flow_light.svg" alt="How we searched: 1v1 tables, CP-SAT, MAP-Elites + racing, LightGBM surrogate, filler races, holdout, policy tuning" width="520">
</picture>

## ▶️ Run it

```bash
pip install -r requirements-ci.txt
python tools/eval.py --team submission/team.json --variants public,aggressive,patient --n 1000 --engine vendor
python tools/make_charts.py
```

## 📖 Words we use

| Term | Meaning |
|---|---|
| **public / aggressive / patient** | The 3 Cynthia variants the organizers score. Public is her real team; the other two are hidden teams. |
| **L** | The official score: average win rate over public, aggressive and patient. |
| **R** | Our robustness score: a weighted mix of L, T2 and the T3 core. It checks the team also beats Cynthias it was not tuned for. |
| **G** | Generalization: average win rate against brand-new Cynthia teams that were never used in the search. |
| **T2 / T3** | Extra test opponents: T2 = the organizers' other known variants (incl. a Giratina team); T3 = made-up Cynthias. |
| **P** | Policy score: the mean of Giratina mode, aggressive and patient, with our policy passed in. |
| **Giratina mode / boss mode** | What happens when a policy is passed: the runner swaps public Cynthia for a Giratina team. |
| **policy** | A custom move picker we built as an optional backup. Official scoring always uses the baseline policy. |
| **pp** | Percentage points: going from 85 to 90 is +5 pp. |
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
| **fastsim** | Our faster copy of the organizers' simulator, checked bit-exact against `vendor/sim`. |
| **Actions shard** | One of many parallel GitHub Actions machines running battles for free. |

## 🙏 Credits

- Simulator, data and sprites: the Cynthia's Gauntlet organizers (`vendor/sim`, unchanged).
- Sprites: PokéAPI sprites via the organizers' simulator package. Pokémon © Nintendo / Game Freak / The Pokémon Company. Poster: Custodia x WiTS.
- Ideas: successive halving and Hyperband, irace, MAP-Elites (pyribs; DSA-ME `arXiv:2112.03534`), VGC-Bench, Reis et al. 2023.
- Libraries: OR-Tools (CP-SAT), LightGBM, NumPy, matplotlib, Pillow. Compute: GitHub Actions.

<img src="assets/panels/footer.gif" width="100%">

📚 Everything in detail (plans, reports, verification, technical notes): **[docs/](docs/README.md)**
