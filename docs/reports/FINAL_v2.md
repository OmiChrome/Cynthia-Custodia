![header](../../assets/docs/FINAL_v2.png)

# FINAL v2: Stage F independent verification (holdout 20,000,000+)

Verifier: fresh session (session 3). Engine: ORIGINAL `vendor/sim` only, via GitHub Actions shards (`engine: vendor`, 20 shards per run). No fastsim, no `policy=`. `tools/verify_vendor.sh` OK before and after.

## 1. Headline (L = mean of public, aggressive, patient; R = 0.60 L + 0.25 T2 + 0.15 T3core)

| Team | Group | L % [95% CI] | public | aggressive | patient | gate (all >= 75) | T2 | policy (Giratina) | T3core (27) | stretch (3) | adv (6) | R | turns in wins (T1 mean) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `521380d562db258d` | top5_L, top3_R | **96.49** [96.40, 96.58] | 89.80 | 99.98 | 99.67 | PASS | 79.59 | 37.05 | 55.39 | 20.87 | 1.36 | 86.10 | 12.242 |
| `32d8cf3649a271c4` | top5_L | **96.46** [96.37, 96.55] | 89.60 | 99.98 | 99.81 | PASS | 79.34 | 36.35 | 53.91 | 20.87 | 1.49 | 85.80 | 12.242 |
| `0c794f821bc182ea` | top5_L | **96.40** [96.31, 96.50] | 89.60 | 99.98 | 99.63 | PASS | 79.35 | 36.50 | 54.80 | 17.05 | 1.05 | 85.90 | 12.274 |
| `e96a4919c79cee4d` | top5_L, top3_R | **96.51** [96.42, 96.60] | 89.86 | 99.98 | 99.67 | PASS | 79.62 | 37.05 | 55.41 | 20.87 | 1.36 | 86.12 | 12.242 |
| `8fee6bbe79658b99` | top5_L, top3_R | **96.48** [96.39, 96.57] | 89.79 | 99.98 | 99.67 | PASS | 79.56 | 36.90 | 55.42 | 20.87 | 1.36 | 86.09 | 12.242 |
| `85b34023d2756e64` | no_slaking | **88.27** [88.12, 88.42] | 70.81 | 99.18 | 94.81 | FAIL | 60.03 | 21.25 | 45.21 | 1.75 | 42.83 | 74.75 | 13.610 |
| `0dc6e70ef1bf0935` | reference_old_best | **94.97** [94.87, 95.08] | 85.23 | 99.98 | 99.70 | PASS | 75.27 | 35.60 | 50.55 | 19.18 | 0.82 | 83.38 | 12.387 |

CIs: L from the per-seed SE (`L_se` over 50,000 shared seeds); T2/T3core/stretch/adv are means over configs with N = 2,000 per config.

## 2. Per variant (N, seeds, Wilson 95% CI, mean turns in wins)

Seeds: Tier 1 = 20,000,000..20,049,999 (N = 50,000); all other configs = 20,000,000..20,001,999 (N = 2,000). Every cell has exactly N rows; engine `vendor` for all.

| Team | Bucket | Config | wins/N | win % [Wilson 95%] | turns in wins |
|---|---|---|---|---|---|
| `521380d562db258d` | t1 | public | 44901/50000 | 89.80 [89.53, 90.06] | 12.28 |
| `521380d562db258d` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.91 |
| `521380d562db258d` | t1 | patient | 49837/50000 | 99.67 [99.62, 99.72] | 15.54 |
| `521380d562db258d` | t2 | offensive | 1759/2000 | 87.95 [86.45, 89.30] | 11.91 |
| `521380d562db258d` | t2 | defensive | 1788/2000 | 89.40 [87.97, 90.67] | 12.65 |
| `521380d562db258d` | t2 | speed | 1840/2000 | 92.00 [90.73, 93.11] | 12.43 |
| `521380d562db258d` | t2 | status | 1831/2000 | 91.55 [90.25, 92.69] | 12.34 |
| `521380d562db258d` | t2 | policy | 741/2000 | 37.05 [34.96, 39.19] | 11.91 |
| `521380d562db258d` | t3core | file:t3_cyn_public_a | 1663/2000 | 83.15 [81.45, 84.73] | 12.46 |
| `521380d562db258d` | t3core | file:t3_cyn_public_b | 1760/2000 | 88.00 [86.50, 89.35] | 11.88 |
| `521380d562db258d` | t3core | file:t3_cyn_public_c | 1854/2000 | 92.70 [91.48, 93.76] | 11.84 |
| `521380d562db258d` | t3core | file:t3_cyn_public_d1 | 1808/2000 | 90.40 [89.03, 91.61] | 11.91 |
| `521380d562db258d` | t3core | file:t3_cyn_aggressive_a | 1979/2000 | 98.95 [98.40, 99.31] | 9.62 |
| `521380d562db258d` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.98 |
| `521380d562db258d` | t3core | file:t3_cyn_patient_a | 1870/2000 | 93.50 [92.33, 94.50] | 14.83 |
| `521380d562db258d` | t3core | file:t3_cyn_patient_b | 1883/2000 | 94.15 [93.03, 95.10] | 14.67 |
| `521380d562db258d` | t3core | file:t3_cyn_giratina | 1122/2000 | 56.10 [53.92, 58.26] | 11.95 |
| `521380d562db258d` | t3core | file:t3_dpp_ou_offense | 45/2000 | 2.25 [1.69, 3.00] | 12.64 |
| `521380d562db258d` | t3core | file:t3_dpp_ou_offense_d1 | 752/2000 | 37.60 [35.50, 39.74] | 15.54 |
| `521380d562db258d` | t3core | file:t3_mono_dragon | 466/2000 | 23.30 [21.50, 25.20] | 12.47 |
| `521380d562db258d` | t3core | file:t3_mono_dragon_aggr | 495/2000 | 24.75 [22.91, 26.69] | 12.60 |
| `521380d562db258d` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `521380d562db258d` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - |
| `521380d562db258d` | t3core | file:t3_bulky_stall | 52/2000 | 2.60 [1.99, 3.39] | 15.46 |
| `521380d562db258d` | t3core | file:t3_ghost_heavy | 70/2000 | 3.50 [2.78, 4.40] | 14.31 |
| `521380d562db258d` | t3core | file:t3_priority_heavy | 1472/2000 | 73.60 [71.62, 75.49] | 10.75 |
| `521380d562db258d` | t3core | file:t3_no_weakness | 1979/2000 | 98.95 [98.40, 99.31] | 13.58 |
| `521380d562db258d` | t3core | file:t3_physical_brutes | 453/2000 | 22.65 [20.87, 24.54] | 14.58 |
| `521380d562db258d` | t3core | file:t3_ohko_gamble | 1255/2000 | 62.75 [60.61, 64.84] | 15.74 |
| `521380d562db258d` | t3core | file:t3_fire_electric | 1442/2000 | 72.10 [70.09, 74.02] | 11.26 |
| `521380d562db258d` | t3core | file:t3_fighting_heavy | 1809/2000 | 90.45 [89.08, 91.66] | 11.89 |
| `521380d562db258d` | t3core | file:t3_fast_physical | 904/2000 | 45.20 [43.03, 47.39] | 14.36 |
| `521380d562db258d` | t3core | file:t3_legend_mixed | 26/2000 | 1.30 [0.89, 1.90] | 13.73 |
| `521380d562db258d` | t3core | file:t3_fixed_damage | 718/2000 | 35.90 [33.83, 38.03] | 11.47 |
| `521380d562db258d` | t3core | file:t3_legend_mixed_d1 | 35/2000 | 1.75 [1.26, 2.42] | 14.37 |
| `521380d562db258d` | stretch | file:t3_dpp_ou_bulky | 1252/2000 | 62.60 [60.46, 64.69] | 10.46 |
| `521380d562db258d` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `521380d562db258d` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `521380d562db258d` | adv | file:t3_adv_r1_881 | 7/2000 | 0.35 [0.17, 0.72] | 16.29 |
| `521380d562db258d` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `521380d562db258d` | adv | file:t3_adv_r2_827 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `521380d562db258d` | adv | file:t3_adv_r2_858 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `521380d562db258d` | adv | file:t3_adv_r3_847 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `521380d562db258d` | adv | file:t3_adv_r3_934 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `32d8cf3649a271c4` | t1 | public | 44798/50000 | 89.60 [89.33, 89.86] | 12.27 |
| `32d8cf3649a271c4` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.91 |
| `32d8cf3649a271c4` | t1 | patient | 49904/50000 | 99.81 [99.77, 99.84] | 15.55 |
| `32d8cf3649a271c4` | t2 | offensive | 1757/2000 | 87.85 [86.35, 89.21] | 11.91 |
| `32d8cf3649a271c4` | t2 | defensive | 1785/2000 | 89.25 [87.82, 90.53] | 12.65 |
| `32d8cf3649a271c4` | t2 | speed | 1840/2000 | 92.00 [90.73, 93.11] | 12.43 |
| `32d8cf3649a271c4` | t2 | status | 1825/2000 | 91.25 [89.93, 92.41] | 12.33 |
| `32d8cf3649a271c4` | t2 | policy | 727/2000 | 36.35 [34.27, 38.48] | 11.86 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_public_a | 1662/2000 | 83.10 [81.39, 84.68] | 12.45 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_public_b | 1754/2000 | 87.70 [86.19, 89.07] | 11.87 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_public_c | 1853/2000 | 92.65 [91.42, 93.71] | 11.84 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_public_d1 | 1808/2000 | 90.40 [89.03, 91.61] | 11.91 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_aggressive_a | 1979/2000 | 98.95 [98.40, 99.31] | 9.62 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.98 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_patient_a | 1862/2000 | 93.10 [91.90, 94.13] | 14.90 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_patient_b | 1894/2000 | 94.70 [93.63, 95.60] | 14.80 |
| `32d8cf3649a271c4` | t3core | file:t3_cyn_giratina | 1117/2000 | 55.85 [53.66, 58.01] | 11.97 |
| `32d8cf3649a271c4` | t3core | file:t3_dpp_ou_offense | 45/2000 | 2.25 [1.69, 3.00] | 12.64 |
| `32d8cf3649a271c4` | t3core | file:t3_dpp_ou_offense_d1 | 211/2000 | 10.55 [9.28, 11.97] | 13.70 |
| `32d8cf3649a271c4` | t3core | file:t3_mono_dragon | 411/2000 | 20.55 [18.84, 22.38] | 12.17 |
| `32d8cf3649a271c4` | t3core | file:t3_mono_dragon_aggr | 456/2000 | 22.80 [21.01, 24.69] | 12.40 |
| `32d8cf3649a271c4` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `32d8cf3649a271c4` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - |
| `32d8cf3649a271c4` | t3core | file:t3_bulky_stall | 49/2000 | 2.45 [1.86, 3.22] | 16.47 |
| `32d8cf3649a271c4` | t3core | file:t3_ghost_heavy | 51/2000 | 2.55 [1.94, 3.34] | 13.22 |
| `32d8cf3649a271c4` | t3core | file:t3_priority_heavy | 1480/2000 | 74.00 [72.03, 75.88] | 10.77 |
| `32d8cf3649a271c4` | t3core | file:t3_no_weakness | 1974/2000 | 98.70 [98.10, 99.11] | 13.60 |
| `32d8cf3649a271c4` | t3core | file:t3_physical_brutes | 415/2000 | 20.75 [19.03, 22.58] | 14.36 |
| `32d8cf3649a271c4` | t3core | file:t3_ohko_gamble | 1254/2000 | 62.70 [60.56, 64.79] | 15.81 |
| `32d8cf3649a271c4` | t3core | file:t3_fire_electric | 1412/2000 | 70.60 [68.57, 72.56] | 10.70 |
| `32d8cf3649a271c4` | t3core | file:t3_fighting_heavy | 1811/2000 | 90.55 [89.19, 91.76] | 11.90 |
| `32d8cf3649a271c4` | t3core | file:t3_fast_physical | 844/2000 | 42.20 [40.05, 44.38] | 14.24 |
| `32d8cf3649a271c4` | t3core | file:t3_legend_mixed | 15/2000 | 0.75 [0.46, 1.23] | 12.67 |
| `32d8cf3649a271c4` | t3core | file:t3_fixed_damage | 715/2000 | 35.75 [33.68, 37.88] | 11.43 |
| `32d8cf3649a271c4` | t3core | file:t3_legend_mixed_d1 | 42/2000 | 2.10 [1.56, 2.83] | 14.17 |
| `32d8cf3649a271c4` | stretch | file:t3_dpp_ou_bulky | 1252/2000 | 62.60 [60.46, 64.69] | 10.46 |
| `32d8cf3649a271c4` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `32d8cf3649a271c4` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `32d8cf3649a271c4` | adv | file:t3_adv_r1_881 | 29/2000 | 1.45 [1.01, 2.07] | 16.45 |
| `32d8cf3649a271c4` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `32d8cf3649a271c4` | adv | file:t3_adv_r2_827 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `32d8cf3649a271c4` | adv | file:t3_adv_r2_858 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `32d8cf3649a271c4` | adv | file:t3_adv_r3_847 | 55/2000 | 2.75 [2.12, 3.56] | 14.18 |
| `32d8cf3649a271c4` | adv | file:t3_adv_r3_934 | 55/2000 | 2.75 [2.12, 3.56] | 14.18 |
| `0c794f821bc182ea` | t1 | public | 44801/50000 | 89.60 [89.33, 89.87] | 12.27 |
| `0c794f821bc182ea` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.91 |
| `0c794f821bc182ea` | t1 | patient | 49813/50000 | 99.63 [99.57, 99.68] | 15.64 |
| `0c794f821bc182ea` | t2 | offensive | 1757/2000 | 87.85 [86.35, 89.21] | 11.91 |
| `0c794f821bc182ea` | t2 | defensive | 1782/2000 | 89.10 [87.66, 90.39] | 12.65 |
| `0c794f821bc182ea` | t2 | speed | 1840/2000 | 92.00 [90.73, 93.11] | 12.43 |
| `0c794f821bc182ea` | t2 | status | 1826/2000 | 91.30 [89.98, 92.46] | 12.33 |
| `0c794f821bc182ea` | t2 | policy | 730/2000 | 36.50 [34.42, 38.63] | 11.86 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_public_a | 1662/2000 | 83.10 [81.39, 84.68] | 12.46 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_public_b | 1754/2000 | 87.70 [86.19, 89.07] | 11.87 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_public_c | 1853/2000 | 92.65 [91.42, 93.71] | 11.84 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_public_d1 | 1809/2000 | 90.45 [89.08, 91.66] | 11.91 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_aggressive_a | 1979/2000 | 98.95 [98.40, 99.31] | 9.62 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.98 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_patient_a | 1839/2000 | 91.95 [90.68, 93.06] | 14.82 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_patient_b | 1859/2000 | 92.95 [91.74, 93.99] | 14.69 |
| `0c794f821bc182ea` | t3core | file:t3_cyn_giratina | 1117/2000 | 55.85 [53.66, 58.01] | 11.95 |
| `0c794f821bc182ea` | t3core | file:t3_dpp_ou_offense | 120/2000 | 6.00 [5.04, 7.13] | 13.24 |
| `0c794f821bc182ea` | t3core | file:t3_dpp_ou_offense_d1 | 788/2000 | 39.40 [37.28, 41.56] | 14.03 |
| `0c794f821bc182ea` | t3core | file:t3_mono_dragon | 411/2000 | 20.55 [18.84, 22.38] | 12.17 |
| `0c794f821bc182ea` | t3core | file:t3_mono_dragon_aggr | 456/2000 | 22.80 [21.01, 24.69] | 12.40 |
| `0c794f821bc182ea` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `0c794f821bc182ea` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0c794f821bc182ea` | t3core | file:t3_bulky_stall | 34/2000 | 1.70 [1.22, 2.37] | 14.94 |
| `0c794f821bc182ea` | t3core | file:t3_ghost_heavy | 52/2000 | 2.60 [1.99, 3.39] | 13.25 |
| `0c794f821bc182ea` | t3core | file:t3_priority_heavy | 1353/2000 | 67.65 [65.57, 69.66] | 11.25 |
| `0c794f821bc182ea` | t3core | file:t3_no_weakness | 1982/2000 | 99.10 [98.58, 99.43] | 13.51 |
| `0c794f821bc182ea` | t3core | file:t3_physical_brutes | 384/2000 | 19.20 [17.53, 20.98] | 15.52 |
| `0c794f821bc182ea` | t3core | file:t3_ohko_gamble | 1238/2000 | 61.90 [59.75, 64.00] | 15.78 |
| `0c794f821bc182ea` | t3core | file:t3_fire_electric | 1409/2000 | 70.45 [68.41, 72.41] | 11.02 |
| `0c794f821bc182ea` | t3core | file:t3_fighting_heavy | 1809/2000 | 90.45 [89.08, 91.66] | 11.89 |
| `0c794f821bc182ea` | t3core | file:t3_fast_physical | 929/2000 | 46.45 [44.27, 48.64] | 13.87 |
| `0c794f821bc182ea` | t3core | file:t3_legend_mixed | 3/2000 | 0.15 [0.05, 0.44] | 12.33 |
| `0c794f821bc182ea` | t3core | file:t3_fixed_damage | 746/2000 | 37.30 [35.21, 39.44] | 11.64 |
| `0c794f821bc182ea` | t3core | file:t3_legend_mixed_d1 | 6/2000 | 0.30 [0.14, 0.65] | 14.33 |
| `0c794f821bc182ea` | stretch | file:t3_dpp_ou_bulky | 1023/2000 | 51.15 [48.96, 53.34] | 11.08 |
| `0c794f821bc182ea` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0c794f821bc182ea` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0c794f821bc182ea` | adv | file:t3_adv_r1_881 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0c794f821bc182ea` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0c794f821bc182ea` | adv | file:t3_adv_r2_827 | 20/2000 | 1.00 [0.65, 1.54] | 13.20 |
| `0c794f821bc182ea` | adv | file:t3_adv_r2_858 | 20/2000 | 1.00 [0.65, 1.54] | 13.20 |
| `0c794f821bc182ea` | adv | file:t3_adv_r3_847 | 43/2000 | 2.15 [1.60, 2.88] | 13.42 |
| `0c794f821bc182ea` | adv | file:t3_adv_r3_934 | 43/2000 | 2.15 [1.60, 2.88] | 13.42 |
| `e96a4919c79cee4d` | t1 | public | 44931/50000 | 89.86 [89.59, 90.12] | 12.28 |
| `e96a4919c79cee4d` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.91 |
| `e96a4919c79cee4d` | t1 | patient | 49837/50000 | 99.67 [99.62, 99.72] | 15.54 |
| `e96a4919c79cee4d` | t2 | offensive | 1761/2000 | 88.05 [86.55, 89.40] | 11.92 |
| `e96a4919c79cee4d` | t2 | defensive | 1788/2000 | 89.40 [87.97, 90.67] | 12.65 |
| `e96a4919c79cee4d` | t2 | speed | 1841/2000 | 92.05 [90.78, 93.16] | 12.43 |
| `e96a4919c79cee4d` | t2 | status | 1831/2000 | 91.55 [90.25, 92.69] | 12.34 |
| `e96a4919c79cee4d` | t2 | policy | 741/2000 | 37.05 [34.96, 39.19] | 11.91 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_public_a | 1669/2000 | 83.45 [81.76, 85.01] | 12.46 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_public_b | 1761/2000 | 88.05 [86.55, 89.40] | 11.88 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_public_c | 1855/2000 | 92.75 [91.53, 93.81] | 11.84 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_public_d1 | 1809/2000 | 90.45 [89.08, 91.66] | 11.92 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_aggressive_a | 1979/2000 | 98.95 [98.40, 99.31] | 9.62 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.98 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_patient_a | 1870/2000 | 93.50 [92.33, 94.50] | 14.83 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_patient_b | 1883/2000 | 94.15 [93.03, 95.10] | 14.67 |
| `e96a4919c79cee4d` | t3core | file:t3_cyn_giratina | 1124/2000 | 56.20 [54.02, 58.36] | 11.96 |
| `e96a4919c79cee4d` | t3core | file:t3_dpp_ou_offense | 45/2000 | 2.25 [1.69, 3.00] | 12.64 |
| `e96a4919c79cee4d` | t3core | file:t3_dpp_ou_offense_d1 | 752/2000 | 37.60 [35.50, 39.74] | 15.54 |
| `e96a4919c79cee4d` | t3core | file:t3_mono_dragon | 466/2000 | 23.30 [21.50, 25.20] | 12.47 |
| `e96a4919c79cee4d` | t3core | file:t3_mono_dragon_aggr | 495/2000 | 24.75 [22.91, 26.69] | 12.60 |
| `e96a4919c79cee4d` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `e96a4919c79cee4d` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - |
| `e96a4919c79cee4d` | t3core | file:t3_bulky_stall | 52/2000 | 2.60 [1.99, 3.39] | 15.46 |
| `e96a4919c79cee4d` | t3core | file:t3_ghost_heavy | 70/2000 | 3.50 [2.78, 4.40] | 14.31 |
| `e96a4919c79cee4d` | t3core | file:t3_priority_heavy | 1472/2000 | 73.60 [71.62, 75.49] | 10.75 |
| `e96a4919c79cee4d` | t3core | file:t3_no_weakness | 1979/2000 | 98.95 [98.40, 99.31] | 13.58 |
| `e96a4919c79cee4d` | t3core | file:t3_physical_brutes | 453/2000 | 22.65 [20.87, 24.54] | 14.58 |
| `e96a4919c79cee4d` | t3core | file:t3_ohko_gamble | 1255/2000 | 62.75 [60.61, 64.84] | 15.74 |
| `e96a4919c79cee4d` | t3core | file:t3_fire_electric | 1442/2000 | 72.10 [70.09, 74.02] | 11.26 |
| `e96a4919c79cee4d` | t3core | file:t3_fighting_heavy | 1809/2000 | 90.45 [89.08, 91.66] | 11.89 |
| `e96a4919c79cee4d` | t3core | file:t3_fast_physical | 903/2000 | 45.15 [42.98, 47.34] | 14.36 |
| `e96a4919c79cee4d` | t3core | file:t3_legend_mixed | 26/2000 | 1.30 [0.89, 1.90] | 13.73 |
| `e96a4919c79cee4d` | t3core | file:t3_fixed_damage | 718/2000 | 35.90 [33.83, 38.03] | 11.47 |
| `e96a4919c79cee4d` | t3core | file:t3_legend_mixed_d1 | 35/2000 | 1.75 [1.26, 2.42] | 14.37 |
| `e96a4919c79cee4d` | stretch | file:t3_dpp_ou_bulky | 1252/2000 | 62.60 [60.46, 64.69] | 10.46 |
| `e96a4919c79cee4d` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `e96a4919c79cee4d` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `e96a4919c79cee4d` | adv | file:t3_adv_r1_881 | 7/2000 | 0.35 [0.17, 0.72] | 16.29 |
| `e96a4919c79cee4d` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `e96a4919c79cee4d` | adv | file:t3_adv_r2_827 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `e96a4919c79cee4d` | adv | file:t3_adv_r2_858 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `e96a4919c79cee4d` | adv | file:t3_adv_r3_847 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `e96a4919c79cee4d` | adv | file:t3_adv_r3_934 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `8fee6bbe79658b99` | t1 | public | 44894/50000 | 89.79 [89.52, 90.05] | 12.28 |
| `8fee6bbe79658b99` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.91 |
| `8fee6bbe79658b99` | t1 | patient | 49837/50000 | 99.67 [99.62, 99.72] | 15.54 |
| `8fee6bbe79658b99` | t2 | offensive | 1761/2000 | 88.05 [86.55, 89.40] | 11.92 |
| `8fee6bbe79658b99` | t2 | defensive | 1785/2000 | 89.25 [87.82, 90.53] | 12.65 |
| `8fee6bbe79658b99` | t2 | speed | 1841/2000 | 92.05 [90.78, 93.16] | 12.43 |
| `8fee6bbe79658b99` | t2 | status | 1831/2000 | 91.55 [90.25, 92.69] | 12.33 |
| `8fee6bbe79658b99` | t2 | policy | 738/2000 | 36.90 [34.81, 39.04] | 11.90 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_public_a | 1670/2000 | 83.50 [81.81, 85.06] | 12.46 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_public_b | 1761/2000 | 88.05 [86.55, 89.40] | 11.88 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_public_c | 1855/2000 | 92.75 [91.53, 93.81] | 11.84 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_public_d1 | 1809/2000 | 90.45 [89.08, 91.66] | 11.92 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_aggressive_a | 1979/2000 | 98.95 [98.40, 99.31] | 9.62 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.98 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_patient_a | 1870/2000 | 93.50 [92.33, 94.50] | 14.83 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_patient_b | 1883/2000 | 94.15 [93.03, 95.10] | 14.67 |
| `8fee6bbe79658b99` | t3core | file:t3_cyn_giratina | 1123/2000 | 56.15 [53.97, 58.31] | 11.96 |
| `8fee6bbe79658b99` | t3core | file:t3_dpp_ou_offense | 45/2000 | 2.25 [1.69, 3.00] | 12.64 |
| `8fee6bbe79658b99` | t3core | file:t3_dpp_ou_offense_d1 | 752/2000 | 37.60 [35.50, 39.74] | 15.55 |
| `8fee6bbe79658b99` | t3core | file:t3_mono_dragon | 473/2000 | 23.65 [21.84, 25.56] | 12.49 |
| `8fee6bbe79658b99` | t3core | file:t3_mono_dragon_aggr | 495/2000 | 24.75 [22.91, 26.69] | 12.60 |
| `8fee6bbe79658b99` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `8fee6bbe79658b99` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - |
| `8fee6bbe79658b99` | t3core | file:t3_bulky_stall | 51/2000 | 2.55 [1.94, 3.34] | 15.41 |
| `8fee6bbe79658b99` | t3core | file:t3_ghost_heavy | 70/2000 | 3.50 [2.78, 4.40] | 14.31 |
| `8fee6bbe79658b99` | t3core | file:t3_priority_heavy | 1472/2000 | 73.60 [71.62, 75.49] | 10.75 |
| `8fee6bbe79658b99` | t3core | file:t3_no_weakness | 1979/2000 | 98.95 [98.40, 99.31] | 13.58 |
| `8fee6bbe79658b99` | t3core | file:t3_physical_brutes | 453/2000 | 22.65 [20.87, 24.54] | 14.58 |
| `8fee6bbe79658b99` | t3core | file:t3_ohko_gamble | 1255/2000 | 62.75 [60.61, 64.84] | 15.74 |
| `8fee6bbe79658b99` | t3core | file:t3_fire_electric | 1442/2000 | 72.10 [70.09, 74.02] | 11.26 |
| `8fee6bbe79658b99` | t3core | file:t3_fighting_heavy | 1809/2000 | 90.45 [89.08, 91.66] | 11.89 |
| `8fee6bbe79658b99` | t3core | file:t3_fast_physical | 903/2000 | 45.15 [42.98, 47.34] | 14.36 |
| `8fee6bbe79658b99` | t3core | file:t3_legend_mixed | 23/2000 | 1.15 [0.77, 1.72] | 13.43 |
| `8fee6bbe79658b99` | t3core | file:t3_fixed_damage | 718/2000 | 35.90 [33.83, 38.03] | 11.47 |
| `8fee6bbe79658b99` | t3core | file:t3_legend_mixed_d1 | 37/2000 | 1.85 [1.35, 2.54] | 14.54 |
| `8fee6bbe79658b99` | stretch | file:t3_dpp_ou_bulky | 1252/2000 | 62.60 [60.46, 64.69] | 10.46 |
| `8fee6bbe79658b99` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `8fee6bbe79658b99` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `8fee6bbe79658b99` | adv | file:t3_adv_r1_881 | 7/2000 | 0.35 [0.17, 0.72] | 16.29 |
| `8fee6bbe79658b99` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `8fee6bbe79658b99` | adv | file:t3_adv_r2_827 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `8fee6bbe79658b99` | adv | file:t3_adv_r2_858 | 20/2000 | 1.00 [0.65, 1.54] | 13.55 |
| `8fee6bbe79658b99` | adv | file:t3_adv_r3_847 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `8fee6bbe79658b99` | adv | file:t3_adv_r3_934 | 58/2000 | 2.90 [2.25, 3.73] | 14.26 |
| `85b34023d2756e64` | t1 | public | 35405/50000 | 70.81 [70.41, 71.21] | 13.69 |
| `85b34023d2756e64` | t1 | aggressive | 49589/50000 | 99.18 [99.09, 99.25] | 10.89 |
| `85b34023d2756e64` | t1 | patient | 47407/50000 | 94.81 [94.62, 95.00] | 16.24 |
| `85b34023d2756e64` | t2 | offensive | 1198/2000 | 59.90 [57.74, 62.03] | 12.40 |
| `85b34023d2756e64` | t2 | defensive | 1481/2000 | 74.05 [72.08, 75.92] | 14.49 |
| `85b34023d2756e64` | t2 | speed | 1498/2000 | 74.90 [72.95, 76.75] | 13.89 |
| `85b34023d2756e64` | t2 | status | 1401/2000 | 70.05 [68.01, 72.02] | 13.96 |
| `85b34023d2756e64` | t2 | policy | 425/2000 | 21.25 [19.51, 23.10] | 13.06 |
| `85b34023d2756e64` | t3core | file:t3_cyn_public_a | 754/2000 | 37.70 [35.60, 39.85] | 12.91 |
| `85b34023d2756e64` | t3core | file:t3_cyn_public_b | 1357/2000 | 67.85 [65.77, 69.86] | 12.80 |
| `85b34023d2756e64` | t3core | file:t3_cyn_public_c | 1209/2000 | 60.45 [58.29, 62.57] | 12.98 |
| `85b34023d2756e64` | t3core | file:t3_cyn_public_d1 | 1416/2000 | 70.80 [68.77, 72.75] | 12.58 |
| `85b34023d2756e64` | t3core | file:t3_cyn_aggressive_a | 1940/2000 | 97.00 [96.16, 97.66] | 11.15 |
| `85b34023d2756e64` | t3core | file:t3_cyn_aggressive_b | 1974/2000 | 98.70 [98.10, 99.11] | 10.75 |
| `85b34023d2756e64` | t3core | file:t3_cyn_patient_a | 1482/2000 | 74.10 [72.14, 75.97] | 16.20 |
| `85b34023d2756e64` | t3core | file:t3_cyn_patient_b | 1441/2000 | 72.05 [70.04, 73.97] | 16.25 |
| `85b34023d2756e64` | t3core | file:t3_cyn_giratina | 797/2000 | 39.85 [37.73, 42.01] | 12.28 |
| `85b34023d2756e64` | t3core | file:t3_dpp_ou_offense | 1/2000 | 0.05 [0.01, 0.28] | 11.00 |
| `85b34023d2756e64` | t3core | file:t3_dpp_ou_offense_d1 | 7/2000 | 0.35 [0.17, 0.72] | 12.14 |
| `85b34023d2756e64` | t3core | file:t3_mono_dragon | 789/2000 | 39.45 [37.33, 41.61] | 11.67 |
| `85b34023d2756e64` | t3core | file:t3_mono_dragon_aggr | 1055/2000 | 52.75 [50.56, 54.93] | 11.05 |
| `85b34023d2756e64` | t3core | file:t3_mono_steel | 1818/2000 | 90.90 [89.56, 92.08] | 10.23 |
| `85b34023d2756e64` | t3core | file:t3_fast_special | 2/2000 | 0.10 [0.03, 0.36] | 9.00 |
| `85b34023d2756e64` | t3core | file:t3_bulky_stall | 14/2000 | 0.70 [0.42, 1.17] | 15.43 |
| `85b34023d2756e64` | t3core | file:t3_ghost_heavy | 124/2000 | 6.20 [5.22, 7.34] | 14.84 |
| `85b34023d2756e64` | t3core | file:t3_priority_heavy | 991/2000 | 49.55 [47.36, 51.74] | 11.13 |
| `85b34023d2756e64` | t3core | file:t3_no_weakness | 1682/2000 | 84.10 [82.43, 85.64] | 14.86 |
| `85b34023d2756e64` | t3core | file:t3_physical_brutes | 685/2000 | 34.25 [32.20, 36.36] | 13.99 |
| `85b34023d2756e64` | t3core | file:t3_ohko_gamble | 1379/2000 | 68.95 [66.89, 70.94] | 13.18 |
| `85b34023d2756e64` | t3core | file:t3_fire_electric | 1002/2000 | 50.10 [47.91, 52.29] | 13.49 |
| `85b34023d2756e64` | t3core | file:t3_fighting_heavy | 1555/2000 | 77.75 [75.87, 79.52] | 10.89 |
| `85b34023d2756e64` | t3core | file:t3_fast_physical | 12/2000 | 0.60 [0.34, 1.05] | 14.92 |
| `85b34023d2756e64` | t3core | file:t3_legend_mixed | 13/2000 | 0.65 [0.38, 1.11] | 13.85 |
| `85b34023d2756e64` | t3core | file:t3_fixed_damage | 890/2000 | 44.50 [42.33, 46.69] | 12.98 |
| `85b34023d2756e64` | t3core | file:t3_legend_mixed_d1 | 22/2000 | 1.10 [0.73, 1.66] | 14.77 |
| `85b34023d2756e64` | stretch | file:t3_dpp_ou_bulky | 105/2000 | 5.25 [4.36, 6.32] | 14.13 |
| `85b34023d2756e64` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `85b34023d2756e64` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `85b34023d2756e64` | adv | file:t3_adv_r1_881 | 1547/2000 | 77.35 [75.46, 79.13] | 11.64 |
| `85b34023d2756e64` | adv | file:t3_adv_r1_942 | 1002/2000 | 50.10 [47.91, 52.29] | 10.62 |
| `85b34023d2756e64` | adv | file:t3_adv_r2_827 | 485/2000 | 24.25 [22.42, 26.18] | 16.58 |
| `85b34023d2756e64` | adv | file:t3_adv_r2_858 | 485/2000 | 24.25 [22.42, 26.18] | 16.58 |
| `85b34023d2756e64` | adv | file:t3_adv_r3_847 | 810/2000 | 40.50 [38.37, 42.67] | 11.97 |
| `85b34023d2756e64` | adv | file:t3_adv_r3_934 | 810/2000 | 40.50 [38.37, 42.67] | 11.97 |
| `0dc6e70ef1bf0935` | t1 | public | 42617/50000 | 85.23 [84.92, 85.54] | 12.46 |
| `0dc6e70ef1bf0935` | t1 | aggressive | 49992/50000 | 99.98 [99.97, 99.99] | 8.65 |
| `0dc6e70ef1bf0935` | t1 | patient | 49848/50000 | 99.70 [99.64, 99.74] | 16.05 |
| `0dc6e70ef1bf0935` | t2 | offensive | 1606/2000 | 80.30 [78.50, 81.98] | 11.94 |
| `0dc6e70ef1bf0935` | t2 | defensive | 1683/2000 | 84.15 [82.48, 85.68] | 12.91 |
| `0dc6e70ef1bf0935` | t2 | speed | 1723/2000 | 86.15 [84.57, 87.59] | 12.63 |
| `0dc6e70ef1bf0935` | t2 | status | 1803/2000 | 90.15 [88.77, 91.38] | 12.57 |
| `0dc6e70ef1bf0935` | t2 | policy | 712/2000 | 35.60 [33.53, 37.72] | 12.21 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_a | 1424/2000 | 71.20 [69.18, 73.14] | 12.42 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_b | 1628/2000 | 81.40 [79.64, 83.04] | 11.93 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_c | 1785/2000 | 89.25 [87.82, 90.53] | 12.10 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_d1 | 1618/2000 | 80.90 [79.12, 82.56] | 11.84 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_aggressive_a | 1977/2000 | 98.85 [98.28, 99.23] | 9.87 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_aggressive_b | 1998/2000 | 99.90 [99.64, 99.97] | 8.95 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_patient_a | 1849/2000 | 92.45 [91.21, 93.53] | 14.59 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_patient_b | 1864/2000 | 93.20 [92.01, 94.22] | 14.54 |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_giratina | 1102/2000 | 55.10 [52.91, 57.27] | 12.35 |
| `0dc6e70ef1bf0935` | t3core | file:t3_dpp_ou_offense | 11/2000 | 0.55 [0.31, 0.98] | 11.27 |
| `0dc6e70ef1bf0935` | t3core | file:t3_dpp_ou_offense_d1 | 43/2000 | 2.15 [1.60, 2.88] | 11.65 |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_dragon | 199/2000 | 9.95 [8.71, 11.34] | 11.95 |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_dragon_aggr | 170/2000 | 8.50 [7.36, 9.80] | 12.85 |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.91 |
| `0dc6e70ef1bf0935` | t3core | file:t3_fast_special | 2/2000 | 0.10 [0.03, 0.36] | 13.00 |
| `0dc6e70ef1bf0935` | t3core | file:t3_bulky_stall | 8/2000 | 0.40 [0.20, 0.79] | 14.62 |
| `0dc6e70ef1bf0935` | t3core | file:t3_ghost_heavy | 137/2000 | 6.85 [5.82, 8.04] | 14.55 |
| `0dc6e70ef1bf0935` | t3core | file:t3_priority_heavy | 1389/2000 | 69.45 [67.40, 71.43] | 11.34 |
| `0dc6e70ef1bf0935` | t3core | file:t3_no_weakness | 1934/2000 | 96.70 [95.82, 97.40] | 13.60 |
| `0dc6e70ef1bf0935` | t3core | file:t3_physical_brutes | 433/2000 | 21.65 [19.90, 23.51] | 14.08 |
| `0dc6e70ef1bf0935` | t3core | file:t3_ohko_gamble | 1035/2000 | 51.75 [49.56, 53.93] | 15.71 |
| `0dc6e70ef1bf0935` | t3core | file:t3_fire_electric | 1418/2000 | 70.90 [68.87, 72.85] | 11.29 |
| `0dc6e70ef1bf0935` | t3core | file:t3_fighting_heavy | 1802/2000 | 90.10 [88.71, 91.33] | 11.29 |
| `0dc6e70ef1bf0935` | t3core | file:t3_fast_physical | 651/2000 | 32.55 [30.53, 34.64] | 13.87 |
| `0dc6e70ef1bf0935` | t3core | file:t3_legend_mixed | 65/2000 | 3.25 [2.56, 4.12] | 14.92 |
| `0dc6e70ef1bf0935` | t3core | file:t3_fixed_damage | 691/2000 | 34.55 [32.50, 36.66] | 11.25 |
| `0dc6e70ef1bf0935` | t3core | file:t3_legend_mixed_d1 | 66/2000 | 3.30 [2.60, 4.18] | 15.15 |
| `0dc6e70ef1bf0935` | stretch | file:t3_dpp_ou_bulky | 1151/2000 | 57.55 [55.37, 59.70] | 10.30 |
| `0dc6e70ef1bf0935` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0dc6e70ef1bf0935` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r1_881 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r1_942 | 0/2000 | 0.00 [0.00, 0.19] | - |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r2_827 | 5/2000 | 0.25 [0.11, 0.58] | 11.60 |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r2_858 | 5/2000 | 0.25 [0.11, 0.58] | 11.60 |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r3_847 | 44/2000 | 2.20 [1.64, 2.94] | 14.32 |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r3_934 | 44/2000 | 2.20 [1.64, 2.94] | 14.32 |

## 3. Paired comparisons (shared seeds; SE from per-seed differences)

Tie rule: a team is tied with the leader if the gap is <= 1 paired SE of that gap. L-SE is the SE of the per-seed average over the 3 Tier-1 variants (50,000 seeds); R-SE combines the L, T2 and T3core paired SEs as independent components.

### Pick rule: best_L (metric L; leader `e96a4919c79cee4d`)

| Team | metric % | gap to leader (pp) | paired SE (pp) | tied | turns in wins |
|---|---|---|---|---|---|
| `521380d562db258d` | 96.487 | +0.020 | 0.004 | no | 12.242 |
| `32d8cf3649a271c4` | 96.463 | +0.044 | 0.010 | no | 12.242 |
| `0c794f821bc182ea` | 96.404 | +0.103 | 0.010 | no | 12.274 |
| `e96a4919c79cee4d` | 96.507 | +0.000 | 0.000 | yes | 12.242 |
| `8fee6bbe79658b99` | 96.482 | +0.025 | 0.004 | no | 12.242 |

### Pick rule: best_R (metric R; leader `e96a4919c79cee4d`)

| Team | metric % | gap to leader (pp) | paired SE (pp) | tied | turns in wins |
|---|---|---|---|---|---|
| `521380d562db258d` | 86.098 | +0.022 | 0.005 | no | 12.242 |
| `e96a4919c79cee4d` | 86.120 | +0.000 | 0.000 | yes | 12.242 |
| `8fee6bbe79658b99` | 86.092 | +0.028 | 0.009 | no | 12.242 |

### Best L `e96a4919c79cee4d` vs reference_old_best `0dc6e70ef1bf0935` (paired, shared seeds)

| Comparison | diff (pp) | paired SE (pp) | z |
|---|---|---|---|
| public | +4.628 | 0.148 | +31.30 |
| aggressive | +0.000 | 0.000 | n/a (no discordant seeds) |
| patient | -0.022 | 0.032 | -0.69 |
| **L (mean of 3)** | **+1.535** | 0.050 | **+30.42** |

## 4. The three picks (rule applied as written)

Rule: eligible = each Tier-1 variant >= 75% and complete data; leader = highest metric in the group; tied = within 1 paired SE of the leader; winner = tied team with the lower mean turns in wins (T1). Gate applies to eligibility.

- **submission/team.json (best L): `e96a4919c79cee4d`**, L = 96.507%. Tied set = ['e96a4919c79cee4d']. Next best `521380d562db258d` is 0.020 pp lower (paired SE 0.004), so it is not tied.
- **submission/team_allrounder.json (best R): `e96a4919c79cee4d`**, R = 86.120. This is the same team as best L; the file is written anyway, as the brief requires.
- **submission/team_no_slaking.json: NOT WRITTEN.** The only no_slaking candidate `85b34023d2756e64` FAILS the Tier-1 gate (public 70.81%, patient 94.81%, aggressive 99.18%), so under the fixed rule the group has no eligible team. Its L (88.27%) and R (74.75%) are reported above for the record only.

## 5. Validator (official vendor engine/validator.py)

```
[validate] candidate 521380d562db258d: LEGAL cost=40/40 errors=[]
[validate] candidate 32d8cf3649a271c4: LEGAL cost=40/40 errors=[]
[validate] candidate 0c794f821bc182ea: LEGAL cost=40/40 errors=[]
[validate] candidate e96a4919c79cee4d: LEGAL cost=40/40 errors=[]
[validate] candidate 8fee6bbe79658b99: LEGAL cost=40/40 errors=[]
[validate] candidate 85b34023d2756e64: LEGAL cost=40/40 errors=[]
[validate] candidate 0dc6e70ef1bf0935: LEGAL cost=40/40 errors=[]
[validate] submission/team.json: LEGAL cost=40/40 errors=[] matches candidate hash e96a4919c79cee4d: True
[validate] submission/team_allrounder.json: LEGAL cost=40/40 errors=[] matches candidate hash e96a4919c79cee4d: True
```

## 6. Runs, battles, Actions minutes

| Part | Actions run | Battles (new in store) | Actions minutes | Queue job |
|---|---|---|---|---|
| Tier 1 (3 variants x 50,000 x 7 teams) | 46749463999 (official_S3_verify_t1) | 1,050,000 | 639.27 | 1201212936-269830 |
| T2 + T3core + stretch + adv (41 configs x 2,000 x 7 teams) | 46757584140 (official_S3_verify_rest) | 574,000 | 389.95 | 1201212936-a6237c |
| **Total** | | **1,624,000** | **1,029.22** | |

Seed overlap check: the collector reported `new` = battles for both runs, so no (team, label, seed) key already existed in the store (the S2 engine-check rows at 20,000,000..20,000,009 did not overlap any key of these runs).

Every (team, label) cell: exactly N rows (308 cells; 50,000 for Tier 1, 2,000 otherwise).

## 7. Reproduce

```
python3 tools/verify_final_v2.py plan
python3 tools/verify_final_v2.py run --part t1     # Actions, resumable
python3 tools/verify_final_v2.py run --part rest   # Actions, resumable
python3 tools/verify_final_v2.py stats            # writes checkpoints/S3_verify/stats.json
python3 tools/verify_final_v2.py select           # writes submission/*.json, checkpoints/S3_verify/select.json
python3 tools/verify_final_v2.py validate
tools/verify_vendor.sh
```

## 8. Notes and deviations

- The brief asked for `reports/FINAL_v2.md`; it is written here as the orchestrator confirmed.
- Gate applied as eligibility (the brief lists it as a gate; it is applied to eligibility in `select`). It only bites on the no_slaking team.
- Paired SE for L: SE of the per-seed average of the three Tier-1 win indicators over 50,000 seeds. Equivalent in expectation to the root-sum-square of the three per-variant paired SEs divided by 3.
- Adversary pairs `t3_adv_r2_827`/`r2_858` and `r3_847`/`r3_934` differ in one move each (`water-pulse` vs `shock-wave`, `zen-headbutt` vs `confusion`). Their per-seed outcomes are identical on all 2,000 seeds, for both `85b34023d2756e64` and `0dc6e70ef1bf0935` (checked from the store). The cause is not investigated here; it suggests the swapped move is never chosen in these battles.

## Orchestrator note (2026-12-01): `submission/team_no_slaking.json`
The verifier correctly left this file unwritten, because the only Slaking-free candidate (`85b34023d2756e64`) fails the Tier-1 ≥ 75% gate (public 70.81%). The gate decides which teams qualify for the main submission. The user also asked for a fallback in case Slaking is banned or fixed, so the orchestrator wrote `submission/team_no_slaking.json` = `85b34023d2756e64`.
- It is LEGAL (vendor validator), cost 40.
- Holdout L 88.27 (public 70.81, aggressive 99.18, patient 94.81), R 74.75.
- Its team_name states that it fails the public gate. Its fatal case is a Garchomp lead (about 11% in search).
