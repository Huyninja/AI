# Controlled trials at the eight-unit budget

Development replays on seeds 950000-950063 (64 seeds), both seats, paired by seed, seat, opponent and rules profile. Each trial keeps the roster, stars, opponent and every other hex or item fixed and changes one thing. Not training data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.

Profiles: `flex-v2-board` (`9abe131f8fb95742…`), `flex-v2-board-checked` (`dc9ccbced8278392…`). Settings replayed under `flex-v2-board-checked`: baseline, order_mode=simultaneous_damage, step_seconds=0.5, step_seconds=0.5 + order_mode=simultaneous_damage.

**How to read this.** `trials.json` keeps gameplay records (`rows`) apart from the analysis.
- *Win rate*: a pair counts only when both builds resolve to win, loss or draw. Assumption-dependent, timeout and refused results are excluded with their reason, and each seed counts once among the paired seeds. For this metric, a draw (mutual elimination) counts as not a win. Two-sided exact sign test on the eligible pairs where exactly one build wins.
- *Baseline margin*: the trial board's surviving HP minus the opponent's in the profile's own run; the mean difference is the mean of paired variant-minus-base differences. Under `flex-v2-board` its sensitivity to movement and event order is unverified.
- *Margin by setting* (`flex-v2-board-checked`): both builds replayed under each setting the profile checks, compared setting by setting. A margin conclusion needs a significant difference the same way in every setting; a seed whose direction reverses between settings is counted as reversing, never as robust.
- *Conclusion per cell* (p < 0.05): win-rate preference; else margin-only preference (*smaller loss* only when both builds lose on every supporting pair, *larger win* only when both win, loss-to-win flips counted apart); else a baseline-only margin difference that alternative settings do not sustain; else identical outcomes on the stated eligible pairs; else inconclusive. No eligible pair means no outcome conclusion.
- *Recommendation*: the same direction from both seats under `flex-v2-board`, with no `flex-v2-board-checked` cell pointing the other way; each seat is then marked robust or baseline only.
- p-values are computed exactly and shown to four significant figures; HP to 0.1.

## belts_front_anchor: Belt holders only

Base `front_anchor, Belts on 2-star Taric/Annie`; variant `front_anchor, Belts on 1-star Karthus/Yunara`.

### Opponent `eight_back_carry`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1 |
| `flex-v2-board` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1 |
| `flex-v2-board-checked` | blue | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1 |
| `flex-v2-board-checked` | red | 64/0/0/0/0/0 | 64/0/0/0/0/0 | 64 / 64 | none | 64 / 0 | 0 / 0 | 1 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | 3415.3 → 3343.1 | -72.2 | 40 / 24 / 0 | 0.05994 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | 3410.6 → 3348.8 | -61.8 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 64 | 3415.3 → 3343.1 | -72.2 | 40 / 24 / 0 | 0.05994 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 0 | n/a → n/a | n/a | 0 / 0 / 0 | n/a |
| `flex-v2-board-checked` | blue | setting baseline | 64 | 3415.3 → 3343.1 | -72.2 | 40 / 24 / 0 | 0.05994 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | 3393.4 → 3312.7 | -80.7 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | 3345.4 → 3236.4 | -108.9 | 41 / 23 / 0 | 0.03277 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | 3333.2 → 3229.1 | -104.1 | 41 / 23 / 0 | 0.03277 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 64 | 3410.6 → 3348.8 | -61.8 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 0 | n/a → n/a | n/a | 0 / 0 / 0 | n/a |
| `flex-v2-board-checked` | red | setting baseline | 64 | 3410.6 → 3348.8 | -61.8 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | 3397.6 → 3350.7 | -46.9 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | 3369.3 → 3291.7 | -77.6 | 37 / 27 / 0 | 0.2604 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | 3379.3 → 3290.4 | -88.9 | 37 / 27 / 0 | 0.2604 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 32, base higher in every setting 17, direction reverses 15 (seeds 950000+0, +7, +12, +18, +21, +25, +28, +32, +34, +35, +39, +40, +53, +61, +63), tied in some setting 0, incomplete 0.
- red: variant higher in every setting 26, base higher in every setting 15, direction reverses 23 (seeds 950000+0, +2, +6, +7, +19, +20, +21, +23, +28, +29, +30, +31, +32, +34, +36, +41, +45, +47, +56, +57, +58, +61, +63), tied in some setting 0, incomplete 0.

Per cell:
- `flex-v2-board` blue: identical outcomes on all 64 eligible pairs of 64; margins not separated at baseline: baseline margin 3415.3 → 3343.1, mean difference -72.2 on 64 pairs (variant higher 40, lower 24, tied 0, p = 0.05994).
- `flex-v2-board` red: identical outcomes on all 64 eligible pairs of 64; margins not separated at baseline: baseline margin 3410.6 → 3348.8, mean difference -61.8 on 64 pairs (variant higher 36, lower 28, tied 0, p = 0.3817).
- `flex-v2-board-checked` blue: identical outcomes on all 64 eligible pairs of 64; margins not separated at baseline: baseline margin 3415.3 → 3343.1, mean difference -72.2 on 64 pairs (variant higher 40, lower 24, tied 0, p = 0.05994); margin significant only under step_seconds=0.5 (front_anchor, Belts on 1-star Karthus/Yunara higher: 41/23, p = 0.03277), step_seconds=0.5 + order_mode=simultaneous_damage (front_anchor, Belts on 1-star Karthus/Yunara higher: 41/23, p = 0.03277), so no margin conclusion.
- `flex-v2-board-checked` red: identical outcomes on all 64 eligible pairs of 64; margins not separated at baseline: baseline margin 3410.6 → 3348.8, mean difference -61.8 on 64 pairs (variant higher 36, lower 28, tied 0, p = 0.3817).

**Conclusion:** no recommendation against 'eight_back_carry' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds): identical outcomes on every eligible pair, seat and profile; margins not separated.
Per seat: blue: frozen identical outcomes (64 eligible) → no frozen-profile conclusion; red: frozen identical outcomes (64 eligible) → no frozen-profile conclusion.

### Opponent `front_anchor, Belts on 2-star Taric/Annie`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 32/32/0/0/0/0 | 25/39/0/0/0/0 | 64 / 64 | none | 23 / 30 | 2 / 9 | 0.06543 |
| `flex-v2-board` | red | 32/32/0/0/0/0 | 21/43/0/0/0/0 | 64 / 64 | none | 20 / 31 | 1 / 12 | 0.003418 |
| `flex-v2-board-checked` | blue | 29/27/0/0/8/0 | 22/35/0/0/7/0 | 51 / 64 | 2 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 1 × base assumption_dependent, variant win; 2 × base loss, variant assumption_dependent; 3 × base win, variant assumption_dependent | 21 / 25 | 0 / 5 | 0.0625 |
| `flex-v2-board-checked` | red | 27/29/0/0/8/0 | 18/38/0/0/8/0 | 51 / 64 | 3 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 2 × base loss, variant assumption_dependent; 3 × base win, variant assumption_dependent | 18 / 27 | 0 / 6 | 0.03125 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | 101.1 → -563.5 | -664.6 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | -101.1 → -619.3 | -518.2 | 27 / 37 / 0 | 0.2604 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 51 | 38.5 → -549.6 | -588.1 | 14 / 37 / 0 | 0.001769 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 13 | 346.9 → -617.9 | -964.8 | 3 / 10 / 0 | 0.09229 |
| `flex-v2-board-checked` | blue | setting baseline | 64 | 101.1 → -563.5 | -664.6 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | 134.0 → -528.3 | -662.2 | 18 / 45 / 1 | 0.000898 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | 52.2 → -603.1 | -655.3 | 14 / 49 / 1 | 1.11e-05 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | 48.3 → -572.5 | -620.8 | 16 / 47 / 1 | 0.0001171 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 51 | -114.7 → -523.2 | -408.4 | 24 / 27 / 0 | 0.7798 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 13 | -47.6 → -996.7 | -949.1 | 3 / 10 / 0 | 0.09229 |
| `flex-v2-board-checked` | red | setting baseline | 64 | -101.1 → -619.3 | -518.2 | 27 / 37 / 0 | 0.2604 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | -134.0 → -597.9 | -463.9 | 24 / 39 / 1 | 0.07693 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | -52.2 → -512.9 | -460.7 | 24 / 40 / 0 | 0.05994 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -48.3 → -484.3 | -436.1 | 25 / 38 / 1 | 0.1299 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 7, base higher in every setting 34, direction reverses 22 (seeds 950000+2, +6, +12, +15, +17, +21, +25, +26, +27, +28, +31, +33, +34, +39, +41, +42, +43, +50, +56, +58, +59, +61), tied in some setting 1, incomplete 0.
- red: variant higher in every setting 13, base higher in every setting 27, direction reverses 23 (seeds 950000+1, +4, +11, +12, +16, +20, +23, +25, +27, +34, +35, +37, +41, +42, +44, +46, +47, +48, +51, +54, +56, +61, +62), tied in some setting 1, incomplete 0.

Per cell:
- `flex-v2-board` blue: higher surviving-HP margin (23 smaller loss, 15 larger win, 9 loss to win) with front_anchor, Belts on 2-star Taric/Annie (margin only): baseline margin 101.1 → -563.5, mean difference -664.6 on 64 pairs (variant higher 17, lower 47, tied 0, p = 0.0002269); sensitivity to movement and event order not checked under this profile; win rate not separated: wins 32 → 25 (64 of 64 pairs eligible; favour variant 2, favour base 9, p = 0.06543). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +7, +8, +9, +10, +11, +12, +13, +14, +15, +18, +19, +20, +22, +23, +25, +26, +27, +30, +32, +34, +35, +36, +37, +39, +41, +42, +44, +45, +46, +47, +48, +49, +51, +52, +53, +54, +56, +59, +60, +62, +63. Results on those pairs: 23 smaller loss, 15 larger win, 9 loss to win.
- `flex-v2-board` red: win-rate preference for front_anchor, Belts on 2-star Taric/Annie: wins 32 → 21 (64 of 64 pairs eligible; favour variant 1, favour base 12, p = 0.003418). Supporting seeds (950000+): +1, +15, +21, +24, +26, +29, +36, +41, +45, +52, +53, +58.
- `flex-v2-board-checked` blue: higher surviving-HP margin (14 smaller loss, 10 larger win, 5 loss to win, 5 varies by setting) with front_anchor, Belts on 2-star Taric/Annie (margin only): significant the same way under every checked setting (variant higher/lower/tied: baseline: 17/47/0, p = 0.0002269; order_mode=simultaneous_damage: 18/45/1, p = 0.000898; step_seconds=0.5: 14/49/1, p = 1.11e-05; step_seconds=0.5 + order_mode=simultaneous_damage: 16/47/1, p = 0.0001171); 34 seeds favour it in every setting, 22 reverse between settings; win rate not separated: wins 26 → 21 (51 of 64 pairs eligible; favour variant 0, favour base 5, p = 0.0625). Supporting seeds (950000+): +0, +1, +3, +4, +5, +7, +8, +9, +10, +11, +13, +14, +18, +19, +20, +22, +23, +30, +32, +35, +36, +37, +44, +45, +46, +47, +48, +49, +52, +53, +54, +60, +62, +63. Results on those pairs: 14 smaller loss, 10 larger win, 5 loss to win, 5 varies by setting.
- `flex-v2-board-checked` red: win-rate preference for front_anchor, Belts on 2-star Taric/Annie: wins 24 → 18 (51 of 64 pairs eligible; favour variant 0, favour base 6, p = 0.03125). Supporting seeds (950000+): +15, +24, +26, +52, +53, +58.

**Conclusion:** prefer 'front_anchor, Belts on 2-star Taric/Annie' (Belt holders only differ; basis under `flex-v2-board`: blue: base higher surviving-HP margin (23 smaller loss, 15 larger win, 9 loss to win), margin only, red: base win rate; robust under the checked profile on both seats) against 'front_anchor, Belts on 2-star Taric/Annie' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds).
Per seat: blue: frozen base higher surviving-HP margin (23 smaller loss, 15 larger win, 9 loss to win), margin only → robust: the checked profile gives the same direction across its settings; red: frozen base win rate → robust: the checked profile gives the same direction across its settings.

## belts_back_carry: Belt holders only

Base `back_carry, Belts on 2-star Karthus/Yunara`; variant `back_carry, Belts on 1-star Taric/Annie`.

### Opponent `eight_front_anchor`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 1/63/0/0/0/0 | 64 / 64 | none | 0 / 63 | 1 / 0 | 1 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/63/0/0/1/0 | 63 / 64 | 1 × base loss, variant assumption_dependent | 0 / 63 | 0 / 0 | 1 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | -3410.6 → -2474.2 | 936.4 | 54 / 10 / 0 | 2e-08 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | -3415.3 → -2472.1 | 943.2 | 59 / 5 / 0 | 9e-13 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 64 | -3410.6 → -2474.2 | 936.4 | 54 / 10 / 0 | 2e-08 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 0 | n/a → n/a | n/a | 0 / 0 / 0 | n/a |
| `flex-v2-board-checked` | blue | setting baseline | 64 | -3410.6 → -2474.2 | 936.4 | 54 / 10 / 0 | 2e-08 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | -3397.6 → -2493.9 | 903.7 | 51 / 13 / 0 | 1.88e-06 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | -3369.3 → -2400.9 | 968.5 | 56 / 7 / 1 | 1.36e-10 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -3379.3 → -2399.9 | 979.4 | 55 / 8 / 1 | 9.76e-10 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 63 | -3417.9 → -2516.1 | 901.8 | 58 / 5 / 0 | 1.66e-12 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 1 | -3249.6 → 301.6 | 3551.2 | 1 / 0 / 0 | 1 |
| `flex-v2-board-checked` | red | setting baseline | 64 | -3415.3 → -2472.1 | 943.2 | 59 / 5 / 0 | 9e-13 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | -3393.4 → -2393.5 | 999.9 | 60 / 4 / 0 | 7.36e-14 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | -3345.4 → -2371.5 | 973.8 | 57 / 7 / 0 | 7.64e-11 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -3333.2 → -2312.7 | 1020.5 | 58 / 6 / 0 | 9.03e-12 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 51, base higher in every setting 5, direction reverses 7 (seeds 950000+29, +32, +54, +56, +57, +58, +62), tied in some setting 1, incomplete 0.
- red: variant higher in every setting 54, base higher in every setting 2, direction reverses 8 (seeds 950000+7, +10, +13, +23, +26, +37, +38, +53), tied in some setting 0, incomplete 0.

Per cell:
- `flex-v2-board` blue: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, Belts on 1-star Taric/Annie (margin only): baseline margin -3410.6 → -2474.2, mean difference 936.4 on 64 pairs (variant higher 54, lower 10, tied 0, p = 2e-08); sensitivity to movement and event order not checked under this profile; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +1, +2, +3, +4, +5, +6, +7, +8, +9, +10, +11, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +26, +27, +28, +30, +31, +33, +34, +35, +37, +38, +39, +40, +41, +42, +43, +44, +46, +47, +48, +49, +50, +52, +54, +55, +58, +59, +61, +62, +63. Results on those pairs: 54 smaller loss.
- `flex-v2-board` red: higher surviving-HP margin (58 smaller loss, 1 loss to win) with back_carry, Belts on 1-star Taric/Annie (margin only): baseline margin -3415.3 → -2472.1, mean difference 943.2 on 64 pairs (variant higher 59, lower 5, tied 0, p = 9e-13); sensitivity to movement and event order not checked under this profile; win rate not separated: wins 0 → 1 (64 of 64 pairs eligible; favour variant 1, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +6, +7, +8, +9, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +27, +28, +29, +30, +31, +32, +33, +34, +35, +36, +37, +40, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +56, +57, +58, +59, +60, +61, +62, +63. Results on those pairs: 58 smaller loss, 1 loss to win.
- `flex-v2-board-checked` blue: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, Belts on 1-star Taric/Annie (margin only): significant the same way under every checked setting (variant higher/lower/tied: baseline: 54/10/0, p = 2e-08; order_mode=simultaneous_damage: 51/13/0, p = 1.88e-06; step_seconds=0.5: 56/7/1, p = 1.36e-10; step_seconds=0.5 + order_mode=simultaneous_damage: 55/8/1, p = 9.76e-10); 51 seeds favour it in every setting, 7 reverse between settings; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +1, +2, +3, +4, +5, +6, +7, +8, +9, +10, +11, +12, +13, +14, +15, +16, +17, +18, +19, +20, +21, +22, +23, +24, +25, +26, +27, +28, +30, +31, +33, +34, +35, +37, +38, +39, +40, +41, +42, +43, +44, +46, +47, +48, +49, +50, +52, +55, +59, +61, +63. Results on those pairs: 51 smaller loss.
- `flex-v2-board-checked` red: identical outcomes on all 63 eligible pairs of 64; higher surviving-HP margin (53 smaller loss, 1 varies by setting) with back_carry, Belts on 1-star Taric/Annie (margin only): significant the same way under every checked setting (variant higher/lower/tied: baseline: 59/5/0, p = 9e-13; order_mode=simultaneous_damage: 60/4/0, p = 7.36e-14; step_seconds=0.5: 57/7/0, p = 7.64e-11; step_seconds=0.5 + order_mode=simultaneous_damage: 58/6/0, p = 9.03e-12); 54 seeds favour it in every setting, 8 reverse between settings; win rate not separated: wins 0 → 0 (63 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +6, +8, +9, +12, +14, +15, +16, +17, +18, +19, +20, +21, +22, +24, +25, +27, +28, +29, +30, +31, +32, +33, +34, +35, +36, +40, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +51, +52, +54, +55, +56, +57, +58, +59, +60, +61, +62, +63. Results on those pairs: 53 smaller loss, 1 varies by setting.

**Conclusion:** prefer 'back_carry, Belts on 1-star Taric/Annie' (Belt holders only differ; basis under `flex-v2-board`: blue: variant smaller loss, margin only, red: variant higher surviving-HP margin (58 smaller loss, 1 loss to win), margin only; robust under the checked profile on both seats) against 'eight_front_anchor' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds).
Per seat: blue: frozen variant smaller loss, margin only → robust: the checked profile gives the same direction across its settings; red: frozen variant higher surviving-HP margin (58 smaller loss, 1 loss to win), margin only → robust: the checked profile gives the same direction across its settings.

### Opponent `back_carry, Belts on 2-star Karthus/Yunara`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 36/28/0/0/0/0 | 64 / 64 | none | 29 / 19 | 7 / 9 | 0.8036 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 47/17/0/0/0/0 | 64 / 64 | none | 21 / 12 | 26 / 5 | 0.0001922 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 27/18/0/0/19/0 | 26 / 64 | 8 × base assumption_dependent, variant assumption_dependent; 9 × base assumption_dependent, variant loss; 10 × base assumption_dependent, variant win; 6 × base loss, variant assumption_dependent; 5 × base win, variant assumption_dependent | 14 / 7 | 3 / 2 | 1 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 39/10/0/0/15/0 | 30 / 64 | 8 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 14 × base assumption_dependent, variant win; 3 × base loss, variant assumption_dependent; 4 × base win, variant assumption_dependent | 12 / 5 | 13 / 0 | 0.0002441 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | 192.4 → 271.9 | 79.5 | 30 / 33 / 1 | 0.8013 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | -192.4 → 661.8 | 854.2 | 44 / 20 / 0 | 0.00369 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 26 | 512.9 → 426.1 | -86.9 | 11 / 15 / 0 | 0.5572 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 38 | -26.9 → 166.4 | 193.4 | 19 / 18 / 1 | 1 |
| `flex-v2-board-checked` | blue | setting baseline | 64 | 192.4 → 271.9 | 79.5 | 30 / 33 / 1 | 0.8013 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | 201.0 → 264.8 | 63.8 | 31 / 32 / 1 | 1 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | -73.5 → 261.0 | 334.5 | 35 / 29 / 0 | 0.5323 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -118.7 → 241.0 | 359.7 | 37 / 27 / 0 | 0.2604 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 30 | -322.2 → 842.2 | 1164.4 | 23 / 7 / 0 | 0.005223 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 34 | -77.9 → 502.7 | 580.6 | 21 / 13 / 0 | 0.2295 |
| `flex-v2-board-checked` | red | setting baseline | 64 | -192.4 → 661.8 | 854.2 | 44 / 20 / 0 | 0.00369 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | -201.0 → 589.9 | 790.8 | 44 / 20 / 0 | 0.00369 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | 73.5 → 493.6 | 420.1 | 37 / 25 / 2 | 0.1619 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | 118.7 → 394.7 | 276.0 | 36 / 27 / 1 | 0.3135 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 19, base higher in every setting 18, direction reverses 26 (seeds 950000+4, +5, +9, +11, +12, +13, +16, +18, +19, +24, +25, +26, +27, +30, +32, +33, +40, +41, +47, +48, +53, +55, +58, +60, +62, +63), tied in some setting 1, incomplete 0.
- red: variant higher in every setting 30, base higher in every setting 12, direction reverses 21 (seeds 950000+1, +4, +14, +15, +16, +20, +22, +24, +28, +33, +35, +44, +45, +47, +49, +50, +51, +55, +59, +60, +63), tied in some setting 1, incomplete 0.

Per cell:
- `flex-v2-board` blue: inconclusive on these 64 seeds: wins 38 → 36 (64 of 64 pairs eligible; favour variant 7, favour base 9, p = 0.8036); baseline margin 192.4 → 271.9, mean difference 79.5 on 64 pairs (variant higher 30, lower 33, tied 1, p = 0.8013).
- `flex-v2-board` red: win-rate preference for back_carry, Belts on 1-star Taric/Annie: wins 26 → 47 (64 of 64 pairs eligible; favour variant 26, favour base 5, p = 0.0001922). Supporting seeds (950000+): +1, +2, +3, +4, +7, +9, +10, +13, +15, +18, +24, +28, +29, +30, +31, +35, +40, +42, +47, +48, +51, +52, +56, +57, +61, +62.
- `flex-v2-board-checked` blue: inconclusive on these 64 seeds: wins 16 → 17 (26 of 64 pairs eligible; favour variant 3, favour base 2, p = 1); baseline margin 192.4 → 271.9, mean difference 79.5 on 64 pairs (variant higher 30, lower 33, tied 1, p = 0.8013).
- `flex-v2-board-checked` red: win-rate preference for back_carry, Belts on 1-star Taric/Annie: wins 12 → 25 (30 of 64 pairs eligible; favour variant 13, favour base 0, p = 0.0002441). Supporting seeds (950000+): +2, +3, +7, +10, +13, +18, +31, +40, +42, +52, +56, +57, +62.

**Conclusion:** no recommendation against 'back_carry, Belts on 2-star Karthus/Yunara' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds): supported in some cells only (`flex-v2-board` blue: inconclusive; `flex-v2-board` red: variant win rate; `flex-v2-board-checked` blue: inconclusive; `flex-v2-board-checked` red: variant win rate).
Per seat: blue: frozen inconclusive → no frozen-profile conclusion; red: frozen variant win rate → robust: the checked profile gives the same direction across its settings.

## position_back_carry: two hexes only

Base `back_carry, 2-star carries in the corners (r4c1, r4c7)`; variant `back_carry, 2-star carries centred (r4c3, r4c5)`.

### Opponent `eight_front_anchor`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |
| `flex-v2-board` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |
| `flex-v2-board-checked` | blue | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |
| `flex-v2-board-checked` | red | 0/64/0/0/0/0 | 0/64/0/0/0/0 | 64 / 64 | none | 0 / 64 | 0 / 0 | 1 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | -3410.6 → -3773.1 | -362.5 | 18 / 46 / 0 | 0.0006174 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | -3415.3 → -3782.9 | -367.6 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 64 | -3410.6 → -3773.1 | -362.5 | 18 / 46 / 0 | 0.0006174 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 0 | n/a → n/a | n/a | 0 / 0 / 0 | n/a |
| `flex-v2-board-checked` | blue | setting baseline | 64 | -3410.6 → -3773.1 | -362.5 | 18 / 46 / 0 | 0.0006174 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | -3397.6 → -3758.9 | -361.3 | 18 / 46 / 0 | 0.0006174 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | -3369.3 → -3742.0 | -372.7 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -3379.3 → -3716.2 | -336.9 | 18 / 46 / 0 | 0.0006174 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 64 | -3415.3 → -3782.9 | -367.6 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 0 | n/a → n/a | n/a | 0 / 0 / 0 | n/a |
| `flex-v2-board-checked` | red | setting baseline | 64 | -3415.3 → -3782.9 | -367.6 | 17 / 47 / 0 | 0.0002269 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | -3393.4 → -3765.3 | -371.9 | 16 / 48 / 0 | 7.73e-05 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | -3345.4 → -3677.2 | -331.8 | 20 / 44 / 0 | 0.00369 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -3333.2 → -3640.8 | -307.6 | 23 / 41 / 0 | 0.03277 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 12, base higher in every setting 40, direction reverses 12 (seeds 950000+2, +12, +13, +29, +30, +32, +33, +51, +52, +56, +61, +63), tied in some setting 0, incomplete 0.
- red: variant higher in every setting 14, base higher in every setting 41, direction reverses 9 (seeds 950000+16, +18, +20, +23, +26, +30, +49, +52, +62), tied in some setting 0, incomplete 0.

Per cell:
- `flex-v2-board` blue: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): baseline margin -3410.6 → -3773.1, mean difference -362.5 on 64 pairs (variant higher 18, lower 46, tied 0, p = 0.0006174); sensitivity to movement and event order not checked under this profile; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +2, +3, +4, +5, +10, +11, +16, +17, +18, +21, +22, +23, +26, +27, +28, +29, +31, +32, +33, +34, +35, +36, +37, +38, +39, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +53, +54, +55, +56, +57, +58, +59, +60, +63. Results on those pairs: 46 smaller loss.
- `flex-v2-board` red: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): baseline margin -3415.3 → -3782.9, mean difference -367.6 on 64 pairs (variant higher 17, lower 47, tied 0, p = 0.0002269); sensitivity to movement and event order not checked under this profile; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +2, +3, +6, +7, +8, +9, +10, +11, +12, +17, +18, +20, +21, +22, +24, +25, +26, +27, +28, +29, +31, +33, +34, +35, +36, +37, +39, +40, +41, +43, +46, +47, +48, +49, +50, +51, +52, +53, +54, +55, +57, +58, +60, +61, +62. Results on those pairs: 47 smaller loss.
- `flex-v2-board-checked` blue: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): significant the same way under every checked setting (variant higher/lower/tied: baseline: 18/46/0, p = 0.0006174; order_mode=simultaneous_damage: 18/46/0, p = 0.0006174; step_seconds=0.5: 17/47/0, p = 0.0002269; step_seconds=0.5 + order_mode=simultaneous_damage: 18/46/0, p = 0.0006174); 40 seeds favour it in every setting, 12 reverse between settings; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +3, +4, +5, +10, +11, +16, +17, +18, +21, +22, +23, +26, +27, +28, +31, +34, +35, +36, +37, +38, +39, +41, +42, +43, +44, +45, +46, +47, +48, +49, +50, +53, +54, +55, +57, +58, +59, +60. Results on those pairs: 40 smaller loss.
- `flex-v2-board-checked` red: identical outcomes on all 64 eligible pairs of 64; smaller loss with back_carry, 2-star carries in the corners (r4c1, r4c7) (margin only): significant the same way under every checked setting (variant higher/lower/tied: baseline: 17/47/0, p = 0.0002269; order_mode=simultaneous_damage: 16/48/0, p = 7.73e-05; step_seconds=0.5: 20/44/0, p = 0.00369; step_seconds=0.5 + order_mode=simultaneous_damage: 23/41/0, p = 0.03277); 41 seeds favour it in every setting, 9 reverse between settings; win rate not separated: wins 0 → 0 (64 of 64 pairs eligible; favour variant 0, favour base 0, p = 1). Supporting seeds (950000+): +0, +1, +2, +3, +6, +7, +8, +9, +10, +11, +12, +17, +21, +22, +24, +25, +27, +28, +29, +31, +33, +34, +35, +36, +37, +39, +40, +41, +43, +46, +47, +48, +50, +51, +53, +54, +55, +57, +58, +60, +61. Results on those pairs: 41 smaller loss.

**Conclusion:** prefer 'back_carry, 2-star carries in the corners (r4c1, r4c7)' (two hexes only differ; basis under `flex-v2-board`: blue: base smaller loss, margin only, red: base smaller loss, margin only; robust under the checked profile on both seats) against 'eight_front_anchor' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds).
Per seat: blue: frozen base smaller loss, margin only → robust: the checked profile gives the same direction across its settings; red: frozen base smaller loss, margin only → robust: the checked profile gives the same direction across its settings.

### Opponent `back_carry, 2-star carries in the corners (r4c1, r4c7)`

| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | Excluded (reason) | Both win / both loss | Favour variant / base | p |
|---|---|---|---|---|---|---|---|---:|
| `flex-v2-board` | blue | 38/26/0/0/0/0 | 47/17/0/0/0/0 | 64 / 64 | none | 29 / 8 | 18 / 9 | 0.1221 |
| `flex-v2-board` | red | 26/38/0/0/0/0 | 34/30/0/0/0/0 | 64 / 64 | none | 14 / 18 | 20 / 12 | 0.2153 |
| `flex-v2-board-checked` | blue | 21/16/0/0/27/0 | 26/10/0/0/28/0 | 21 / 64 | 12 × base assumption_dependent, variant assumption_dependent; 5 × base assumption_dependent, variant loss; 10 × base assumption_dependent, variant win; 8 × base loss, variant assumption_dependent; 8 × base win, variant assumption_dependent | 11 / 3 | 5 / 2 | 0.4531 |
| `flex-v2-board-checked` | red | 16/21/0/0/27/0 | 25/19/0/0/20/0 | 24 / 64 | 7 × base assumption_dependent, variant assumption_dependent; 6 × base assumption_dependent, variant loss; 14 × base assumption_dependent, variant win; 7 × base loss, variant assumption_dependent; 6 × base win, variant assumption_dependent | 5 / 8 | 6 / 5 | 1 |

Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays both builds.

| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / lower / tied | p |
|---|---|---|---:|---|---:|---|---:|
| `flex-v2-board` | blue | profile run (sensitivity unverified) | 64 | 192.4 → 512.1 | 319.7 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board` | red | profile run (sensitivity unverified) | 64 | -192.4 → 70.1 | 262.5 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | blue | profile run: resolved pairs | 21 | 435.0 → 731.1 | 296.1 | 12 / 9 / 0 | 0.6636 |
| `flex-v2-board-checked` | blue | profile run: disputed pairs (not evidence) | 43 | 73.9 → 405.2 | 331.3 | 27 / 16 / 0 | 0.1263 |
| `flex-v2-board-checked` | blue | setting baseline | 64 | 192.4 → 512.1 | 319.7 | 39 / 25 / 0 | 0.1034 |
| `flex-v2-board-checked` | blue | setting order_mode=simultaneous_damage | 64 | 201.0 → 472.5 | 271.6 | 40 / 24 / 0 | 0.05994 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 | 64 | -73.5 → -142.9 | -69.4 | 33 / 31 / 0 | 0.9007 |
| `flex-v2-board-checked` | blue | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | -118.7 → -106.1 | 12.6 | 34 / 30 / 0 | 0.708 |
| `flex-v2-board-checked` | red | profile run: resolved pairs | 24 | -259.8 → -172.9 | 87.0 | 13 / 11 / 0 | 0.8388 |
| `flex-v2-board-checked` | red | profile run: disputed pairs (not evidence) | 40 | -151.9 → 215.9 | 367.8 | 23 / 17 / 0 | 0.4296 |
| `flex-v2-board-checked` | red | setting baseline | 64 | -192.4 → 70.1 | 262.5 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | red | setting order_mode=simultaneous_damage | 64 | -201.0 → 71.2 | 272.2 | 37 / 27 / 0 | 0.2604 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 | 64 | 73.5 → 177.9 | 104.4 | 36 / 28 / 0 | 0.3817 |
| `flex-v2-board-checked` | red | setting step_seconds=0.5 + order_mode=simultaneous_damage | 64 | 118.7 → 231.1 | 112.4 | 36 / 28 / 0 | 0.3817 |

Per seed across the checked settings (`flex-v2-board-checked`):

- blue: variant higher in every setting 25, base higher in every setting 14, direction reverses 25 (seeds 950000+4, +5, +8, +9, +11, +12, +13, +19, +20, +21, +24, +28, +29, +31, +32, +36, +38, +40, +51, +54, +56, +58, +59, +60, +62), tied in some setting 0, incomplete 0.
- red: variant higher in every setting 24, base higher in every setting 16, direction reverses 24 (seeds 950000+1, +8, +9, +12, +14, +19, +23, +25, +26, +28, +31, +32, +35, +39, +40, +44, +45, +47, +53, +54, +55, +56, +58, +63), tied in some setting 0, incomplete 0.

Per cell:
- `flex-v2-board` blue: inconclusive on these 64 seeds: wins 38 → 47 (64 of 64 pairs eligible; favour variant 18, favour base 9, p = 0.1221); baseline margin 192.4 → 512.1, mean difference 319.7 on 64 pairs (variant higher 39, lower 25, tied 0, p = 0.1034).
- `flex-v2-board` red: inconclusive on these 64 seeds: wins 26 → 34 (64 of 64 pairs eligible; favour variant 20, favour base 12, p = 0.2153); baseline margin -192.4 → 70.1, mean difference 262.5 on 64 pairs (variant higher 36, lower 28, tied 0, p = 0.3817).
- `flex-v2-board-checked` blue: inconclusive on these 64 seeds: wins 13 → 16 (21 of 64 pairs eligible; favour variant 5, favour base 2, p = 0.4531); baseline margin 192.4 → 512.1, mean difference 319.7 on 64 pairs (variant higher 39, lower 25, tied 0, p = 0.1034).
- `flex-v2-board-checked` red: inconclusive on these 64 seeds: wins 10 → 11 (24 of 64 pairs eligible; favour variant 6, favour base 5, p = 1); baseline margin -192.4 → 70.1, mean difference 262.5 on 64 pairs (variant higher 36, lower 28, tied 0, p = 0.3817).

**Conclusion:** no recommendation against 'back_carry, 2-star carries in the corners (r4c1, r4c7)' at the level-8, 20-unit-gold budget, from both seats, on seeds 950000-950063 (64 seeds): inconclusive on these 64 seeds (`flex-v2-board` blue: inconclusive; `flex-v2-board` red: inconclusive; `flex-v2-board-checked` blue: inconclusive; `flex-v2-board-checked` red: inconclusive).
Per seat: blue: frozen inconclusive → no frozen-profile conclusion; red: frozen inconclusive → no frozen-profile conclusion.

## Checksum: both boards' Belts moved at once

Under `flex-v2-board`, with the front anchor's Belts on its 1-star Karthus/Yunara and the back carry's on its 1-star Taric/Annie, the anchor formation wins 125/128 (63 as blue, 62 as red). This is a joint change, not a controlled trial.

W/L/D/T/AD/R: win, loss, draw (mutual elimination), timeout, assumption-dependent, refused, for the trial board, over all paired seeds.
