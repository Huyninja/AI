# Two-stage coach evaluation

The promotion criterion was **unmet** across 768 paired cases from 48 starts. Promotion requires a strictly positive survival gain and lower confidence bound against each comparison policy.

| Two-stage compared with | Survival gain (pp) | 95% interval (pp) |
|---|---:|---:|
| fixed | +1.30 | [-0.26, +4.17] |
| opening | -0.13 | [-0.39, +0.00] |

The intervals use 10,000 paired bootstrap draws with seed 5101. Each draw resamples whole starts within each family and retains every seed from each selected start. Bounds are the 2.5th and 97.5th percentiles.

## Cutoff outcomes

| Policy | Survived / cases | Survival | Mean HP | Mean gold | Mean observed place | Placement missing | Observed place × count |
|---|---:|---:|---:|---:|---:|---:|---|
| keep_free | 198 / 768 | 25.78% | 1.06 | 84.46 | 5.43 | 196 | 1 × 2, 2 × 20, 3 × 44, 4 × 109, 5 × 128, 6 × 104, 7 × 90, 8 × 75 |
| keep_now | 218 / 768 | 28.39% | 2.21 | 69.39 | 5.37 | 216 | 1 × 2, 2 × 24, 3 × 46, 4 × 109, 5 × 117, 6 × 94, 7 × 87, 8 × 73 |
| keep_later | 210 / 768 | 27.34% | 2.12 | 67.88 | 5.36 | 208 | 1 × 2, 2 × 25, 3 × 46, 4 × 111, 5 × 120, 6 × 97, 7 × 85, 8 × 74 |
| switch_free | 237 / 768 | 30.86% | 2.41 | 86.80 | 5.29 | 235 | 1 × 2, 2 × 20, 3 × 47, 4 × 107, 5 × 126, 6 × 96, 7 × 75, 8 × 60 |
| switch_now | 257 / 768 | 33.46% | 3.35 | 75.96 | 5.24 | 255 | 1 × 2, 2 × 24, 3 × 49, 4 × 110, 5 × 110, 6 × 86, 7 × 73, 8 × 59 |
| switch_later | 256 / 768 | 33.33% | 3.44 | 76.30 | 5.24 | 254 | 1 × 2, 2 × 25, 3 × 50, 4 × 103, 5 × 115, 6 × 88, 7 × 71, 8 × 60 |
| fixed | 257 / 768 | 33.46% | 3.35 | 75.96 | 5.24 | 255 | 1 × 2, 2 × 24, 3 × 49, 4 × 110, 5 × 110, 6 × 86, 7 × 73, 8 × 59 |
| v1 | 261 / 768 | 33.98% | 3.60 | 83.62 | 5.31 | 259 | 1 × 2, 2 × 20, 3 × 48, 4 × 99, 5 × 115, 6 × 90, 7 × 75, 8 × 60 |
| opening | 268 / 768 | 34.90% | 3.86 | 77.14 | 5.25 | 266 | 1 × 2, 2 × 24, 3 × 49, 4 × 104, 5 × 106, 6 × 85, 7 × 73, 8 × 59 |
| two_stage | 267 / 768 | 34.77% | 3.80 | 76.97 | 5.25 | 265 | 1 × 2, 2 × 24, 3 × 48, 4 × 105, 5 × 107, 6 × 85, 7 × 73, 8 × 59 |

## Paired survival outcomes

Triples give the counts favoring the two-stage policy, favoring the comparison policy, and tied, in that order. Each start is counted once using its net gain across paired seeds.

| Two-stage compared with | Survival gain (pp) | Cases | Starts |
|---|---:|---:|---:|
| keep_free | +8.98 | 73 / 4 / 691 | 15 / 2 / 31 |
| keep_now | +6.38 | 51 / 2 / 715 | 9 / 1 / 38 |
| keep_later | +7.42 | 61 / 4 / 703 | 12 / 1 / 35 |
| switch_free | +3.91 | 34 / 4 / 730 | 8 / 2 / 38 |
| switch_now | +1.30 | 12 / 2 / 754 | 1 / 1 / 46 |
| switch_later | +1.43 | 17 / 6 / 745 | 5 / 2 / 41 |
| fixed | +1.30 | 12 / 2 / 754 | 1 / 1 / 46 |
| v1 | +0.78 | 10 / 4 / 754 | 3 / 2 / 43 |
| opening | -0.13 | 0 / 1 / 767 | 0 / 1 / 47 |

## Stage 5-1 and subgroup results

The two-stage policy reached 5-1 in 684 cases, changed the continuation in 25, and changed the first action in 25. Conditional rows compare all policies on the same cases selected by the two-stage trajectory.

| Group | Starts | Cases | Reached / changed / first action changed | Two-stage survival | Gain vs fixed (pp) | Gain vs opening (pp) | Cases vs fixed | Cases vs opening | Starts vs fixed | Starts vs opening |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5-1 · reached | 48 | 684 | 684 / 25 / 25 | 267 / 684 (39.04%) | +1.46 | -0.15 | 12 / 2 / 670 | 0 / 1 / 683 | 1 / 1 / 46 | 0 / 1 / 47 |
| 5-1 · changed | 7 | 25 | 25 / 25 / 25 | 2 / 25 (8.00%) | -4.00 | -4.00 | 0 / 1 / 24 | 0 / 1 / 24 | 0 / 1 / 6 | 0 / 1 / 6 |
| Kind · new-combination | 16 | 256 | 216 / 11 / 11 | 56 / 256 (21.88%) | +0.00 | +0.00 | 0 / 0 / 256 | 0 / 0 / 256 | 0 / 0 / 16 | 0 / 0 / 16 |
| Kind · new-example | 32 | 512 | 468 / 14 / 14 | 211 / 512 (41.21%) | +1.95 | -0.20 | 12 / 2 / 498 | 0 / 1 / 511 | 1 / 1 / 30 | 0 / 1 / 31 |
| Family · healthy-finish-pair | 4 | 64 | 64 / 0 / 0 | 28 / 64 (43.75%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · healthy-keep-or-pivot | 4 | 64 | 64 / 0 / 0 | 46 / 64 (71.88%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · healthy-roll-for-copy | 4 | 64 | 64 / 2 / 2 | 48 / 64 (75.00%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · healthy-save-threshold | 4 | 64 | 64 / 0 / 0 | 13 / 64 (20.31%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · low-hp-finish-pair | 4 | 64 | 52 / 1 / 1 | 9 / 64 (14.06%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · low-hp-keep-or-pivot | 4 | 64 | 38 / 10 / 10 | 0 / 64 (0.00%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · low-hp-roll-for-copy | 4 | 64 | 53 / 10 / 10 | 4 / 64 (6.25%) | -1.56 | -1.56 | 0 / 1 / 63 | 0 / 1 / 63 | 0 / 1 / 3 | 0 / 1 / 3 |
| Family · low-hp-save-threshold | 4 | 64 | 29 / 0 / 0 | 0 / 64 (0.00%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · mid-finish-pair | 4 | 64 | 64 / 0 / 0 | 53 / 64 (82.81%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · mid-keep-or-pivot | 4 | 64 | 64 / 0 / 0 | 15 / 64 (23.44%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
| Family · mid-roll-for-copy | 4 | 64 | 64 / 1 / 1 | 25 / 64 (39.06%) | +17.19 | +0.00 | 12 / 1 / 51 | 0 / 0 / 64 | 1 / 0 / 3 | 0 / 0 / 4 |
| Family · mid-save-threshold | 4 | 64 | 64 / 1 / 1 | 26 / 64 (40.62%) | +0.00 | +0.00 | 0 / 0 / 64 | 0 / 0 / 64 | 0 / 0 / 4 | 0 / 0 / 4 |
