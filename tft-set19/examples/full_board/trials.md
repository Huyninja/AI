# Controlled trials at the eight-unit budget

Development replays on seeds 950000-950063, both seats, paired by seed, seat, opponent and rules profile. Each trial keeps the roster, stars, opponent and every other hex or item fixed and changes one thing. Not training data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.

Profiles: `flex-v2-board` (`42ae7bc869197b7e…`), `flex-v2-board-checked` (`2da335545803be6a…`).

**How to read this.**
- *Win rate*: a pair counts only when both builds resolve to win, loss or draw. Assumption-dependent, timeout and refused results are excluded with their reason, and each seed counts once among the paired seeds. For this metric, a draw (mutual elimination) counts as not a win. The p-value is a two-sided exact sign test on the eligible pairs where exactly one build wins.
- *Measured margin*: the trial board's surviving HP minus the opponent's, compared only where both fights have survivor data from a settled (or timed-out) fight. Margins from disputed fights are the baseline-assumption run and are reported apart, never used for a conclusion. A refused fight has no margin, not a zero.
- *Conclusion per cell*: a win-rate preference (p < 0.05), else a margin-only preference (a better margin in fights still lost is a *smaller loss*), else identical observed outcomes, else inconclusive on these seeds.
- *Recommendation*: needs the same direction from both seats under `flex-v2-board`, with no `flex-v2-board-checked` cell pointing the other way.

## belts_front_anchor: Belt holders only

Base `front_anchor, Belts on 2-star Taric/Annie`; variant `front_anchor, Belts on 1-star Karthus/Yunara`.

### Opponent `eight_back_carry`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1.0000 |
| `flex-v2-board` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1.0000 |
| `flex-v2-board-checked` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1.0000 |
| `flex-v2-board-checked` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1.0000 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | 3415.3 → 3343.1 | 40 / 24 / 0 | 0.0599 | 0 | none |
| `flex-v2-board` | red | 64 | 3410.6 → 3348.8 | 36 / 28 / 0 | 0.3817 | 0 | none |
| `flex-v2-board-checked` | blue | 64 | 3415.3 → 3343.1 | 40 / 24 / 0 | 0.0599 | 0 | none |
| `flex-v2-board-checked` | red | 64 | 3410.6 → 3348.8 | 36 / 28 / 0 | 0.3817 | 0 | none |

Per cell:
- `flex-v2-board` blue: identical observed outcomes on all 64 seeds; margins not separated: measured margin 3415.3 → 3343.1 on 64 pairs (variant higher 40, lower 24, p = 0.0599).
- `flex-v2-board` red: identical observed outcomes on all 64 seeds; margins not separated: measured margin 3410.6 → 3348.8 on 64 pairs (variant higher 36, lower 28, p = 0.3817).
- `flex-v2-board-checked` blue: identical observed outcomes on all 64 seeds; margins not separated: measured margin 3415.3 → 3343.1 on 64 pairs (variant higher 40, lower 24, p = 0.0599).
- `flex-v2-board-checked` red: identical observed outcomes on all 64 seeds; margins not separated: measured margin 3410.6 → 3348.8 on 64 pairs (variant higher 36, lower 28, p = 0.3817).

**Conclusion:** no recommendation against 'eight_back_carry' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063: identical observed outcomes on every seed, seat and profile; margins not separated.

### Opponent `front_anchor, Belts on 2-star Taric/Annie`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 32/32/0/0/0/0 | 25/39/0/0/0/0 | 64 / 64 | none | 23 / 30 | 2 / 9 | 0.0654 |
| `flex-v2-board` | red | 32/32/0/0/0/0 | 21/43/0/0/0/0 | 64 / 64 | none | 20 / 31 | 1 / 12 | 0.0034 |
| `flex-v2-board-checked` | blue | 29/27/0/0/8/0 | 22/35/0/0/7/0 | 51 / 64 | 2 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 1 × base assumption_dependent, variant win; 2 × base loss, variant assumption_dependent; 3 × base win, variant assumption_dependent | 21 / 25 | 0 / 5 | 0.0625 |
| `flex-v2-board-checked` | red | 27/29/0/0/8/0 | 18/38/0/0/8/0 | 51 / 64 | 3 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 2 × base loss, variant assumption_dependent; 3 × base win, variant assumption_dependent | 18 / 27 | 0 / 6 | 0.0312 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | 101.1 → -563.5 | 17 / 47 / 0 | 0.0002 | 0 | none |
| `flex-v2-board` | red | 64 | -101.1 → -619.3 | 27 / 37 / 0 | 0.2604 | 0 | none |
| `flex-v2-board-checked` | blue | 51 | 38.5 → -549.6 | 14 / 37 / 0 | 0.0018 | 13: 346.9 → -617.9, 3 / 10 | none |
| `flex-v2-board-checked` | red | 51 | -114.7 → -523.2 | 24 / 27 / 0 | 0.7798 | 13: -47.6 → -996.7, 3 / 10 | none |

Per cell:
- `flex-v2-board` blue: higher surviving-HP margin (the preferred build's results on those pairs: 24 wins, 23 losses) with front_anchor, Belts on 2-star Taric/Annie (margin only): measured margin 101.1 → -563.5 on 64 pairs (variant higher 17, lower 47, p = 0.0002); win rate not separated: wins 32 → 25 (64 of 64 pairs eligible; favour variant 2, favour base 9, p = 0.0654). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +7, +8, +9, +10, +11, +12, +13, +14, +15, +18, +19, +20, +22, +23, +25, +26, +27, +30, +32, +34, +35, +36, +37, +39, +41, +42, +44, +45, +46, +47, +48, +49, +51, +52, +53, +54, +56, +59, +60, +62, +63.
- `flex-v2-board` red: win-rate preference for front_anchor, Belts on 2-star Taric/Annie: wins 32 → 21 (64 of 64 pairs eligible; favour variant 1, favour base 12, p = 0.0034). Supporting seeds (950000+): +1, +15, +21, +24, +26, +29, +36, +41, +45, +52, +53, +58.
- `flex-v2-board-checked` blue: higher surviving-HP margin (the preferred build's results on those pairs: 18 wins, 19 losses) with front_anchor, Belts on 2-star Taric/Annie (margin only): measured margin 38.5 → -549.6 on 51 pairs (variant higher 14, lower 37, p = 0.0018); win rate not separated: wins 26 → 21 (51 of 64 pairs eligible; favour variant 0, favour base 5, p = 0.0625). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +7, +8, +9, +10, +13, +15, +18, +19, +20, +22, +23, +27, +30, +32, +34, +35, +41, +42, +44, +46, +47, +48, +49, +52, +53, +54, +56, +59, +60, +62, +63.
- `flex-v2-board-checked` red: win-rate preference for front_anchor, Belts on 2-star Taric/Annie: wins 24 → 18 (51 of 64 pairs eligible; favour variant 0, favour base 6, p = 0.0312). Supporting seeds (950000+): +15, +24, +26, +52, +53, +58.

**Conclusion:** prefer 'front_anchor, Belts on 2-star Taric/Annie' (Belt holders only differ; basis under `flex-v2-board`: blue: higher surviving-HP margin (the preferred build's results on those pairs: 24 wins, 23 losses) (margin only), red: win rate) against 'front_anchor, Belts on 2-star Taric/Annie' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063.
By cell: `flex-v2-board` blue: base higher surviving-HP margin (the preferred build's results on those pairs: 24 wins, 23 losses), margin only; `flex-v2-board` red: base win rate; `flex-v2-board-checked` blue: base higher surviving-HP margin (the preferred build's results on those pairs: 18 wins, 19 losses), margin only; `flex-v2-board-checked` red: base win rate.

## belts_back_carry: Belt holders only

Base `back_carry, Belts on 2-star Karthus/Yunara`; variant `back_carry, Belts on 1-star Taric/Annie`.

### Opponent `eight_front_anchor`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 1/63/0/0/0/0 | 64 / 64 | none | 0 / 63 | 1 / 0 | 1.0000 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/63/0/0/1/0 | 63 / 64 | 1 × base loss, variant assumption_dependent | 0 / 63 | 0 / 0 | 1.0000 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | -3410.6 → -2474.2 | 54 / 10 / 0 | <0.0001 | 0 | none |
| `flex-v2-board` | red | 64 | -3415.3 → -2472.1 | 59 / 5 / 0 | <0.0001 | 0 | none |
| `flex-v2-board-checked` | blue | 64 | -3410.6 → -2474.2 | 54 / 10 / 0 | <0.0001 | 0 | none |
| `flex-v2-board-checked` | red | 63 | -3417.9 → -2516.1 | 58 / 5 / 0 | <0.0001 | 1: -3249.6 → 301.6, 1 / 0 | none |

Per cell:
- `flex-v2-board` blue: identical outcomes on every seed; smaller loss with back_carry, Belts on 1-star Taric/Annie (margin only): measured margin -3410.6 → -2474.2 on 64 pairs (variant higher 54, lower 10, p < 0.0001); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +1, +2, +3, +4, +5, +6, +7, +8, +9, +10, +11, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +26, +27, +28, +30, +31, +33, +34, +35, +37, +38, +39, +40, +41, +42, +43, +44, +46, +47, +48, +49, +50, +52, +54, +55, +58, +59, +61, +62, +63.
- `flex-v2-board` red: higher surviving-HP margin (the preferred build's results on those pairs: 1 win, 58 losses) with back_carry, Belts on 1-star Taric/Annie (margin only): measured margin -3415.3 → -2472.1 on 64 pairs (variant higher 59, lower 5, p < 0.0001); win rate not separated: wins 0 → 1 (64 of 64 pairs eligible; favour variant 1, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +6, +7, +8, +9, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +27, +28, +29, +30, +31, +32, +33, +34, +35, +36, +37, +40, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +56, +57, +58, +59, +60, +61, +62, +63.
- `flex-v2-board-checked` blue: identical outcomes on every seed; smaller loss with back_carry, Belts on 1-star Taric/Annie (margin only): measured margin -3410.6 → -2474.2 on 64 pairs (variant higher 54, lower 10, p < 0.0001); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +1, +2, +3, +4, +5, +6, +7, +8, +9, +10, +11, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +26, +27, +28, +30, +31, +33, +34, +35, +37, +38, +39, +40, +41, +42, +43, +44, +46, +47, +48, +49, +50, +52, +54, +55, +58, +59, +61, +62, +63.
- `flex-v2-board-checked` red: smaller loss with back_carry, Belts on 1-star Taric/Annie (margin only): measured margin -3417.9 → -2516.1 on 63 pairs (variant higher 58, lower 5, p < 0.0001); win rate not separated: wins 0 → 0 (63 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +6, +7, +9, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +27, +28, +29, +30, +31, +32, +33, +34, +35, +36, +37, +40, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +56, +57, +58, +59, +60, +61, +62, +63.

**Conclusion:** prefer 'back_carry, Belts on 1-star Taric/Annie' (Belt holders only differ; basis under `flex-v2-board`: blue: smaller loss (margin only), red: higher surviving-HP margin (the preferred build's results on those pairs: 1 win, 58 losses) (margin only)) against 'eight_front_anchor' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063.
By cell: `flex-v2-board` blue: variant smaller loss, margin only; `flex-v2-board` red: variant higher surviving-HP margin (the preferred build's results on those pairs: 1 win, 58 losses), margin only; `flex-v2-board-checked` blue: variant smaller loss, margin only; `flex-v2-board-checked` red: variant smaller loss, margin only.

### Opponent `back_carry, Belts on 2-star Karthus/Yunara`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 36/28/0/0/0/0 | 64 / 64 | none | 29 / 19 | 7 / 9 | 0.8036 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 47/17/0/0/0/0 | 64 / 64 | none | 21 / 12 | 26 / 5 | 0.0002 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 27/18/0/0/19/0 | 26 / 64 | 8 × base assumption_dependent, variant assumption_dependent; 9 × base assumption_dependent, variant loss; 10 × base assumption_dependent, variant win; 6 × base loss, variant assumption_dependent; 5 × base win, variant assumption_dependent | 14 / 7 | 3 / 2 | 1.0000 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 39/10/0/0/15/0 | 30 / 64 | 8 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 14 × base assumption_dependent, variant win; 3 × base loss, variant assumption_dependent; 4 × base win, variant assumption_dependent | 12 / 5 | 13 / 0 | 0.0002 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | 192.4 → 271.9 | 30 / 33 / 1 | 0.8013 | 0 | none |
| `flex-v2-board` | red | 64 | -192.4 → 661.8 | 44 / 20 / 0 | 0.0037 | 0 | none |
| `flex-v2-board-checked` | blue | 26 | 512.9 → 426.1 | 11 / 15 / 0 | 0.5572 | 38: -26.9 → 166.4, 19 / 18 | none |
| `flex-v2-board-checked` | red | 30 | -322.2 → 842.2 | 23 / 7 / 0 | 0.0052 | 34: -77.9 → 502.7, 21 / 13 | none |

Per cell:
- `flex-v2-board` blue: inconclusive on these 64 seeds: wins 38 → 36 (64 of 64 pairs eligible; favour variant 7, favour base 9, p = 0.8036); measured margin 192.4 → 271.9 on 64 pairs (variant higher 30, lower 33, p = 0.8013).
- `flex-v2-board` red: win-rate preference for back_carry, Belts on 1-star Taric/Annie: wins 26 → 47 (64 of 64 pairs eligible; favour variant 26, favour base 5, p = 0.0002). Supporting seeds (950000+): +1, +2, +3, +4, +7, +9, +10, +13, +15, +18, +24, +28, +29, +30, +31, +35, +40, +42, +47, +48, +51, +52, +56, +57, +61, +62.
- `flex-v2-board-checked` blue: inconclusive on these 64 seeds: wins 16 → 17 (26 of 64 pairs eligible; favour variant 3, favour base 2, p = 1.0000); measured margin 512.9 → 426.1 on 26 pairs (variant higher 11, lower 15, p = 0.5572).
- `flex-v2-board-checked` red: win-rate preference for back_carry, Belts on 1-star Taric/Annie: wins 12 → 25 (30 of 64 pairs eligible; favour variant 13, favour base 0, p = 0.0002). Supporting seeds (950000+): +2, +3, +7, +10, +13, +18, +31, +40, +42, +52, +56, +57, +62.

**Conclusion:** no recommendation against 'back_carry, Belts on 2-star Karthus/Yunara' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063: supported in some cells only (`flex-v2-board` blue: inconclusive; `flex-v2-board` red: variant win rate; `flex-v2-board-checked` blue: inconclusive; `flex-v2-board-checked` red: variant win rate).

## position_back_carry: two hexes only

Base `back_carry, 2-star carries in the corners (r4c1, r4c7)`; variant `back_carry, 2-star carries centred (r4c3, r4c5)`.

### Opponent `eight_front_anchor`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1.0000 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | -3410.6 → -3773.1 | 18 / 46 / 0 | 0.0006 | 0 | none |
| `flex-v2-board` | red | 64 | -3415.3 → -3782.9 | 17 / 47 / 0 | 0.0002 | 0 | none |
| `flex-v2-board-checked` | blue | 64 | -3410.6 → -3773.1 | 18 / 46 / 0 | 0.0006 | 0 | none |
| `flex-v2-board-checked` | red | 64 | -3415.3 → -3782.9 | 17 / 47 / 0 | 0.0002 | 0 | none |

Per cell:
- `flex-v2-board` blue: identical outcomes on every seed; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): measured margin -3410.6 → -3773.1 on 64 pairs (variant higher 18, lower 46, p = 0.0006); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +10, +11, +16, +17, +18, +21, +22, +23, +26, +27, +28, +29, +31, +32, +33, +34, +35, +36, +37, +38, +39, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +53, +54, +55, +56, +57, +58, +59, +60, +63.
- `flex-v2-board` red: identical outcomes on every seed; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): measured margin -3415.3 → -3782.9 on 64 pairs (variant higher 17, lower 47, p = 0.0002); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +6, +7, +8, +9, +10, +11, +12, +17, +18, +20, +21, +22, +24, +25, +26, +27, +28, +29, +31, +33, +34, +35, +36, +37, +39, +40, +41, +43, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +57, +58, +60, +61, +62.
- `flex-v2-board-checked` blue: identical outcomes on every seed; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): measured margin -3410.6 → -3773.1 on 64 pairs (variant higher 18, lower 46, p = 0.0006); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +10, +11, +16, +17, +18, +21, +22, +23, +26, +27, +28, +29, +31, +32, +33, +34, +35, +36, +37, +38, +39, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +53, +54, +55, +56, +57, +58, +59, +60, +63.
- `flex-v2-board-checked` red: identical outcomes on every seed; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): measured margin -3415.3 → -3782.9 on 64 pairs (variant higher 17, lower 47, p = 0.0002); win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1.0000). Supporting seeds (950000+): +0, +1, +2, +3, +6, +7, +8, +9, +10, +11, +12, +17, +18, +20, +21, +22, +24, +25, +26, +27, +28, +29, +31, +33, +34, +35, +36, +37, +39, +40, +41, +43, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +57, +58, +60, +61, +62.

**Conclusion:** prefer 'back_carry, 2-star carries in the corners (r4c1, r4c7)' (two hexes only differ; basis under `flex-v2-board`: smaller loss (margin only), from both seats) against 'eight_front_anchor' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063.
By cell: `flex-v2-board` blue: base smaller loss, margin only; `flex-v2-board` red: base smaller loss, margin only; `flex-v2-board-checked` blue: base smaller loss, margin only; `flex-v2-board-checked` red: base smaller loss, margin only.

### Opponent `back_carry, 2-star carries in the corners (r4c1, r4c7)`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 47/17/0/0/0/0 | 64 / 64 | none | 29 / 8 | 18 / 9 | 0.1221 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 34/30/0/0/0/0 | 64 / 64 | none | 14 / 18 | 20 / 12 | 0.2153 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 26/10/0/0/28/0 | 21 / 64 | 12 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 10 × base assumption_dependent, variant win; 8 × base loss, variant assumption_dependent; 8 × base win, variant assumption_dependent | 11 / 3 | 5 / 2 | 0.4531 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 25/19/0/0/20/0 | 24 / 64 | 7 × base assumption_dependent, variant assumption_dependent; 6 × base assumption_dependent, variant loss; 14 × base assumption_dependent, variant win; 7 × base loss, variant assumption_dependent; 6 × base win, variant assumption_dependent | 5 / 8 | 6 / 5 | 1.0000 |

| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied | p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |
|---|---|---:|---|---|---:|---|---|
| `flex-v2-board` | blue | 64 | 192.4 → 512.1 | 39 / 25 / 0 | 0.1034 | 0 | none |
| `flex-v2-board` | red | 64 | -192.4 → 70.1 | 36 / 28 / 0 | 0.3817 | 0 | none |
| `flex-v2-board-checked` | blue | 21 | 435.0 → 731.1 | 12 / 9 / 0 | 0.6636 | 43: 73.9 → 405.2, 27 / 16 | none |
| `flex-v2-board-checked` | red | 24 | -259.8 → -172.9 | 13 / 11 / 0 | 0.8388 | 40: -151.9 → 215.9, 23 / 17 | none |

Per cell:
- `flex-v2-board` blue: inconclusive on these 64 seeds: wins 38 → 47 (64 of 64 pairs eligible; favour variant 18, favour base 9, p = 0.1221); measured margin 192.4 → 512.1 on 64 pairs (variant higher 39, lower 25, p = 0.1034).
- `flex-v2-board` red: inconclusive on these 64 seeds: wins 26 → 34 (64 of 64 pairs eligible; favour variant 20, favour base 12, p = 0.2153); measured margin -192.4 → 70.1 on 64 pairs (variant higher 36, lower 28, p = 0.3817).
- `flex-v2-board-checked` blue: inconclusive on these 64 seeds: wins 13 → 16 (21 of 64 pairs eligible; favour variant 5, favour base 2, p = 0.4531); measured margin 435.0 → 731.1 on 21 pairs (variant higher 12, lower 9, p = 0.6636).
- `flex-v2-board-checked` red: inconclusive on these 64 seeds: wins 10 → 11 (24 of 64 pairs eligible; favour variant 6, favour base 5, p = 1.0000); measured margin -259.8 → -172.9 on 24 pairs (variant higher 13, lower 11, p = 0.8388).

**Conclusion:** no recommendation against 'back_carry, 2-star carries in the corners (r4c1, r4c7)' at the level-8, 20-unit-gold budget, from both seats, on development seeds 950000-950063: inconclusive on these 64 seeds (observed counts in the tables).

## Checksum: both boards' Belts moved at once

Under `flex-v2-board`, with the front anchor's Belts on its 1-star Karthus/Yunara and the back carry's on its 1-star Taric/Annie, the anchor formation wins 125/128 (63 as blue, 62 as red). This is a joint change, not a controlled trial.

W/L/D/T/AD/R: win, loss, draw (mutual elimination), timeout, assumption-dependent, refused, for the trial board, over all paired seeds.
