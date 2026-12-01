### Loss taxonomy: datasage (N = 3000 battles)

**Win rates (Tier 1, Wilson 95%)**

| variant | N | wins | win rate | 95% CI |
|---|---|---|---|---|
| public | 1000 | 527 | 52.7% | [49.6, 55.8] |
| aggressive | 1000 | 706 | 70.6% | [67.7, 73.3] |
| patient | 1000 | 719 | 71.9% | [69.0, 74.6] |
| **mean (score)** | 3000 | 1952 | 65.1% | [63.4, 66.7] |

**Cynthia's lead**

| variant | Cynthia lead | N | wins | losses | win rate | CI |
|---|---|---|---|---|---|---|
| aggressive | salamence | 1000 | 706 | 294 | 70.6% | [68, 73] |
| patient | gliscor | 1000 | 719 | 281 | 71.9% | [69, 75] |
| public | spiritomb | 174 | 24 | 150 | 13.8% | [9, 20] |
| public | gastrodon | 186 | 37 | 149 | 19.9% | [15, 26] |
| public | milotic | 170 | 34 | 136 | 20.0% | [15, 27] |
| public | garchomp | 157 | 132 | 25 | 84.1% | [78, 89] |
| public | lucario | 148 | 136 | 12 | 91.9% | [86, 95] |
| public | roserade | 165 | 164 | 1 | 99.4% | [97, 100] |

**Killers (our mons KO'd by Cynthia mon + move)**

| killer (Cynthia mon + move) | KOs in losses | per loss | KOs in wins | per win |
|---|---|---|---|---|
| hippowdon earthquake | 454 | 0.43 | 634 | 0.32 |
| garchomp earthquake | 869 | 0.83 | 184 | 0.09 |
| gengar shadow-ball | 601 | 0.57 | 370 | 0.19 |
| roserade sludge-bomb | 529 | 0.50 | 298 | 0.15 |
| gliscor earthquake | 416 | 0.40 | 98 | 0.05 |
| gastrodon surf | 176 | 0.17 | 334 | 0.17 |
| lucario aura-sphere | 424 | 0.40 | 6 | 0.00 |
| vaporeon surf | 71 | 0.07 | 349 | 0.18 |
| umbreon iron-tail | 241 | 0.23 | 131 | 0.07 |
| gengar sludge-bomb | 56 | 0.05 | 293 | 0.15 |
| gastrodon earthquake | 210 | 0.20 | 135 | 0.07 |
| electivire earthquake | 320 | 0.31 | 25 | 0.01 |

**Our first faint**

| outcome | median turn | mean | p10 | p90 |
|---|---|---|---|---|
| wins | 6.0 | 7.10 | 5 | 13 |
| losses | 6.0 | 5.70 | 3 | 10 |

- first faint by slot, wins: slot 0 slaking: 1543; slot 1 weavile: 401; slot 3 rotom: 1
- first faint by slot, losses: slot 0 slaking: 870; slot 1 weavile: 173; slot 3 rotom: 5

**Underperformance (damage dealt per turn active, per species)**

| species | active-battles (wins) | dmg/turn wins | active-battles (losses) | dmg/turn losses | losses/wins |
|---|---|---|---|---|---|
| slaking | 1952 | 80.9 | 1048 | 76.0 | 0.94 |
| weavile | 1877 | 84.7 | 1048 | 70.0 | 0.83 |
| ludicolo | 1625 | 51.5 | 1048 | 43.0 | 0.84 |
| rotom | 852 | 43.9 | 1048 | 33.1 | 0.75 |
| swinub | 331 | 52.9 | 1048 | 12.0 | 0.23 |
| ralts | 130 | 0.0 | 1048 | 0.5 | - |

Worst underperformer in each loss (lowest damage/turn vs its win average): swinub 701, rotom 177, slaking 112, ludicolo 42, weavile 16

**Pilot tie events**

| outcome | N | share with >=1 tie | mean ties per battle | tie kinds (first 40 per battle) |
|---|---|---|---|---|
| wins | 1952 | 0.934 | 1.91 | {'move': 3724} |
| losses | 1048 | 0.996 | 3.41 | {'move': 3573} |

**Voluntary (phantom-KO) switches**

| phantom switches in battle | N | win rate | 95% CI |
|---|---|---|---|
| 0 | 2286 | 64.8% | [62.8, 66.8] |
| 1 | 709 | 66.3% | [62.7, 69.7] |
| 2 | 5 | 0.0% | [0.0, 43.4] |

Mean voluntary switches per battle: wins 0.365, losses 0.286; phantom: wins 0.241, losses 0.238.

**PP, Struggle, timeouts**

| outcome | N | battles with our PP exhausted | battles with our Struggle | 200-turn timeouts | mean our faints |
|---|---|---|---|---|---|
| wins | 1952 | 0 | 0 | 0 | 2.20 |
| losses | 1048 | 0 | 0 | 0 | 6.00 |

End reasons: {'all_opponents_fainted': 3000}
