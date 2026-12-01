### Loss taxonomy: best_gen1 (N = 3000 battles)

**Win rates (Tier 1, Wilson 95%)**

| variant | N | wins | win rate | 95% CI |
|---|---|---|---|---|
| public | 1000 | 775 | 77.5% | [74.8, 80.0] |
| aggressive | 1000 | 998 | 99.8% | [99.3, 99.9] |
| patient | 1000 | 988 | 98.8% | [97.9, 99.3] |
| **mean (score)** | 3000 | 2761 | 92.0% | [91.1, 92.9] |

**Cynthia's lead**

| variant | Cynthia lead | N | wins | losses | win rate | CI |
|---|---|---|---|---|---|---|
| aggressive | salamence | 1000 | 998 | 2 | 99.8% | [99, 100] |
| patient | gliscor | 1000 | 988 | 12 | 98.8% | [98, 99] |
| public | roserade | 165 | 94 | 71 | 57.0% | [49, 64] |
| public | spiritomb | 174 | 132 | 42 | 75.9% | [69, 82] |
| public | gastrodon | 186 | 145 | 41 | 78.0% | [71, 83] |
| public | lucario | 148 | 119 | 29 | 80.4% | [73, 86] |
| public | milotic | 170 | 141 | 29 | 82.9% | [77, 88] |
| public | garchomp | 157 | 144 | 13 | 91.7% | [86, 95] |

**Killers (our mons KO'd by Cynthia mon + move)**

| killer (Cynthia mon + move) | KOs in losses | per loss | KOs in wins | per win |
|---|---|---|---|---|
| umbreon dark-pulse | 31 | 0.13 | 855 | 0.31 |
| hippowdon earthquake | 19 | 0.08 | 762 | 0.28 |
| garchomp earthquake | 244 | 1.02 | 328 | 0.12 |
| garchomp dragon-claw | 219 | 0.92 | 261 | 0.09 |
| roserade sludge-bomb | 138 | 0.58 | 298 | 0.11 |
| spiritomb dark-pulse | 115 | 0.48 | 303 | 0.11 |
| roserade energy-ball | 78 | 0.33 | 219 | 0.08 |
| gastrodon surf | 91 | 0.38 | 192 | 0.07 |
| gastrodon earthquake | 81 | 0.34 | 202 | 0.07 |
| gengar sludge-bomb | 2 | 0.01 | 262 | 0.09 |
| tyranitar earthquake | 0 | 0.00 | 237 | 0.09 |
| milotic hydro-pump | 64 | 0.27 | 149 | 0.05 |

**Our first faint**

| outcome | median turn | mean | p10 | p90 |
|---|---|---|---|---|
| wins | 6.0 | 5.83 | 3 | 8 |
| losses | 5.0 | 4.81 | 4 | 6 |

- first faint by slot, wins: slot 0 slaking: 2751
- first faint by slot, losses: slot 0 slaking: 239

**Underperformance (damage dealt per turn active, per species)**

| species | active-battles (wins) | dmg/turn wins | active-battles (losses) | dmg/turn losses | losses/wins |
|---|---|---|---|---|---|
| slaking | 2761 | 87.9 | 239 | 66.3 | 0.75 |
| garchomp | 2487 | 86.6 | 239 | 68.6 | 0.79 |
| gliscor | 2060 | 70.4 | 239 | 60.1 | 0.85 |
| hoppip | 841 | 17.5 | 239 | 22.0 | 1.26 |
| togepi | 291 | 21.9 | 239 | 7.4 | 0.34 |
| marill | 273 | 12.0 | 239 | 19.4 | 1.62 |

Worst underperformer in each loss (lowest damage/turn vs its win average): togepi 92, hoppip 71, marill 52, garchomp 17, gliscor 4, slaking 3

**Pilot tie events**

| outcome | N | share with >=1 tie | mean ties per battle | tie kinds (first 40 per battle) |
|---|---|---|---|---|
| wins | 2761 | 0.595 | 1.40 | {'move': 3864} |
| losses | 239 | 0.992 | 3.33 | {'move': 795} |

**Voluntary (phantom-KO) switches**

| phantom switches in battle | N | win rate | 95% CI |
|---|---|---|---|
| 0 | 2991 | 92.1% | [91.1, 93.0] |
| 1 | 9 | 66.7% | [35.4, 87.9] |

Mean voluntary switches per battle: wins 0.194, losses 0.088; phantom: wins 0.002, losses 0.013.

**PP, Struggle, timeouts**

| outcome | N | battles with our PP exhausted | battles with our Struggle | 200-turn timeouts | mean our faints |
|---|---|---|---|---|---|
| wins | 2761 | 0 | 0 | 0 | 1.96 |
| losses | 239 | 0 | 0 | 0 | 6.00 |

End reasons: {'all_opponents_fainted': 3000}
