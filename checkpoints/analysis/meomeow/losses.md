### Loss taxonomy: meomeow (N = 3000 battles)

**Win rates (Tier 1, Wilson 95%)**

| variant | N | wins | win rate | 95% CI |
|---|---|---|---|---|
| public | 1000 | 346 | 34.6% | [31.7, 37.6] |
| aggressive | 1000 | 1000 | 100.0% | [99.6, 100.0] |
| patient | 1000 | 725 | 72.5% | [69.7, 75.2] |
| **mean (score)** | 3000 | 2071 | 69.0% | [67.7, 70.4] |

**Cynthia's lead**

| variant | Cynthia lead | N | wins | losses | win rate | CI |
|---|---|---|---|---|---|---|
| aggressive | salamence | 1000 | 1000 | 0 | 100.0% | [100, 100] |
| patient | gliscor | 1000 | 725 | 275 | 72.5% | [70, 75] |
| public | lucario | 148 | 20 | 128 | 13.5% | [9, 20] |
| public | roserade | 165 | 45 | 120 | 27.3% | [21, 35] |
| public | milotic | 170 | 56 | 114 | 32.9% | [26, 40] |
| public | gastrodon | 186 | 67 | 119 | 36.0% | [29, 43] |
| public | spiritomb | 174 | 80 | 94 | 46.0% | [39, 53] |
| public | garchomp | 157 | 78 | 79 | 49.7% | [42, 57] |

**Killers (our mons KO'd by Cynthia mon + move)**

| killer (Cynthia mon + move) | KOs in losses | per loss | KOs in wins | per win |
|---|---|---|---|---|
| umbreon dark-pulse | 638 | 0.69 | 588 | 0.28 |
| garchomp earthquake | 1065 | 1.15 | 108 | 0.05 |
| lucario aura-sphere | 947 | 1.02 | 151 | 0.07 |
| vaporeon ice-beam | 275 | 0.30 | 650 | 0.31 |
| skarmory x-scissor | 298 | 0.32 | 558 | 0.27 |
| metagross earthquake | 0 | 0.00 | 744 | 0.36 |
| hippowdon earthquake | 219 | 0.24 | 348 | 0.17 |
| lucario extreme-speed | 358 | 0.39 | 87 | 0.04 |
| spiritomb dark-pulse | 274 | 0.29 | 142 | 0.07 |
| gengar shadow-ball | 0 | 0.00 | 380 | 0.18 |
| roserade energy-ball | 293 | 0.32 | 84 | 0.04 |
| milotic ice-beam | 307 | 0.33 | 37 | 0.02 |

**Our first faint**

| outcome | median turn | mean | p10 | p90 |
|---|---|---|---|---|
| wins | 4.0 | 4.02 | 3 | 5 |
| losses | 2.0 | 2.70 | 1 | 4 |

- first faint by slot, wins: slot 0 weavile: 346; slot 1 garchomp: 725; slot 2 starmie: 1000
- first faint by slot, losses: slot 0 weavile: 654; slot 1 garchomp: 275

**Underperformance (damage dealt per turn active, per species)**

| species | active-battles (wins) | dmg/turn wins | active-battles (losses) | dmg/turn losses | losses/wins |
|---|---|---|---|---|---|
| garchomp | 2071 | 88.6 | 929 | 69.7 | 0.79 |
| weavile | 2071 | 75.8 | 929 | 78.6 | 1.04 |
| starmie | 2058 | 59.9 | 929 | 68.5 | 1.14 |
| alakazam | 955 | 61.8 | 929 | 42.1 | 0.68 |
| swinub | 259 | 18.0 | 929 | 5.9 | 0.33 |
| pichu | 142 | 23.9 | 929 | 3.7 | 0.16 |

Worst underperformer in each loss (lowest damage/turn vs its win average): swinub 548, alakazam 182, pichu 166, weavile 33

**Pilot tie events**

| outcome | N | share with >=1 tie | mean ties per battle | tie kinds (first 40 per battle) |
|---|---|---|---|---|
| wins | 2071 | 0.953 | 1.60 | {'move': 3309} |
| losses | 929 | 1.000 | 3.27 | {'move': 3038} |

**Voluntary (phantom-KO) switches**

| phantom switches in battle | N | win rate | 95% CI |
|---|---|---|---|
| 0 | 603 | 40.8% | [36.9, 44.8] |
| 1 | 2104 | 73.2% | [71.3, 75.1] |
| 2 | 293 | 96.9% | [94.3, 98.4] |

Mean voluntary switches per battle: wins 1.025, losses 0.663; phantom: wins 1.018, losses 0.625.

**PP, Struggle, timeouts**

| outcome | N | battles with our PP exhausted | battles with our Struggle | 200-turn timeouts | mean our faints |
|---|---|---|---|---|---|
| wins | 2071 | 0 | 0 | 0 | 2.31 |
| losses | 929 | 0 | 0 | 0 | 6.00 |

End reasons: {'all_opponents_fainted': 2996, 'simultaneous_faint': 4}
