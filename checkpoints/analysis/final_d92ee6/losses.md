### Loss taxonomy: final_d92ee6 (N = 6000 battles)

**Win rates (Tier 1, Wilson 95%)**

| variant | N | wins | win rate | 95% CI |
|---|---|---|---|---|
| public | 2000 | 1697 | 84.9% | [83.2, 86.4] |
| aggressive | 2000 | 1997 | 99.9% | [99.6, 99.9] |
| patient | 2000 | 1979 | 99.0% | [98.4, 99.3] |
| **mean (score)** | 6000 | 5673 | 94.5% | [94.0, 95.1] |

**Cynthia's lead**

| variant | Cynthia lead | N | wins | losses | win rate | CI |
|---|---|---|---|---|---|---|
| aggressive | salamence | 2000 | 1997 | 3 | 99.9% | [100, 100] |
| patient | gliscor | 2000 | 1979 | 21 | 99.0% | [98, 99] |
| public | gastrodon | 363 | 286 | 77 | 78.8% | [74, 83] |
| public | spiritomb | 345 | 277 | 68 | 80.3% | [76, 84] |
| public | milotic | 340 | 278 | 62 | 81.8% | [77, 86] |
| public | lucario | 330 | 280 | 50 | 84.8% | [81, 88] |
| public | garchomp | 307 | 276 | 31 | 89.9% | [86, 93] |
| public | roserade | 315 | 300 | 15 | 95.2% | [92, 97] |

**Killers (our mons KO'd by Cynthia mon + move)**

| killer (Cynthia mon + move) | KOs in losses | per loss | KOs in wins | per win |
|---|---|---|---|---|
| hippowdon earthquake | 34 | 0.10 | 1641 | 0.29 |
| garchomp earthquake | 316 | 0.97 | 818 | 0.14 |
| umbreon dark-pulse | 47 | 0.14 | 885 | 0.16 |
| roserade sludge-bomb | 273 | 0.83 | 593 | 0.10 |
| spiritomb dark-pulse | 102 | 0.31 | 663 | 0.12 |
| garchomp dragon-claw | 263 | 0.80 | 482 | 0.08 |
| roserade energy-ball | 146 | 0.45 | 463 | 0.08 |
| gastrodon earthquake | 145 | 0.44 | 408 | 0.07 |
| gengar sludge-bomb | 3 | 0.01 | 503 | 0.09 |
| tyranitar earthquake | 0 | 0.00 | 504 | 0.09 |
| milotic hydro-pump | 128 | 0.39 | 292 | 0.05 |
| tyranitar stone-edge | 0 | 0.00 | 339 | 0.06 |

**Our first faint**

| outcome | median turn | mean | p10 | p90 |
|---|---|---|---|---|
| wins | 6.0 | 5.95 | 4 | 8 |
| losses | 5.0 | 4.83 | 3 | 6 |

- first faint by slot, wins: slot 0 slaking: 5651
- first faint by slot, losses: slot 0 slaking: 327

**Underperformance (damage dealt per turn active, per species)**

| species | active-battles (wins) | dmg/turn wins | active-battles (losses) | dmg/turn losses | losses/wins |
|---|---|---|---|---|---|
| slaking | 5673 | 88.6 | 327 | 65.3 | 0.74 |
| garchomp | 5074 | 82.1 | 327 | 71.4 | 0.87 |
| gliscor | 4241 | 68.4 | 327 | 60.9 | 0.89 |
| hoppip | 1728 | 15.4 | 327 | 12.6 | 0.82 |
| togepi | 593 | 22.1 | 327 | 9.2 | 0.42 |
| marill | 537 | 13.1 | 327 | 17.2 | 1.32 |

Worst underperformer in each loss (lowest damage/turn vs its win average): hoppip 134, marill 93, togepi 73, garchomp 16, gliscor 6, slaking 5

**Pilot tie events**

| outcome | N | share with >=1 tie | mean ties per battle | tie kinds (first 40 per battle) |
|---|---|---|---|---|
| wins | 5673 | 0.609 | 1.34 | {'move': 7622} |
| losses | 327 | 0.985 | 2.93 | {'move': 957} |

**Voluntary (phantom-KO) switches**

| phantom switches in battle | N | win rate | 95% CI |
|---|---|---|---|
| 0 | 5162 | 93.8% | [93.1, 94.4] |
| 1 | 834 | 99.3% | [98.4, 99.7] |
| 2 | 4 | 100.0% | [51.0, 100.0] |

Mean voluntary switches per battle: wins 0.353, losses 0.113; phantom: wins 0.147, losses 0.018.

**PP, Struggle, timeouts**

| outcome | N | battles with our PP exhausted | battles with our Struggle | 200-turn timeouts | mean our faints |
|---|---|---|---|---|---|
| wins | 5673 | 0 | 0 | 0 | 1.80 |
| losses | 327 | 0 | 0 | 0 | 6.00 |

End reasons: {'all_opponents_fainted': 6000}
